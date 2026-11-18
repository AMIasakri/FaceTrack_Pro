"""
FaceTrack Pro - Liveness WebSocket
Real-time liveness detection via WebSocket (uses same LivenessDetector as CLI).
"""

import base64
import json

import cv2
import mediapipe as mp
import numpy as np
from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.core.liveness import get_liveness_detector

router = APIRouter()

# MediaPipe drawing utilities (for landmarks/connections)
mp_face_mesh = mp.solutions.face_mesh


@router.websocket("/ws/liveness")
async def liveness_websocket(websocket: WebSocket):
    """
    WebSocket endpoint for real-time liveness detection.

    Client sends: {"frame": "data:image/jpeg;base64,..."}
    Server responds: {
        "face_detected": bool,
        "is_live": bool,
        "all_passed": bool,
        "blink_detected": bool,
        "head_movement_detected": bool,
        "texture_detected": bool,
        "ear_avg": float,
        "texture_score": float,
        "landmarks": list,       # [[x, y], ...] normalized
        "connections": list,     # [[i, j], ...] index pairs
    }
    """
    await websocket.accept()
    detector = get_liveness_detector()
    detector.reset()

    # Precompute tesselation connections (list of index pairs) once
    connections = [
        [int(a), int(b)]
        for a, b in mp_face_mesh.FACEMESH_TESSELATION
    ]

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

            # Process with existing LivenessDetector (Python)
            result = detector.process_frame(frame)

            # Get face landmarks for drawing
            landmarks = []
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            mesh_results = detector.face_mesh.process(rgb)
            if mesh_results.multi_face_landmarks:
                for face_landmarks in mesh_results.multi_face_landmarks:
                    for lm in face_landmarks.landmark:
                        landmarks.append([lm.x, lm.y])

            response = {
                "face_detected": result.get("face_detected", False),
                "is_live": result.get("is_live", False),
                "all_passed": result.get("all_passed", False),
                "blink_detected": result.get("blink_detected", False),
                "head_movement_detected": result.get("head_movement_detected", False),
                "texture_detected": result.get("texture_detected", False),
                "ear_avg": result.get("ear_avg", 0.0),
                "texture_score": result.get("texture_score", 0.0),
                "landmarks": landmarks,
                "connections": connections,
            }
            await websocket.send_json(response)

    except WebSocketDisconnect:
        print("🔌 WebSocket disconnected")
    except Exception as e:
        print(f"❌ WebSocket error: {e}")
    finally:
        detector.reset()