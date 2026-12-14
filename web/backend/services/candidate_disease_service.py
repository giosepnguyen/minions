
from typing import Any, Dict, List

import models



def build_candidate_diseases(
    db,
    selected_symptoms: List[models.Symptoms],
) -> List[Dict[str, Any]]:

    symptom_ids = list({
        symptom.id
        for symptom in selected_symptoms
        if symptom.id is not None
    })

    if not symptom_ids:
        return []

    rows = (
        db.query(
            models.Diseases,
            models.DiseaseSymptoms,
            models.Symptoms,
        )
        .join(
            models.DiseaseSymptoms,
            models.Diseases.id == models.DiseaseSymptoms.disease_id,
        )
        .join(
            models.Symptoms,
            models.DiseaseSymptoms.symptom_id == models.Symptoms.id,
        )
        .filter(
            models.DiseaseSymptoms.symptom_id.in_(symptom_ids)
        )
        .all()
    )

    candidates = {}

    for disease, mapping, symptom in rows:
        mapping_data = mapping.mapping_data or {}
        status = mapping_data.get("status", "unknown")

        # Đọc cả draft và verified để phục vụ đối chiếu dữ liệu.
        # Không coi draft là bằng chứng y khoa đã xác minh.
        if status not in ("verified", "draft"):
            continue

        disease_id = disease.id

        if disease_id not in candidates:
            candidates[disease_id] = {
                "disease_id": disease.id,
                "disease_name": disease.name,
                "description": disease.description,
                "causes": disease.causes,
                "matched_symptoms": [],
                "mapping_evidence": [],
                "mapping_statuses": set(),
                "all_mappings_verified": True,
                "verified_match_count": 0,
                "draft_match_count": 0,
                "match_count": 0,
            }

        symptom_entry = mapping_data.get("symptom_entry") or {}

        candidates[disease_id]["matched_symptoms"].append({
            "symptom_id": symptom.id,
            "symptom_name": symptom.name,
            "symptom_name_vi": symptom.name_vi,
        })

        candidates[disease_id]["mapping_evidence"].append({
            "symptom_id": symptom.id,
            "map_id": mapping_data.get("map_id"),
            "status": status,
            "version": mapping_data.get("version"),
            "source_disease_id": mapping_data.get("source_disease_id"),
            "entry_id": symptom_entry.get("entry_id"),
            "evidence_id": symptom_entry.get("evidence_id", []),
            "support_level": symptom_entry.get("support_level"),
            "diagnostic_weight": symptom_entry.get("diagnostic_weight"),
            "triage_contribution": symptom_entry.get(
                "triage_contribution", []
            ),
            "is_required_for_consideration": symptom_entry.get(
                "is_required_for_consideration"
            ),
        })

        candidate = candidates[disease_id]
        candidate["mapping_statuses"].add(status)
        candidate["match_count"] += 1

        if status == "verified":
            candidate["verified_match_count"] += 1
        else:
            candidate["draft_match_count"] += 1
            candidate["all_mappings_verified"] = False

    result = list(candidates.values())

    for item in result:
        item["mapping_statuses"] = sorted(item["mapping_statuses"])

        item["mapping_quality_warning"] = (
            "Contains unverified draft mappings. "
            "Do not use draft mappings as clinical evidence."
            if item["draft_match_count"] > 0
            else "All included mappings are verified. "
                 "This does not establish a diagnosis."
        )

    result.sort(
        key=lambda item: (
            item["verified_match_count"],
            item["match_count"],
        ),
        reverse=True,
    )

    return result


    symptom_ids = list({
        symptom.id
        for symptom in selected_symptoms
        if symptom.id is not None
    })

    if not symptom_ids:
        return []

    rows = (
        db.query(
            models.Diseases,
            models.DiseaseSymptoms,
            models.Symptoms,
        )
        .join(
            models.DiseaseSymptoms,
            models.Diseases.id == models.DiseaseSymptoms.disease_id,
        )
        .join(
            models.Symptoms,
            models.DiseaseSymptoms.symptom_id == models.Symptoms.id,
        )
        .filter(
            models.DiseaseSymptoms.symptom_id.in_(symptom_ids)
        )
        .all()
    )

    candidates = {}

    for disease, mapping, symptom in rows:
        disease_id = disease.id
        mapping_data = mapping.mapping_data or {}

        status = str(mapping_data.get("status", "")).lower()

        if status not in ("verified", "draft"):
            continue

        if disease_id not in candidates:
            candidates[disease_id] = {
                "disease_id": disease.id,
                "disease_name": disease.name,
                "description": disease.description,
                "causes": disease.causes,
                "matched_symptoms": [],
                "mapping_evidence": [],
                "mapping_statuses": set(),
                "all_mappings_verified": True,
                "verified_match_count": 0,
                "draft_match_count": 0,
                "match_count": 0,
            }

        symptom_entry = mapping_data.get("symptom_entry") or {}
        status = mapping_data.get("status", "unknown")

        candidates[disease_id]["matched_symptoms"].append({
            "symptom_id": symptom.id,
            "symptom_name": symptom.name,
            "symptom_name_vi": symptom.name_vi,
        })

        candidates[disease_id]["mapping_evidence"].append({
            "symptom_id": symptom.id,
            "map_id": mapping_data.get("map_id"),
            "status": status,
            "version": mapping_data.get("version"),
            "source_disease_id": mapping_data.get("source_disease_id"),
            "entry_id": symptom_entry.get("entry_id"),
            "evidence_id": symptom_entry.get("evidence_id", []),
            "support_level": symptom_entry.get("support_level"),
            "diagnostic_weight": symptom_entry.get("diagnostic_weight"),
            "triage_contribution": symptom_entry.get("triage_contribution", []),
            "is_required_for_consideration": symptom_entry.get(
                "is_required_for_consideration"
            ),
        })

        candidates[disease_id]["mapping_statuses"].add(status)
        candidates[disease_id]["match_count"] += 1

        if status == "verified":
            candidates[disease_id]["verified_match_count"] += 1
        else:
            candidates[disease_id]["draft_match_count"] += 1

        if status != "verified":
            candidates[disease_id]["all_mappings_verified"] = False

    result = list(candidates.values())

    for item in result:
        item["mapping_statuses"] = sorted(item["mapping_statuses"])
        item["mapping_quality_warning"] = (
            "Candidate may contain unverified draft mappings. "
            "Draft mappings must not be treated as verified clinical evidence."
        )

    result.sort(
        key=lambda item: item["match_count"],
        reverse=True,
    )

    return result



def get_mapping_coverage(
    db,
    selected_symptoms: List[models.Symptoms],
) -> Dict[str, Any]:

    symptom_ids = list({
        symptom.id
        for symptom in selected_symptoms
        if symptom.id is not None
    })

    if not symptom_ids:
        return {
            "total_mapping_count": 0,
            "verified_mapping_count": 0,
            "draft_mapping_count": 0,
            "other_mapping_count": 0,
            "data_quality": "no_selected_symptoms",
        }

    mappings = (
        db.query(models.DiseaseSymptoms)
        .filter(
            models.DiseaseSymptoms.symptom_id.in_(symptom_ids)
        )
        .all()
    )

    counts = {
        "verified": 0,
        "draft": 0,
        "other": 0,
    }

    for mapping in mappings:
        mapping_data = mapping.mapping_data or {}
        status = mapping_data.get("status")

        if status == "verified":
            counts["verified"] += 1
        elif status == "draft":
            counts["draft"] += 1
        else:
            counts["other"] += 1

    return {
        "total_mapping_count": len(mappings),
        "verified_mapping_count": counts["verified"],
        "draft_mapping_count": counts["draft"],
        "other_mapping_count": counts["other"],
        "data_quality": (
            "has_verified_data"
            if counts["verified"] > 0
            else "insufficient_verified_data"
        ),
    }
