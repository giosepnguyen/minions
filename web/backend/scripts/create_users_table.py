"""Create the users table if it does not exist yet."""

import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from database import engine  # noqa: E402
import models  # noqa: E402

if __name__ == "__main__":
    models.User.__table__.create(bind=engine, checkfirst=True)
    print("users table is ready")
