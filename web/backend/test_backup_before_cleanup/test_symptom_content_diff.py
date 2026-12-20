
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


def main():
    db = SessionLocal()

    try:
        db_rows = db.query(Symptoms).all()
        db_data = {}

        for row in db_rows:
            data = row.symptom_data or {}

            if isinstance(data, str):
                try:
                    data = json.loads(data)
                except (ValueError, TypeError):
                    continue

            if isinstance(data, dict) and data.get("symptom_id"):
                db_data[data["symptom_id"]] = {
                    "row_id": row.id,
                    "name": row.name,
                    "name_vi": row.name_vi,
                    "standard_name": data.get("standard_name"),
                    "common_name_vi": data.get("common_name_vi"),
                }

        csv_data = {}

        with open(CSV_PATH, encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                try:
                    data = json.loads(row.get("json_tab2") or "{}")
                except (ValueError, TypeError):
                    continue

                if not isinstance(data, dict):
                    continue

                sid = data.get("canonical_symptom_id")

                if sid:
                    csv_data[sid] = {
                        "standard_name": row.get("standard_name"),
                        "common_name_vi": row.get("common_name_vi"),
                    }

        matched = set(db_data) & set(csv_data)

        standard_diff = []
        vietnamese_diff = []

        for sid in sorted(matched):
            db_item = db_data[sid]
            csv_item = csv_data[sid]

            if (
                db_item["standard_name"]
                and db_item["standard_name"].strip().lower()
                != (csv_item["standard_name"] or "").strip().lower()
            ):
                standard_diff.append(sid)

            if (
                db_item["common_name_vi"]
                and db_item["common_name_vi"].strip()
                != (csv_item["common_name_vi"] or "").strip()
            ):
                vietnamese_diff.append(sid)

        print("=== CONTENT DIFFERENCE AUDIT ===")
        print("MATCHED IDs:", len(matched))
        print("STANDARD NAME DIFFERENCES:", len(standard_diff))
        print("VIETNAMESE NAME DIFFERENCES:", len(vietnamese_diff))

        print("\n=== STANDARD NAME DIFFERENCES ===")
        for sid in standard_diff[:30]:
            print(sid, {
                "DB": db_data[sid]["standard_name"],
                "CSV": csv_data[sid]["standard_name"],
            })

        print("\n=== VIETNAMESE NAME DIFFERENCES ===")
        for sid in vietnamese_diff[:30]:
            print(sid, {
                "DB": db_data[sid]["common_name_vi"],
                "CSV": csv_data[sid]["common_name_vi"],
            })

    finally:
        db.close()


if __name__ == "__main__":
    main()
