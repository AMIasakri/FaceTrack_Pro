import time

from app.config import settings
from app.core.totp import decrypt_secret
from app.models.admin_account import AdminAccount


def _code(secret: str) -> str:
    import base64
    import hashlib
    import hmac
    import struct

    key = base64.b32decode(secret + "=" * ((8 - len(secret) % 8) % 8))
    counter = int(time.time()) // 30
    digest = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    binary = struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF
    return f"{binary % 1_000_000:06d}"


def test_privileged_mfa_setup_confirm_and_login(client, db, monkeypatch):
    monkeypatch.setattr(settings, "REQUIRE_PRIVILEGED_MFA", True)

    setup = client.post(
        "/api/v1/auth/mfa/setup",
        json={"email": "admin@test.local", "password": "test-password-123"},
    )
    assert setup.status_code == 200
    secret = setup.json()["secret"]

    confirm = client.post(
        "/api/v1/auth/mfa/confirm",
        json={"email": "admin@test.local", "password": "test-password-123", "code": _code(secret)},
    )
    assert confirm.status_code == 200

    account = db.scalar(
        __import__("sqlalchemy")
        .select(AdminAccount)
        .where(AdminAccount.email == "admin@test.local")
    )
    assert account is not None
    assert account.mfa_enabled
    assert decrypt_secret(account.mfa_secret or "") == secret

    login = client.post(
        "/api/v1/auth/login",
        json={
            "email": "admin@test.local",
            "password": "test-password-123",
            "mfa_code": _code(secret),
        },
    )
    assert login.status_code == 200
    assert "access_token" in login.json()


def test_privileged_login_requires_mfa_setup(client, db, monkeypatch):
    monkeypatch.setattr(settings, "REQUIRE_PRIVILEGED_MFA", True)
    account = db.scalar(
        __import__("sqlalchemy")
        .select(AdminAccount)
        .where(AdminAccount.email == "admin@test.local")
    )
    assert account is not None
    account.mfa_enabled = False
    account.mfa_secret = None
    db.commit()

    response = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@test.local", "password": "test-password-123"},
    )
    assert response.status_code == 403
    assert response.json()["detail"] == "MFA_SETUP_REQUIRED"
