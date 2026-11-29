"""Apply db/migrations/*.sql to the database in SUPABASE_DB_URL, once each.

- Records applied files in a `shotspot_migrations` table, so running it again
  only applies new files (safe to run any time).
- Each file runs in its own transaction: if it fails, nothing from it stays.
- Reads .env with python-dotenv, so values with symbols are handled safely,
  and never prints the connection string.

Run it:  make db-migrate
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MIGRATIONS = ROOT / "db" / "migrations"


def main() -> int:
    import psycopg
    from dotenv import dotenv_values

    url = os.environ.get("SUPABASE_DB_URL") or dotenv_values(ROOT / ".env").get("SUPABASE_DB_URL")
    if not url:
        print("Set SUPABASE_DB_URL in .env first (Supabase -> Connect -> Session pooler).")
        return 1
    files = sorted(MIGRATIONS.glob("*.sql"))
    try:
        with psycopg.connect(url, connect_timeout=15, autocommit=True) as conn:
            conn.execute(
                "create table if not exists shotspot_migrations "
                "(name text primary key, applied_at timestamptz not null default now())"
            )
            # Only the database owner should touch the migration log.
            conn.execute("alter table shotspot_migrations enable row level security")
            done = {r[0] for r in conn.execute("select name from shotspot_migrations")}
            for f in files:
                if f.name in done:
                    print(f"  already applied  {f.name}")
                    continue
                with conn.transaction():
                    conn.execute(f.read_text())
                    conn.execute("insert into shotspot_migrations (name) values (%s)", (f.name,))
                print(f"  applied          {f.name}")
    except psycopg.Error as err:
        # The message can contain parts of the connection string; show the type only.
        print(
            f"Migration failed: {type(err).__name__}. Fix it and run again (nothing partial kept)."
        )
        return 1
    print("Database is up to date.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
