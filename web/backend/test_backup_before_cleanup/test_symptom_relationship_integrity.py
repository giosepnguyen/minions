
import sys
import re
from pathlib import Path
from collections import Counter, defaultdict

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from database import SessionLocal
from models import Symptoms, Diseases, DiseaseSymptoms


DISEASE_PATTERN = re.compile(r"^DIS_(\d+)$")
SYMPTOM_PATTERN = re.compile(r"^SYM_(\d+)$")


def extract_related_disease_ids(value):
    """Lấy related_disease_ids từ mọi cấp JSON."""
    result = []

    if isinstance(value, dict):
        for key, item in value.items():
            if key == "related_disease_ids" and isinstance(item, list):
                result.extend(
                    x for x in item if isinstance(x, str)
                )
            else:
                result.extend(extract_related_disease_ids(item))

    elif isinstance(value, list):
        for item in value:
            result.extend(extract_related_disease_ids(item))

    return result


def main():
    db = SessionLocal()

    try:
        print("=" * 75)
        print("HEALTHGUIDE - SYMPTOM RELATIONSHIP INTEGRITY AUDIT")
        print("=" * 75)

        # -------------------------------------------------
        # 1. Load database records
        # -------------------------------------------------
        diseases = db.query(Diseases).all()
        symptoms = db.query(Symptoms).all()
        relations = db.query(DiseaseSymptoms).all()

        disease_ids = {d.id for d in diseases}

        symptom_code_to_id = {}
        symptom_id_to_code = {}

        for symptom in symptoms:
            data = symptom.symptom_data or {}
            code = data.get("symptom_id")

            if isinstance(code, str):
                symptom_code_to_id[code] = symptom.id
                symptom_id_to_code[symptom.id] = code

        disease_code_to_id = {
            f"DIS_{d.id:03d}": d.id for d in diseases
        }

        print("\n1. DATABASE COUNTS")
        print(f"Diseases: {len(diseases)}")
        print(f"Symptoms: {len(symptoms)}")
        print(f"Disease-symptom relations: {len(relations)}")
        print(f"Unique symptom codes: {len(symptom_code_to_id)}")

        # -------------------------------------------------
        # 2. Validate mapping_data
        # -------------------------------------------------
        relation_pairs = set()
        relation_pairs_from_integer_ids = set()

        invalid_disease_mapping = []
        invalid_symptom_mapping = []
        missing_mapping_data = []
        duplicate_pairs = Counter()

        source_disease_codes = set()

        for relation in relations:
            pair = (relation.disease_id, relation.symptom_id)
            duplicate_pairs[pair] += 1

            data = relation.mapping_data or {}

            if not isinstance(data, dict):
                missing_mapping_data.append(relation.id)
                continue

            source_code = data.get("source_disease_id")
            entry = data.get("symptom_entry") or {}

            symptom_code = (
                entry.get("symptom_id")
                if isinstance(entry, dict)
                else None
            )

            if not isinstance(source_code, str):
                invalid_disease_mapping.append({
                    "relation_id": relation.id,
                    "source_disease_id": source_code,
                    "db_disease_id": relation.disease_id,
                })
            else:
                source_disease_codes.add(source_code)

                match = DISEASE_PATTERN.match(source_code)

                if (
                    not match
                    or int(match.group(1)) != relation.disease_id
                    or relation.disease_id not in disease_ids
                ):
                    invalid_disease_mapping.append({
                        "relation_id": relation.id,
                        "source_disease_id": source_code,
                        "db_disease_id": relation.disease_id,
                    })

            expected_symptom_code = symptom_id_to_code.get(
                relation.symptom_id
            )

            if (
                not isinstance(symptom_code, str)
                or symptom_code != expected_symptom_code
            ):
                invalid_symptom_mapping.append({
                    "relation_id": relation.id,
                    "db_symptom_id": relation.symptom_id,
                    "mapping_symptom_code": symptom_code,
                    "actual_symptom_code": expected_symptom_code,
                })

            if isinstance(source_code, str) and isinstance(symptom_code, str):
                relation_pairs.add((source_code, symptom_code))

            relation_pairs_from_integer_ids.add(pair)

        print("\n2. RELATION MAPPING VALIDATION")
        print(f"Invalid disease mappings: {len(invalid_disease_mapping)}")
        print(f"Invalid symptom mappings: {len(invalid_symptom_mapping)}")
        print(f"Missing/invalid mapping_data: {len(missing_mapping_data)}")

        duplicate_pair_list = [
            (pair, count)
            for pair, count in duplicate_pairs.items()
            if count > 1
        ]

        print(f"Duplicate disease-symptom pairs: {len(duplicate_pair_list)}")

        if invalid_disease_mapping:
            print("\nDisease mapping examples:")
            for item in invalid_disease_mapping[:10]:
                print(item)

        if invalid_symptom_mapping:
            print("\nSymptom mapping examples:")
            for item in invalid_symptom_mapping[:10]:
                print(item)

        if duplicate_pair_list:
            print("\nDuplicate pair examples:")
            for item in duplicate_pair_list[:10]:
                print(item)

        # -------------------------------------------------
        # 3. Validate JSON disease references
        # -------------------------------------------------
        json_pairs = set()
        json_disease_codes = set()
        unknown_json_codes = defaultdict(set)

        for symptom in symptoms:
            data = symptom.symptom_data or {}
            symptom_code = data.get("symptom_id")

            if not isinstance(symptom_code, str):
                continue

            related_codes = extract_related_disease_ids(data)

            for disease_code in related_codes:
                json_disease_codes.add(disease_code)

                if disease_code not in disease_code_to_id:
                    unknown_json_codes[disease_code].add(symptom_code)

                json_pairs.add((disease_code, symptom_code))

        print("\n3. JSON DISEASE REFERENCES")
        print(f"Unique disease codes in JSON: {len(json_disease_codes)}")
        print(f"Unique JSON disease-symptom pairs: {len(json_pairs)}")
        print(f"Unknown disease codes: {len(unknown_json_codes)}")

        for code, symptom_codes in sorted(unknown_json_codes.items()):
            print({
                "disease_code": code,
                "affected_symptom_count": len(symptom_codes),
                "sample_symptoms": sorted(symptom_codes)[:10],
            })

        # -------------------------------------------------
        # 4. Compare JSON pairs with mapping_data pairs
        # -------------------------------------------------
        json_only = json_pairs - relation_pairs
        relation_only = relation_pairs - json_pairs

        print("\n4. JSON VS DISEASE_SYMPTOMS COMPARISON")
        print(f"Pairs in JSON: {len(json_pairs)}")
        print(f"Pairs in mapping_data: {len(relation_pairs)}")
        print(f"JSON only: {len(json_only)}")
        print(f"Mapping only: {len(relation_only)}")

        print("\nJSON-only examples:")
        for item in sorted(json_only)[:20]:
            print(item)

        print("\nMapping-only examples:")
        for item in sorted(relation_only)[:20]:
            print(item)

        # -------------------------------------------------
        # 5. Foreign key integrity
        # -------------------------------------------------
        invalid_fk_diseases = []
        invalid_fk_symptoms = []

        for relation in relations:
            if relation.disease_id not in disease_ids:
                invalid_fk_diseases.append(relation.id)

            if relation.symptom_id not in symptom_id_to_code:
                invalid_fk_symptoms.append(relation.id)

        print("\n5. FOREIGN KEY INTEGRITY")
        print(f"Relations with missing diseases: {len(invalid_fk_diseases)}")
        print(f"Relations with missing symptoms: {len(invalid_fk_symptoms)}")

        # -------------------------------------------------
        # 6. Summary
        # -------------------------------------------------
        print("\n" + "=" * 75)
        print("AUDIT SUMMARY")
        print("=" * 75)

        checks = {
            "Disease mapping": len(invalid_disease_mapping) == 0,
            "Symptom mapping": len(invalid_symptom_mapping) == 0,
            "Mapping data": len(missing_mapping_data) == 0,
            "Duplicate pairs": len(duplicate_pair_list) == 0,
            "Foreign key diseases": len(invalid_fk_diseases) == 0,
            "Foreign key symptoms": len(invalid_fk_symptoms) == 0,
            "JSON disease references": len(unknown_json_codes) == 0,
        }

        for name, passed in checks.items():
            print(f"[{'PASS' if passed else 'CHECK'}] {name}")

        print("\nNOTE:")
        print("- JSON-only and Mapping-only pairs are differences to review.")
        print("- They are not automatically classified as errors.")
        print("- This script performs no database writes.")

        print("\nAUDIT COMPLETED - READ ONLY")
        print("=" * 75)

    finally:
        db.close()


if __name__ == "__main__":
    main()
