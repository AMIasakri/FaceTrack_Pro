"""
FaceTrack Pro - Recognition WebSocket
Real-time liveness + face recognition via WebSocket.
"""

import base64
import json

import cv2
import numpy as np
from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.core.face_recognition import get_recognizer
from app.core.liveness import get_liveness_detector
from app.db.database import SessionLocal
from app.models.user import User

router = APIRouter()


@router.websocket("/ws/recognize")
async def recognize_websocket(websocket: WebSocket):
    """
    WebSocket endpoint for liveness + recognition.

    Client sends: {"frame": "data:image/jpeg;base64,..."}
    Server responds: {
        "face_detected": bool,
        "all_passed": bool,
        "blink_detected": bool,
        "head_movement_detected": bool,
        "texture_detected": bool,
        "recognized": bool,
        "user": {"id": int, "name": str, "email": str, "employee_id": str} | None,
        "similarity": float,
        "landmarks": list,
        "connections": list,
    }
    """
    await websocket.accept()
    detector = get_liveness_detector()
    detector.reset()

    recognizer = get_recognizer()
    db = SessionLocal()

    # Precompute connections
    import mediapipe as mp

    mp_face_mesh = mp.solutions.face_mesh
    connections = [[int(a), int(b)] for a, b in mp_face_mesh.FACEMESH_TESSELATION]

    recognition_done = False
    recognized_user = None
    best_similarity = 0.0

    try:
        while True:
            data = await websocket.receive_text()
            message = json.loads(data)

            frame_data = message.get("frame")
            if not frame_data:
                continue

            if "," in frame_data:
                frame_data = frame_data.split(",")[1]

            img_bytes = base64.b64decode(frame_data)
            np_arr = np.frombuffer(img_bytes, np.uint8)
            frame = cv2.imdecode(np_arr, cv2.IMREAD_COLOR)

            if frame is None:
                await websocket.send_json({"error": "Invalid frame"})
                continue

            # Liveness
            result = detector.process_frame(frame)

            # Landmarks
            landmarks = []
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            mesh_results = detector.face_mesh.process(rgb)
            if mesh_results.multi_face_landmarks:
                for face_landmarks in mesh_results.multi_face_landmarks:
                    for lm in face_landmarks.landmark:
                        landmarks.append([lm.x, lm.y])

            # Recognition (only once, when liveness passes)
            if result.get("all_passed") and not recognition_done:
                recognition_done = True
                print("✅ Liveness passed! Recognizing face...")

                embedding = recognizer.get_embedding(frame)
                if embedding is not None:
                    users = db.query(User).filter(User.is_active == True).all()  # noqa: E712
                    for user in users:
                        user_emb = user.get_embedding()
                        sim = recognizer.compare_faces(embedding, user_emb)
                        if sim > best_similarity:
                            best_similarity = sim
                            if sim >= recognizer.threshold:
                                recognized_user = user

                if recognized_user:
                    print(f"🎉 RECOGNIZED: {recognized_user.name} ({best_similarity:.4f})")
                else:
                    print(f"❌ UNKNOWN FACE (best: {best_similarity:.4f})")

            response = {
                "face_detected": result.get("face_detected", False),
                "all_passed": result.get("all_passed", False),
                "blink_detected": result.get("blink_detected", False),
                "head_movement_detected": result.get("head_movement_detected", False),
                "texture_detected": result.get("texture_detected", False),
                "landmarks": landmarks,
                "connections": connections,
                "recognition_done": recognition_done,
                "recognized": recognized_user is not None,
                "similarity": float(best_similarity),
                "user": (
                    {
                        "id": recognized_user.id,
                        "name": recognized_user.name,
                        "email": recognized_user.email,
                        "employee_id": recognized_user.employee_id,
                    }
                    if recognized_user
                    else None
                ),
            }
            await websocket.send_json(response)

    except WebSocketDisconnect:
        print("🔌 Recognize WebSocket disconnected")
    except Exception as e:
        print(f"❌ WebSocket error: {e}")
    finally:
        detector.reset()
        db.close()
