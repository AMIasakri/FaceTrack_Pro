"""WebSocket protocol tests with a fake detector and a fake recognizer."""

import base64

import cv2
import numpy as np
import pytest
from starlette.websockets import WebSocketDisconnect

from app.models.attendance import Attendance
from app.models.user import User
from app.services.photos import has_photo
from tests.conftest import make_embedding


def jpeg_frame() -> str:
    ok, buf = cv2.imencode(".jpg", np.full((48, 64, 3), 128, np.uint8))
    assert ok
    return "data:image/jpeg;base64," + base64.b64encode(buf.tobytes()).decode()


class FakeDetector:
    """Passes the checklist on the 2nd frame."""

    def __init__(self):
        self.frames = 0
        self.resets = 0

    def process_frame(self, _image):
        self.frames += 1
        passed = self.frames >= 2
        return {
            "face_detected": True,
            "restarted": False,
            "all_passed": passed,
            "is_live": passed,
            "challenge": "left",
            "instruction": "Verified" if passed else "Blink once",
            "blink_detected": passed,
            "head_movement_detected": passed,
            "texture_detected": True,
            "ear_avg": 0.3,
            "yaw": 0.0,
            "texture_score": 99.0,
            "landmarks": [[0.1, 0.1]],
            "reason": "",
        }

    def reset(self):
        self.frames = 0
        self.resets += 1

    def contour_connections(self):
        return [[0, 0]]

    def close(self):
        pass


class FakeRecognizer:
    threshold = 0.5

    def __init__(self, embeddings):
        self.embeddings = list(embeddings)  # returned in order, last one repeats
        self.calls = 0

    def get_single_face_embedding(self, _frame):
        item = self.embeddings[min(self.calls, len(self.embeddings) - 1)]
        self.calls += 1
        return item if isinstance(item, tuple) else (item, 1)

    @staticmethod
    def compare_faces(a, b):
        return float(np.dot(a, b))


@pytest.fixture
def fakes(monkeypatch):
    def install(*embeddings):
        detector = FakeDetector()
        monkeypatch.setattr("app.api.ws_session.create_liveness_detector", lambda _c: detector)
        monkeypatch.setattr("app.api.ws_session.get_recognizer", lambda: FakeRecognizer(embeddings))
        return detector

    return install


def run(client, path, headers=None, max_messages=12):
    """Send frames until the server closes; return all JSON messages."""
    messages = []
    with client.websocket_connect(path, headers=headers or {}) as ws:
        messages.append(ws.receive_json())  # hello
        for _ in range(max_messages):
            ws.send_json({"frame": jpeg_frame()})
            try:
                messages.append(ws.receive_json())
            except WebSocketDisconnect:
                break
            if messages[-1]["type"] == "result":
                try:
                    ws.send_json({"frame": jpeg_frame()})
                    messages.append(ws.receive_json())
                except Exception:  # closed by server after a terminal result
                    break
    return messages


def results(messages):
    return [m for m in messages if m["type"] == "result"]


def test_hello_and_state_messages(client, fakes):
    fakes(make_embedding(1))
    messages = run(client, "/ws/recognize")
    assert messages[0] == {"type": "hello", "connections": [[0, 0]]}
    assert messages[1]["type"] == "state" and messages[1]["instruction"] == "Blink once"


def test_recognition_records_attendance_server_side(client, fakes, make_user, db):
    user = make_user("Alice", 1, employee_id="E1")
    fakes(make_embedding(1))
    result = results(run(client, "/ws/recognize"))[0]
    assert result["status"] == "success"
    assert result["user"] == {"id": user.id, "name": "Alice", "employee_id": "E1"}
    assert "email" not in result["user"]
    record = db.query(Attendance).one()
    assert record.user_id == user.id and record.check_type == "check_in"


def test_check_out_and_invalid_check_type(client, fakes, make_user, db):
    make_user("Alice", 1)
    fakes(make_embedding(1))
    results(run(client, "/ws/recognize?check_type=check_out"))
    assert db.query(Attendance).one().check_type == "check_out"
    db.query(Attendance).delete()
    db.commit()
    fakes(make_embedding(1))
    results(run(client, "/ws/recognize?check_type=hacked"))
    assert db.query(Attendance).one().check_type == "check_in"


def test_second_scan_within_cooldown_is_duplicate(client, fakes, make_user, db):
    make_user("Alice", 1)
    fakes(make_embedding(1))
    assert results(run(client, "/ws/recognize"))[0]["status"] == "success"
    fakes(make_embedding(1))
    assert results(run(client, "/ws/recognize"))[0]["status"] == "duplicate"
    assert db.query(Attendance).count() == 1


def test_unknown_face_retries_with_new_challenge(client, fakes, make_user, db):
    make_user("Alice", 1)
    detector = fakes(make_embedding(77))
    out = results(run(client, "/ws/recognize", max_messages=5))
    assert out and out[0]["status"] == "retry"
    assert detector.resets >= 1  # a fresh challenge was started
    assert db.query(Attendance).count() == 0


def test_inactive_user_gets_pending_not_attendance(client, fakes, make_user, db):
    make_user("Pending", 1, active=False)
    fakes(make_embedding(1))
    assert results(run(client, "/ws/recognize"))[0]["status"] == "pending"
    assert db.query(Attendance).count() == 0


def test_multiple_faces_rejected(client, fakes, make_user, db):
    make_user("Alice", 1)
    fakes((make_embedding(1), 1), (None, 2))  # anchor ok, final frame has 2 faces
    out = results(run(client, "/ws/recognize", max_messages=4))
    assert out[0]["status"] == "retry" and "Multiple" in out[0]["message"]
    assert db.query(Attendance).count() == 0


def test_person_swap_during_liveness_is_rejected(client, fakes, make_user, db):
    make_user("Alice", 1)
    # anchor = Alice (did the blink), final frame = someone else
    fakes(make_embedding(1), make_embedding(2))
    out = results(run(client, "/ws/recognize", max_messages=4))
    assert out[0]["status"] == "retry" and "changed" in out[0]["message"]
    assert db.query(Attendance).count() == 0


def test_cross_site_websocket_origin_rejected(client, fakes):
    fakes(make_embedding(1))
    with (
        pytest.raises(WebSocketDisconnect),
        client.websocket_connect("/ws/recognize", headers={"origin": "https://evil.example"}),
    ):
        pass


def test_invalid_frame_returns_error(client, fakes):
    fakes(make_embedding(1))
    with client.websocket_connect("/ws/recognize") as ws:
        ws.receive_json()
        ws.send_json({"frame": "data:image/jpeg;base64,AAAA"})
        assert ws.receive_json()["type"] == "error"


def test_liveness_ws_issues_token_and_signup_redeems_it(client, fakes, db):
    fakes(make_embedding(42))
    messages = run(client, "/ws/liveness")
    result = results(messages)[0]
    capture_states = [
        message
        for message in messages
        if message["type"] == "state"
        and message["instruction"]
        == "Please face the camera and hold still while we take your profile photo."
    ]
    assert len(capture_states) > 8
    assert result["status"] == "passed" and result["token"]
    assert result["message"].startswith("Profile photo captured.")
    response = client.post(
        "/api/v1/signup",
        json={"name": "New Person", "email": "n@x.com", "token": result["token"]},
    )
    assert response.status_code == 201
    user = db.query(User).one()
    assert user.is_active is False
    assert np.allclose(user.get_embedding(), make_embedding(42), atol=1e-6)
    assert has_photo(user.id)


def test_liveness_ws_rejects_already_registered_face(client, fakes, make_user):
    make_user("Existing", 42, active=False)
    fakes(make_embedding(42))
    result = results(run(client, "/ws/liveness"))[0]
    assert result["status"] == "already_registered" and "token" not in result
