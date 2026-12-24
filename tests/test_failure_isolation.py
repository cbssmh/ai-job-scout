import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.agents import job_analyst
from app.db import models
from app.db.database import Base
from app.db.models import Job
from app.db.schemas import JobCreate, RecommendationResponse
from app.services import recommend_service
from scripts import fetch_greenhouse_jobs as ingestion


def _posting(board: str, name: str, **overrides):
    posting = {
        "source": "greenhouse",
        "title": "Backend Engineer",
        "company": board,
        "location": "Berlin, Germany",
        "url": f"https://example.com/{board}/{name}",
        "description_raw": "Python",
        "posted_at": None,
    }
    posting.update(overrides)
    return posting


@pytest.fixture
def session_factory(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'jobs.db'}")
    factory = sessionmaker(bind=engine)
    monkeypatch.setattr(ingestion, "engine", engine)
    monkeypatch.setattr(ingestion, "SessionLocal", factory)
    Base.metadata.create_all(bind=engine)
    return factory


def _stored(factory):
    with factory() as db:
        return {job.url: job.description_raw for job in db.query(Job).all()}


def test_one_invalid_posting_does_not_stop_the_board(session_factory, monkeypatch):
    monkeypatch.setattr(ingestion, "BOARD_TOKENS", ["a"])
    monkeypatch.setattr(
        ingestion,
        "fetch_greenhouse_jobs",
        lambda board: [_posting(board, "bad", title="x" * 300), _posting(board, "good")],
    )

    ingestion.main()

    assert list(_stored(session_factory)) == ["https://example.com/a/good"]


def test_failed_board_does_not_stop_the_next_one(session_factory, monkeypatch):
    def fetch(board):
        if board == "broken":
            raise RuntimeError("boom")
        return [_posting(board, "good")]

    monkeypatch.setattr(ingestion, "BOARD_TOKENS", ["broken", "ok"])
    monkeypatch.setattr(ingestion, "fetch_greenhouse_jobs", fetch)

    with pytest.raises(SystemExit) as exit_info:
        ingestion.main()

    assert exit_info.value.code == 1
    assert list(_stored(session_factory)) == ["https://example.com/ok/good"]


def test_long_crawled_description_is_stored_whole(session_factory, monkeypatch):
    long_text = "a" * 40_000
    monkeypatch.setattr(ingestion, "BOARD_TOKENS", ["a"])
    monkeypatch.setattr(
        ingestion,
        "fetch_greenhouse_jobs",
        lambda board: [_posting(board, "long", description_raw=long_text)],
    )

    ingestion.main()

    assert _stored(session_factory) == {"https://example.com/a/long": long_text}


def test_public_api_keeps_its_description_cap():
    with pytest.raises(ValueError):
        JobCreate(**_posting("a", "long", description_raw="a" * 32_001))


def test_only_the_llm_input_is_truncated(monkeypatch):
    sent = []

    def fail_after_recording(llm, messages):
        sent.append(messages[1]["content"])
        raise TimeoutError

    monkeypatch.setattr(job_analyst, "get_llm_client_config", lambda: None)
    monkeypatch.setattr(job_analyst, "_create_chat_completion", fail_after_recording)
    text = "a" * job_analyst.MAX_LLM_DESCRIPTION_CHARS + " visa sponsorship"

    result = job_analyst.analyze_job_text(text)

    assert "visa sponsorship" not in sent[0]
    # The rule-based fallback still reads the whole description.
    assert result["visa_sponsorship"] == "possible"


def _seeded_session(count: int):
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    db = sessionmaker(bind=engine)()
    for i in range(1, count + 1):
        db.add(models.Job(source="t", title=f"job{i}", company="c", url=f"u{i}", description_raw="python"))
    db.commit()
    return db


def test_one_failing_posting_does_not_block_the_rest(monkeypatch):
    def analyze(text, title):
        if title == "job1":
            raise RuntimeError("boom")
        return {"tech_stack": "python", "summary": "ok"}

    monkeypatch.setattr(recommend_service, "analyze_job_text", analyze)
    with _seeded_session(3) as db:
        result = recommend_service.analyze_all_jobs(db)

    assert result["status"] == "partial"
    assert len(result["completed"]) == 2
    assert result["remaining_count"] == 1


def test_repeated_failures_stop_the_batch(monkeypatch):
    calls = []

    def analyze(text, title):
        calls.append(title)
        raise RuntimeError("boom")

    monkeypatch.setattr(recommend_service, "analyze_job_text", analyze)
    with _seeded_session(5) as db:
        result = recommend_service.analyze_all_jobs(db)

    assert result["status"] == "failed"
    assert len(calls) == recommend_service.MAX_CONSECUTIVE_FAILURES


def test_unscorable_posting_stays_in_the_list(monkeypatch):
    original = recommend_service.RecommendationScorer.score

    def score(self, context, request):
        if context.title == "job1":
            raise RuntimeError("boom")
        return original(self, context, request)

    monkeypatch.setattr(recommend_service.RecommendationScorer, "score", score)
    with _seeded_session(2) as db:
        for job in db.query(models.Job).all():
            db.add(models.JobAnalysis(job_id=job.id, tech_stack="python", summary="ok"))
        db.commit()
        result = recommend_service.get_recommendations(db)

    assert {item["title"] for item in result} == {"job1", "job2"}
    assert all(RecommendationResponse(**item) for item in result)
    assert [i for i in result if i["title"] == "job1"][0]["reason"] == "판정 실패: 확인 필요"
