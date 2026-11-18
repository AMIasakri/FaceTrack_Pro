"""
FaceTrack Pro - Liveness Signup
Register a new user with liveness verification.

Flow:
1. Open webcam
2. User completes liveness checklist (blink, head, texture)
3. After liveness passed → prompt for name/email
4. Save user + embedding to database

Usage:
    python -m scripts.liveness_signup
"""

import sys
import time

import cv2
import mediapipe as mp

from app.core.face_recognition import get_recognizer
from app.core.liveness import LivenessDetector
from app.db.database import SessionLocal, init_db
from app.models.user import User

mp_face_mesh = mp.solutions.face_mesh
mp_drawing = mp.solutions.drawing_utils
mp_styles = mp.solutions.drawing_styles


def draw_checklist(frame, result):
    """Draw liveness checklist on frame."""
    h, w = frame.shape[:2]

    # Panel
    panel_x = w - 220
    panel_y = 10
    panel_w = 210
    panel_h = 160

    overlay = frame.copy()
    cv2.rectangle(
        overlay, (panel_x, panel_y), (panel_x + panel_w, panel_y + panel_h), (0, 0, 0), -1
    )
    cv2.addWeighted(overlay, 0.6, frame, 0.4, 0, frame)

    cv2.putText(
        frame,
        "LIVENESS",
        (panel_x + 10, panel_y + 25),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.6,
        (255, 255, 255),
        2,
    )
    cv2.line(
        frame,
        (panel_x + 10, panel_y + 35),
        (panel_x + panel_w - 10, panel_y + 35),
        (255, 255, 255),
        1,
    )

    items = [
        ("Blink", result.get("blink_detected", False)),
        ("Head Move", result.get("head_movement_detected", False)),
        ("Texture", result.get("texture_detected", False)),
    ]

    for i, (label, passed) in enumerate(items):
        y = panel_y + 65 + (i * 30)
        color = (0, 255, 0) if passed else (150, 150, 150)
        mark = "✓" if passed else "○"
        cv2.putText(
            frame, f"{mark} {label}", (panel_x + 15, y), cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 1
        )


def main():
    print("=" * 60)
    print("FaceTrack Pro - Liveness Signup")
    print("=" * 60)

    # Init
    print("\n💾 Initializing database...")
    init_db()
    db = SessionLocal()

    print("🧠 Initializing FaceRecognizer...")
    recognizer = get_recognizer()

    print("🧠 Initializing LivenessDetector...")
    liveness = LivenessDetector()

    # Open webcam
    print("\n📷 Opening webcam...")
    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        print("❌ Could not open webcam")
        sys.exit(1)

    print("✅ Ready!")
    print("\n" + "=" * 60)
    print("Controls:")
    print("  Q / ESC : Quit")
    print("  R       : Reset liveness")
    print("=" * 60)
    print("\n💡 Complete the liveness checklist, then we'll ask for your info.\n")

    frame_count = 0
    liveness_passed = False
    passed_time = None
    captured_frame = None

    try:
        while True:
            ret, frame = cap.read()
            if not ret:
                break

            frame_count += 1
            frame = cv2.flip(frame, 1)

            # Process liveness
            result = liveness.process_frame(frame)

            # Log
            if frame_count % 10 == 0:
                print(
                    f"[Frame {frame_count}] "
                    f"Blink={'✓' if result.get('blink_detected') else '○'} | "
                    f"Head={'✓' if result.get('head_movement_detected') else '○'} | "
                    f"Texture={'✓' if result.get('texture_detected') else '○'} | "
                    f"LIVE={'✅' if result.get('is_live') else '❌'}"
                )

            # Draw face mesh
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            mesh_results = liveness.face_mesh.process(rgb)
            if mesh_results.multi_face_landmarks:
                for face_landmarks in mesh_results.multi_face_landmarks:
                    mp_drawing.draw_landmarks(
                        image=frame,
                        landmark_list=face_landmarks,
                        connections=mp_face_mesh.FACEMESH_TESSELATION,
                        landmark_drawing_spec=None,
                        connection_drawing_spec=mp_styles.get_default_face_mesh_tesselation_style(),
                    )
                    mp_drawing.draw_landmarks(
                        image=frame,
                        landmark_list=face_landmarks,
                        connections=mp_face_mesh.FACEMESH_CONTOURS,
                        landmark_drawing_spec=None,
                        connection_drawing_spec=mp_styles.get_default_face_mesh_contours_style(),
                    )

            # Draw checklist
            draw_checklist(frame, result)

            # Status
            h, w = frame.shape[:2]
            status_color = (0, 255, 0) if result.get("is_live") else (0, 0, 255)
            status_text = "LIVE ✓" if result.get("is_live") else "CHECKING..."
            cv2.putText(
                frame,
                f"Status: {status_text}",
                (10, 30),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.7,
                status_color,
                2,
            )

            # === Liveness passed → capture and prompt ===
            if result.get("is_live"):
                if passed_time is None:
                    passed_time = time.time()
                    captured_frame = frame.copy()
                    print("\n✅ Liveness passed! Capturing frame...")

                elapsed = time.time() - passed_time
                remaining = max(0, 3 - int(elapsed))

                cv2.putText(
                    frame,
                    "✅ LIVENESS PASSED!",
                    (w // 2 - 200, h // 2 - 60),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    1.2,
                    (0, 255, 0),
                    3,
                )
                cv2.putText(
                    frame,
                    f"Capturing in {remaining}s...",
                    (w // 2 - 130, h // 2 + 20),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.8,
                    (0, 255, 0),
                    2,
                )

                if elapsed >= 3:
                    liveness_passed = True
                    break

            cv2.imshow("FaceTrack Pro - Signup", frame)

            key = cv2.waitKey(1) & 0xFF
            if key == ord("q") or key == 27:
                break
            elif key == ord("r"):
                liveness.reset()
                passed_time = None
                print("🔄 Reset")

    except KeyboardInterrupt:
        print("\n👋 Interrupted")

    finally:
        cap.release()
        cv2.destroyAllWindows()
        liveness.close()

    # === After webcam closed ===
    if not liveness_passed or captured_frame is None:
        print("\n❌ Signup cancelled (liveness not passed)")
        db.close()
        return

    # Prompt for user info
    print("\n" + "=" * 60)
    print("📝 Please enter user information:")
    print("=" * 60)

    name = input("Name: ").strip()
    if not name:
        print("❌ Name is required")
        db.close()
        return

    email = input("Email (optional): ").strip() or None
    employee_id = input("Employee ID (optional): ").strip() or None

    # Extract embedding
    print("\n🧠 Extracting face embedding...")
    embedding = recognizer.get_embedding(captured_frame)
    if embedding is None:
        print("❌ No face detected in captured frame")
        db.close()
        return

    # Check if user exists
    existing = db.query(User).filter(User.name == name).first()
    if existing:
        print(f"\n⚠️  User '{name}' already exists (id={existing.id})")
        response = input("Update embedding? (y/n): ")
        if response.lower() != "y":
            print("❌ Cancelled")
            db.close()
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
        print("\n✅ SIGNUP COMPLETE!")
        print(f"   User: {user.name}")
        print(f"   ID: {user.id}")
        if user.email:
            print(f"   Email: {user.email}")
        if user.employee_id:
            print(f"   Employee ID: {user.employee_id}")

    db.close()
    print("\n🎉 Done!")


if __name__ == "__main__":
    main()
