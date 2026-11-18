"""
FaceTrack Pro - Face Recognition Module
Handles face detection, embedding extraction, and comparison.
Supports both CPU and GPU (CUDA) via ONNX Runtime.
"""

import logging
from pathlib import Path

import cv2
import numpy as np
from insightface.app import FaceAnalysis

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
        self.use_gpu = use_gpu if use_gpu is not None else settings.USE_GPU
        self.model_name = settings.FACE_MODEL
        self.det_size = (settings.FACE_DETECTION_SIZE, settings.FACE_DETECTION_SIZE)
        self.threshold = settings.FACE_SIMILARITY_THRESHOLD

        # Choose providers based on GPU availability
        if self.use_gpu:
            self.providers = ["CUDAExecutionProvider", "CPUExecutionProvider"]
            logger.info("Initializing FaceRecognizer with GPU (CUDA) support")
        else:
            self.providers = ["CPUExecutionProvider"]
            logger.info("Initializing FaceRecognizer with CPU only")

        # Load model
        logger.info(f"Loading model: {self.model_name}")
        self.app = FaceAnalysis(
            name=self.model_name,
            providers=self.providers,
        )
        self.app.prepare(ctx_id=0 if self.use_gpu else -1, det_size=self.det_size)
        logger.info("FaceRecognizer ready")

    def detect_faces(self, image: np.ndarray) -> list:
        """
        Detect all faces in an image.

        Args:
            image: BGR image (OpenCV format)

        Returns:
            List of Face objects (InsightFace format)
        """
        if image is None or image.size == 0:
            logger.warning("Empty image provided to detect_faces")
            return []

        faces = self.app.get(image)
        logger.debug(f"Detected {len(faces)} face(s)")
        return faces

    def get_embedding(self, image: np.ndarray) -> np.ndarray | None:
        """
        Extract face embedding from an image (assumes single face).

        Args:
            image: BGR image (OpenCV format)

        Returns:
            512-dim embedding vector, or None if no face detected.
        """
        faces = self.detect_faces(image)

        if len(faces) == 0:
            logger.warning("No face detected in image")
            return None

        if len(faces) > 1:
            logger.warning(f"Multiple faces detected ({len(faces)}), using the largest one")

        # Pick the largest face (closest to camera)
        largest_face = max(faces, key=lambda f: (f.bbox[2] - f.bbox[0]) * (f.bbox[3] - f.bbox[1]))
        embedding = largest_face.embedding

        # Normalize (L2)
        embedding = embedding / np.linalg.norm(embedding)
        return embedding

    def compare_faces(self, embedding1: np.ndarray, embedding2: np.ndarray) -> float:
        """
        Compare two face embeddings using cosine similarity.

        Args:
            embedding1: First embedding vector
            embedding2: Second embedding vector

        Returns:
            Similarity score between -1 and 1 (higher = more similar).
        """
        # Cosine similarity (both vectors are L2-normalized)
        similarity = float(np.dot(embedding1, embedding2))
        return similarity

    def is_same_person(
        self,
        embedding1: np.ndarray,
        embedding2: np.ndarray,
        threshold: float | None = None,
    ) -> bool:
        """
        Check if two embeddings belong to the same person.

        Args:
            embedding1: First embedding vector
            embedding2: Second embedding vector
            threshold: Optional custom threshold (default: settings.FACE_SIMILARITY_THRESHOLD)

        Returns:
            True if same person, False otherwise.
        """
        threshold = threshold if threshold is not None else self.threshold
        similarity = self.compare_faces(embedding1, embedding2)
        return similarity >= threshold

    def get_face_image(self, image: np.ndarray, face) -> np.ndarray:
        """
        Extract the face region from an image.

        Args:
            image: BGR image
            face: InsightFace Face object

        Returns:
            Cropped face image.
        """
        x1, y1, x2, y2 = face.bbox.astype(int)
        # Add padding
        padding = 20
        h, w = image.shape[:2]
        x1 = max(0, x1 - padding)
        y1 = max(0, y1 - padding)
        x2 = min(w, x2 + padding)
        y2 = min(h, y2 + padding)
        return image[y1:y2, x1:x2]


# === Singleton instance ===
_recognizer: FaceRecognizer | None = None


def get_recognizer() -> FaceRecognizer:
    """
    Get or create the global FaceRecognizer instance.

    Returns:
        FaceRecognizer singleton.
    """
    global _recognizer
    if _recognizer is None:
        _recognizer = FaceRecognizer()
    return _recognizer


# === Convenience functions ===
def extract_embedding_from_file(image_path: str | Path) -> np.ndarray | None:
    """
    Extract face embedding from an image file.

    Args:
        image_path: Path to image file.

    Returns:
        Embedding vector or None.
    """
    image = cv2.imread(str(image_path))
    if image is None:
        logger.error(f"Could not read image: {image_path}")
        return None
    return get_recognizer().get_embedding(image)


def extract_embedding_from_bytes(image_bytes: bytes) -> np.ndarray | None:
    """
    Extract face embedding from image bytes (e.g., from upload).

    Args:
        image_bytes: Raw image bytes.

    Returns:
        Embedding vector or None.
    """
    nparr = np.frombuffer(image_bytes, np.uint8)
    image = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
    if image is None:
        logger.error("Could not decode image bytes")
        return None
    return get_recognizer().get_embedding(image)
