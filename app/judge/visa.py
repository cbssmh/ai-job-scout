"""Read what a posting says about visa sponsorship and work authorization."""

import re

from app.judge.models import Finding

_TOPIC = re.compile(
    r"\bvisa\b(?!\s*(?:card|inc\b))|sponsorship|\bsponsor\b|work permit|work authori[sz]ation|authori[sz]ed to work"
    r"|right to (?:live and )?work|eligib\w+ to work|citizen|based in the eu\b|arbeitsgenehmigung|arbeitserlaubnis|aufenthaltstitel|blue card",
    re.I,
)
_REFUSES = re.compile(
    r"(?:unable|not able|cannot|can't|can not|won't|will not|do not|don't|does not|doesn't|not in a position)\b[^.;]{0,40}\bsponsor"
    r"|\bno (?:visa )?sponsorship\b|sponsorship[^.;]{0,30}\b(?:not|unavailable)\b(?! guaranteed)"
    r"|without (?:the need for |requiring )?(?:visa )?sponsorship"
    r"|\brequires? (?:an )?existing right to (?:live and )?work"
    r"|\bmust (?:already )?(?:have|hold|possess|be)\b[^.;]{0,60}(?:right to (?:live and )?work|work permit|work authori|authori[sz]ed to work|eligib\w+ to work)",
    re.I,
)
_OFFERS = re.compile(
    r"\bwe (?:can |will |do )?(?:offer|provide)\b[^.;]{0,50}(?:visa|sponsorship|blue card)"
    r"|\bwe (?:can |will |do )?sponsor (?:(?:your|a|the|work) )*(?:visas?|work permits?|blue cards?)"
    r"|\bwe(?: are|'re|’re) (?:happy|glad|pleased|able) to (?:sponsor (?:(?:your|a|the|work) )*(?:visas?|work permits?|blue cards?)"
    r"|(?:offer|provide) (?:visa sponsorship|a blue card))"
    r"|visa (?:sponsorship|support)[^.;]{0,20}\b(?:is )?(?:available|offered|provided)\b",
    re.I,
)
_HEDGE = re.compile(
    r"\bmay\b|\bmight\b|case[- ]by[- ]case|cannot guarantee|not guaranteed|obtain|depending|\bsome\b"
    r"|\bonly\b|\bif\b|\bonce\b|\bexcept\b|\bunless\b|\bfamily\b|citizens|\bsenior\b",
    re.I,
)
# A following sentence can take an offer back: "This role is not eligible."
_TAKES_BACK = re.compile(r"\bnot\b|n't\b|\bonly\b|\bexcept\b|^however\b|unfortunately|exclud", re.I)


def find_visa(sentence_list: list[str], visa_needed: bool) -> list[Finding]:
    if not visa_needed:
        return []
    findings = []
    for index, sentence in enumerate(sentence_list):
        if not _TOPIC.search(sentence):
            continue
        refuses, offers = bool(_REFUSES.search(sentence)), bool(_OFFERS.search(sentence))
        if _HEDGE.search(sentence) or refuses == offers:
            status = "unclear"
        else:
            status = "unmet" if refuses else "met"
        findings.append(Finding("visa", "visa sponsorship", None, status, sentence))
        following = sentence_list[index + 1] if index + 1 < len(sentence_list) else ""
        if status == "met" and _TAKES_BACK.search(following):
            findings.append(Finding("visa", "visa sponsorship", None, "unclear", following))
    return findings
