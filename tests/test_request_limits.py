import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.main import app


@pytest.fixture
def production_limits(monkeypatch):
    monkeypatch.setattr(settings, "DEBUG", False)
    monkeypatch.setattr(settings, "ENFORCE_RATE_LIMITS", True)
    monkeypatch.setattr(settings, "HTTP_REQUESTS_PER_WINDOW", 1000)
    monkeypatch.setattr(settings, "LOGIN_REQUESTS_PER_WINDOW", 1000)
    monkeypatch.setattr(settings, "HTTP_MAX_REQUEST_BYTES", 100)
    return settings


def test_http_request_size_limit_returns_413(production_limits):
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/signup",
            content=b"x" * 101,
            headers={"content-type": "application/json"},
        )
    assert response.status_code == 413
    assert response.json() == {"detail": "Request payload too large"}


def test_chunked_http_request_size_limit_returns_413(production_limits):
    def chunks():
        yield b"x" * 60
        yield b"x" * 60

    with TestClient(app) as client:
        response = client.post(
            "/api/v1/signup",
            content=chunks(),
            headers={"content-type": "application/json", "transfer-encoding": "chunked"},
        )
    assert response.status_code == 413


def test_non_debug_rate_limit_can_reject_requests(monkeypatch):
    monkeypatch.setattr(settings, "DEBUG", False)
    monkeypatch.setattr(settings, "ENFORCE_RATE_LIMITS", True)
    monkeyphone = settings
    monkeyphone.HTTP_REQUESTS_PER_WINDOW = 1
    monkeyphone.RATE_LIMIT_WINDOW_SECONDS = 60
    monkeyphone.LOGIN_REQUESTS_PER_WINDOW = 100

    with TestClient(app) as client:
        first = client.get("/api/v1/ping")
        second = client.get("/api/v1/ping")

    assert first.status_code == 200
    assert second.status_code == 429
