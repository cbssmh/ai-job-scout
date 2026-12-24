import os

os.environ.setdefault("OPENAI_API_KEY", "test")

from fastapi.testclient import TestClient

from app.api import routes_health
from app.main import app


client = TestClient(app)


def test_health_check_returns_ok():
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "service": "ai-job-scout-api",
    }


def test_database_health_check_returns_connected():
    response = client.get("/health/db")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "database": "connected",
    }


def test_database_health_failure_does_not_expose_the_error(monkeypatch):
    class BrokenEngine:
        def connect(self):
            raise RuntimeError("secret-path/jobs.db is locked")

    monkeypatch.setattr(routes_health, "engine", BrokenEngine())

    response = client.get("/health/db")

    assert response.status_code == 503
    assert response.json() == {"status": "error", "database": "disconnected"}
