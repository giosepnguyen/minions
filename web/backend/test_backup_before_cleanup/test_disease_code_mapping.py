
import sys
import re
import json
from pathlib import Path
from collections import Counter

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from database import SessionLocal
from models import Symptoms, DiseaseSymptoms, Diseases


CODE_PATTERN = re.compile(r"^DIS_(\d+)$")


def find_disease_codes(value, path="$"):
    """Tìm mã DIS_... ở mọi cấp JSON."""
    found = []

    if isinstance(value, dict):
        for key, item in value.items():
            found.extend(
                find_disease_codes(item, f"{path}.{key}")
            )

    elif isinstance(value, list):
        for index, item in enumerate(value):
            found.extend(
                find_disease_codes(item, f"{path}[{index}]")
            )

    elif isinstance(value, str):
        if CODE_PATTERN.match(value):
            found.append((value, path))

    return found


def main():
    db = SessionLocal()

    try:
        print("=" * 70)
        print("DISEASE CODE MAPPING AUDIT")
        print("=" * 70)

        # 1. Disease table statistics
        diseases = db.query(Diseases).order_by(Diseases.id).all()
        disease_ids = {d.id for d in diseases}

        print(f"\n1. DISEASE TABLE")
        print(f"Total diseases: {len(diseases)}")
        print(f"Minimum DB ID: {min(disease_ids) if disease_ids else None}")
        print(f"Maximum DB ID: {max(disease_ids) if disease_ids else None}")

        print("\nFirst 10 disease records:")
        for disease in diseases[:10]:
            print({
                "id": disease.id,
                "name": disease.name,
            })

        # 2. Inspect mapping_data
        relations = db.query(DiseaseSymptoms).all()

        print(f"\n2. DISEASE_SYMPTOMS")
        print(f"Total relations: {len(relations)}")

        mapping_types = Counter()
        mapping_keys = Counter()
        mapping_samples = []

        for relation in relations:
            data = relation.mapping_data

            mapping_types[type(data).__name__] += 1

            if isinstance(data, dict):
                mapping_keys.update(data.keys())

            if data and len(mapping_samples) < 10:
                mapping_samples.append({
                    "relation_id": relation.id,
                    "disease_id": relation.disease_id,
                    "symptom_id": relation.symptom_id,
                    "mapping_data": data,
                })

        print("mapping_data types:", dict(mapping_types))
        print("mapping_data keys:", dict(mapping_keys))

        print("\nNon-empty mapping_data samples:")
        for sample in mapping_samples:
            print(json.dumps(
                sample,
                ensure_ascii=False,
                default=str,
                indent=2
            ))

        # 3. Scan all symptom JSON for DIS codes
        symptoms = db.query(Symptoms).all()

        code_to_symptoms = {}
        code_paths = Counter()

        for symptom in symptoms:
            data = symptom.symptom_data or {}

            for code, path in find_disease_codes(data):
                code_to_symptoms.setdefault(code, set()).add(symptom.id)
                code_paths[path.split(".")[-1]] += 1

        json_codes = set(code_to_symptoms)

        print("\n3. DISEASE CODES FOUND IN SYMPTOM JSON")
        print(f"Unique DIS codes: {len(json_codes)}")
        print(f"JSON code occurrences: {sum(map(len, code_to_symptoms.values()))}")
        print("JSON fields containing codes:", dict(code_paths))

        print("\nFirst 30 codes:")
        for code in sorted(
            json_codes,
            key=lambda x: int(CODE_PATTERN.match(x).group(1))
        )[:30]:
            print(f"{code}: used by {len(code_to_symptoms[code])} symptoms")

        # 4. Diagnostic only: compare numeric suffix with DB ID
        suffix_matches = []
        suffix_missing = []

        for code in sorted(
            json_codes,
            key=lambda x: int(CODE_PATTERN.match(x).group(1))
        ):
            numeric_id = int(CODE_PATTERN.match(code).group(1))

            if numeric_id in disease_ids:
                suffix_matches.append((code, numeric_id))
            else:
                suffix_missing.append((code, numeric_id))

        print("\n4. NUMERIC SUFFIX COMPARISON (NOT PROOF OF MAPPING)")
        print(f"Suffix exists as DB ID: {len(suffix_matches)}")
        print(f"Suffix absent from DB: {len(suffix_missing)}")

        print("First 20 suffix matches:")
        for item in suffix_matches[:20]:
            print(item)

        print("First 20 suffixes absent from DB:")
        for item in suffix_missing[:20]:
            print(item)

        print("\n" + "=" * 70)
        print("AUDIT COMPLETED - READ ONLY")
        print("=" * 70)

    finally:
        db.close()


if __name__ == "__main__":
    main()
