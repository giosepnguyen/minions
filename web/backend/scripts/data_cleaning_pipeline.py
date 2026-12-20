"""
HealthGuide data cleaning pipeline
----------------------------------
Read-only with respect to MySQL and source files.
Outputs are written to data/cleaned/.

Run from backend directory:
    python -X utf8 scripts/data_cleaning_pipeline.py

Expected project imports:
    database.SessionLocal
    models.Symptoms, models.Diseases, models.DiseaseSymptoms
"""

from __future__ import annotations

import csv
import json
import re
import sys
import traceback
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# Ensure imports work when run from backend or from scripts/
BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from database import SessionLocal
from models import Symptoms, Diseases, DiseaseSymptoms


DATA_DIR = BACKEND_DIR / "data"
EXOTE_DIR = DATA_DIR / "import" / "exote"
OUTPUT_DIR = DATA_DIR / "cleaned"

SYMPTOM_SOURCE = EXOTE_DIR / "symptoms_exote_2026-12-02_fixed.csv"
MAPPING_SOURCE = DATA_DIR / "disease_symptom.csv"

SYM_RE = re.compile(r"\bSYM_\d{3,}\b", re.IGNORECASE)
DISEASE_RE = re.compile(r"\bDIS_\d{3,}\b", re.IGNORECASE)


def json_value(value: Any) -> Any:
    """Return a Python object from a SQLAlchemy JSON field or JSON string."""
    if value is None:
        return None
    if isinstance(value, (dict, list)):
        return value
    if isinstance(value, str):
        try:
            return json.loads(value)
        except json.JSONDecodeError:
            return None
    return None


def write_csv(path: Path, rows: list[dict[str, Any]], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=fieldnames,
            extrasaction="ignore",
            lineterminator="\n",
        )
        writer.writeheader()
        for row in rows:
            clean = {}
            for key in fieldnames:
                value = row.get(key, "")
                if isinstance(value, (dict, list, tuple, set)):
                    if isinstance(value, set):
                        value = sorted(value)
                    value = json.dumps(value, ensure_ascii=False)
                elif value is None:
                    value = ""
                clean[key] = value
            writer.writerow(clean)


def read_mapping_csv(path: Path):
    """Read two-column CSV where column 2 is a multiline, escaped JSON string."""
    records: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []

    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f, delimiter=",", quotechar='"')
        for record_no, row in enumerate(reader, start=1):
            if not row:
                continue
            if len(row) != 2:
                rejected.append({
                    "source_file": str(path.relative_to(BACKEND_DIR)),
                    "record_number": record_no,
                    "map_id": row[0] if row else "",
                    "reason": f"Expected 2 CSV columns; found {len(row)}",
                    "raw_preview": repr(row)[:500],
                })
                continue

            outer_map_id, json_text = row
            try:
                payload = json.loads(json_text)
            except json.JSONDecodeError as exc:
                rejected.append({
                    "source_file": str(path.relative_to(BACKEND_DIR)),
                    "record_number": record_no,
                    "map_id": outer_map_id,
                    "reason": f"Invalid JSON: {exc}",
                    "raw_preview": json_text[:500],
                })
                continue

            if not isinstance(payload, dict):
                rejected.append({
                    "source_file": str(path.relative_to(BACKEND_DIR)),
                    "record_number": record_no,
                    "map_id": outer_map_id,
                    "reason": "JSON root is not an object",
                    "raw_preview": json_text[:500],
                })
                continue

            entries = payload.get("symptom_entries")
            if not isinstance(entries, list):
                rejected.append({
                    "source_file": str(path.relative_to(BACKEND_DIR)),
                    "record_number": record_no,
                    "map_id": outer_map_id,
                    "reason": "symptom_entries is missing or is not a list",
                    "raw_preview": json_text[:500],
                })
                continue

            records.append({
                "outer_map_id": outer_map_id,
                "payload": payload,
                "record_number": record_no,
            })

    return records, rejected


def read_symptom_source(path: Path):
    rows: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []

    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        required = {"symptom_group_id", "standard_name", "common_name_vi", "json_tab2"}
        missing = required - set(reader.fieldnames or [])
        if missing:
            raise ValueError(f"Symptom CSV missing columns: {sorted(missing)}")

        for row_no, row in enumerate(reader, start=2):
            raw_json = row.get("json_tab2") or ""
            try:
                payload = json.loads(raw_json)
            except json.JSONDecodeError as exc:
                rejected.append({
                    "source_file": str(path.relative_to(BACKEND_DIR)),
                    "record_number": row_no,
                    "map_id": row.get("symptom_group_id", ""),
                    "reason": f"Invalid json_tab2 JSON: {exc}",
                    "raw_preview": raw_json[:500],
                })
                continue

            if not isinstance(payload, dict):
                rejected.append({
                    "source_file": str(path.relative_to(BACKEND_DIR)),
                    "record_number": row_no,
                    "map_id": row.get("symptom_group_id", ""),
                    "reason": "json_tab2 root is not an object",
                    "raw_preview": raw_json[:500],
                })
                continue

            symptom_id = (
                payload.get("canonical_symptom_id")
                or payload.get("symptom_group_id")
                or row.get("symptom_group_id")
            )
            rows.append({
                "symptom_id": symptom_id,
                "symptom_group_id": row.get("symptom_group_id"),
                "canonical_symptom_id": payload.get("canonical_symptom_id"),
                "standard_name": payload.get("standard_name") or row.get("standard_name"),
                "common_name_vi": payload.get("common_name_vi") or row.get("common_name_vi"),
                "symptom_type": payload.get("symptom_type") or row.get("symptom_type"),
                "body_region": payload.get("body_region"),
                "merge_status": payload.get("merge_status"),
                "merge_reason": payload.get("merge_reason"),
                "review_status": payload.get("review_status"),
                "payload": payload,
            })

    return rows, rejected


def extract_questionnaire_pairs(symptom_id: str, symptom_data: Any):
    """
    Extract disease references from severity_question.answer_options only.
    This deliberately does not assume these are equivalent to scored mappings.
    """
    pairs = set()
    data = json_value(symptom_data)
    if not isinstance(data, dict):
        return pairs

    severity_question = data.get("severity_question")
    if not isinstance(severity_question, dict):
        return pairs

    answer_options = severity_question.get("answer_options")
    if not isinstance(answer_options, list):
        return pairs

    for option in answer_options:
        if not isinstance(option, dict):
            continue
        refs = option.get("related_disease_ids")
        if isinstance(refs, list):
            for disease_code in refs:
                if isinstance(disease_code, str) and DISEASE_RE.fullmatch(disease_code.strip()):
                    pairs.add((disease_code.strip(), symptom_id))
    return pairs


def extract_merge_hints(mapping_records):
    """Parse legacy merge hints from notes; never auto-merge."""
    hints = []
    seen = set()

    for record in mapping_records:
        payload = record["payload"]
        disease_code = payload.get("disease_id")
        map_id = payload.get("map_id")
        for entry in payload.get("symptom_entries", []):
            if not isinstance(entry, dict):
                continue
            notes = entry.get("notes") or ""
            if not isinstance(notes, str):
                continue
            ids = sorted({x.upper() for x in SYM_RE.findall(notes)})
            if len(ids) < 2:
                continue

            canonical = entry.get("symptom_id")
            group_key = (canonical or "", tuple(ids))
            if group_key in seen:
                continue
            seen.add(group_key)

            hints.append({
                "canonical_symptom_id_candidate": canonical,
                "symptom_ids_in_note": ids,
                "source_disease_id": disease_code,
                "map_id": map_id,
                "entry_id": entry.get("entry_id"),
                "source_notes": notes,
                "merge_status_from_source": "UNVERIFIED_LEGACY_HINT",
                "action": "REVIEW_REQUIRED_NO_AUTOMATIC_MERGE",
            })

    return hints


def main():
    started = datetime.now(timezone.utc).isoformat()
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    for required_path in (SYMPTOM_SOURCE, MAPPING_SOURCE):
        if not required_path.exists():
            raise FileNotFoundError(f"Required source file not found: {required_path}")

    print("=" * 76)
    print("HEALTHGUIDE DATA CLEANING PIPELINE")
    print("=" * 76)
    print("Backend:", BACKEND_DIR)
    print("Output:", OUTPUT_DIR)

    symptom_source, symptom_rejected = read_symptom_source(SYMPTOM_SOURCE)
    mapping_records, mapping_rejected = read_mapping_csv(MAPPING_SOURCE)
    rejected = symptom_rejected + mapping_rejected

    # Validate and flatten source disease-symptom mappings.
    source_mapping_rows = []
    source_pair_to_entries = defaultdict(list)
    source_disease_codes = set()
    source_symptom_ids = set()
    map_id_mismatches = []

    for record in mapping_records:
        outer_map_id = record["outer_map_id"]
        payload = record["payload"]
        map_id = payload.get("map_id")
        disease_code = payload.get("disease_id")
        source_disease_codes.add(disease_code)

        if outer_map_id != map_id:
            map_id_mismatches.append({
                "outer_map_id": outer_map_id,
                "json_map_id": map_id,
            })

        for entry_index, entry in enumerate(payload.get("symptom_entries", []), start=1):
            if not isinstance(entry, dict):
                rejected.append({
                    "source_file": str(MAPPING_SOURCE.relative_to(BACKEND_DIR)),
                    "record_number": record["record_number"],
                    "map_id": map_id,
                    "reason": f"symptom_entries[{entry_index - 1}] is not an object",
                    "raw_preview": repr(entry)[:500],
                })
                continue

            symptom_id = entry.get("symptom_id")
            if not isinstance(disease_code, str) or not disease_code:
                rejected.append({
                    "source_file": str(MAPPING_SOURCE.relative_to(BACKEND_DIR)),
                    "record_number": record["record_number"],
                    "map_id": map_id,
                    "reason": "Missing disease_id",
                    "raw_preview": repr(entry)[:500],
                })
                continue
            if not isinstance(symptom_id, str) or not symptom_id:
                rejected.append({
                    "source_file": str(MAPPING_SOURCE.relative_to(BACKEND_DIR)),
                    "record_number": record["record_number"],
                    "map_id": map_id,
                    "reason": "Missing symptom_id",
                    "raw_preview": repr(entry)[:500],
                })
                continue

            source_symptom_ids.add(symptom_id)
            pair = (disease_code, symptom_id)
            flat = {
                "map_id": map_id,
                "source_disease_id": disease_code,
                "disease_name_vi": payload.get("disease_name_vi"),
                "entry_id": entry.get("entry_id"),
                "symptom_id": symptom_id,
                "symptom_name": entry.get("symptom_name"),
                "severity": entry.get("severity"),
                "support_level": entry.get("support_level"),
                "diagnostic_weight": entry.get("diagnostic_weight"),
                "is_required_for_consideration": entry.get("is_required_for_consideration"),
                "triage_contribution": entry.get("triage_contribution"),
                "typical_presentation_vi": entry.get("typical_presentation_vi"),
                "evidence_id": entry.get("evidence_id"),
                "notes": entry.get("notes"),
                "source_mapping_status": payload.get("status"),
                "source_version": payload.get("version"),
                "source_record_number": record["record_number"],
            }
            source_mapping_rows.append(flat)
            source_pair_to_entries[pair].append(flat)

    duplicate_source_pairs = {
        pair: values for pair, values in source_pair_to_entries.items() if len(values) > 1
    }

    # Read DB in a read-only manner.
    db = SessionLocal()
    try:
        db_symptoms = db.query(Symptoms).all()
        db_diseases = db.query(Diseases).all()
        db_relations = db.query(DiseaseSymptoms).all()

        db_symptoms_by_code = {}
        for symptom in db_symptoms:
            data = json_value(getattr(symptom, "symptom_data", None))
            code = data.get("symptom_id") if isinstance(data, dict) else None
            if code:
                db_symptoms_by_code[code] = symptom

        db_disease_by_id = {d.id: d for d in db_diseases}
        db_pair_to_rows = defaultdict(list)
        source_code_to_internal_ids = defaultdict(set)
        db_relation_codes = set()
        db_relation_symptom_ids = set()
        malformed_db_relations = []

        for relation in db_relations:
            mapping_data = json_value(getattr(relation, "mapping_data", None))
            if not isinstance(mapping_data, dict):
                malformed_db_relations.append(relation.id)
                continue

            disease_code = mapping_data.get("source_disease_id")
            symptom_entry = mapping_data.get("symptom_entry")
            symptom_code = (
                symptom_entry.get("symptom_id")
                if isinstance(symptom_entry, dict)
                else None
            )

            if disease_code and symptom_code:
                pair = (disease_code, symptom_code)
                db_pair_to_rows[pair].append(relation)
                db_relation_codes.add(disease_code)
                db_relation_symptom_ids.add(symptom_code)
                source_code_to_internal_ids[disease_code].add(relation.disease_id)

        db_pairs = set(db_pair_to_rows)
        source_pairs = set(source_pair_to_entries)

        # Build disease mapping clean file: source rows enriched with DB comparison.
        disease_mapping_clean = []
        mapping_review = []

        for row in source_mapping_rows:
            pair = (row["source_disease_id"], row["symptom_id"])
            db_rows = db_pair_to_rows.get(pair, [])
            internal_ids = sorted({r.disease_id for r in db_rows})
            row = dict(row)
            row["db_relation_exists"] = bool(db_rows)
            row["db_relation_row_ids"] = [r.id for r in db_rows]
            row["internal_disease_ids"] = internal_ids
            row["structural_review_status"] = (
                "MATCHES_EXISTING_DB_RELATION"
                if db_rows
                else "SOURCE_MAPPING_NOT_FOUND_IN_DB"
            )
            row["clinical_validation_status"] = "UNVERIFIED_SOURCE_STATUS_DRAFT"
            disease_mapping_clean.append(row)

            if not db_rows:
                mapping_review.append({
                    "review_type": "SOURCE_MAPPING_NOT_FOUND_IN_DB",
                    "source_disease_id": pair[0],
                    "symptom_id": pair[1],
                    "map_id": row["map_id"],
                    "entry_id": row["entry_id"],
                    "details": "Present in source CSV but no DB mapping_data pair matches",
                })
            if len(internal_ids) > 1:
                mapping_review.append({
                    "review_type": "SOURCE_CODE_MAPS_TO_MULTIPLE_INTERNAL_DISEASES",
                    "source_disease_id": pair[0],
                    "symptom_id": pair[1],
                    "map_id": row["map_id"],
                    "entry_id": row["entry_id"],
                    "details": f"Internal disease IDs: {internal_ids}",
                })

        for pair in sorted(db_pairs - source_pairs):
            rows = db_pair_to_rows[pair]
            mapping_review.append({
                "review_type": "DB_MAPPING_NOT_FOUND_IN_SOURCE_CSV",
                "source_disease_id": pair[0],
                "symptom_id": pair[1],
                "db_relation_row_ids": [r.id for r in rows],
                "details": "Present in DB mapping_data but absent from source CSV",
            })

        # Questionnaire disease associations: separate semantic category.
        questionnaire_pairs = set()
        for symptom_code, symptom in db_symptoms_by_code.items():
            questionnaire_pairs.update(
                extract_questionnaire_pairs(symptom_code, symptom.symptom_data)
            )

        for disease_code, symptom_code in sorted(questionnaire_pairs - source_pairs):
            mapping_review.append({
                "review_type": "QUESTIONNAIRE_ASSOCIATION_NOT_IN_SCORING_MAPPING",
                "source_disease_id": disease_code,
                "symptom_id": symptom_code,
                "internal_disease_ids": sorted(source_code_to_internal_ids.get(disease_code, set())),
                "details": (
                    "Found in severity_question.answer_options.related_disease_ids; "
                    "not assumed to be a missing scored disease-symptom mapping"
                ),
            })

        # Explicit review of non-suffix/exception source code; no numeric inference.
        for disease_code in sorted(source_disease_codes):
            internal_ids = sorted(source_code_to_internal_ids.get(disease_code, set()))
            if not internal_ids:
                mapping_review.append({
                    "review_type": "SOURCE_DISEASE_CODE_HAS_NO_DB_INTERNAL_ID",
                    "source_disease_id": disease_code,
                    "details": "No existing DB relation provides an internal disease_id",
                })

        # Symptoms clean: union of DB symptoms and source CSV symptoms.
        source_symptoms_by_id = {}
        for row in symptom_source:
            code = row.get("symptom_id")
            if code:
                source_symptoms_by_id[code] = row

        symptoms_clean = []
        all_symptom_codes = sorted(set(db_symptoms_by_code) | set(source_symptoms_by_id))
        for code in all_symptom_codes:
            db_row = db_symptoms_by_code.get(code)
            source_row = source_symptoms_by_id.get(code)
            db_data = json_value(db_row.symptom_data) if db_row else {}
            db_data = db_data if isinstance(db_data, dict) else {}

            if db_row and source_row:
                status = "MATCHED_DB_AND_SOURCE"
            elif db_row:
                status = "DB_ONLY_NOT_IN_CURRENT_EXOTE_CSV"
            else:
                status = "SOURCE_ONLY_NOT_IN_DB"

            symptoms_clean.append({
                "symptom_id": code,
                "db_symptom_pk": db_row.id if db_row else "",
                "db_name": db_row.name if db_row else "",
                "db_name_vi": db_row.name_vi if db_row else "",
                "source_symptom_group_id": source_row.get("symptom_group_id") if source_row else "",
                "source_canonical_symptom_id": source_row.get("canonical_symptom_id") if source_row else "",
                "source_standard_name": source_row.get("standard_name") if source_row else "",
                "source_common_name_vi": source_row.get("common_name_vi") if source_row else "",
                "source_symptom_type": source_row.get("symptom_type") if source_row else "",
                "source_body_region": source_row.get("body_region") if source_row else "",
                "source_merge_status": source_row.get("merge_status") if source_row else "",
                "source_merge_reason": source_row.get("merge_reason") if source_row else "",
                "source_review_status": source_row.get("review_status") if source_row else "",
                "db_standard_name": db_data.get("standard_name", ""),
                "db_common_name_vi": db_data.get("common_name_vi", ""),
                "structural_status": status,
                "clinical_validation_status": "NOT_ASSESSED_BY_THIS_PIPELINE",
            })

            if status != "MATCHED_DB_AND_SOURCE":
                mapping_review.append({
                    "review_type": "SYMPTOM_SOURCE_DB_COVERAGE_DIFFERENCE",
                    "symptom_id": code,
                    "details": status,
                })

        # Legacy merge notes are hints only.
        merge_hints = extract_merge_hints(mapping_records)

        # Duplicate checks.
        for pair, values in sorted(duplicate_source_pairs.items()):
            mapping_review.append({
                "review_type": "DUPLICATE_SOURCE_DISEASE_SYMPTOM_PAIR",
                "source_disease_id": pair[0],
                "symptom_id": pair[1],
                "details": f"{len(values)} source entries share this pair",
            })

        for map_id in map_id_mismatches:
            mapping_review.append({
                "review_type": "OUTER_JSON_MAP_ID_MISMATCH",
                "map_id": map_id.get("outer_map_id"),
                "details": f"JSON map_id={map_id.get('json_map_id')}",
            })

        # DIS_078 explicit reporting based only on actual DB metadata.
        if "DIS_078" in source_disease_codes:
            mapping_review.append({
                "review_type": "SPECIAL_SOURCE_DISEASE_CODE_DIS_078",
                "source_disease_id": "DIS_078",
                "internal_disease_ids": sorted(source_code_to_internal_ids.get("DIS_078", set())),
                "details": (
                    "Internal ID(s) shown only where existing DB mapping_data explicitly "
                    "links this source code. No suffix-based ID conversion was used."
                ),
            })

    finally:
        db.close()

    # Write output files.
    write_csv(
        OUTPUT_DIR / "symptoms_clean.csv",
        symptoms_clean,
        [
            "symptom_id", "db_symptom_pk", "db_name", "db_name_vi",
            "source_symptom_group_id", "source_canonical_symptom_id",
            "source_standard_name", "source_common_name_vi", "source_symptom_type",
            "source_body_region", "source_merge_status", "source_merge_reason",
            "source_review_status", "db_standard_name", "db_common_name_vi",
            "structural_status", "clinical_validation_status",
        ],
    )

    write_csv(
        OUTPUT_DIR / "symptom_merge_map.csv",
        merge_hints,
        [
            "canonical_symptom_id_candidate", "symptom_ids_in_note",
            "source_disease_id", "map_id", "entry_id", "source_notes",
            "merge_status_from_source", "action",
        ],
    )

    write_csv(
        OUTPUT_DIR / "disease_mapping_clean.csv",
        disease_mapping_clean,
        [
            "map_id", "source_disease_id", "disease_name_vi", "entry_id",
            "symptom_id", "symptom_name", "severity", "support_level",
            "diagnostic_weight", "is_required_for_consideration",
            "triage_contribution", "typical_presentation_vi", "evidence_id",
            "notes", "source_mapping_status", "source_version",
            "source_record_number", "db_relation_exists", "db_relation_row_ids",
            "internal_disease_ids", "structural_review_status",
            "clinical_validation_status",
        ],
    )

    write_csv(
        OUTPUT_DIR / "mapping_review.csv",
        mapping_review,
        [
            "review_type", "source_disease_id", "symptom_id", "map_id",
            "entry_id", "db_relation_row_ids", "internal_disease_ids", "details",
        ],
    )

    write_csv(
        OUTPUT_DIR / "mapping_rejected.csv",
        rejected,
        ["source_file", "record_number", "map_id", "reason", "raw_preview"],
    )

    # Counts and explicit scope notes.
    review_counts = Counter(row.get("review_type", "UNKNOWN") for row in mapping_review)
    symptom_status_counts = Counter(row["structural_status"] for row in symptoms_clean)
    mapping_status_counts = Counter(row["structural_review_status"] for row in disease_mapping_clean)

    report = {
        "pipeline": "healthguide_data_cleaning_pipeline",
        "pipeline_version": "1.0.0",
        "started_at_utc": started,
        "completed_at_utc": datetime.now(timezone.utc).isoformat(),
        "mode": "READ_ONLY_MYSQL_AND_SOURCE_FILES",
        "source_files": {
            "symptoms_csv": str(SYMPTOM_SOURCE.relative_to(BACKEND_DIR)),
            "disease_symptom_csv": str(MAPPING_SOURCE.relative_to(BACKEND_DIR)),
        },
        "counts": {
            "source_symptom_records_valid": len(symptom_source),
            "source_symptom_records_rejected": len(symptom_rejected),
            "source_mapping_groups_valid": len(mapping_records),
            "source_mapping_groups_rejected": len(mapping_rejected),
            "source_mapping_entries_valid": len(source_mapping_rows),
            "source_unique_disease_codes": len(source_disease_codes),
            "source_unique_symptom_codes_in_mapping": len(source_symptom_ids),
            "source_unique_disease_symptom_pairs": len(source_pairs),
            "db_symptom_rows": len(db_symptoms_by_code),
            "db_disease_rows": len(db_disease_by_id),
            "db_disease_symptom_rows": len(db_relations),
            "db_unique_disease_symptom_pairs_from_mapping_data": len(db_pairs),
            "questionnaire_unique_disease_symptom_pairs_scope_severity_question": len(questionnaire_pairs),
            "questionnaire_pairs_not_in_source_scoring_mapping": len(questionnaire_pairs - source_pairs),
            "source_pairs_not_in_db": len(source_pairs - db_pairs),
            "db_pairs_not_in_source": len(db_pairs - source_pairs),
            "symptom_clean_union_rows": len(symptoms_clean),
            "symptom_status_counts": dict(symptom_status_counts),
            "mapping_status_counts": dict(mapping_status_counts),
            "merge_hint_groups": len(merge_hints),
            "review_rows": len(mapping_review),
            "review_counts": dict(review_counts),
            "rejected_rows": len(rejected),
            "duplicate_source_pairs": len(duplicate_source_pairs),
            "outer_json_map_id_mismatches": len(map_id_mismatches),
            "malformed_db_relation_rows": len(malformed_db_relations),
        },
        "important_interpretation": [
            "Structural consistency is not clinical validation.",
            "All source mapping records retain their source status; draft is not upgraded.",
            "Merge notes are exported as unverified hints and are never applied automatically.",
            "Disease source codes are linked to internal disease IDs only through existing DB mapping_data.",
            "Questionnaire related_disease_ids are compared separately and are not assumed to equal scored mappings.",
            "The questionnaire comparison is limited to severity_question.answer_options.related_disease_ids.",
            "Source text is preserved; this pipeline does not attempt speculative mojibake repair.",
            "No INSERT, UPDATE, DELETE, ALTER, or DROP statements are executed.",
        ],
        "outputs": [
            "symptoms_clean.csv",
            "symptom_merge_map.csv",
            "disease_mapping_clean.csv",
            "mapping_review.csv",
            "mapping_rejected.csv",
            "data_cleaning_report.json",
        ],
    }

    with (OUTPUT_DIR / "data_cleaning_report.json").open("w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    print("\n" + "=" * 76)
    print("PIPELINE COMPLETED")
    print("=" * 76)
    print("Source symptom rows:", len(symptom_source))
    print("Source mapping groups:", len(mapping_records))
    print("Source mapping entries:", len(source_mapping_rows))
    print("DB mapping rows:", report["counts"]["db_disease_symptom_rows"])
    print("DB/source pair differences:")
    print("  Source not in DB:", report["counts"]["source_pairs_not_in_db"])
    print("  DB not in source:", report["counts"]["db_pairs_not_in_source"])
    print("Symptom union rows:", len(symptoms_clean))
    print("Merge hint groups (unverified):", len(merge_hints))
    print("Review rows:", len(mapping_review))
    print("Rejected rows:", len(rejected))
    print("\nOUTPUT DIRECTORY:", OUTPUT_DIR)
    for filename in report["outputs"]:
        print(" -", filename)
    print("\nNo database records were modified.")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print("\nPIPELINE FAILED:", repr(exc))
        traceback.print_exc()
        raise
