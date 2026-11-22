import os
import sqlite3
import psycopg
from psycopg import sql

DATABASE_URL = os.environ.get("DATABASE_URL")

if not DATABASE_URL:
    raise SystemExit("ERREUR : DATABASE_URL absente.")

TABLES = [
    "users",
    "posts",
    "comments",
    "likes",
    "messages",
    "followers",
    "notifications"
]

sqlite_db = sqlite3.connect("database.db")
sqlite_db.row_factory = sqlite3.Row

try:
    with psycopg.connect(
        DATABASE_URL,
        sslmode="require"
    ) as pg:

        # Vérifier que PostgreSQL est vide
        for table in TABLES:
            total = pg.execute(
                sql.SQL("SELECT COUNT(*) FROM {}").format(
                    sql.Identifier(table)
                )
            ).fetchone()[0]

            if total != 0:
                raise SystemExit(
                    f"ARRÊT : la table {table} contient déjà des données."
                )

        print("PostgreSQL est vide. Début du transfert.")

        for table in TABLES:
            rows = sqlite_db.execute(
                f'SELECT * FROM "{table}"'
            ).fetchall()

            columns = [column[1] for column in sqlite_db.execute(
                f'PRAGMA table_info("{table}")'
            ).fetchall()]

            pg_columns = [
                row[0] for row in pg.execute("""
                    SELECT column_name
                    FROM information_schema.columns
                    WHERE table_schema = 'public'
                    AND table_name = %s
                    ORDER BY ordinal_position
                """, (table,)).fetchall()
            ]

            if columns != pg_columns:
                raise RuntimeError(
                    f"Colonnes différentes dans la table {table} : "
                    f"SQLite={columns}, PostgreSQL={pg_columns}"
                )

            if rows:
                query = sql.SQL(
                    "INSERT INTO {} ({}) VALUES ({})"
                ).format(
                    sql.Identifier(table),
                    sql.SQL(", ").join(
                        sql.Identifier(col) for col in columns
                    ),
                    sql.SQL(", ").join(
                        sql.Placeholder() for _ in columns
                    )
                )

                pg.cursor().executemany(
                    query,
                    [tuple(row) for row in rows]
                )

            # Réinitialiser la séquence des identifiants
            max_id = pg.execute(
                sql.SQL("SELECT COALESCE(MAX(id), 0) FROM {}").format(
                    sql.Identifier(table)
                )
            ).fetchone()[0]

            if max_id:
                pg.execute(
                    "SELECT setval(pg_get_serial_sequence(%s, 'id'), %s, true)",
                    (table, max_id)
                )

            print(f"{table} : {len(rows)} enregistrements transférés.")

        print("\nTRANSFERT TERMINÉ AVEC SUCCÈS.")

except Exception as error:
    print("\nERREUR : transfert annulé.")
    print(error)
    raise

finally:
    sqlite_db.close()
