from fastapi.testclient import TestClient

from app.config import load_settings
from app.main import create_app


def test_old_api_is_off_unless_enabled(monkeypatch):
    monkeypatch.delenv("LEGACY_API_ENABLED", raising=False)
    assert load_settings().legacy_api_enabled is False


def test_public_app_exposes_only_check_and_health(tmp_path):
    client = TestClient(create_app(legacy_api=False, web_dir=tmp_path))

    for path in ("/jobs/", "/analysis/", "/recommendations/"):
        assert client.get(path).status_code == 404
    assert client.post("/jobs/", json={}).status_code == 404
    assert set(client.get("/openapi.json").json()["paths"]) == {
        "/", "/health", "/health/db", "/check",
    }


def test_web_screen_is_served_without_hiding_the_api(tmp_path):
    (tmp_path / "index.html").write_text("<h1>screen</h1>")
    client = TestClient(create_app(legacy_api=False, web_dir=tmp_path))

    assert "screen" in client.get("/").text
    assert client.get("/health").status_code == 200
    assert client.post("/check", json={"text": "German required."}).status_code == 200
