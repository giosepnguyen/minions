
import csv
import json
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

CSV_PATH = (
    BASE_DIR / "data" / "import" / "exote"
    / "symptoms_exote_2026-12-02_fixed.csv"
)

OUTPUT_PATH = (
    BASE_DIR / "data" / "import" / "exote"
    / "symptom_matching_terms_preview.json"
)

TARGET_NAMES = {
    "ho",
    "sốt",
    "khó thở",
    "đau đầu",
    "đau họng",
    "nghẹt mũi",
    "sổ mũi",
    "buồn nôn",
    "tiêu chảy",
    "đau ngực",
}


def get_json_data(row):
    raw = row.get("json_tab2")

    if not raw:
        return {}

    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return {}


def main():
    if not CSV_PATH.exists():
        raise FileNotFoundError(f"Không tìm thấy CSV: {CSV_PATH}")

    with CSV_PATH.open(
        "r", encoding="utf-8-sig", newline=""
    ) as f:
        rows = list(csv.DictReader(f))

    preview = []

    for row in rows:
        name_vi = (row.get("common_name_vi") or "").strip()

        if name_vi.lower() not in TARGET_NAMES:
            continue

        data = get_json_data(row)

        canonical_id = (
            row.get("canonical_symptom_id")
            or data.get("canonical_symptom_id")
        )

        preview.append({
            "canonical_symptom_id": canonical_id,
            "symptom_group_id": row.get("symptom_group_id"),
            "standard_name": row.get("standard_name"),
            "common_name_vi": name_vi,
            "matching_terms": [name_vi],
            "review_status": "pending",
        })

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)

    with OUTPUT_PATH.open("w", encoding="utf-8") as f:
        json.dump(preview, f, ensure_ascii=False, indent=2)

    print("TOTAL CSV:", len(rows))
    print("MATCHED SYMPTOMS:", len(preview))
    print("OUTPUT:", OUTPUT_PATH)

    for item in preview:
        print(
            item["canonical_symptom_id"],
            "|",
            item["symptom_group_id"],
            "|",
            item["common_name_vi"],
        )


if __name__ == "__main__":
    main()
