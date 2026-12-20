import csv
import json
from pathlib import Path
from collections import defaultdict

CSV_PATH = (
    Path(__file__).resolve().parents[1]
    / "data"
    / "import"
    / "exote"
    / "symptoms_exote_2026-12-02_fixed.csv"
)

with open(CSV_PATH, "r", encoding="utf-8-sig", newline="") as f:
    rows = list(csv.DictReader(f))

canonical_to_groups = defaultdict(list)
missing_canonical = []
non_empty_associated = []
empty_associated_count = 0

for row in rows:
    data = json.loads(row["json_tab2"])

    group_id = row["symptom_group_id"]
    canonical_id = data.get("canonical_symptom_id")

    if not canonical_id:
        missing_canonical.append(group_id)
    else:
        canonical_to_groups[canonical_id].append(group_id)

    has_associated = False

    for onset in data.get("onset_groups", []):
        for frequency in onset.get("frequency_groups", []):
            for severity in frequency.get("severity_groups", []):
                associated = severity.get("associated_symptoms", [])

                if associated:
                    has_associated = True
                    non_empty_associated.append({
                        "symptom_group_id": group_id,
                        "associated_symptoms": associated
                    })

    if not has_associated:
        empty_associated_count += 1

duplicate_canonical = {
    canonical: groups
    for canonical, groups in canonical_to_groups.items()
    if len(groups) > 1
}

print("TOTAL ROWS:", len(rows))
print("UNIQUE SYMPTOM GROUP IDs:", len(set(
    row["symptom_group_id"] for row in rows
)))
print("UNIQUE CANONICAL IDs:", len(canonical_to_groups))
print("MISSING CANONICAL IDs:", missing_canonical)
print("DUPLICATE CANONICAL IDs:", duplicate_canonical)
print("ROWS WITH EMPTY ASSOCIATED SYMPTOMS:", empty_associated_count)
print("ROWS WITH NON-EMPTY ASSOCIATED SYMPTOMS:", len(non_empty_associated))

if non_empty_associated:
    print("\nNON-EMPTY ASSOCIATED EXAMPLES:")
    for item in non_empty_associated[:10]:
        print(item)