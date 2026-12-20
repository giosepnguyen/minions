
import sys
from pathlib import Path
from collections import Counter

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from database import SessionLocal
from models import Symptoms


def main():
    db = SessionLocal()

    try:
        rows = db.query(Symptoms).all()

        symptom_ids = []
        missing_ids = []

        for row in rows:
            data = row.symptom_data or {}

            if isinstance(data, str):
                import json
                try:
                    data = json.loads(data)
                except (ValueError, TypeError):
                    data = {}

            sid = data.get("symptom_id")

            if sid:
                symptom_ids.append(sid)
            else:
                missing_ids.append(row.id)

        counts = Counter(symptom_ids)
        duplicates = {
            sid: count
            for sid, count in counts.items()
            if count > 1
        }

        print("=== SYMPTOM ID AUDIT ===")
        print("TOTAL ROWS:", len(rows))
        print("ROWS WITH symptom_id:", len(symptom_ids))
        print("ROWS WITHOUT symptom_id:", len(missing_ids))
        print("UNIQUE symptom_id:", len(counts))
        print("DUPLICATE symptom_id:", len(duplicates))

        print("\n=== DUPLICATE IDS ===")
        print(duplicates)

        print("\n=== SAMPLE IDS ===")
        print(sorted(counts.keys())[:15])

        print("\n=== ROWS WITHOUT symptom_id ===")
        print(missing_ids[:20])

    finally:
        db.close()


if __name__ == "__main__":
    main()
