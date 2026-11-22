"""
Tests for attendance API.
"""

import pytest
from fastapi.testclient import TestClient

from app.db.database import init_db
from app.main import app

client = TestClient(app)


@pytest.fixture(autouse=True)
def setup_db():
    """Ensure database is initialized before tests."""
    init_db()


def test_attendance_check_missing_user():
    """Test attendance check with non-existent user returns 404."""
    response = client.post(
        "/api/v1/attendance/check",
        json={"user_id": 99999, "similarity": 0.8, "check_type": "check_in"},
    )
    assert response.status_code == 404
    data = response.json()
    assert "error" in data


def test_attendance_list_empty():
    """Test attendance list returns valid response (may be empty)."""
    response = client.get("/api/v1/attendance")
    assert response.status_code == 200
    data = response.json()
    assert "count" in data
    assert "records" in data
    assert isinstance(data["records"], list)