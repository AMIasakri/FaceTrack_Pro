"""
Tests for admin API.
"""

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_admin_stats():
    """Test admin stats endpoint."""
    response = client.get("/api/v1/admin/stats")
    assert response.status_code == 200
    data = response.json()
    assert "total_users" in data
    assert "today_attendance" in data
    assert "week_attendance" in data
    assert isinstance(data["total_users"], int)


def test_admin_users_list():
    """Test admin users list endpoint."""
    response = client.get("/api/v1/admin/users")
    assert response.status_code == 200
    data = response.json()
    assert "count" in data
    assert "users" in data
    assert isinstance(data["users"], list)