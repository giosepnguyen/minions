
import csv
import json
from collections import Counter
from pathlib import Path

CSV_PATH = (
    Path(__file__).resolve().parents[1]
    / "data" / "import" / "exote"
    / "symptoms_exote_2026-12-02_fixed.csv"
)

def walk(data, prefix=""):
    result = Counter()

    if isinstance(data, dict):
        for key, value in data.items():
            path = f"{prefix}.{key}" if prefix else key
            result[path] += 1
            result.update(walk(value, path))

    elif isinstance(data, list):
        for item in data:
            result.update(walk(item, prefix))

    return result


counter = Counter()

with open(CSV_PATH, encoding="utf-8-sig", newline="") as f:
    rows = list(csv.DictReader(f))

for row in rows:
    data = json.loads(row["json_tab2"])
    counter.update(walk(data))

print("TOTAL:", len(rows))
print("\nJSON FIELD FREQUENCY:")

for field, count in counter.most_common():
    print(f"{field}: {count}/{len(rows)}")
