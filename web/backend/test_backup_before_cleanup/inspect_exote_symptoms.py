
import csv
import json
from pathlib import Path
from collections import Counter

CSV_PATH = Path(
    "data/import/exote/symptoms_exote_2026-12-02_fixed.csv"
)

def main():
    with CSV_PATH.open(
        "r",
        encoding="utf-8-sig",
        newline=""
    ) as f:
        reader = csv.DictReader(f)
        rows = list(reader)

    print("=" * 70)
    print("EXOTE SOURCE DATA INSPECTION")
    print("=" * 70)

    print("\nTOTAL ROWS:", len(rows))
    print("\nCSV COLUMNS:")
    print(reader.fieldnames)

    json_fields = Counter()
    merge_status = Counter()
    review_status = Counter()
    canonical_ids = set()
    group_ids = set()

    for row in rows:
        try:
            data = json.loads(row.get("json_tab2") or "{}")
        except json.JSONDecodeError:
            continue

        json_fields.update(data.keys())

        canonical_id = data.get("canonical_symptom_id")
        group_id = data.get("symptom_group_id")

        if canonical_id:
            canonical_ids.add(canonical_id)

        if group_id:
            group_ids.add(group_id)

        merge_status[data.get("merge_status")] += 1
        review_status[data.get("review_status")] += 1

    print("\nJSON FIELDS:")
    for field, count in json_fields.most_common():
        print(f"{field}: {count}")

    print("\nMERGE STATUS:")
    print(dict(merge_status))

    print("\nREVIEW STATUS:")
    print(dict(review_status))

    print("\nUNIQUE CANONICAL IDS:", len(canonical_ids))
    print("UNIQUE GROUP IDS:", len(group_ids))

    print("\nSAMPLE RECORDS:")
    for row in rows[:3]:
        data = json.loads(row.get("json_tab2") or "{}")

        print(json.dumps({
            "symptom_group_id": row.get("symptom_group_id"),
            "standard_name": row.get("standard_name"),
            "canonical_symptom_id": data.get(
                "canonical_symptom_id"
            ),
            "merge_status": data.get("merge_status"),
            "merge_reason": data.get("merge_reason"),
            "review_status": data.get("review_status")
        }, ensure_ascii=False, indent=2))

    print("\nREAD-ONLY INSPECTION COMPLETED")


if __name__ == "__main__":
    main()
