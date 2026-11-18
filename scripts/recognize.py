"""
FaceTrack Pro - Recognize Face
Recognize a face by comparing it against all users in the database.

Usage:
    python -m scripts.recognize --image path/to/photo.jpg
"""

import argparse
import sys

import cv2

from app.core.face_recognition import get_recognizer
from app.db.database import SessionLocal, init_db
from app.models.user import User


def recognize_face(image_path: str, threshold: float | None = None):
    """Recognize a face against all users in the database."""
    print(f"📷 Loading image: {image_path}")
    image = cv2.imread(image_path)
    if image is None:
        print(f"❌ Could not read image: {image_path}")
        sys.exit(1)

    print(f"✅ Image loaded: {image.shape}")

    # Extract embedding
    print("\n🧠 Extracting face embedding...")
    recognizer = get_recognizer()
    embedding = recognizer.get_embedding(image)

    if embedding is None:
        print("❌ No face detected in image")
        sys.exit(1)

    print(f"✅ Embedding extracted: {embedding.shape}")

    # Load all users from database
    print("\n💾 Loading users from database...")
    init_db()
    db = SessionLocal()

    try:
        users = db.query(User).filter(User.is_active == True).all()  # noqa: E712
        print(f"✅ Found {len(users)} active user(s) in database")

        if len(users) == 0:
            print("⚠️  No users in database. Register someone first.")
            return

        # Compare against all users
        print("\n🔍 Comparing against all users...")
        best_match = None
        best_similarity = -1.0
        all_similarities = []

        for user in users:
            user_embedding = user.get_embedding()
            similarity = recognizer.compare_faces(embedding, user_embedding)
            all_similarities.append((user.name, similarity))

            if similarity > best_similarity:
                best_similarity = similarity
                best_match = user

        # Sort by similarity (descending)
        all_similarities.sort(key=lambda x: x[1], reverse=True)

        print("\n📊 Similarity scores:")
        for name, sim in all_similarities:
            bar = "█" * int(sim * 20)
            print(f"  {name:20s} {sim:.4f}  {bar}")

        # Check threshold
        final_threshold = threshold if threshold is not None else recognizer.threshold

        print(f"\n🎯 Threshold: {final_threshold}")
        print(f"🎯 Best match: {best_match.name} (similarity: {best_similarity:.4f})")

        if best_similarity >= final_threshold:
            print(f"\n✅ RECOGNIZED: {best_match.name}")
            print(f"   User ID: {best_match.id}")
            if best_match.email:
                print(f"   Email: {best_match.email}")
            if best_match.employee_id:
                print(f"   Employee ID: {best_match.employee_id}")
        else:
            print(f"\n❌ UNKNOWN: Similarity too low ({best_similarity:.4f} < {final_threshold})")
            print(f"   Closest match: {best_match.name}")

    except Exception as e:
        print(f"❌ Database error: {e}")
        sys.exit(1)
    finally:
        db.close()


def main():
    parser = argparse.ArgumentParser(description="Recognize a face against database")
    parser.add_argument("--image", required=True, help="Path to face image")
    parser.add_argument(
        "--threshold", type=float, help="Custom similarity threshold (default: from config)"
    )

    args = parser.parse_args()

    recognize_face(
        image_path=args.image,
        threshold=args.threshold,
    )


if __name__ == "__main__":
    main()
