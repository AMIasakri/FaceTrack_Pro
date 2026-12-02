"""Basic app / health tests."""


def test_health(client):
    data = client.get("/health").json()
    assert data["status"] == "healthy"
    assert data["app"] == "FaceTrack Pro"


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
