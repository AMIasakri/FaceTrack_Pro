"""Registration photo tests: storage, admin-only access, deletion, opt-out."""

import cv2
import numpy as np

from app.config import settings
from app.services.enrollment import enrollment_store
from app.services.photos import encode_photo, has_photo, photo_path, save_photo
from tests.conftest import make_embedding
from tests.test_websocket import FakeDetector, FakeRecognizer, results, run


def jpeg_bytes(width=64, height=48, color=120) -> bytes:
    ok, buf = cv2.imencode(".jpg", np.full((height, width, 3), color, np.uint8))
    assert ok
    return buf.tobytes()


def signup(client, token, **extra):
    body = {"name": "Photo Person", "email": "p@x.com", "token": token, **extra}
    return client.post("/api/v1/signup", json=body)


def test_encode_photo_downsizes_large_frames():
    big = np.full((1200, 1600, 3), 90, np.uint8)
    decoded = cv2.imdecode(np.frombuffer(encode_photo(big), np.uint8), cv2.IMREAD_COLOR)
    assert max(decoded.shape[:2]) == settings.FACE_PHOTO_MAX_SIZE


def test_signup_stores_photo(client, db):
    token = enrollment_store.create(make_embedding(1), jpeg_bytes())
    user_id = signup(client, token).json()["user"]["id"]
    assert has_photo(user_id)
    assert photo_path(user_id).read_bytes()[:2] == b"\xff\xd8"  # JPEG magic number


def test_signup_without_photo_or_with_storage_disabled(client, monkeypatch):
    token = enrollment_store.create(make_embedding(2), None)
    assert not has_photo(signup(client, token).json()["user"]["id"])

    monkeypatch.setattr(settings, "STORE_FACE_PHOTOS", False)
    token = enrollment_store.create(make_embedding(3), jpeg_bytes())
    uid = signup(client, token, email="q@x.com").json()["user"]["id"]
    assert not has_photo(uid)


def test_signup_never_inherits_stale_photo_of_reused_id(client):
    save_photo(1, b"stale-photo-of-a-deleted-user")
    token = enrollment_store.create(make_embedding(4), None)
    assert signup(client, token).json()["user"]["id"] == 1
    assert not has_photo(1)


def test_photo_endpoint_requires_admin(client, admin_headers):
    token = enrollment_store.create(make_embedding(5), jpeg_bytes())
    uid = signup(client, token).json()["user"]["id"]
    assert client.get(f"/api/v1/admin/users/{uid}/photo").status_code == 401
    assert client.delete(f"/api/v1/admin/users/{uid}/photo").status_code == 401

    response = client.get(f"/api/v1/admin/users/{uid}/photo", headers=admin_headers)
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/jpeg"
    assert response.headers["cache-control"] == "no-store"
    assert response.content[:2] == b"\xff\xd8"


def test_photo_not_reachable_as_static_file(client):
    token = enrollment_store.create(make_embedding(6), jpeg_bytes())
    uid = signup(client, token).json()["user"]["id"]
    for path in (f"/static/{uid}.jpg", f"/static/faces/{uid}.jpg", f"/data/faces/{uid}.jpg"):
        assert client.get(path).status_code == 404


def test_photo_404_when_missing(client, admin_headers, make_user):
    old_user = make_user("Registered before photos existed", 1)
    assert (
        client.get(f"/api/v1/admin/users/{old_user.id}/photo", headers=admin_headers).status_code
        == 404
    )
    assert client.get("/api/v1/admin/users/999/photo", headers=admin_headers).status_code == 404


def test_users_list_reports_has_photo(client, admin_headers, make_user):
    make_user("No photo", 1)
    token = enrollment_store.create(make_embedding(7), jpeg_bytes())
    signup(client, token)
    users = client.get("/api/v1/admin/users", headers=admin_headers).json()["users"]
    assert {u["name"]: u["has_photo"] for u in users} == {"No photo": False, "Photo Person": True}


def test_delete_photo_keeps_account(client, admin_headers):
    token = enrollment_store.create(make_embedding(8), jpeg_bytes())
    uid = signup(client, token).json()["user"]["id"]
    assert (
        client.delete(f"/api/v1/admin/users/{uid}/photo", headers=admin_headers).status_code == 204
    )
    assert not has_photo(uid)
    users = client.get("/api/v1/admin/users", headers=admin_headers).json()["users"]
    assert users[0]["id"] == uid and users[0]["has_photo"] is False


def test_delete_user_deletes_photo(client, admin_headers):
    token = enrollment_store.create(make_embedding(9), jpeg_bytes())
    uid = signup(client, token).json()["user"]["id"]
    assert has_photo(uid)
    assert client.delete(f"/api/v1/admin/users/{uid}", headers=admin_headers).status_code == 204
    assert not has_photo(uid)


def test_full_flow_liveness_websocket_to_admin_photo(client, admin_headers, monkeypatch):
    """Browser frames -> /ws/liveness -> token -> signup -> admin sees the same frame."""
    monkeypatch.setattr("app.api.ws_session.create_liveness_detector", lambda _c: FakeDetector())
    monkeypatch.setattr(
        "app.api.ws_session.get_recognizer", lambda: FakeRecognizer([make_embedding(42)])
    )
    result = results(run(client, "/ws/liveness"))[0]
    assert result["status"] == "passed"
    uid = signup(client, result["token"]).json()["user"]["id"]
    photo = client.get(f"/api/v1/admin/users/{uid}/photo", headers=admin_headers).content
    decoded = cv2.imdecode(np.frombuffer(photo, np.uint8), cv2.IMREAD_COLOR)
    assert decoded.shape[:2] == (48, 64)  # the frame the test streamed


def test_websocket_without_photo_storage_still_issues_token(client, monkeypatch):
    monkeypatch.setattr(settings, "STORE_FACE_PHOTOS", False)
    monkeypatch.setattr("app.api.ws_session.create_liveness_detector", lambda _c: FakeDetector())
    monkeypatch.setattr(
        "app.api.ws_session.get_recognizer", lambda: FakeRecognizer([make_embedding(43)])
    )
    token = results(run(client, "/ws/liveness"))[0]["token"]
    assert enrollment_store.get_photo(token) is None
