"""
Tests for signup API.
"""

import io

import numpy as np
from fastapi.testclient import TestClient
from PIL import Image

from app.main import app

client = TestClient(app)


def create_test_image() -> bytes:
    """Create a simple test image (black)."""
    img = Image.new("RGB", (100, 100), color=(0, 0, 0))
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    return buf.getvalue()


def test_signup_invalid_image():
    """Test signup with invalid image returns 400."""
    response = client.post(
        "/api/v1/signup",
        data={"name": "Test User"},
        files={"image": ("test.jpg", b"invalid image data", "image/jpeg")},
    )
    assert response.status_code == 400
    assert "Invalid image" in response.json()["detail"]


def test_signup_missing_name():
    """Test signup without name returns 422."""
    response = client.post(
        "/api/v1/signup",
        files={"image": ("test.jpg", create_test_image(), "image/jpeg")},
    )
    assert response.status_code == 422


def test_signup_no_face():
    """Test signup with image that has no face returns 400."""
    response = client.post(
        "/api/v1/signup",
        data={"name": "No Face User"},
        files={"image": ("test.jpg", create_test_image(), "image/jpeg")},
    )
    assert response.status_code == 400
    assert "No face detected" in response.json()["detail"]