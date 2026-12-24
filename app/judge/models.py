from dataclasses import dataclass


@dataclass(frozen=True)
class Finding:
    kind: str  # "language" | "visa" | "experience"
    subject: str
    level: str | None
    status: str  # met | unmet | unclear | bonus | bonus_met | not_required | not_checked
    evidence: str  # exact sentence from the pasted posting
