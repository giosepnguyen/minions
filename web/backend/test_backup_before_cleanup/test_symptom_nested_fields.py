
import sys
from pathlib import Path
from collections import Counter, defaultdict

# Đảm bảo import được module từ thư mục backend
BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from database import SessionLocal
from models import Symptoms


# Các trường bắt buộc theo cấu trúc dự kiến
EXPECTED_FIELDS = {
    "root": [
        "symptom_id",
        "standard_name",
        "common_name_vi",
        "symptom_type",
        "body_region",
        "question",
        "severity_question",
        "severity_variants",
        "meta",
    ],
    "question": [
        "text_vi",
        "answer_type",
        "answer_options",
        "unit",
    ],
    "severity_question": [
        "text_vi",
        "allow_other",
        "answer_type",
        "answer_options",
        "other_label_vi",
        "source_pending",
    ],
    "variant": [
        "severity",
        "image",
        "clinical",
    ],
    "clinical": [
        "duration",
        "onset_type",
        "frequency_type",
        "characteristics",
        "location_detail",
        "relieving_factors",
        "aggravating_factors",
        "associated_symptoms",
    ],
    "relieving_factor": [
        "type",
        "level",
        "text_vi",
        "evidence_id",
        "source_pending",
    ],
    "answer_option": [
        "value",
        "label_vi",
        "related_disease_ids",
    ],
    "image": [
        "required",
    ],
}


class Audit:
    def __init__(self):
        self.field_presence = defaultdict(Counter)
        self.field_null = Counter()
        self.field_empty = Counter()
        self.field_missing = Counter()
        self.field_types = defaultdict(Counter)
        self.invalid_types = Counter()
        self.value_counts = defaultdict(Counter)
        self.source_pending = Counter()
        self.variant_distribution = Counter()
        self.variant_severity = Counter()
        self.records_with_errors = set()
        self.top_level_fields = Counter()
        self.nested_fields = Counter()

    @staticmethod
    def type_name(value):
        if isinstance(value, bool):
            return "bool"
        if isinstance(value, dict):
            return "dict"
        if isinstance(value, list):
            return "list"
        if value is None:
            return "null"
        return type(value).__name__

    def inspect_object(
        self,
        obj,
        expected_fields,
        scope,
        symptom_id,
        expected_types=None,
    ):
        if not isinstance(obj, dict):
            self.invalid_types[scope] += 1
            self.records_with_errors.add(symptom_id)
            return

        for field in expected_fields:
            key = f"{scope}.{field}"
            self.field_presence[key]["present"] += field in obj

            if field not in obj:
                self.field_missing[key] += 1
                self.records_with_errors.add(symptom_id)
                continue

            value = obj[field]
            self.field_types[key][self.type_name(value)] += 1

            if value is None:
                self.field_null[key] += 1
            elif value == "" or value == [] or value == {}:
                self.field_empty[key] += 1

            if expected_types and field in expected_types:
                allowed = expected_types[field]
                if not isinstance(value, allowed) and value is not None:
                    self.invalid_types[key] += 1
                    self.records_with_errors.add(symptom_id)

    def inspect_pending(self, obj, scope):
        if not isinstance(obj, dict):
            return

        if obj.get("source_pending") is True:
            self.source_pending[scope] += 1


def main():
    db = SessionLocal()
    audit = Audit()

    try:
        rows = db.query(Symptoms).order_by(Symptoms.id).all()
        total = len(rows)

        print("=" * 75)
        print("HEALTHGUIDE - SYMPTOM DEEP JSON AUDIT")
        print("=" * 75)
        print(f"TOTAL DATABASE ROWS: {total}")

        for row in rows:
            data = row.symptom_data
            symptom_id = (
                data.get("symptom_id", f"DB_ID_{row.id}")
                if isinstance(data, dict)
                else f"DB_ID_{row.id}"
            )

            if not isinstance(data, dict):
                audit.invalid_types["symptom_data"] += 1
                audit.records_with_errors.add(symptom_id)
                continue

            audit.top_level_fields.update(data.keys())

            # 1. Root
            audit.inspect_object(
                data,
                EXPECTED_FIELDS["root"],
                "root",
                symptom_id,
                {
                    "symptom_id": str,
                    "standard_name": str,
                    "common_name_vi": str,
                    "symptom_type": str,
                    "body_region": dict,
                    "question": dict,
                    "severity_question": dict,
                    "severity_variants": list,
                    "meta": dict,
                },
            )

            # 2. Question
            question = data.get("question")
            if isinstance(question, dict):
                audit.nested_fields.update(
                    f"question.{key}" for key in question
                )
                audit.inspect_object(
                    question,
                    EXPECTED_FIELDS["question"],
                    "question",
                    symptom_id,
                    {
                        "text_vi": str,
                        "answer_type": str,
                        "answer_options": list,
                    },
                )

                options = question.get("answer_options")
                if isinstance(options, list):
                    for option in options:
                        audit.inspect_object(
                            option,
                            EXPECTED_FIELDS["answer_option"],
                            "question.answer_option",
                            symptom_id,
                            {
                                "value": str,
                                "label_vi": str,
                                "related_disease_ids": list,
                            },
                        )

            # 3. Severity question
            severity_question = data.get("severity_question")

            if isinstance(severity_question, dict):
                audit.nested_fields.update(
                    f"severity_question.{key}"
                    for key in severity_question
                )

                audit.inspect_object(
                    severity_question,
                    EXPECTED_FIELDS["severity_question"],
                    "severity_question",
                    symptom_id,
                    {
                        "text_vi": str,
                        "allow_other": bool,
                        "answer_type": str,
                        "answer_options": list,
                        "source_pending": bool,
                    },
                )

                audit.inspect_pending(
                    severity_question,
                    "severity_question",
                )

                options = severity_question.get("answer_options")

                if isinstance(options, list):
                    for option in options:
                        audit.inspect_object(
                            option,
                            EXPECTED_FIELDS["answer_option"],
                            "severity_question.answer_option",
                            symptom_id,
                            {
                                "value": str,
                                "label_vi": str,
                                "related_disease_ids": list,
                            },
                        )

            # 4. Severity variants
            variants = data.get("severity_variants")

            if isinstance(variants, list):
                audit.variant_distribution[len(variants)] += 1

                for variant in variants:
                    if not isinstance(variant, dict):
                        audit.invalid_types[
                            "severity_variants.item"
                        ] += 1
                        audit.records_with_errors.add(symptom_id)
                        continue

                    audit.inspect_object(
                        variant,
                        EXPECTED_FIELDS["variant"],
                        "variant",
                        symptom_id,
                        {
                            "severity": str,
                            "image": dict,
                            "clinical": dict,
                        },
                    )

                    severity = variant.get("severity")
                    audit.variant_severity[
                        str(severity)
                    ] += 1

                    # 5. Image
                    image = variant.get("image")

                    if isinstance(image, dict):
                        audit.nested_fields.update(
                            f"variant.image.{key}" for key in image
                        )

                        audit.inspect_object(
                            image,
                            EXPECTED_FIELDS["image"],
                            "variant.image",
                            symptom_id,
                            {"required": bool},
                        )

                    # 6. Clinical
                    clinical = variant.get("clinical")

                    if isinstance(clinical, dict):
                        audit.nested_fields.update(
                            f"clinical.{key}" for key in clinical
                        )

                        audit.inspect_object(
                            clinical,
                            EXPECTED_FIELDS["clinical"],
                            "clinical",
                            symptom_id,
                            {
                                "duration": str,
                                "onset_type": str,
                                "frequency_type": str,
                                "characteristics": str,
                                "location_detail": str,
                                "relieving_factors": list,
                                "aggravating_factors": str,
                                "associated_symptoms": list,
                            },
                        )

                        # 7. Relieving factors
                        factors = clinical.get("relieving_factors")

                        if isinstance(factors, list):
                            for factor in factors:
                                audit.inspect_object(
                                    factor,
                                    EXPECTED_FIELDS["relieving_factor"],
                                    "relieving_factor",
                                    symptom_id,
                                    {
                                        "type": str,
                                        "level": int,
                                        "text_vi": str,
                                        "evidence_id": list,
                                        "source_pending": bool,
                                    },
                                )

                                audit.inspect_pending(
                                    factor,
                                    "relieving_factor",
                                )

                    elif clinical is not None:
                        audit.invalid_types["clinical"] += 1
                        audit.records_with_errors.add(symptom_id)

        # REPORT
        print("\n" + "=" * 75)
        print("1. TOP-LEVEL FIELD DISTRIBUTION")
        print("=" * 75)

        for field, count in audit.top_level_fields.most_common():
            print(f"{field}: {count}/{total}")

        print("\n" + "=" * 75)
        print("2. FIELD COVERAGE / MISSING / NULL / EMPTY")
        print("=" * 75)

        for field in sorted(audit.field_types):
            types = audit.field_types[field]
            present = sum(types.values())
            missing = audit.field_missing[field]
            null = audit.field_null[field]
            empty = audit.field_empty[field]

            print(f"\n{field}")
            print(f"  Present: {present}")
            print(f"  Missing: {missing}")
            print(f"  Null: {null}")
            print(f"  Empty: {empty}")
            print(f"  Types: {dict(types)}")

        print("\n" + "=" * 75)
        print("3. INVALID TYPES")
        print("=" * 75)

        if audit.invalid_types:
            for field, count in audit.invalid_types.most_common():
                print(f"{field}: {count}")
        else:
            print("No invalid types detected.")

        print("\n" + "=" * 75)
        print("4. SEVERITY VARIANT DISTRIBUTION")
        print("=" * 75)

        for count, records in sorted(
            audit.variant_distribution.items()
        ):
            print(f"{count} variants: {records} symptoms")

        print("\nSeverity values:")
        for severity, count in sorted(
            audit.variant_severity.items()
        ):
            print(f"{severity}: {count}")

        print("\n" + "=" * 75)
        print("5. NESTED FIELDS DISCOVERED")
        print("=" * 75)

        for field in sorted(audit.nested_fields):
            print(field)

        print("\n" + "=" * 75)
        print("6. SOURCE PENDING COUNTS")
        print("=" * 75)

        if audit.source_pending:
            for field, count in audit.source_pending.most_common():
                print(f"{field}: {count}")
        else:
            print("No source_pending = true found.")

        print("\n" + "=" * 75)
        print("7. RECORDS WITH STRUCTURAL ISSUES")
        print("=" * 75)
        print(f"Records affected: {len(audit.records_with_errors)}")

        print("\n" + "=" * 75)
        print("AUDIT COMPLETED - READ ONLY")
        print("=" * 75)

    finally:
        db.close()


if __name__ == "__main__":
    main()
