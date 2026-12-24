"""Stateless check of one pasted posting. Nothing is stored or logged but the verdict."""

import logging
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.api.routes_jobs import enforce_job_request_body_size
from app.judge.language import LANGUAGES
from app.judge.verdict import judge

router = APIRouter(prefix="/check", tags=["check"])
logger = logging.getLogger(__name__)

Language = Literal[tuple(LANGUAGES)]
Level = Literal["A1", "A2", "B1", "B2", "C1", "C2", "native"]


class CheckRequest(BaseModel):
    text: str = Field(min_length=1, max_length=20_000)
    languages: dict[Language, Level] = Field(default_factory=dict)
    visa_needed: bool = False


class FindingResponse(BaseModel):
    kind: str
    subject: str
    level: str | None
    status: str
    evidence: str


class CheckResponse(BaseModel):
    verdict: Literal["eligible", "check", "difficult"]
    reasons: list[str]
    findings: list[FindingResponse]
    not_checked: list[str]


@router.post("", response_model=CheckResponse)
def check_posting(
    request: CheckRequest,
    _body_size: None = Depends(enforce_job_request_body_size),
):
    result = judge(request.text, request.languages, request.visa_needed)
    logger.info("posting checked verdict=%s", result["verdict"])
    result["findings"] = [vars(f) for f in result["findings"]]
    return result
