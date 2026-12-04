from database import SessionLocal
import models
import json

db = SessionLocal()

try:
    rows = (
        db.query(models.DiseaseSymptoms)
        .limit(3)
        .all()
    )

    for row in rows:
        print(f"\nMapping ID: {row.id}")
        print(json.dumps(
            row.mapping_data,
            ensure_ascii=False,
            indent=2,
            default=str
        ))

finally:
    db.close()