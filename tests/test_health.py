"""
FaceTrack Pro - Health Check Tests
"""

import pytest
from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


def test_root_endpoint():
    """Test root endpoint returns correct info."""
    response = client.get("/")
    assert response.status_code == 200
    data = response.json()
    assert data["app"] == "FaceTrack Pro"
    assert data["status"] == "running"
    assert "version" in data


def test_health_endpoint():
    """Test health check endpoint."""
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert data["app"] == "FaceTrack Pro"


def test_ping_endpoint():
    """Test ping endpoint."""
    response = client.get("/api/v1/ping")
    assert response.status_code == 200
    data = response.json()
    assert data["message"] == "pong"


def test_docs_endpoint():
    """Test Swagger UI docs are accessible."""
    response = client.get("/docs")
    assert response.status_code == 200


def test_openapi_endpoint():
    """Test OpenAPI schema is accessible."""
    response = client.get("/openapi.json")
    assert response.status_code == 200
    data = response.json()
    assert data["info"]["title"] == "FaceTrack Pro"


def test_404_not_found():
    """Test 404 handler."""
    response = client.get("/nonexistent-endpoint")
    assert response.status_code == 404
