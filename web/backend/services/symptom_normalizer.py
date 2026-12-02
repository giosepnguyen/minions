"""
Text normalization utilities for HealthGuide symptom matching.

This module only normalizes text. It does not decide whether two symptoms
are medically equivalent and does not map symptom codes to canonical IDs.
"""

import unicodedata


def normalize_medical_text(value: str) -> str:
    """
    Normalize text for case-insensitive, accent-insensitive matching.

    Examples:
        "Đau đầu và SỐT" -> "dau dau va sot"
        "  Khó thở! "    -> "kho tho"

    The function:
    - safely handles None and non-string input;
    - converts Vietnamese đ/Đ to d;
    - removes Vietnamese diacritics;
    - lowercases text;
    - replaces punctuation/symbols with spaces;
    - collapses repeated whitespace.

    It intentionally does not perform stemming, synonym matching,
    negation detection, or canonical symptom mapping.
    """
    if value is None:
        return ""

    if not isinstance(value, str):
        value = str(value)

    # Handle Vietnamese đ/Đ, which is not decomposed by Unicode NFD.
    value = value.replace("đ", "d").replace("Đ", "d")

    value = unicodedata.normalize("NFD", value.lower())

    characters = []
    for char in value:
        # Remove combining marks (Vietnamese tone and vowel marks).
        if unicodedata.category(char) == "Mn":
            continue

        # Keep letters and numbers; turn punctuation/symbols into spaces.
        if char.isalnum():
            characters.append(char)
        else:
            characters.append(" ")

    return " ".join("".join(characters).split())


# Backward-compatible private-style alias if existing code prefers
# the previous helper name.
_normalize_medical_text = normalize_medical_text
