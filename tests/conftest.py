"""
Shared test fixtures.

Environment variables are set BEFORE the app is imported so tests never touch the real
.env or the real database.
"""

import os
import shutil
import tempfile
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="facetrack-tests-"))
os.environ.update(
    {
        "DEBUG": "true",
        "DATABASE_URL": f"sqlite:///{(_TMP / 'test.db').as_posix()}",
        "ADMIN_EMAIL": "admin@test.local",
        "ADMIN_PASSWORD": "test-password-123",
        "JWT_SECRET_KEY": "x" * 48,
        "TIMEZONE": "UTC",
        "PRELOAD_MODELS": "false",
        "PHOTOS_DIR": str(_TMP / "faces"),
        "FACE_SIMILARITY_THRESHOLD": "0.5",
        "ATTENDANCE_COOLDOWN_MINUTES": "5",
        "LOGIN_MAX_ATTEMPTS": "5",
        "REQUIRE_PRIVILEGED_MFA": "false",
    }
)

import numpy as np  # noqa: E402
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.core.security import login_limiter  # noqa: E402
from app.db.database import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models.user import User  # noqa: E402


def make_embedding(seed: int) -> np.ndarray:
    """Deterministic, L2-normalised fake embedding."""
    vector = np.random.default_rng(seed).normal(size=512).astype(np.float32)
    return vector / np.linalg.norm(vector)


@pytest.fixture(autouse=True)
def clean_db():
    """Fresh tables for every test."""
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    shutil.rmtree(_TMP / "faces", ignore_errors=True)
    login_limiter.reset_all()
    yield


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def db():
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def admin_headers(client):
    response = client.post(
        "/api/v1/auth/login", json={"email": "admin@test.local", "password": "test-password-123"}
    )
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture
def make_user(db):
    def _make(name="Alice", seed=1, active=True, email=None, employee_id=None) -> User:
        user = User(name=name, email=email, employee_id=employee_id, is_active=active)
        user.set_embedding(make_embedding(seed))
        db.add(user)
        db.commit()
        db.refresh(user)
        return user

    return _make
