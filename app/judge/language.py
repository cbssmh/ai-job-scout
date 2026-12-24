"""Find language requirements and compare them with the applicant's levels.

Anything the rules cannot read with confidence is "unclear", never "met".
"""

import re

from app.judge.models import Finding

LEVELS = ["A1", "A2", "B1", "B2", "C1", "C2", "native"]

LANGUAGES = {
    "english": r"english|englisch\w*",
    "german": r"german|deutsch(?!land)\w*",
    "french": r"french|französisch\w*",
    "dutch": r"dutch|niederländisch\w*",
    "spanish": r"spanish|spanisch\w*",
    "italian": r"italian|italienisch\w*",
    "portuguese": r"portuguese",
    "polish": r"polish(?=[\s-]*(?:language|speak|skills|[abc][12]))|(?<=fluent in )polish",
    "swedish": r"swedish",
    "danish": r"danish",
    "japanese": r"japanese",
    "korean": r"korean",
    "chinese": r"chinese|mandarin|cantonese",
}

_NAMES = {name: re.compile(rf"\b(?:{pattern})\b", re.I) for name, pattern in LANGUAGES.items()}
_LEVEL = re.compile(r"\b([ABC][12])(?![\w])")
_NATIVE = re.compile(r"\bnative\b|\bmother[- ]tongue\b|muttersprach", re.I)
_OPTIONAL = re.compile(
    r"\ba (?:big |strong |huge )?plus\b|nice[- ]to[- ]have|\bbonus\b|\bpreferr?(?:ed|able)\b"
    r"|\badvantage(?:ous)?\b|\bbeneficial\b|von vorteil|wünschenswert|\bideally\b",
    re.I,
)
_NOT_REQUIRED = re.compile(
    r"\bno\b[^,;]{0,30}\b(?:required|needed|necessary)\b|\b(?:not|n't)\s+(?:be\s+)?(?:required|needed|necessary|a requirement|mandatory)\b"
    r"|\b(?:don't|do not|no) need\b",
    re.I,
)
_REQUIRED = re.compile(
    r"requir|\bmust\b|essential|mandatory|necessary|need|fluen|proficien|\bspeak|\bspoken\b|written|communicat"
    r"|command of|knowledge|skills|level|very good|excellent|erforderlich|voraussetz|kenntnisse|fließend|sicher",
    re.I,
)
# "Fluent" with no level counts as met from C1, unless the wording asks for more.
_FLUENT = re.compile(r"\bfluen(?:t|cy|tly)\b|fließend", re.I)
_BEYOND_FLUENT = re.compile(r"native|flawless|perfect|exceptional|mother[- ]tongue|muttersprach", re.I)
# "native or fluent" is satisfied by fluency.
_EITHER_NATIVE = re.compile(
    r"\bnative(?:[- ]level)? (?:or|/) ?(?:\w+ )?fluen|\bfluent(?: \w+)? (?:or|/) ?native\b", re.I
)
# Words that make "optional" or "not required" unsafe to believe on their own.
_STRONG = re.compile(r"requir|\bmust\b|mandatory|essential|erforderlich|voraussetz", re.I)
_NOT_ONLY = re.compile(r"\bnot (?:only|just|merely)\b", re.I)
# A language is being asked for without a name we know: "the local language".
_UNNAMED = re.compile(r"\blanguages?\b(?! model)|sprachkenntnisse|\b\w*sprache\b", re.I)
_PROGRAMMING = re.compile(r"programming|scripting|query|programmiersprache|markup", re.I)
# "open to learning German" asks for willingness, not for the skill today.
_WILLING = re.compile(
    r"\b(?:open|willing|willingness|eager|keen|interested)\b[^,;]{0,15}?\b(?:to learn(?:ing)?|in learning)\s+(\w+)", re.I
)
_CLAUSE = re.compile(r"\s+[-–—]\s+(?=[^-–—]{0,30}\b(?:english|german)\b[^-–—]{0,20}\bnot (?:required|needed|necessary))|;|,\s*(?=but\b|while\b|although\b|though\b)|\s+(?=but\b|while\b|although\b)|,(?=[^,]*\b(?:plus|preferred|bonus|nice|advantage))", re.I)
# "German market" describes a place or a customer, not a skill to have.
_NOT_A_SKILL = re.compile(
    r"^\W*(?:market|office|compan|customer|client|law|government|team in|site|subsidiar|entity|headquarter)",
    re.I,
)


def _mentions(clause: str) -> list[str]:
    found = []
    for name, pattern in _NAMES.items():
        for match in pattern.finditer(clause):
            if not _NOT_A_SKILL.match(clause[match.end():]):
                found.append(name)
                break
    return found


def _compare(required: str | None, mine: str | None) -> str:
    if mine is None:
        return "unmet"
    if mine == "native":
        return "met"
    if required is None:
        # "fluent" or "very good" has no agreed level.
        return "met" if mine == "C2" else "unclear"
    return "met" if LEVELS.index(mine) >= LEVELS.index(required) else "unmet"


def find_languages(sentence_list: list[str], mine: dict[str, str]) -> list[Finding]:
    findings = []
    for sentence in sentence_list:
        for clause in _CLAUSE.split(sentence):
            names = _mentions(clause)
            if not names:
                continue
            negated = _NOT_REQUIRED.search(clause)
            # "not necessary for the interview but required for the job"
            if negated and _STRONG.search(_NOT_REQUIRED.sub("", sentence)) and clause != sentence:
                findings += [Finding("language", n, None, "unclear", sentence) for n in names]
                continue
            if negated:
                findings += [Finding("language", n, None, "not_required", sentence) for n in names]
                continue

            levels = set(_LEVEL.findall(clause.upper() if re.search(r"\b[abc][12]\b", clause) else clause))
            either_native = bool(_EITHER_NATIVE.search(clause))
            if _NATIVE.search(clause) and not either_native:
                levels.add("native")
            ordered = sorted(levels, key=LEVELS.index)

            optional = _OPTIONAL.search(clause) and not _NOT_ONLY.search(clause)
            # "German is preferred but you must speak it within 6 months."
            demanded_elsewhere = any(
                _STRONG.search(other) and not _mentions(other)
                for other in _CLAUSE.split(sentence)
                if other != clause
            )
            if optional and (_STRONG.search(clause) or demanded_elsewhere):
                findings += [Finding("language", n, None, "unclear", sentence) for n in names]
                continue
            if optional:
                level = ordered[0] if ordered else None
                for name in names:
                    status = "bonus_met" if _compare(level, mine.get(name)) == "met" else "bonus"
                    findings.append(Finding("language", name, level, status, sentence))
                continue

            stated_as_need = bool(ordered) or bool(_REQUIRED.search(clause))
            # One level range such as "B2/C1" means the lower one is enough.
            # Different levels for different languages cannot be paired safely.
            ambiguous = len(names) > 1 and len(ordered) > 1
            level = ordered[0] if ordered and not ambiguous else None
            statuses = {}
            for name in names:
                if not stated_as_need or ambiguous:
                    statuses[name] = "unclear"
                else:
                    statuses[name] = _compare(level, mine.get(name))

            fluent_is_enough = (
                level is None
                and not ambiguous
                and bool(_FLUENT.search(clause))
                and (either_native or not _BEYOND_FLUENT.search(clause))
            )
            if fluent_is_enough:
                for name in names:
                    if statuses[name] == "unclear" and mine.get(name) == "C1":
                        statuses[name] = "met"

            if len(names) > 1 and re.search(r"\bor\b|\boder\b", clause, re.I):
                # Any one of the listed languages is enough.
                if "met" in statuses.values():
                    statuses = dict.fromkeys(names, "met")
                elif "unclear" in statuses.values():
                    statuses = dict.fromkeys(names, "unclear")

            learning = {name for word in _WILLING.findall(clause) for name in _mentions(word)}
            for name in learning:
                if statuses.get(name) == "unmet":
                    statuses[name] = "unclear"

            findings += [Finding("language", n, level, statuses[n], sentence) for n in names]
        # A level with no language we recognise, e.g. "DE: C1".
        unnamed = _UNNAMED.search(sentence) and not _PROGRAMMING.search(sentence)
        if (_LEVEL.search(sentence) or unnamed) and not _mentions(sentence):
            findings.append(Finding("language", "unrecognised language", None, "unclear", sentence))
    return findings
