"""Settings validation tests."""

import pytest

from app.config import Settings

STRONG = "x" * 40


@pytest.fixture(autouse=True)
def _no_ambient_secrets(monkeypatch):
    """conftest sets these for the app; here we test the defaults."""
    for name in ("JWT_SECRET_KEY", "ADMIN_PASSWORD", "DEBUG"):
        monkeypatch.delenv(name, raising=False)


def build(**kwargs) -> Settings:
    return Settings(_env_file=None, **kwargs)


def test_blank_jwt_secret_is_replaced_by_random_key():
    first, second = build(JWT_SECRET_KEY="", DEBUG=True), build(JWT_SECRET_KEY="  ", DEBUG=True)
    assert len(first.JWT_SECRET_KEY) >= 32 and first.JWT_SECRET_KEY != second.JWT_SECRET_KEY


def test_default_jwt_secret_is_random_per_instance():
    assert build().JWT_SECRET_KEY != build().JWT_SECRET_KEY


def test_production_rejects_placeholder_admin_password():
    with pytest.raises(ValueError, match="ADMIN_PASSWORD"):
        build(DEBUG=False, ADMIN_PASSWORD="change-this-password", JWT_SECRET_KEY=STRONG)


def test_production_rejects_blank_jwt_secret():
    with pytest.raises(ValueError, match="JWT_SECRET_KEY"):
        build(DEBUG=False, JWT_SECRET_KEY="", ADMIN_PASSWORD="long-enough-pw")


def test_production_rejects_short_admin_password_and_weak_jwt():
    with pytest.raises(ValueError, match="JWT_SECRET_KEY"):
        build(DEBUG=False, ADMIN_PASSWORD="long-enough-pw", JWT_SECRET_KEY="short")
    with pytest.raises(ValueError, match="ADMIN_PASSWORD"):
        build(DEBUG=False, ADMIN_PASSWORD="short", JWT_SECRET_KEY=STRONG)


def test_debug_mode_only_warns():
    assert build(DEBUG=True, ADMIN_PASSWORD="change-this-password").DEBUG is True


def test_production_with_strong_secrets_and_no_admin_is_allowed():
    assert build(DEBUG=False, JWT_SECRET_KEY=STRONG).ADMIN_PASSWORD == ""


def test_allowed_origins_parsing():
    assert build(ALLOWED_ORIGINS=" http://a.com , http://b.com ,").allowed_origins_list == [
        "http://a.com",
        "http://b.com",
    ]
