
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
    reader = csv.DictReader(f)

    print("=== CSV HEADERS ===")
    print(reader.fieldnames)

    for index, row in enumerate(reader):
        if index >= 3:
            break

        print(f"\n=== ROW {index + 1} ===")
        print("symptom_group_id:", row.get("symptom_group_id"))
        print("standard_name:", row.get("standard_name"))
        print("common_name_vi:", row.get("common_name_vi"))

        raw = row.get("json_tab2")
        print("json_tab2 raw:", repr(raw[:1000] if raw else raw))

        try:
            parsed = json.loads(raw or "{}")
            print("JSON type:", type(parsed).__name__)

            if isinstance(parsed, dict):
                print("JSON keys:", list(parsed.keys()))
            elif isinstance(parsed, list):
                print("JSON list length:", len(parsed))
                if parsed:
                    print("First item:", parsed[0])

        except (ValueError, TypeError) as e:
            print("JSON parse error:", e)
