"""
FaceTrack Pro - Signup API
Handles user registration with face embedding.
"""

import base64
from io import BytesIO

import numpy as np
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from PIL import Image
from sqlalchemy.orm import Session

from app.core.face_recognition import get_recognizer
from app.db.database import get_db
from app.models.user import User

router = APIRouter(prefix="/api/v1", tags=["signup"])


@router.post("/signup")
async def signup(
    name: str = Form(...),
    email: str | None = Form(None),
    employee_id: str | None = Form(None),
    image: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    """
    Register a new user with face embedding.

    Args:
        name: User's full name
        email: Optional email
        employee_id: Optional employee ID
        image: Face image (multipart/form-data)

    Returns:
        User info + success message
    """
    # Read image
    contents = await image.read()
    nparr = np.frombuffer(contents, np.uint8)

    import cv2

    img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)

    if img is None:
        raise HTTPException(status_code=400, detail="Invalid image")

    # Extract embedding
    recognizer = get_recognizer()
    embedding = recognizer.get_embedding(img)

    if embedding is None:
        raise HTTPException(status_code=400, detail="No face detected in image")

    # Check if user exists
    existing = db.query(User).filter(User.name == name).first()
    if existing:
        existing.set_embedding(embedding)
        if email:
            existing.email = email
        if employee_id:
            existing.employee_id = employee_id
        db.commit()
        db.refresh(existing)
        return {
            "success": True,
            "message": f"User '{name}' updated",
            "user": {
                "id": existing.id,
                "name": existing.name,
                "email": existing.email,
                "employee_id": existing.employee_id,
            },
        }

    # Create new user
    user = User(name=name, email=email, employee_id=employee_id)
    user.set_embedding(embedding)
    db.add(user)
    db.commit()
    db.refresh(user)

    return {
        "success": True,
        "message": f"User '{name}' registered successfully",
        "user": {
            "id": user.id,
            "name": user.name,
            "email": user.email,
            "employee_id": user.employee_id,
        },
    }