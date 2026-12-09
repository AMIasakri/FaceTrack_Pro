"""Basic app / health tests."""

from redis.exceptions import ConnectionError as RedisConnectionError
from sqlalchemy.exc import OperationalError


def test_health(client):
    data = client.get("/health").json()
    assert data["status"] == "healthy"
    assert data["app"] == "FaceTrack Pro"


def test_readiness_checks_database_and_optional_redis(client):
    response = client.get("/ready")
    assert response.status_code == 200
    assert response.json() == {
        "status": "ready",
        "checks": {"database": "healthy", "redis": "not_configured"},
    }


def test_readiness_returns_service_unavailable_when_database_is_down(client, monkeypatch):
    def fail_connect():
        raise OperationalError("SELECT 1", {}, Exception("database unavailable"))

    monkeypatch.setattr("app.main.engine.connect", fail_connect)

    response = client.get("/ready")
    assert response.status_code == 503
    assert response.json()["status"] == "not_ready"
    assert response.json()["checks"]["database"] == "unavailable"


def test_readiness_returns_service_unavailable_when_redis_is_down(client, monkeypatch):
    class BrokenRedis:
        def ping(self):
            raise RedisConnectionError("Redis unavailable")

        def close(self):
            pass

    monkeypatch.setattr("app.main.redis_client", lambda: BrokenRedis())

    response = client.get("/ready")
    assert response.status_code == 503
    assert response.json()["checks"]["redis"] == "unavailable"


def test_info(client):
    data = client.get("/api/v1/info").json()
    assert data["status"] == "running"


def test_root_redirects_to_ui(client):
    response = client.get("/", follow_redirects=False)
    assert response.status_code in (302, 307)
    assert response.headers["location"] == "/static/index.html"


def test_ping(client):
    assert client.get("/api/v1/ping").json() == {"message": "pong"}


def test_static_pages_served_with_csp(client):
    for page in ("index", "login", "signup", "admin"):
        response = client.get(f"/static/{page}.html")
        assert response.status_code == 200
        assert "default-src 'self'" in response.headers["content-security-policy"]
        assert response.headers["x-frame-options"] == "DENY"


def test_frontend_has_no_inline_scripts_or_styles(client):
    """The CSP forbids inline code - make sure the pages don't rely on it."""
    for page in ("index", "login", "signup", "admin"):
        html = client.get(f"/static/{page}.html").text
        assert "<style" not in html
        assert ' style="' not in html
        assert "onclick=" not in html


def test_openapi_available_in_debug(client):
    assert client.get("/openapi.json").status_code == 200
