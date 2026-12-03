
import csv
import json
from pathlib import Path

CSV_PATH = (
    Path(__file__).resolve().parents[1]
    / "data" / "import" / "exote"
    / "symptoms_exote_2026-12-02_fixed.csv"
)

with open(CSV_PATH, encoding="utf-8-sig", newline="") as f:
    rows = list(csv.DictReader(f))

count = 0

for row in rows:
    data = json.loads(row["json_tab2"])

    for onset in data.get("onset_groups", []):
        for frequency in onset.get("frequency_groups", []):
            for severity in frequency.get("severity_groups", []):

                characteristics = severity.get("characteristics_list", [])

                for item in characteristics:
                    text = item.get("text_vi")

                    if text:
                        count += 1
                        print(
                            row["symptom_group_id"],
                            row["common_name_vi"],
                            "->",
                            text
                        )

print("\nTOTAL CHARACTERISTICS:", count)
