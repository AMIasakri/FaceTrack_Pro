"""Signup flow tests (token redemption, duplicates, approval)."""

from app.config import settings
from app.models.user import User
from app.services.enrollment import enrollment_store
from tests.conftest import make_embedding


def payload(token, **extra):
    return {
        "name": "Jane Doe",
        "email": "jane@example.com",
        "employee_id": "E-7",
        "token": token,
        **extra,
    }


def test_signup_requires_valid_token(client):
    response = client.post("/api/v1/signup", json=payload("not-a-real-token"))
    assert response.status_code == 400
    assert "expired" in response.json()["detail"].lower()


def test_signup_creates_pending_user(client, db):
    token = enrollment_store.create(make_embedding(10))
    response = client.post("/api/v1/signup", json=payload(token))
    assert response.status_code == 201
    assert response.json()["status"] == "pending"
    user = db.query(User).one()
    assert user.is_active is False
    assert user.email == "jane@example.com"
    assert user.get_embedding().shape == (512,)
    # token is one-time
    assert client.post("/api/v1/signup", json=payload(token)).status_code == 400


def test_signup_auto_approve(client, db, monkeypatch):
    monkeypatch.setattr(settings, "AUTO_APPROVE_SIGNUPS", True)
    token = enrollment_store.create(make_embedding(11))
    assert client.post("/api/v1/signup", json=payload(token)).json()["status"] == "active"
    assert db.query(User).one().is_active is True


def test_signup_rejects_already_registered_face_even_if_pending(client, make_user):
    make_user("Existing", seed=5, active=False)
    token = enrollment_store.create(make_embedding(5))
    response = client.post("/api/v1/signup", json=payload(token))
    assert response.status_code == 409
    assert "face" in response.json()["detail"].lower()


def test_signup_duplicate_email_keeps_token_usable(client, make_user):
    make_user("Other", seed=6, email="jane@example.com")
    token = enrollment_store.create(make_embedding(12))
    assert client.post("/api/v1/signup", json=payload(token)).status_code == 409
    fixed = client.post("/api/v1/signup", json=payload(token, email="jane2@example.com"))
    assert fixed.status_code == 201


def test_signup_never_overwrites_existing_user(client, make_user, db):
    original = make_user("Jane Doe", seed=7, active=True)
    before = bytes(original.embedding)
    token = enrollment_store.create(make_embedding(13))  # different face, same name
    client.post("/api/v1/signup", json=payload(token, email="new@example.com", employee_id="X"))
    db.refresh(original)
    assert bytes(original.embedding) == before
    assert db.query(User).count() == 2


def test_signup_validation(client):
    token = enrollment_store.create(make_embedding(14))
    assert client.post("/api/v1/signup", json=payload(token, name="A")).status_code == 422
    assert client.post("/api/v1/signup", json=payload(token, email="nope")).status_code == 422
    assert (
        client.post("/api/v1/signup", json=payload(token, employee_id="bad id!")).status_code == 422
    )


def test_signup_name_with_html_is_stored_verbatim_but_api_is_json(client, db):
    """Escaping happens at render time (frontend FT.esc); the API must not alter data."""
    token = enrollment_store.create(make_embedding(15))
    name = "<img src=x onerror=alert(1)>"
    assert client.post("/api/v1/signup", json=payload(token, name=name)).status_code == 201
    assert db.query(User).one().name == name
