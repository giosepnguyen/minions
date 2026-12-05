import csv
import json
import unicodedata
from pathlib import Path
from collections import defaultdict

CSV_PATH = (
    Path(__file__).resolve().parents[1]
    / "data"
    / "import"
    / "exote"
    / "symptoms_exote_2026-12-02_fixed.csv"
)


def normalize(text):
    if not text:
        return ""

    text = text.strip().lower()
    text = unicodedata.normalize("NFD", text)

    text = "".join(
        char for char in text
        if unicodedata.category(char) != "Mn"
    )

    return " ".join(text.split())


with open(CSV_PATH, "r", encoding="utf-8-sig", newline="") as f:
    rows = list(csv.DictReader(f))

name_groups = defaultdict(list)
standard_groups = defaultdict(list)

for row in rows:
    data = json.loads(row["json_tab2"])

    group_id = row["symptom_group_id"]

    common_name = normalize(data.get("common_name_vi"))
    standard_name = normalize(data.get("standard_name"))

    if common_name:
        name_groups[common_name].append(group_id)

    if standard_name:
        standard_groups[standard_name].append(group_id)


print("TOTAL:", len(rows))

print("\n=== DUPLICATE VIETNAMESE NAMES ===")

for name, ids in name_groups.items():
    if len(ids) > 1:
        print(name, ":", ids)

print("\n=== DUPLICATE STANDARD NAMES ===")

for name, ids in standard_groups.items():
    if len(ids) > 1:
        print(name, ":", ids)