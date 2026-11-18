"""
Test FaceRecognizer with a real image.
"""

import sys
from pathlib import Path

import cv2

from app.core.face_recognition import get_recognizer


def main():
    if len(sys.argv) < 2:
        print("Usage: python scripts/test_face_recognition.py <image_path>")
        sys.exit(1)

    image_path = Path(sys.argv[1])
    if not image_path.exists():
        print(f"❌ Image not found: {image_path}")
        sys.exit(1)

    print(f"📷 Loading image: {image_path}")
    image = cv2.imread(str(image_path))
    if image is None:
        print(f"❌ Could not read image: {image_path}")
        sys.exit(1)

    print(f"✅ Image loaded: {image.shape}")

    print("\n🧠 Initializing FaceRecognizer...")
    recognizer = get_recognizer()

    print("\n🔍 Detecting faces...")
    faces = recognizer.detect_faces(image)
    print(f"✅ Detected {len(faces)} face(s)")

    if len(faces) == 0:
        print("⚠️  No faces detected. Try a clearer image.")
        return

    for i, face in enumerate(faces):
        x1, y1, x2, y2 = face.bbox.astype(int)
        print(f"\n  Face {i + 1}:")
        print(f"    BBox: ({x1}, {y1}) -> ({x2}, {y2})")
        print(f"    Detection score: {face.det_score:.4f}")
        print(f"    Embedding shape: {face.embedding.shape}")

    print("\n📊 Extracting embedding from largest face...")
    embedding = recognizer.get_embedding(image)
    if embedding is not None:
        print(f"✅ Embedding shape: {embedding.shape}")
        print(f"   L2 norm: {float((embedding ** 2).sum() ** 0.5):.4f}")

    print("\n🎉 Test complete!")


if __name__ == "__main__":
    main()
