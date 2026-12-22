"""Show the users table structure and its rows.

Usage (from the backend folder):
    ./venv/Scripts/python.exe -X utf8 scripts/show_users.py
"""

import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import inspect, text  # noqa: E402

from database import engine  # noqa: E402


def main() -> None:
    with engine.connect() as conn:
        total = conn.execute(text("SELECT COUNT(*) FROM users")).scalar_one()

        print("=== STRUCTURE: users ===")
        for column in inspect(conn).get_columns("users"):
            nullable = "NULL" if column["nullable"] else "NOT NULL"
            print(f"  {column['name']:<20} {str(column['type']):<12} {nullable}")

        print()
        print(f"=== ROWS: {total} ===")
        if total == 0:
            print("  (no rows)")
            return

        rows = conn.execute(
            text(
                "SELECT id, email, display_name, "
                "LEFT(password_hash, 20) AS hash_prefix, "
                "terms_accepted_at, created_at, last_login_at "
                "FROM users ORDER BY id"
            )
        ).mappings()

        for row in rows:
            print(
                f"  id={row['id']}  email={row['email']}  "
                f"name={row['display_name']}  "
                f"hash={row['hash_prefix']}...  "
                f"terms={row['terms_accepted_at']}  "
                f"created={row['created_at']}  "
                f"last_login={row['last_login_at']}"
            )


if __name__ == "__main__":
    main()
