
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

with open(CSV_PATH, encoding="utf-8-sig", newline="") as f:
    rows = list(csv.DictReader(f))

fields = [
    "standard_name",
    "common_name_vi",
    "aliases",
    "synonyms",
    "keywords",
    "name_variants",
]

print("TOTAL SYMPTOMS:", len(rows))

for field in fields:
    count = 0

    for row in rows:
        try:
            data = json.loads(row["json_tab2"])
        except (json.JSONDecodeError, TypeError):
            continue

        value = data.get(field)

        if value:
            count += 1

    print(f"{field}: {count}/{len(rows)}")
