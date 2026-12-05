import csv
import json
from pathlib import Path
from itertools import combinations

CSV_PATH = (
    Path(__file__).resolve().parents[1]
    / "data"
    / "import"
    / "exote"
    / "symptoms_exote_2026-12-02_fixed.csv"
)

with open(CSV_PATH, "r", encoding="utf-8-sig", newline="") as f:
    rows = list(csv.DictReader(f))

symptoms = []

for row in rows:
    data = json.loads(row["json_tab2"])

    question = data.get("question", {})

    symptoms.append({
        "id": row["symptom_group_id"],
        "canonical_id": data.get("canonical_symptom_id"),
        "standard_name": data.get("standard_name"),
        "common_name_vi": data.get("common_name_vi"),
        "question": question.get("text_vi", "")
    })

print("TOTAL:", len(symptoms))
print("\n=== POSSIBLE SIMILAR SYMPTOMS ===")

keywords = [
    "ho", "khó thở", "thở khó",
    "đau đầu", "sốt", "đau họng",
    "nghẹt mũi", "sổ mũi",
    "buồn nôn", "nôn", "tiêu chảy",
    "phát ban", "mắt đỏ", "đau ngực"
]

for keyword in keywords:
    matches = [
        s for s in symptoms
        if keyword in (
            (s["common_name_vi"] or "").lower()
            + " "
            + (s["question"] or "").lower()
        )
    ]

    if len(matches) > 1:
        print(f"\n[{keyword.upper()}]")
        for s in matches:
            print(
                s["id"],
                "|",
                s["standard_name"],
                "|",
                s["common_name_vi"]
            )