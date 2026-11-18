"""
FaceTrack Pro - Register Face
Register a new user with their face embedding.

Usage:
    python -m scripts.register_face --name "Amir" --image path/to/photo.jpg
"""

import argparse
import sys

import cv2

from app.core.face_recognition import get_recognizer
from app.db.database import SessionLocal, init_db
from app.models.user import User


def register_user(
    name: str, image_path: str, email: str | None = None, employee_id: str | None = None
):
    """Register a new user with face embedding."""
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

    # Save to database
    print("\n💾 Saving to database...")
    init_db()
    db = SessionLocal()

    try:
        existing = db.query(User).filter(User.name == name).first()
        if existing:
            print(f"⚠️  User '{name}' already exists (id={existing.id})")
            response = input("Update embedding? (y/n): ")
            if response.lower() != "y":
                print("❌ Cancelled")
                return
            existing.set_embedding(embedding)
            if email:
                existing.email = email
            if employee_id:
                existing.employee_id = employee_id
            db.commit()
            print(f"✅ Updated user: {name}")
        else:
            user = User(name=name, email=email, employee_id=employee_id)
            user.set_embedding(embedding)
            db.add(user)
            db.commit()
            db.refresh(user)
            print(f"✅ Registered new user: {name} (id={user.id})")

    except Exception as e:
        db.rollback()
        print(f"❌ Database error: {e}")
        sys.exit(1)
    finally:
        db.close()


def main():
    parser = argparse.ArgumentParser(description="Register a user with face embedding")
    parser.add_argument("--name", required=True, help="User's full name")
    parser.add_argument("--image", required=True, help="Path to face image")
    parser.add_argument("--email", help="User's email (optional)")
    parser.add_argument("--employee-id", help="Employee ID (optional)")

    args = parser.parse_args()

    register_user(
        name=args.name,
        image_path=args.image,
        email=args.email,
        employee_id=args.employee_id,
    )


if __name__ == "__main__":
    main()
