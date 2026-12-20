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

for row in rows[:30]:
    data = json.loads(row["json_tab2"])

    question = data.get("question", {})

    print("\n" + "=" * 70)
    print("ID:", row["symptom_group_id"])
    print("STANDARD NAME:", data.get("standard_name"))
    print("COMMON NAME:", data.get("common_name_vi"))
    print("QUESTION:", question.get("text_vi"))