"""
Rule-based symptom extraction for HealthGuide.

This module detects configured symptom names and aliases in text.
It does not diagnose, infer unstated symptoms, handle negation reliably,
or decide canonical symptom equivalence.
"""

import json
import re
from typing import Any, Dict, Iterable, List, Optional

from services.symptom_normalizer import normalize_medical_text


def _safe_json_dict(value: Any) -> Dict[str, Any]:
    """Return a dictionary from a JSON column value or JSON string."""
    if isinstance(value, dict):
        return value

    if isinstance(value, str):
        try:
            parsed = json.loads(value)
        except (TypeError, ValueError):
            return {}
        return parsed if isinstance(parsed, dict) else {}

    return {}


def _flatten_terms(value: Any) -> Iterable[str]:
    """Yield text terms from strings and nested list/tuple/set values."""
    if isinstance(value, str):
        term = value.strip()
        if term:
            yield term
    elif isinstance(value, (list, tuple, set)):
        for item in value:
            yield from _flatten_terms(item)


def _collect_symptom_terms(symptom: Any) -> List[str]:
    """
    Collect searchable terms from the existing Symptoms model fields.

    Supported symptom_data keys:
    standard_name, common_name_vi, aliases, synonyms, keywords,
    name_variants.
    """
    terms: List[str] = []

    for field_name in ("name_vi", "name"):
        value = getattr(symptom, field_name, None)
        if isinstance(value, str) and value.strip():
            terms.append(value.strip())

    symptom_data = _safe_json_dict(
        getattr(symptom, "symptom_data", None)
    )

    for key in (
        "standard_name",
        "common_name_vi",
        "aliases",
        "synonyms",
        "keywords",
        "name_variants",
    ):
        terms.extend(_flatten_terms(symptom_data.get(key)))

    # Normalize and deduplicate while preserving original display terms.
    unique_terms: Dict[str, str] = {}
    for term in terms:
        normalized = normalize_medical_text(term)
        if normalized:
            unique_terms.setdefault(normalized, term)

    return list(unique_terms.values())


def _contains_phrase(normalized_text: str, normalized_term: str) -> bool:
    """Match a complete normalized phrase, not a substring inside a word."""
    if not normalized_text or not normalized_term:
        return False

    pattern = r"(?<!\w)" + re.escape(normalized_term) + r"(?!\w)"
    return re.search(pattern, normalized_text) is not None


def extract_symptom_mentions(
    text: str,
    symptom_rows: Iterable[Any],
) -> Dict[int, Dict[str, Any]]:
    """
    Find symptom rows whose configured names/aliases occur in text.

    Returns a dictionary keyed by Symptoms.id:
        {
            11: {
                "symptom": <Symptoms ORM row>,
                "matched_terms": {"đau đầu"}
            }
        }

    A symptom row is included once even if multiple aliases match.
    """
    normalized_text = normalize_medical_text(text)
    if not normalized_text:
        return {}

    mentions: Dict[int, Dict[str, Any]] = {}

    for symptom in symptom_rows:
        symptom_id = getattr(symptom, "id", None)
        if symptom_id is None:
            continue

        matched_terms = set()

        for term in _collect_symptom_terms(symptom):
            normalized_term = normalize_medical_text(term)

            # Avoid matching very short tokens that create excessive
            # false positives (for example, a one-character alias).
            if len(normalized_term) < 2:
                continue

            if _contains_phrase(normalized_text, normalized_term):
                matched_terms.add(term)

        if matched_terms:
            mentions[symptom_id] = {
                "symptom": symptom,
                "matched_terms": matched_terms,
            }

    return mentions


# Compatibility alias for code that uses the earlier private helper name.
_extract_symptom_mentions = extract_symptom_mentions
