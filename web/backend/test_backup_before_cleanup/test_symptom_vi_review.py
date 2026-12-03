
import csv
import json
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from database import SessionLocal
from models import Symptoms

CSV_PATH = (
    BACKEND_DIR / "data" / "import" / "exote"
    / "symptoms_exote_2026-12-02_fixed.csv"
)

TARGET_IDS = ["SYM_013", "SYM_018", "SYM_021", "SYM_033"]


def main():
    db = SessionLocal()

    try:
        csv_data = {}

        with open(CSV_PATH, encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                try:
                    data = json.loads(row.get("json_tab2") or "{}")
                except (ValueError, TypeError):
                    continue

                if isinstance(data, dict):
                    sid = data.get("canonical_symptom_id")
                    if sid in TARGET_IDS:
                        csv_data[sid] = data

        rows = db.query(Symptoms).all()

        for row in rows:
            data = row.symptom_data or {}

            if isinstance(data, str):
                try:
                    data = json.loads(data)
                except (ValueError, TypeError):
                    data = {}

            if not isinstance(data, dict):
                continue

            sid = data.get("symptom_id")

            if sid not in TARGET_IDS:
                continue

            source = csv_data.get(sid, {})

            print(f"\n{'=' * 50}")
            print("SYMPTOM ID:", sid)
            print("DB ROW ID:", row.id)

            print("\n--- DATABASE ---")
            print("name:", row.name)
            print("name_vi:", row.name_vi)
            print("standard_name:", data.get("standard_name"))
            print("common_name_vi:", data.get("common_name_vi"))

            print("\n--- EXOTE CSV ---")
            print("standard_name:", source.get("standard_name"))
            print("common_name_vi:", source.get("common_name_vi"))
            print("question:", source.get("question"))

    finally:
        db.close()


if __name__ == "__main__":
    main()
