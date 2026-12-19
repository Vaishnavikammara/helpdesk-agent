"""Create the tables, demo data and the restricted role. Safe to run again.

Needs ADMIN_DATABASE_URL (the owner) and DATABASE_URL (the restricted role,
whose user name and password are taken from the URL).
"""

import os
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

GRANTS = """
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM {role};
GRANT USAGE ON SCHEMA public TO {role};
GRANT SELECT (employee_id, full_name, email, phone, department, job_title, manager_id, location, start_date)
    ON employees TO {role};
GRANT SELECT ON leave_balances, devices, tickets TO {role};
GRANT INSERT (employee_id, category, priority, title, description) ON tickets TO {role};
"""


def main() -> None:
    app = conninfo_to_dict(os.environ["DATABASE_URL"])
    role, password = app["user"], app["password"]
    with psycopg.connect(os.environ["ADMIN_DATABASE_URL"]) as conn:
        conn.execute((ROOT / "db" / "schema.sql").read_text(encoding="utf-8"))
        conn.execute((ROOT / "db" / "seed.sql").read_text(encoding="utf-8"))
        exists = conn.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (role,)).fetchone()
        verb = "ALTER" if exists else "CREATE"
        conn.execute(
            sql.SQL(verb + " ROLE {} LOGIN PASSWORD {}").format(sql.Identifier(role), sql.Literal(password))
        )
        conn.execute(sql.SQL(GRANTS).format(role=sql.Identifier(role)))
    print(f"Database ready. Restricted role: {role}")


if __name__ == "__main__":
    main()
