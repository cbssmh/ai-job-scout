import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.agents import job_analyst
from app.db.database import Base
from app.db.models import Job
from app.db.schemas import JobCreate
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
