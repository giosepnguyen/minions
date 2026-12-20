
import csv
import json
import argparse
from pathlib import Path

from sqlalchemy import text
from database import engine


# CSV nằm trong backend/data/
CSV_PATH = Path(__file__).resolve().parent / "data" / "disease_symptom.csv"

# Ngoại lệ đã được đối chiếu với database
DISEASE_ID_MAPPING = {
    "DIS_078": 75
}


def convert_disease_id(code):
    if code in DISEASE_ID_MAPPING:
        return DISEASE_ID_MAPPING[code]

    if not code.startswith("DIS_"):
        raise ValueError(f"Disease code không hợp lệ: {code}")

    return int(code.replace("DIS_", ""))


def convert_symptom_id(code):
    if not code.startswith("SYM_"):
        raise ValueError(f"Symptom code không hợp lệ: {code}")

    return int(code.replace("SYM_", ""))


def load_mapping():
    if not CSV_PATH.exists():
        raise FileNotFoundError(f"Không tìm thấy file: {CSV_PATH}")

    mappings = []

    with open(CSV_PATH, "r", encoding="utf-8-sig", newline="") as file:
        reader = csv.reader(file)

        for line_number, row in enumerate(reader, start=1):
            if len(row) != 2:
                raise ValueError(
                    f"Dòng {line_number}: CSV phải có đúng 2 cột"
                )

            map_code = row[0].strip()
            mapping = json.loads(row[1])

            if map_code != mapping.get("map_id"):
                raise ValueError(
                    f"Dòng {line_number}: map_id không khớp"
                )

            mappings.append(mapping)

    return mappings


def prepare_records(mappings):
    records = []

    for mapping in mappings:
        disease_id = convert_disease_id(mapping["disease_id"])

        for entry in mapping["symptom_entries"]:
            symptom_id = convert_symptom_id(entry["symptom_id"])

            # Giữ lại metadata từ cả mapping và symptom entry
            metadata = {
                "map_id": mapping["map_id"],
                "source_disease_id": mapping["disease_id"],
                "disease_name_vi": mapping["disease_name_vi"],
                "symptom_entry": entry,
                "disease_consideration_rule": mapping.get(
                    "disease_consideration_rule"
                ),
                "status": mapping.get("status"),
                "version": mapping.get("version")
            }

            records.append({
                "disease_id": disease_id,
                "symptom_id": symptom_id,
                "mapping_data": json.dumps(
                    metadata,
                    ensure_ascii=False
                )
            })

    return records


def validate_database(conn, records):
    disease_ids = {
        row["disease_id"] for row in records
    }

    symptom_ids = {
        row["symptom_id"] for row in records
    }

    existing_diseases = set(
        conn.execute(
            text("SELECT id FROM diseases")
        ).scalars().all()
    )

    existing_symptoms = set(
        conn.execute(
            text("SELECT id FROM symptoms")
        ).scalars().all()
    )

    missing_diseases = disease_ids - existing_diseases
    missing_symptoms = symptom_ids - existing_symptoms

    if missing_diseases:
        raise ValueError(
            f"Disease ID không tồn tại: {sorted(missing_diseases)}"
        )

    if missing_symptoms:
        raise ValueError(
            f"Symptom ID không tồn tại: {sorted(missing_symptoms)}"
        )

    pairs = [
        (row["disease_id"], row["symptom_id"])
        for row in records
    ]

    if len(pairs) != len(set(pairs)):
        raise ValueError("Phát hiện cặp disease-symptom bị trùng")

    current_count = conn.execute(
        text("SELECT COUNT(*) FROM disease_symptoms")
    ).scalar_one()

    if current_count != 0:
        raise ValueError(
            f"Bảng disease_symptoms hiện có {current_count} dòng. "
            "Script dừng để tránh import trùng."
        )

    print("Kiểm tra database thành công!")
    print("Disease IDs:", len(disease_ids))
    print("Symptom IDs:", len(symptom_ids))
    print("Records chuẩn bị:", len(records))


def import_records(conn, records):
    statement = text("""
        INSERT INTO disease_symptoms
            (disease_id, symptom_id, mapping_data)
        VALUES
            (:disease_id, :symptom_id, :mapping_data)
    """)

    conn.execute(statement, records)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--execute",
        action="store_true",
        help="Thực sự import dữ liệu vào MySQL"
    )
    args = parser.parse_args()

    mappings = load_mapping()
    records = prepare_records(mappings)

    print("Tổng mapping:", len(mappings))
    print("Tổng records:", len(records))

    if not args.execute:
        with engine.connect() as conn:
            validate_database(conn, records)

        print("\nDRY RUN: Kiểm tra thành công.")
        print("Chưa có dữ liệu nào được ghi vào MySQL.")
        print("Nếu muốn import, chạy: python import_mapping.py --execute")
        return

    # Một transaction: nếu INSERT lỗi, toàn bộ sẽ rollback
    with engine.begin() as conn:
        validate_database(conn, records)
        import_records(conn, records)

        imported_count = conn.execute(
            text("SELECT COUNT(*) FROM disease_symptoms")
        ).scalar_one()

        if imported_count != len(records):
            raise RuntimeError(
                f"Số dòng sau import không khớp: {imported_count}"
            )

    print("\nIMPORT THÀNH CÔNG!")
    print("Tổng dòng trong disease_symptoms:", imported_count)


if __name__ == "__main__":
    main()
