
import json
import re
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

DATA_PATH = (
    BASE_DIR / "data" / "import" / "exote"
    / "symptom_matching_terms.json"
)


def normalize_text(text):
    return " ".join(text.casefold().split())


def contains_term(text, term):
    text = normalize_text(text)
    term = normalize_text(term)

    pattern = r"(?<!\w)" + re.escape(term) + r"(?!\w)"
    return re.search(pattern, text) is not None


def extract_symptoms(text, symptoms):
    results = []

    for symptom in symptoms:
        for term in symptom["matching_terms"]:
            if contains_term(text, term):
                results.append({
                    "canonical_symptom_id": symptom["canonical_symptom_id"],
                    "common_name_vi": symptom["common_name_vi"],
                    "matched_term": term
                })
                break

    return results


def main():
    with DATA_PATH.open("r", encoding="utf-8") as file:
        symptoms = json.load(file)

    test_cases = [
        ("Tôi đang bị ho", "SYM_001"),
        ("Tôi bị khó thở", "SYM_002"),
        ("Tôi thường xuyên nhức đầu", "SYM_011"),
        ("Tôi đang sốt", "SYM_016"),
        ("Tôi bị rát họng", "SYM_017"),
        ("Tôi đi ngoài phân lỏng", "SYM_019"),
        ("Tôi bị đau ngực", "SYM_024"),
        ("Tôi bị tắc mũi", "SYM_025"),
        ("Tôi có cảm giác muốn nôn", "SYM_037"),
        ("Tôi bị chảy nước mũi", "SYM_053"),
    ]

    passed = 0
    failed = 0

    print("=== MATCHING TERMS EXTRACTION TEST ===")

    for text, expected_id in test_cases:
        results = extract_symptoms(text, symptoms)
        found_ids = {
            item["canonical_symptom_id"]
            for item in results
        }

        success = expected_id in found_ids

        if success:
            passed += 1
            print("[PASS]", text, "->", expected_id)
        else:
            failed += 1
            print("[FAIL]", text, "-> Expected:", expected_id)
            print("       Found:", found_ids)

    print("\nTOTAL:", len(test_cases))
    print("PASSED:", passed)
    print("FAILED:", failed)


if __name__ == "__main__":
    main()
