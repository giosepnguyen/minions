
import sys
from pathlib import Path

# Đưa thư mục backend vào Python import path
BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from database import SessionLocal
from models import Symptoms, DiseaseSymptoms


def main():
    db = SessionLocal()

    try:
        total = db.query(Symptoms).count()

        linked = (
            db.query(DiseaseSymptoms.symptom_id)
            .distinct()
            .count()
        )

        print("=== EXISTING SYMPTOMS ===")
        print("TOTAL SYMPTOMS:", total)
        print("SYMPTOMS LINKED TO DISEASES:", linked)

        print("\n=== SAMPLE RECORDS ===")

        records = db.query(Symptoms).limit(5).all()

        for item in records:
            print({
                "id": item.id,
                "name": item.name,
                "name_vi": item.name_vi,
                "symptom_data": item.symptom_data
            })

    finally:
        db.close()


if __name__ == "__main__":
    main()
