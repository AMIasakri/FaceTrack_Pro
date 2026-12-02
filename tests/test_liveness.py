"""Liveness state-machine tests (pure logic - no camera or MediaPipe needed)."""

import numpy as np
import pytest

from app.core.liveness import LivenessDetector


@pytest.fixture
def detector():
    d = LivenessDetector(challenge="left", texture_min=60.0, session_timeout=30)
    yield d
    d.close()


OPEN, CLOSED = 0.32, 0.15


def warm(detector, ear=OPEN, frames=5, yaw=0.0, texture=0):
    """Feed a few open-eye frames so the detector learns this person's baseline."""
    for _ in range(frames):
        detector.update_state(ear, yaw, texture)


def test_ear_open_vs_closed():
    open_eye = np.array([[0, 0], [1, 1], [2, 1], [3, 0], [2, -1], [1, -1]], dtype=float)
    closed_eye = np.array([[0, 0], [1, 0.1], [2, 0.1], [3, 0], [2, -0.1], [1, -0.1]], dtype=float)
    assert LivenessDetector._calculate_ear(open_eye) > 0.5
    assert LivenessDetector._calculate_ear(closed_eye) < 0.1
    assert LivenessDetector._calculate_ear(np.zeros((6, 2))) == 0.0


def test_blink_requires_close_then_open(detector):
    warm(detector)
    detector.update_state(CLOSED, 0.0, 0)
    assert not detector.blink_detected  # still closed
    detector.update_state(OPEN, 0.0, 0)
    assert detector.blink_detected


def test_eyes_closed_too_long_is_not_a_blink(detector):
    warm(detector)
    for _ in range(20):
        detector.update_state(CLOSED, 0.0, 0)
    detector.update_state(OPEN, 0.0, 0)
    assert not detector.blink_detected


def test_turn_must_follow_challenge_direction(detector):  # challenge = left => yaw > 0
    detector.update_state(OPEN, 0.0, 0)  # frontal first
    detector.update_state(OPEN, -0.3, 0)  # wrong direction
    assert not detector.head_movement_detected
    detector.update_state(OPEN, 0.3, 0)
    assert detector.head_movement_detected


def test_right_challenge_needs_negative_yaw():
    d = LivenessDetector(challenge="right")
    d.update_state(OPEN, 0.0, 0)
    d.update_state(OPEN, 0.3, 0)
    assert not d.head_movement_detected
    d.update_state(OPEN, -0.3, 0)
    assert d.head_movement_detected
    d.close()


def test_static_side_profile_never_passes(detector):
    """A photo already turned away never shows a frontal face first."""
    for _ in range(10):
        detector.update_state(OPEN, 0.4, 0)
    assert not detector.head_movement_detected


def test_any_mode_accepts_both_directions():
    d = LivenessDetector(challenge="any")
    d.update_state(OPEN, 0.0, 0)
    d.update_state(OPEN, -0.3, 0)
    assert d.head_movement_detected
    d.close()


def test_texture_threshold(detector):
    detector.update_state(OPEN, 0.0, 10.0)
    assert not detector.texture_detected
    detector.update_state(OPEN, 0.0, 80.0)
    assert detector.texture_detected


def test_all_passed_and_reset(detector):
    warm(detector, texture=100)
    detector.update_state(CLOSED, 0.0, 100)
    detector.update_state(OPEN, 0.0, 100)
    detector.update_state(OPEN, 0.3, 100)
    assert detector.all_passed and detector.instruction() == "Verified"
    detector.reset()
    assert not detector.all_passed and not detector.blink_detected


def test_random_challenge_is_left_or_right():
    d = LivenessDetector(challenge="random")
    seen = set()
    for _ in range(60):
        d.reset()
        seen.add(d.challenge)
    assert seen == {"left", "right"}
    d.close()


def test_session_timeout_restarts(detector):
    detector.session_timeout = -1  # already expired
    result = detector.process_frame(np.zeros((120, 160, 3), np.uint8))
    assert result["restarted"] is True
    assert result["face_detected"] is False
    assert result["instruction"] == "Position your face in the frame"


def test_no_face_in_blank_frame(detector):
    result = detector.process_frame(np.zeros((240, 320, 3), np.uint8))
    assert result["face_detected"] is False and result["landmarks"] == []


def test_blink_detected_for_person_with_naturally_low_ear(detector):
    """Open eyes at EAR 0.21 (< fixed 0.25 threshold) must not read as 'always closed'."""
    warm(detector, ear=0.21, frames=10)
    assert not detector.blink_detected  # steady open eyes are not a blink
    detector.update_state(0.10, 0.0, 0)  # real blink
    detector.update_state(0.21, 0.0, 0)
    assert detector.blink_detected


def test_constantly_closed_eyes_never_become_a_blink(detector):
    """A photo with closed eyes must not teach the detector that 'closed' is normal."""
    for _ in range(30):
        detector.update_state(CLOSED, 0.0, 100)
    assert not detector.blink_detected
