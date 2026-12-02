"""
FaceTrack Pro - Shared WebSocket liveness session.

One session = one connection = one LivenessDetector (MediaPipe) - never shared between
clients. CPU-heavy work runs in worker threads so the event loop stays responsive.

Protocol (server -> client, JSON):
  {"type": "hello", "connections": [[i, j], ...]}            once, after connect
  {"type": "state", "face_detected", "instruction", "challenge", "blink_detected",
   "head_movement_detected", "texture_detected", "texture_score", "landmarks", ...}
  {"type": "result", "status": ..., "message": ..., ...}     verdict of an attempt
  {"type": "error", "message": ...}
Client -> server: {"frame": "data:image/jpeg;base64,..."}
"""

import asyncio
import base64
import binascii
import json
import logging
from collections.abc import Awaitable, Callable
from urllib.parse import urlparse

import cv2
import numpy as np
from fastapi import WebSocket, WebSocketDisconnect

from app.config import settings
from app.core.face_recognition import get_recognizer
from app.core.liveness import LivenessDetector, create_liveness_detector

logger = logging.getLogger(__name__)

IDLE_TIMEOUT_SECONDS = 60
# status values after which the server closes the connection
TERMINAL = {"success", "duplicate", "passed", "already_registered", "pending", "error"}

# on_passed(embedding) -> result dict (must contain "status" and "message")
OnPassed = Callable[[np.ndarray], Awaitable[dict]]


def origin_allowed(websocket: WebSocket) -> bool:
    """Reject cross-site WebSocket connections (browsers always send Origin)."""
    origin = websocket.headers.get("origin")
    if not origin:
        return True  # non-browser client
    host = urlparse(origin).netloc
    return host == websocket.headers.get("host") or origin in settings.allowed_origins_list


def _decode_frame(data: str) -> np.ndarray | None:
    if "," in data:
        data = data.split(",", 1)[1]
    try:
        raw = base64.b64decode(data, validate=False)
    except (binascii.Error, ValueError):
        return None
    return cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)


def _analyze(detector: LivenessDetector, data: str) -> tuple[dict | None, np.ndarray | None]:
    frame = _decode_frame(data)
    if frame is None:
        return None, None
    return detector.process_frame(frame), frame


async def run_session(websocket: WebSocket, on_passed: OnPassed) -> None:
    """Drive a liveness session on an (un-accepted) WebSocket."""
    if not origin_allowed(websocket):
        await websocket.close(code=1008)
        return
    await websocket.accept()

    detector: LivenessDetector | None = None
    try:
        detector = await asyncio.to_thread(create_liveness_detector, "random")
        await websocket.send_json({"type": "hello", "connections": detector.contour_connections()})
        recognizer = get_recognizer()
        threshold = recognizer.threshold
        anchor: np.ndarray | None = None  # identity seen at the start of the attempt
        attempts = 0

        while True:
            try:
                text = await asyncio.wait_for(websocket.receive_text(), IDLE_TIMEOUT_SECONDS)
            except TimeoutError:
                await websocket.close(code=1000)
                return
            if len(text) > settings.MAX_FRAME_BYTES * 1.4:
                await websocket.send_json({"type": "error", "message": "Frame too large"})
                continue
            try:
                frame_data = json.loads(text).get("frame")
            except (json.JSONDecodeError, AttributeError):
                continue
            if not isinstance(frame_data, str):
                continue

            state, frame = await asyncio.to_thread(_analyze, detector, frame_data)
            if state is None or frame is None:
                await websocket.send_json({"type": "error", "message": "Invalid frame"})
                continue

            if state["restarted"]:
                anchor = None
            if state["face_detected"] and anchor is None and not state["all_passed"]:
                anchor, _ = await asyncio.to_thread(recognizer.get_single_face_embedding, frame)

            await websocket.send_json({"type": "state", **state})
            if not state["all_passed"]:
                continue

            # --- all challenges passed: verify identity continuity, then hand over ---
            result = await _verdict(recognizer, frame, anchor, threshold, on_passed)
            attempts += 1
            await websocket.send_json({"type": "result", **result})
            if result["status"] in TERMINAL or attempts >= settings.MAX_ATTEMPTS_PER_CONNECTION:
                await websocket.close(code=1000)
                return
            detector.reset()
            anchor = None

    except WebSocketDisconnect:
        logger.debug("WebSocket disconnected")
    except Exception:
        logger.exception("WebSocket session failed")
        try:
            await websocket.send_json({"type": "error", "message": "Internal error"})
            await websocket.close(code=1011)
        except Exception:  # connection already gone
            logger.debug("Could not notify client about the error")
    finally:
        if detector is not None:
            detector.close()


async def _verdict(recognizer, frame, anchor, threshold, on_passed) -> dict:
    embedding, faces = await asyncio.to_thread(recognizer.get_single_face_embedding, frame)
    if embedding is None:
        message = "Multiple faces in view" if faces > 1 else "No face detected"
        return {"status": "retry", "message": message}
    if anchor is not None and recognizer.compare_faces(anchor, embedding) < threshold:
        return {"status": "retry", "message": "The person changed during verification"}
    result: dict = await on_passed(embedding)
    return result
