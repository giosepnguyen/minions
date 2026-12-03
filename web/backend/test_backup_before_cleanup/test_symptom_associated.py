import csv
import json
from pathlib import Path

CSV_PATH = (
    Path(__file__).resolve().parents[1]
    / "data"
    / "import"
    / "exote"
    / "symptoms_exote_2026-12-02_fixed.csv"
)

with open(CSV_PATH, "r", encoding="utf-8-sig", newline="") as f:
    rows = list(csv.DictReader(f))

for row in rows[:10]:
    data = json.loads(row["json_tab2"])

    print("\n" + "=" * 70)
    print("SYMPTOM:", row["symptom_group_id"])
    print("NAME:", row["standard_name"])
    print("CANONICAL ID:", data.get("canonical_symptom_id"))

    for onset in data.get("onset_groups", []):
        for frequency in onset.get("frequency_groups", []):
            for severity in frequency.get("severity_groups", []):
                print(
                    "ASSOCIATED SYMPTOMS:",
                    severity.get("associated_symptoms")
                )