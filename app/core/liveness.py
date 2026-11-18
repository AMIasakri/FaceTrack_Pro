"""
FaceTrack Pro - Liveness Detection
Detects if a face is real (live person) or fake (photo/video).

Methods:
1. Eye Blink Detection (EAR - Eye Aspect Ratio)
2. Head Movement Detection
3. Texture Analysis (LBP)

Optimized for CPU (lightweight, no GPU required).
"""

import logging
from collections import deque

import cv2
import mediapipe as mp
import numpy as np

logger = logging.getLogger(__name__)


class LivenessDetector:
    """
    Liveness detection using MediaPipe Face Mesh.

    Tracks:
    - Eye blinks (via EAR)
    - Head movement (via face landmarks)
    - Texture (via Laplacian variance)
    """

    def __init__(
        self,
        ear_threshold: float = 0.25,
        blink_timeout: float = 2.0,
        movement_threshold: float = 10.0,
    ):
        """
        Initialize liveness detector.

        Args:
            ear_threshold: EAR below this = eye closed.
            blink_timeout: Max seconds to wait for a blink.
            movement_threshold: Min pixel movement to count as head movement.
        """
        self.ear_threshold = ear_threshold
        self.blink_timeout = blink_timeout
        self.movement_threshold = movement_threshold

        # MediaPipe Face Mesh
        self.mp_face_mesh = mp.solutions.face_mesh
        self.face_mesh = self.mp_face_mesh.FaceMesh(
            static_image_mode=False,
            max_num_faces=1,
            refine_landmarks=True,
            min_detection_confidence=0.5,
            min_tracking_confidence=0.5,
        )

        # Eye landmark indices (MediaPipe Face Mesh)
        # Left eye: 33 (outer), 160 (top), 158 (bottom), 133 (inner)
        # Right eye: 362 (inner), 385 (top), 387 (bottom), 263 (outer)
        self.LEFT_EYE = [33, 160, 158, 133]
        self.RIGHT_EYE = [362, 385, 387, 263]

        # State tracking
        self.blink_history = deque(maxlen=30)  # Last 30 frames
        self.head_positions = deque(maxlen=30)
        self.blink_detected = False
        self.last_blink_time = 0.0

        logger.info("LivenessDetector initialized")

    def _calculate_ear(self, eye_points: np.ndarray) -> float:
        """
        Calculate Eye Aspect Ratio (EAR).

        EAR = (|p2-p6| + |p3-p5|) / (2 * |p1-p4|)

        Args:
            eye_points: 4 points of the eye (outer, top, bottom, inner).

        Returns:
            EAR value (lower = more closed).
        """
        # Vertical distances
        v1 = np.linalg.norm(eye_points[1] - eye_points[2])
        # Horizontal distance
        h = np.linalg.norm(eye_points[0] - eye_points[3])

        if h == 0:
            return 0.0

        ear = v1 / h
        return float(ear)

    def _get_eye_points(self, landmarks, indices, image_shape) -> np.ndarray:
        """Extract eye landmark coordinates."""
        h, w = image_shape[:2]
        points = []
        for idx in indices:
            lm = landmarks.landmark[idx]
            points.append([lm.x * w, lm.y * h])
        return np.array(points)

    def _calculate_head_position(self, landmarks, image_shape) -> tuple[float, float]:
        """Calculate head center position (nose tip)."""
        h, w = image_shape[:2]
        # Nose tip is landmark 1
        nose = landmarks.landmark[1]
        return (nose.x * w, nose.y * h)

    def _analyze_texture(self, image: np.ndarray, face_bbox: tuple) -> float:
        """
        Analyze texture using Laplacian variance.

        Real faces have more texture variance than flat photos/screens.

        Args:
            image: Full image.
            face_bbox: (x1, y1, x2, y2) of face.

        Returns:
            Laplacian variance (higher = more texture = more likely real).
        """
        x1, y1, x2, y2 = face_bbox
        face_roi = image[y1:y2, x1:x2]

        if face_roi.size == 0:
            return 0.0

        gray = cv2.cvtColor(face_roi, cv2.COLOR_BGR2GRAY)
        laplacian = cv2.Laplacian(gray, cv2.CV_64F)
        variance = laplacian.var()

        return float(variance)

    def check_liveness_single_frame(self, image: np.ndarray) -> dict:
        """
        Check liveness on a single frame (for testing).

        Args:
            image: BGR image.

        Returns:
            Dict with EAR, head position, texture score.
        """
        rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
        results = self.face_mesh.process(rgb)

        if not results.multi_face_landmarks:
            return {
                "face_detected": False,
                "ear_left": 0.0,
                "ear_right": 0.0,
                "ear_avg": 0.0,
                "eyes_closed": False,
                "head_position": (0, 0),
                "texture_score": 0.0,
            }

        landmarks = results.multi_face_landmarks[0]

        # Calculate EAR
        left_eye_pts = self._get_eye_points(landmarks, self.LEFT_EYE, image.shape)
        right_eye_pts = self._get_eye_points(landmarks, self.RIGHT_EYE, image.shape)

        ear_left = self._calculate_ear(left_eye_pts)
        ear_right = self._calculate_ear(right_eye_pts)
        ear_avg = (ear_left + ear_right) / 2

        # Head position
        head_pos = self._calculate_head_position(landmarks, image.shape)

        # Texture (using full image as fallback)
        h, w = image.shape[:2]
        face_bbox = (int(w * 0.2), int(h * 0.2), int(w * 0.8), int(h * 0.8))
        texture_score = self._analyze_texture(image, face_bbox)

        return {
            "face_detected": True,
            "ear_left": ear_left,
            "ear_right": ear_right,
            "ear_avg": ear_avg,
            "eyes_closed": ear_avg < self.ear_threshold,
            "head_position": head_pos,
            "texture_score": texture_score,
        }

    def process_frame(self, image: np.ndarray) -> dict:
        """
        Process a single frame and update liveness state.

        Args:
            image: BGR image.

        Returns:
            Dict with liveness status.
        """
        result = self.check_liveness_single_frame(image)

        if not result["face_detected"]:
            return {
                "face_detected": False,
                "is_live": False,
                "reason": "No face detected",
                "blink_detected": self.blink_detected,
            }

        # Track blink
        self.blink_history.append(result["eyes_closed"])

        # Detect blink (eye was closed, now open)
        if len(self.blink_history) >= 3:
            if self.blink_history[-3] and not self.blink_history[-1]:
                self.blink_detected = True

        # Track head movement
        self.head_positions.append(result["head_position"])

        head_movement = 0.0
        if len(self.head_positions) >= 2:
            prev = np.array(self.head_positions[-2])
            curr = np.array(self.head_positions[-1])
            head_movement = float(np.linalg.norm(curr - prev))

        # Determine liveness
        is_live = False
        reason = ""

        if self.blink_detected:
            is_live = True
            reason = "Blink detected"
        elif head_movement > self.movement_threshold:
            is_live = True
            reason = f"Head movement detected ({head_movement:.1f}px)"
        elif result["texture_score"] > 100:
            is_live = True
            reason = f"Good texture ({result['texture_score']:.1f})"
        else:
            reason = "Waiting for blink or movement"

        return {
            "face_detected": True,
            "is_live": is_live,
            "reason": reason,
            "blink_detected": self.blink_detected,
            "ear_avg": result["ear_avg"],
            "head_movement": head_movement,
            "texture_score": result["texture_score"],
        }

    def reset(self):
        """Reset liveness state (for new session)."""
        self.blink_history.clear()
        self.head_positions.clear()
        self.blink_detected = False
        self.last_blink_time = 0.0

    def close(self):
        """Release MediaPipe resources."""
        self.face_mesh.close()


# === Singleton ===
_detector: LivenessDetector | None = None


def get_liveness_detector() -> LivenessDetector:
    """Get or create global LivenessDetector instance."""
    global _detector
    if _detector is None:
        _detector = LivenessDetector()
    return _detector