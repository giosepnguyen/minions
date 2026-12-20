
import sys
import json
from pathlib import Path
from collections import Counter

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from database import SessionLocal
from models import Diseases, DiseaseSymptoms, Symptoms


def main():
    db = SessionLocal()

    try:
        print("=" * 70)
        print("DIS_078 MAPPING REVIEW")
        print("=" * 70)

        # 1. Inspect DB disease 75
        disease = db.query(Diseases).filter(
            Diseases.id == 75
        ).first()

        print("\n1. DATABASE DISEASE ID 75")

        if disease:
            print({
                "id": disease.id,
                "name": disease.name,
                "category_id": disease.category_id,
                "description": disease.description,
            })
        else:
            print("Disease ID 75 not found")

        # 2. Inspect all relations mapped to DIS_078
        relations = db.query(DiseaseSymptoms).filter(
            DiseaseSymptoms.mapping_data["source_disease_id"].as_string()
            == "DIS_078"
        ).all()

        print("\n2. DIS_078 RELATIONS")
        print("Total:", len(relations))

        symptom_ids = set()
        statuses = Counter()
        db_disease_ids = Counter()

        for relation in relations:
            data = relation.mapping_data or {}
            entry = data.get("symptom_entry") or {}

            symptom_ids.add(relation.symptom_id)
            statuses[data.get("status")] += 1
            db_disease_ids[relation.disease_id] += 1

            symptom = db.query(Symptoms).filter(
                Symptoms.id == relation.symptom_id
            ).first()

            symptom_data = symptom.symptom_data if symptom else {}

            print({
                "relation_id": relation.id,
                "db_disease_id": relation.disease_id,
                "db_symptom_id": relation.symptom_id,
                "symptom_code_in_json": symptom_data.get("symptom_id"),
                "symptom_code_in_mapping": entry.get("symptom_id"),
                "symptom_name": entry.get("symptom_name"),
                "status": data.get("status"),
                "map_id": data.get("map_id"),
            })

        print("\n3. SUMMARY")
        print("Unique symptoms:", len(symptom_ids))
        print("DB disease IDs:", dict(db_disease_ids))
        print("Mapping statuses:", dict(statuses))

        # 4. Check all relation records assigned to DB disease 75
        all_relations_75 = db.query(DiseaseSymptoms).filter(
            DiseaseSymptoms.disease_id == 75
        ).all()

        print("\n4. ALL RELATIONS FOR DB DISEASE 75")
        print("Total:", len(all_relations_75))

        source_codes = Counter(
            (r.mapping_data or {}).get("source_disease_id")
            for r in all_relations_75
        )

        print("Source disease codes:", dict(source_codes))

        print("\n5. READ-ONLY AUDIT COMPLETED")

    finally:
        db.close()


if __name__ == "__main__":
    main()
