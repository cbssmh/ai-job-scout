"""Combine findings into eligible / check / difficult.

"eligible" means nothing stated in the text blocks an application. It is not a
chance of being hired and not a statement about visa law.
"""

import re

from app.judge.language import find_languages
from app.judge.models import Finding
from app.judge.text import sentences
from app.judge.visa import find_visa

_YEARS = re.compile(r"\b\d+\s*(?:\+|-\s*\d+|–\s*\d+)?\s*(?:years?|yrs|jahre\w*)\b", re.I)


def judge(text: str, languages: dict[str, str], visa_needed: bool) -> dict:
    parts = sentences(text)
    language = find_languages(parts, languages)
    visa = find_visa(parts, visa_needed)
    experience = [
        Finding("experience", "experience", None, "not_checked", s)
        for s in parts
        if _YEARS.search(s) and re.search(r"experience|erfahrung", s, re.I)
    ]

    reasons = []
    statuses = {f.status for f in language + visa}
    if not any(f.status in {"met", "unmet", "unclear", "not_required"} for f in language):
        reasons.append("No required language is stated.")
    if visa_needed and not visa:
        reasons.append("Visa sponsorship is not mentioned.")
    if "unclear" in statuses:
        reasons.append("Some sentences could not be read with confidence.")
    if experience:
        reasons.append("Years of experience are mentioned; compare them with yours.")

    if "unmet" in statuses:
        result = "difficult"
        reasons = ["A stated requirement is not met."] + reasons
    elif reasons:
        result = "check"
    else:
        result = "eligible"
        reasons = ["Nothing stated about language or visa blocks an application."]

    return {
        "verdict": result,
        "reasons": reasons,
        "findings": language + visa + experience,
        "not_checked": ["years of experience", "skills", "salary"],  # years are flagged, not compared
    }
