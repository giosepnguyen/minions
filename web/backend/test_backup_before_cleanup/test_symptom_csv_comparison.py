
import csv
import json
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from database import SessionLocal
from models import Symptoms

CSV_PATH = (
    BACKEND_DIR
    / "data"
    / "import"
    / "exote"
    / "symptoms_exote_2026-12-02_fixed.csv"
)


def main():
    db = SessionLocal()

    try:
        # Read database
        db_rows = db.query(Symptoms).all()
        db_data = {}

        for row in db_rows:
            data = row.symptom_data or {}

            if isinstance(data, str):
                try:
                    data = json.loads(data)
                except (ValueError, TypeError):
                    continue

            if not isinstance(data, dict):
                continue

            sid = data.get("symptom_id")

            if sid:
                db_data[sid] = {
                    "row_id": row.id,
                    "name": row.name,
                    "name_vi": row.name_vi,
                }

        # Read Exote CSV
        csv_data = {}

        with open(CSV_PATH, "r", encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)

            for row in reader:
                try:
                    json_data = json.loads(row.get("json_tab2") or "{}")
                except (ValueError, TypeError):
                    continue

                if not isinstance(json_data, dict):
                    continue

                sid = json_data.get("canonical_symptom_id")

                if sid:
                    csv_data[sid] = {
                        "standard_name": row.get("standard_name"),
                        "common_name_vi": row.get("common_name_vi"),
                    }

        db_ids = set(db_data)
        csv_ids = set(csv_data)

        common_ids = db_ids & csv_ids
        only_db = db_ids - csv_ids
        only_csv = csv_ids - db_ids

        print("=== DATABASE vs EXOTE CSV ===")
        print("DB IDs:", len(db_ids))
        print("CSV IDs:", len(csv_ids))
        print("IDs IN BOTH:", len(common_ids))
        print("ONLY IN DB:", len(only_db))
        print("ONLY IN CSV:", len(only_csv))

        print("\n=== ONLY IN DB (first 30) ===")
        print(sorted(only_db)[:30])

        print("\n=== ONLY IN CSV (first 30) ===")
        print(sorted(only_csv)[:30])

        print("\n=== SAMPLE MATCHED RECORDS ===")

        for sid in sorted(common_ids)[:10]:
            print({
                "symptom_id": sid,
                "db_row_id": db_data[sid]["row_id"],
                "db_name": db_data[sid]["name"],
                "csv_standard_name": csv_data[sid]["standard_name"],
            })

    finally:
        db.close()


if __name__ == "__main__":
    main()
