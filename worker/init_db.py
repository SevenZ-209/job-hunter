from __future__ import annotations

import os
import sys
from pathlib import Path

import psycopg2
from dotenv import load_dotenv


ROOT_DIR = Path(__file__).resolve().parent.parent
ENV_PATH = ROOT_DIR / ".env"
SCHEMA_PATH = ROOT_DIR / "schema.sql"


def get_migration_database_url() -> str:
    load_dotenv(dotenv_path=ENV_PATH)
    url = os.getenv("DATABASE_URL_UNPOOLED") or os.getenv("DATABASE_URL")
    if not url:
        raise RuntimeError(
            "Missing DATABASE_URL_UNPOOLED and DATABASE_URL in .env. "
            "Please configure Neon connection string first."
        )
    return url


def init_db() -> None:
    if not SCHEMA_PATH.exists():
        raise FileNotFoundError(f"Schema file not found: {SCHEMA_PATH}")

    schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")
    db_url = get_migration_database_url()
    used_var = "DATABASE_URL_UNPOOLED" if os.getenv("DATABASE_URL_UNPOOLED") else "DATABASE_URL"

    print(f"Connecting to Neon Postgres using {used_var}...")
    with psycopg2.connect(db_url) as conn:
        with conn.cursor() as cur:
            cur.execute(schema_sql)
            cur.execute(
                """
                SELECT table_name
                FROM information_schema.tables
                WHERE table_schema = 'public'
                  AND table_name IN ('cv_profiles', 'jobs', 'job_matches')
                ORDER BY table_name;
                """
            )
            tables = [row[0] for row in cur.fetchall()]
            cur.execute(
                """
                SELECT indexname
                FROM pg_indexes
                WHERE schemaname = 'public'
                  AND indexname IN ('idx_job_matches_score', 'idx_job_matches_status')
                ORDER BY indexname;
                """
            )
            indexes = [row[0] for row in cur.fetchall()]
        conn.commit()

    print("Schema applied successfully!")
    print(f"Verified tables ({len(tables)}): {', '.join(tables)}")
    print(f"Verified indexes ({len(indexes)}): {', '.join(indexes)}")


if __name__ == "__main__":
    try:
        init_db()
    except Exception as exc:
        print(f"Database initialization failed: {exc}", file=sys.stderr)
        sys.exit(1)
