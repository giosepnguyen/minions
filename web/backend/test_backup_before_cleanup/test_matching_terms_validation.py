
import json
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

DATA_PATH = (
    BASE_DIR
    / "data"
    / "import"
    / "exote"
    / "symptom_matching_terms.json"
)

EXPECTED_COUNT = 10


def normalize_text(value):
    """Chuẩn hóa chuỗi để so sánh, không phân biệt hoa thường."""
    if not isinstance(value, str):
        return ""

    return " ".join(value.strip().casefold().split())


def load_data():
    if not DATA_PATH.exists():
        raise FileNotFoundError(
            f"Không tìm thấy file dữ liệu: {DATA_PATH}"
        )

    with DATA_PATH.open("r", encoding="utf-8") as file:
        return json.load(file)


def validate_data(data):
    errors = []

    if not isinstance(data, list):
        return ["Dữ liệu JSON phải là một danh sách."]

    if len(data) != EXPECTED_COUNT:
        errors.append(
            f"Số lượng bản ghi phải là {EXPECTED_COUNT}, "
            f"hiện tại là {len(data)}."
        )

    required_fields = [
        "canonical_symptom_id",
        "symptom_group_id",
        "common_name_vi",
        "matching_terms",
        "review_status",
    ]

    seen_ids = set()

    for index, item in enumerate(data, start=1):
        prefix = f"[Bản ghi {index}]"

        if not isinstance(item, dict):
            errors.append(f"{prefix} Phải là một JSON object.")
            continue

        # Kiểm tra trường bắt buộc
        for field in required_fields:
            if field not in item or item[field] is None:
                errors.append(f"{prefix} Thiếu trường {field}.")

        canonical_id = item.get("canonical_symptom_id")
        group_id = item.get("symptom_group_id")
        name = item.get("common_name_vi")
        terms = item.get("matching_terms")

        # Kiểm tra ID
        if isinstance(canonical_id, str) and canonical_id.strip():
            if canonical_id in seen_ids:
                errors.append(
                    f"{prefix} ID bị trùng: {canonical_id}"
                )
            seen_ids.add(canonical_id)

        if isinstance(group_id, str) and group_id.strip():
            if isinstance(canonical_id, str) and canonical_id.strip():
                if group_id != canonical_id:
                    print(
                        f"WARNING: {canonical_id} có symptom_group_id "
                        f"khác canonical_symptom_id: {group_id}"
                    )

        # Kiểm tra tên triệu chứng
        if not isinstance(name, str) or not name.strip():
            errors.append(f"{prefix} common_name_vi không hợp lệ.")

        # Kiểm tra matching terms
        if not isinstance(terms, list) or not terms:
            errors.append(
                f"{prefix} matching_terms phải là danh sách không rỗng."
            )
            continue

        normalized_terms = set()

        for term in terms:
            if not isinstance(term, str) or not term.strip():
                errors.append(
                    f"{prefix} Có matching term rỗng hoặc không hợp lệ."
                )
                continue

            normalized_terms.add(normalize_text(term))

        if isinstance(name, str) and name.strip():
            if normalize_text(name) not in normalized_terms:
                errors.append(
                    f"{prefix} Tên gốc '{name}' không có trong matching_terms."
                )

        # Kiểm tra trạng thái duyệt
        if item.get("review_status") not in ["pending", "approved", "rejected"]:
            errors.append(
                f"{prefix} review_status không hợp lệ."
            )

    return errors, seen_ids


def main():
    print("=== MATCHING TERMS VALIDATION ===")

    try:
        data = load_data()
    except (FileNotFoundError, json.JSONDecodeError) as error:
        print("ERROR:", error)
        sys.exit(1)

    result = validate_data(data)

    if isinstance(result, list):
        errors = result
        seen_ids = set()
    else:
        errors, seen_ids = result

    print("TOTAL RECORDS:", len(data) if isinstance(data, list) else 0)
    print("UNIQUE IDS:", len(seen_ids))

    if errors:
        print("\nVALIDATION: FAILED")
        for error in errors:
            print("-", error)
        sys.exit(1)

    print("VALIDATION: PASSED")


if __name__ == "__main__":
    main()
