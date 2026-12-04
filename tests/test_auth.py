"""Admin authentication tests."""

import pytest


def login(client, email="admin@test.local", password="test-password-123"):
    return client.post("/api/v1/auth/login", json={"email": email, "password": password})


def test_login_success_and_me(client):
    token = login(client).json()["access_token"]
    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["email"] == "admin@test.local"


def test_login_is_case_insensitive_on_email(client):
    assert login(client, email="ADMIN@test.local").status_code == 200


@pytest.mark.parametrize(
    "email,password", [("admin@test.local", "nope"), ("x@y.z", "test-password-123")]
)
def test_login_rejects_bad_credentials(client, email, password):
    assert login(client, email, password).status_code == 401


def test_login_is_rate_limited(client):
    for _ in range(5):
        assert login(client, password="wrong").status_code == 401
    assert login(client, password="wrong").status_code == 429
    # even the right password is blocked while the limiter is active
    assert login(client).status_code == 429


@pytest.mark.parametrize(
    "path",
    [
        "/api/v1/admin/stats",
        "/api/v1/admin/users",
        "/api/v1/admin/attendance",
        "/api/v1/admin/attendance/export.csv",
    ],
)
def test_admin_endpoints_require_auth(client, path):
    assert client.get(path).status_code == 401
    assert client.get(path, headers={"Authorization": "Bearer garbage"}).status_code == 401


def test_admin_mutations_require_auth(client, make_user):
    user = make_user()
    assert (
        client.patch(f"/api/v1/admin/users/{user.id}", json={"is_active": False}).status_code == 401
    )
    assert client.delete(f"/api/v1/admin/users/{user.id}").status_code == 401
    assert client.delete("/api/v1/admin/attendance/1").status_code == 401


def test_expired_or_forged_tokens_rejected(client):
    import jwt

    forged = jwt.encode({"sub": "admin@test.local", "role": "admin"}, "wrong-key" * 6, "HS256")
    assert (
        client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {forged}"}).status_code
        == 401
    )


def test_admin_password_change_revokes_existing_tokens(client, admin_headers):
    response = client.post(
        "/api/v1/auth/password",
        headers=admin_headers,
        json={
            "current_password": "test-password-123",
            "new_password": "new-strong-password-456",
        },
    )
    assert response.status_code == 200
    assert client.get("/api/v1/auth/me", headers=admin_headers).status_code == 401
    assert login(client).status_code == 401
    assert login(client, password="new-strong-password-456").status_code == 200


def test_admin_password_policy_requires_twelve_characters(client, admin_headers):
    response = client.post(
        "/api/v1/admin/admin-accounts",
        headers=admin_headers,
        json={
            "email": "shortpass@example.com",
            "display_name": "Short Pass",
            "password": "short-pass",
            "role": "hr",
        },
    )
    assert response.status_code == 422
