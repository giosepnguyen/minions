
import sys
from pathlib import Path
from collections import defaultdict

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from database import SessionLocal
from models import Symptoms, DiseaseSymptoms


def main():
    db = SessionLocal()

    try:
        # Build symptom code -> database symptom
        symptoms = db.query(Symptoms).all()

        code_to_symptom = {}
        for symptom in symptoms:
            data = symptom.symptom_data or {}
            code = data.get("symptom_id")
            if code:
                code_to_symptom[code] = symptom

        # Existing mapping pairs
        relations = db.query(DiseaseSymptoms).all()

        mapping_pairs = set()
        for relation in relations:
            data = relation.mapping_data or {}
            source_disease = data.get("source_disease_id")
            entry = data.get("symptom_entry") or {}
            source_symptom = entry.get("symptom_id")

            if source_disease and source_symptom:
                mapping_pairs.add(
                    (source_disease, source_symptom)
                )

        # Read disease references from symptom JSON
        json_pairs = set()

        for code, symptom in code_to_symptom.items():
            data = symptom.symptom_data or {}

            severity_question = data.get(
                "severity_question"
            ) or {}

            options = severity_question.get(
                "answer_options"
            ) or []

            for option in options:
                disease_ids = option.get(
                    "related_disease_ids"
                ) or []

                for disease_id in disease_ids:
                    json_pairs.add((disease_id, code))

        json_only = json_pairs - mapping_pairs

        print("=" * 70)
        print("JSON-ONLY MERGE AUDIT")
        print("=" * 70)
        print("JSON pairs:", len(json_pairs))
        print("Mapping pairs:", len(mapping_pairs))
        print("JSON only:", len(json_only))

        # Find merge notes
        merged_codes = defaultdict(list)

        for code, symptom in code_to_symptom.items():
            data = symptom.symptom_data or {}

            # Check notes in existing disease mappings
            # This section only reports source codes
            # explicitly found in mapping notes.
            pass

        print("\nJSON-ONLY SAMPLE:")
        for disease_code, symptom_code in sorted(
            json_only
        )[:30]:
            symptom = code_to_symptom.get(symptom_code)

            print({
                "disease_code": disease_code,
                "symptom_code": symptom_code,
                "symptom_name": (
                    symptom.name if symptom else None
                )
            })

        print("\nREAD-ONLY AUDIT COMPLETED")

    finally:
        db.close()


if __name__ == "__main__":
    main()
