"""
FaceTrack Pro - Liveness Detection
Detects whether the person in front of the camera is a live person (not a photo/screen).

Challenge-response checklist (one MediaPipe Face Mesh instance per session):
1. Eye blink          (EAR - Eye Aspect Ratio)
2. Head turn          (random direction chosen by the server, normalised by face width)
3. Texture sanity     (Laplacian variance on the face crop - rejects blurry/tiny faces)

Note: this raises the bar against printed photos and simple replays, but it is NOT a
certified anti-spoofing system (no depth / IR). Treat it accordingly.
"""

import logging
import secrets
import time
from collections import deque

import cv2
import numpy as np

logger = logging.getLogger(__name__)

# Eye landmark indices (6 points per eye)
LEFT_EYE = [33, 160, 158, 133, 153, 144]
RIGHT_EYE = [362, 385, 387, 263, 373, 380]
# Nose tip and the two face edges, used for a resolution-independent yaw estimate
NOSE_TIP, FACE_EDGE_A, FACE_EDGE_B = 1, 234, 454

FRONTAL_MAX = 0.07  # |yaw| below this counts as "looking at the camera"
MAX_BLINK_FRAMES = 12  # eyes closed longer than this is not a blink
EAR_HISTORY = 30  # frames used to learn this person's "eyes open" level
CLOSED_FRACTION = 0.8  # closed = below 80% of the person's open-eye EAR
WARMUP_FRAMES = 5  # frames needed before blinks are evaluated
MIN_PLAUSIBLE_OPEN_EAR = 0.18
MIN_FACE_PIXELS = 40


class LivenessDetector:
    """
    Liveness detection using MediaPipe Face Mesh.

    Args:
        ear_threshold: EAR below this = eye closed.
        turn_threshold: Required |yaw| (nose offset / face width) for the head-turn challenge.
        texture_min: Minimum Laplacian variance of the face crop.
        session_timeout: Seconds allowed to finish the checklist before it restarts.
        challenge: "left" / "right" / "random" / "any". "left"/"right" are given from the
            point of view of a *mirrored* preview (what the user sees on screen).
            "any" accepts a turn in either direction (used by the CLI scripts).
    """

    def __init__(
        self,
        ear_threshold: float = 0.25,
        blink_timeout: float = 2.0,  # kept for backwards compatibility (unused)
        movement_threshold: float = 0.15,
        texture_min: float = 60.0,
        session_timeout: float = 30.0,
        challenge: str = "any",
    ):
        import mediapipe as mp  # lazy: heavy import

        self.ear_threshold = ear_threshold
        self.turn_threshold = movement_threshold
        self.texture_min = texture_min
        self.session_timeout = session_timeout
        self.challenge_mode = challenge

        self.mp_face_mesh = mp.solutions.face_mesh
        self.face_mesh = self.mp_face_mesh.FaceMesh(
            static_image_mode=False,
            max_num_faces=1,
            refine_landmarks=False,
            min_detection_confidence=0.5,
            min_tracking_confidence=0.5,
        )
        self.reset()
        logger.debug("LivenessDetector initialized (challenge=%s)", self.challenge)

    # ------------------------------------------------------------------ state
    def reset(self) -> None:
        """Start a new session with a fresh (random) challenge."""
        self.challenge = (
            secrets.choice(["left", "right"])
            if self.challenge_mode == "random"
            else self.challenge_mode
        )
        self.started_at = time.monotonic()
        self.blink_detected = False
        self.head_movement_detected = False
        self.texture_detected = False
        self._closed_frames = 0
        self._seen_frontal = False
        self._ear_history: deque[float] = deque(maxlen=EAR_HISTORY)

    @property
    def all_passed(self) -> bool:
        return self.blink_detected and self.head_movement_detected and self.texture_detected

    def update_state(self, ear: float, yaw: float, texture_score: float) -> None:
        """Advance the checklist with one frame's measurements (pure logic, easy to test)."""
        # Blink: eyes closed for >=1 frame, then open again.
        # "Closed" must be below the fixed threshold AND clearly below this person's own
        # open-eye level (some people's open eyes already measure ~0.21).
        self._ear_history.append(ear)
        if len(self._ear_history) >= WARMUP_FRAMES:  # first frames only learn the open-eye level
            open_level = float(np.percentile(self._ear_history, 90))
            closed_limit = self.ear_threshold
            if open_level >= MIN_PLAUSIBLE_OPEN_EAR:  # ignore a "baseline" learned from closed eyes
                closed_limit = min(closed_limit, CLOSED_FRACTION * open_level)
            if ear < closed_limit:
                self._closed_frames += 1
            else:
                if 1 <= self._closed_frames <= MAX_BLINK_FRAMES:
                    self.blink_detected = True
                self._closed_frames = 0

        # Head turn: must first be frontal, then turn in the requested direction
        if abs(yaw) < FRONTAL_MAX:
            self._seen_frontal = True
        if self._seen_frontal and not self.head_movement_detected:
            # yaw > 0: nose moved to the image's right = left side of a mirrored preview
            if self.challenge == "left":
                done = yaw > self.turn_threshold
            elif self.challenge == "right":
                done = yaw < -self.turn_threshold
            else:
                done = abs(yaw) > self.turn_threshold
            self.head_movement_detected = done

        if texture_score >= self.texture_min:
            self.texture_detected = True

    def instruction(self) -> str:
        if self.all_passed:
            return "Verified"
        if not self.blink_detected:
            return "Blink once"
        if not self.head_movement_detected:
            side = {"left": "left", "right": "right"}.get(self.challenge)
            return f"Turn your head to the {side}" if side else "Turn your head slightly"
        return "Move closer and improve the lighting"

    # --------------------------------------------------------------- geometry
    @staticmethod
    def _calculate_ear(eye_points: np.ndarray) -> float:
        """EAR = (|p2-p6| + |p3-p5|) / (2 * |p1-p4|); lower = more closed."""
        v1 = np.linalg.norm(eye_points[1] - eye_points[5])
        v2 = np.linalg.norm(eye_points[2] - eye_points[4])
        h = np.linalg.norm(eye_points[0] - eye_points[3])
        return 0.0 if h == 0 else float((v1 + v2) / (2.0 * h))

    @staticmethod
    def _points(landmarks, indices, width: int, height: int) -> np.ndarray:
        return np.array([[landmarks[i].x * width, landmarks[i].y * height] for i in indices])

    @staticmethod
    def _yaw(landmarks) -> float:
        """Nose offset from the face centre divided by face width (about -0.3 .. 0.3)."""
        a, b, nose = landmarks[FACE_EDGE_A], landmarks[FACE_EDGE_B], landmarks[NOSE_TIP]
        width = abs(b.x - a.x)
        if width < 1e-6:
            return 0.0
        return float((nose.x - (a.x + b.x) / 2.0) / width)

    def _texture(self, image: np.ndarray, landmarks) -> float:
        """Laplacian variance on the face bounding box (derived from the landmarks)."""
        h, w = image.shape[:2]
        xs = [lm.x for lm in landmarks]
        ys = [lm.y for lm in landmarks]
        x1, x2 = max(0, int(min(xs) * w)), min(w, int(max(xs) * w))
        y1, y2 = max(0, int(min(ys) * h)), min(h, int(max(ys) * h))
        if x2 - x1 < MIN_FACE_PIXELS or y2 - y1 < MIN_FACE_PIXELS:
            return 0.0
        gray = cv2.cvtColor(image[y1:y2, x1:x2], cv2.COLOR_BGR2GRAY)
        return float(cv2.Laplacian(gray, cv2.CV_64F).var())

    # ----------------------------------------------------------------- public
    def check_liveness_single_frame(self, image: np.ndarray) -> dict:
        """Measure one frame without touching the checklist state."""
        rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
        results = self.face_mesh.process(rgb)
        if not results.multi_face_landmarks:
            return {"face_detected": False, "landmarks": []}

        lm = results.multi_face_landmarks[0].landmark
        h, w = image.shape[:2]
        ear_left = self._calculate_ear(self._points(lm, LEFT_EYE, w, h))
        ear_right = self._calculate_ear(self._points(lm, RIGHT_EYE, w, h))
        ear_avg = (ear_left + ear_right) / 2
        return {
            "face_detected": True,
            "ear_left": ear_left,
            "ear_right": ear_right,
            "ear_avg": ear_avg,
            "eyes_closed": ear_avg < self.ear_threshold,
            "yaw": self._yaw(lm),
            "texture_score": self._texture(image, lm),
            "landmarks": [[round(p.x, 3), round(p.y, 3)] for p in lm],
        }

    def process_frame(self, image: np.ndarray) -> dict:
        """Process a frame, update the checklist and return the full status."""
        restarted = False
        if not self.all_passed and time.monotonic() - self.started_at > self.session_timeout:
            self.reset()
            restarted = True

        m = self.check_liveness_single_frame(image)
        if m["face_detected"]:
            self.update_state(m["ear_avg"], m["yaw"], m["texture_score"])

        passed = self.all_passed
        return {
            "face_detected": m["face_detected"],
            "is_live": passed,
            "all_passed": passed,
            "restarted": restarted,
            "challenge": self.challenge,
            "instruction": (
                "Position your face in the frame" if not m["face_detected"] else self.instruction()
            ),
            "reason": "All checks passed!" if passed else "Waiting for checklist...",
            "blink_detected": self.blink_detected,
            "head_movement_detected": self.head_movement_detected,
            "texture_detected": self.texture_detected,
            "ear_avg": round(m.get("ear_avg", 0.0), 3),
            "yaw": round(m.get("yaw", 0.0), 3),
            "texture_score": round(m.get("texture_score", 0.0), 1),
            "landmarks": m["landmarks"],
        }

    def contour_connections(self) -> list[list[int]]:
        """Index pairs for drawing the face contours (eyes, lips, brows, oval)."""
        return [[int(a), int(b)] for a, b in self.mp_face_mesh.FACEMESH_CONTOURS]

    def close(self) -> None:
        """Release MediaPipe resources."""
        self.face_mesh.close()


def create_liveness_detector(challenge: str = "random") -> LivenessDetector:
    """Build a detector configured from settings (one per WebSocket session)."""
    from app.config import settings

    return LivenessDetector(
        ear_threshold=settings.LIVENESS_EAR_THRESHOLD,
        movement_threshold=settings.LIVENESS_TURN_THRESHOLD,
        texture_min=settings.LIVENESS_TEXTURE_MIN,
        session_timeout=settings.LIVENESS_SESSION_TIMEOUT,
        challenge=challenge,
    )
