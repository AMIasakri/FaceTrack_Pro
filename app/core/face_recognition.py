"""
FaceTrack Pro - Face Recognition Module
Handles face detection, embedding extraction, and comparison.
Supports both CPU and GPU (CUDA) via ONNX Runtime.
"""

import logging
import threading
from pathlib import Path

import cv2
import numpy as np

from app.config import settings

logger = logging.getLogger(__name__)


class FaceRecognizer:
    """
    Face recognition using InsightFace (ArcFace embeddings).

    Provides:
    - Face detection
    - Embedding extraction (512-dim vector)
    - Face comparison (cosine similarity)
    """

    def __init__(self, use_gpu: bool | None = None):
        """
        Initialize the face recognizer.

        Args:
            use_gpu: Override GPU setting. If None, uses settings.USE_GPU.
        """
        # Imported lazily so the web app / tests start without loading heavy models
        from insightface.app import FaceAnalysis

        self.use_gpu = use_gpu if use_gpu is not None else settings.USE_GPU
        self.model_name = settings.FACE_MODEL
        self.det_size = (settings.FACE_DETECTION_SIZE, settings.FACE_DETECTION_SIZE)
        self.threshold = settings.FACE_SIMILARITY_THRESHOLD

        if self.use_gpu:
            self.providers = ["CUDAExecutionProvider", "CPUExecutionProvider"]
            logger.info("Initializing FaceRecognizer with GPU (CUDA) support")
        else:
            self.providers = ["CPUExecutionProvider"]
            logger.info("Initializing FaceRecognizer with CPU only")

        logger.info("Loading model: %s", self.model_name)
        kwargs = {"root": settings.FACE_MODEL_ROOT} if settings.FACE_MODEL_ROOT else {}
        self.app = FaceAnalysis(name=self.model_name, providers=self.providers, **kwargs)
        self.app.prepare(ctx_id=0 if self.use_gpu else -1, det_size=self.det_size)
        logger.info("FaceRecognizer ready")

    def detect_faces(self, image: np.ndarray) -> list:
        """Detect all faces in a BGR image (InsightFace Face objects)."""
        if image is None or image.size == 0:
            logger.warning("Empty image provided to detect_faces")
            return []
        faces: list = list(self.app.get(image))
        logger.debug("Detected %d face(s)", len(faces))
        return faces

    @staticmethod
    def _normalize(embedding: np.ndarray) -> np.ndarray:
        norm = np.linalg.norm(embedding)
        return embedding if norm == 0 else embedding / norm

    def get_embedding(self, image: np.ndarray) -> np.ndarray | None:
        """
        Extract the embedding of the largest face (used by CLI scripts).

        Returns:
            L2-normalised 512-dim embedding, or None if no face was detected.
        """
        faces = self.detect_faces(image)
        if not faces:
            logger.warning("No face detected in image")
            return None
        if len(faces) > 1:
            logger.warning("Multiple faces detected (%d), using the largest one", len(faces))
        largest = max(faces, key=lambda f: (f.bbox[2] - f.bbox[0]) * (f.bbox[3] - f.bbox[1]))
        return self._normalize(largest.embedding)

    def get_single_face_embedding(self, image: np.ndarray) -> tuple[np.ndarray | None, int]:
        """
        Strict variant for the web flow: only accept frames with exactly one face.

        Returns:
            (embedding or None, number of faces seen)
        """
        faces = self.detect_faces(image)
        if len(faces) != 1:
            return None, len(faces)
        return self._normalize(faces[0].embedding), 1

    def compare_faces(self, embedding1: np.ndarray, embedding2: np.ndarray) -> float:
        """Cosine similarity of two L2-normalised embeddings (-1..1)."""
        return float(np.dot(embedding1, embedding2))

    def is_same_person(
        self,
        embedding1: np.ndarray,
        embedding2: np.ndarray,
        threshold: float | None = None,
    ) -> bool:
        """Check if two embeddings belong to the same person."""
        threshold = threshold if threshold is not None else self.threshold
        return self.compare_faces(embedding1, embedding2) >= threshold

    def get_face_image(self, image: np.ndarray, face) -> np.ndarray:
        """Crop the face region (with padding) from an image."""
        x1, y1, x2, y2 = face.bbox.astype(int)
        padding = 20
        h, w = image.shape[:2]
        x1, y1 = max(0, x1 - padding), max(0, y1 - padding)
        x2, y2 = min(w, x2 + padding), min(h, y2 + padding)
        return image[y1:y2, x1:x2]


# === Singleton instance ===
_recognizer: FaceRecognizer | None = None
_recognizer_lock = threading.Lock()


def get_recognizer() -> FaceRecognizer:
    """Get or create the global FaceRecognizer instance (thread-safe)."""
    global _recognizer
    if _recognizer is None:
        with _recognizer_lock:
            if _recognizer is None:
                _recognizer = FaceRecognizer()
    return _recognizer


# === Convenience functions ===
def extract_embedding_from_file(image_path: str | Path) -> np.ndarray | None:
    """Extract face embedding from an image file."""
    image = cv2.imread(str(image_path))
    if image is None:
        logger.error("Could not read image: %s", image_path)
        return None
    return get_recognizer().get_embedding(image)


def extract_embedding_from_bytes(image_bytes: bytes) -> np.ndarray | None:
    """Extract face embedding from image bytes (e.g., from an upload)."""
    image = cv2.imdecode(np.frombuffer(image_bytes, np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        logger.error("Could not decode image bytes")
        return None
    return get_recognizer().get_embedding(image)
