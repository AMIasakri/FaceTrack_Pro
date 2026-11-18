"""
FaceTrack Pro - Liveness Camera Test
Real-time liveness detection with visual checklist.

Usage:
    python -m scripts.liveness_camera

Controls:
    Q / ESC : Quit
    R       : Reset liveness state
"""

import math
import sys
import time

import cv2
import mediapipe as mp

from app.core.liveness import LivenessDetector

mp_face_mesh = mp.solutions.face_mesh
mp_drawing = mp.solutions.drawing_utils
mp_styles = mp.solutions.drawing_styles


def draw_checklist(frame, result, frame_count):
    """Draw a visual checklist on the right side of the frame."""
    h, w = frame.shape[:2]

    # === Checklist panel (right side) ===
    panel_x = w - 320
    panel_y = 10
    panel_w = 310
    panel_h = 240

    # Semi-transparent background
    overlay = frame.copy()
    cv2.rectangle(overlay, (panel_x, panel_y), (panel_x + panel_w, panel_y + panel_h), (0, 0, 0), -1)
    cv2.addWeighted(overlay, 0.6, frame, 0.4, 0, frame)

    # Title
    cv2.putText(
        frame,
        "LIVENESS CHECKLIST",
        (panel_x + 10, panel_y + 25),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.6,
        (255, 255, 255),
        2,
    )
    cv2.line(frame, (panel_x + 10, panel_y + 35), (panel_x + panel_w - 10, panel_y + 35), (255, 255, 255), 1)

    # === Checklist items ===
    items = [
        ("1. Blink your eyes", result.get("blink_detected", False)),
        ("2. Move your head", result.get("head_movement_detected", False)),
        ("3. Good texture", result.get("texture_detected", False)),
    ]

    for i, (text, passed) in enumerate(items):
        y = panel_y + 65 + (i * 35)

        # Checkbox
        box_x = panel_x + 15
        box_size = 20

        if passed:
            # Green checkmark
            cv2.rectangle(frame, (box_x, y - 15), (box_x + box_size, y + 5), (0, 255, 0), 2)
            cv2.line(frame, (box_x + 3, y - 5), (box_x + 8, y), (0, 255, 0), 2)
            cv2.line(frame, (box_x + 8, y), (box_x + 17, y - 12), (0, 255, 0), 2)
            text_color = (0, 255, 0)
        else:
            # Empty checkbox
            cv2.rectangle(frame, (box_x, y - 15), (box_x + box_size, y + 5), (200, 200, 200), 2)
            text_color = (200, 200, 200)

        cv2.putText(
            frame,
            text,
            (box_x + 30, y),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.5,
            text_color,
            1,
        )

    # === Overall status (bottom of panel) ===
    status_y = panel_y + panel_h - 15
    if result.get("is_live"):
        cv2.putText(
            frame,
            "✅ LIVE PERSON DETECTED",
            (panel_x + 10, status_y),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.6,
            (0, 255, 0),
            2,
        )
    else:
        cv2.putText(
            frame,
            "⏳ CHECKING...",
            (panel_x + 10, status_y),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.6,
            (0, 165, 255),
            2,
        )


def main():
    print("=" * 60)
    print("FaceTrack Pro - Liveness Camera Test")
    print("=" * 60)
    print("\n📷 Opening webcam...")

    cap = cv2.VideoCapture(0)

    if not cap.isOpened():
        print("❌ Could not open webcam")
        print("   Make sure no other app is using the camera.")
        sys.exit(1)

    print("✅ Webcam opened")

    print("\n🧠 Initializing LivenessDetector...")
    detector = LivenessDetector()
    print("✅ Detector ready")

    print("\n" + "=" * 60)
    print("Controls:")
    print("  Q / ESC : Quit")
    print("  R       : Reset liveness state")
    print("=" * 60)
    print("\n💡 Follow the checklist on the right side of the screen.\n")

    frame_count = 0
    blink_guide_angle = 0
    verified_start_time = None

    try:
        while True:
            ret, frame = cap.read()
            if not ret:
                print("⚠️  Could not read frame")
                break

            frame_count += 1
            frame = cv2.flip(frame, 1)

            # Process frame
            result = detector.process_frame(frame)

            # === Log every 10 frames ===
            if frame_count % 10 == 0:
                if result.get("face_detected"):
                    print(
                        f"[Frame {frame_count}] "
                        f"EAR={result.get('ear_avg', 0):.3f} | "
                        f"Blink={'YES' if result.get('blink_detected') else 'no'} | "
                        f"Head={'YES' if result.get('head_movement_detected') else 'no'} | "
                        f"Texture={'YES' if result.get('texture_detected') else 'no'} | "
                        f"LIVE={'✅' if result.get('is_live') else '❌'}"
                    )

            # === Draw face mesh (full tesselation) ===
            rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            mesh_results = detector.face_mesh.process(rgb_frame)

            if mesh_results.multi_face_landmarks:
                for face_landmarks in mesh_results.multi_face_landmarks:
                    # Full mesh (tesselation)
                    mp_drawing.draw_landmarks(
                        image=frame,
                        landmark_list=face_landmarks,
                        connections=mp_face_mesh.FACEMESH_TESSELATION,
                        landmark_drawing_spec=None,
                        connection_drawing_spec=mp_styles.get_default_face_mesh_tesselation_style(),
                    )
                    # Contours (outline, eyes, lips)
                    mp_drawing.draw_landmarks(
                        image=frame,
                        landmark_list=face_landmarks,
                        connections=mp_face_mesh.FACEMESH_CONTOURS,
                        landmark_drawing_spec=None,
                        connection_drawing_spec=mp_styles.get_default_face_mesh_contours_style(),
                    )

            # === Blink guide (animated circle in center) ===
            h, w = frame.shape[:2]
            center_x, center_y = w // 2, h // 2

            pulse = int(abs(math.sin(blink_guide_angle)) * 15) + 50
            blink_guide_angle += 0.1

            guide_color = (0, 255, 0) if result.get("blink_detected") else (0, 0, 255)

            cv2.circle(frame, (center_x, center_y), pulse, guide_color, 2)
            cv2.circle(frame, (center_x, center_y), 5, guide_color, -1)

            if not result.get("blink_detected"):
                cv2.putText(
                    frame,
                    "BLINK NOW",
                    (center_x - 60, center_y + pulse + 25),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.7,
                    (0, 0, 255),
                    2,
                )
            else:
                cv2.putText(
                    frame,
                    "BLINK ✓",
                    (center_x - 50, center_y + pulse + 25),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.7,
                    (0, 255, 0),
                    2,
                )

            # === Draw checklist ===
            draw_checklist(frame, result, frame_count)

            # === Top-left status ===
            status_text = "LIVE" if result.get("is_live") else "CHECKING"
            status_color = (0, 255, 0) if result.get("is_live") else (0, 0, 255)
            cv2.putText(
                frame,
                f"Status: {status_text}",
                (10, 30),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.8,
                status_color,
                2,
            )

            # === Verification overlay ===
            if result.get("all_passed"):
                if verified_start_time is None:
                    verified_start_time = time.time()

                # Big verification message
                cv2.putText(
                    frame,
                    "✅ VERIFIED!",
                    (center_x - 180, center_y - 50),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    2.0,
                    (0, 255, 0),
                    4,
                )
                cv2.putText(
                    frame,
                    "You are verified!",
                    (center_x - 130, center_y + 30),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.9,
                    (0, 255, 0),
                    2,
                )

                # Countdown
                elapsed = time.time() - verified_start_time
                remaining = max(0, 3 - int(elapsed))
                cv2.putText(
                    frame,
                    f"Closing in {remaining}s...",
                    (center_x - 100, center_y + 80),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.6,
                    (255, 255, 255),
                    1,
                )

                # Auto-close after 3 seconds
                if elapsed >= 3:
                    print("\n🎉 VERIFIED! All checks passed.")
                    print("Closing camera...")
                    break

            # Show
            cv2.imshow("FaceTrack Pro - Liveness Test", frame)

            # Handle keys
            key = cv2.waitKey(1) & 0xFF
            if key == ord("q") or key == 27:
                print("\n👋 Quitting...")
                break
            elif key == ord("r"):
                detector.reset()
                verified_start_time = None
                print("🔄 Liveness state reset")

    except KeyboardInterrupt:
        print("\n👋 Interrupted by user")

    finally:
        cap.release()
        cv2.destroyAllWindows()
        detector.close()
        print("✅ Camera released, resources cleaned up")


if __name__ == "__main__":
    main()