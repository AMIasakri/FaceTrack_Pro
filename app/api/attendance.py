"""
FaceTrack Pro - Attendance API
Records and lists attendance.
"""

from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.models.attendance import Attendance
from app.models.user import User

router = APIRouter(prefix="/api/v1", tags=["attendance"])


class CheckInRequest(BaseModel):
    user_id: int
    similarity: float = 0.0
    check_type: str = "check_in"  # check_in / check_out


@router.post("/attendance/check")
def record_attendance(
    request: CheckInRequest,
    db: Session = Depends(get_db),
):
    """Record a check-in or check-out."""
    user = db.query(User).filter(User.id == request.user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    # Prevent duplicate check-in within 5 minutes
    five_min_ago = datetime.now() - timedelta(minutes=5)
    recent = (
        db.query(Attendance)
        .filter(
            Attendance.user_id == request.user_id,
            Attendance.check_type == request.check_type,
            Attendance.timestamp >= five_min_ago,
        )
        .first()
    )
    if recent:
        return {
            "success": False,
            "message": "Already checked in within 5 minutes",
            "attendance_id": recent.id,
        }

    record = Attendance(
        user_id=request.user_id,
        check_type=request.check_type,
        similarity=request.similarity,
    )
    db.add(record)
    db.commit()
    db.refresh(record)

    return {
        "success": True,
        "message": f"{request.check_type.replace('_', ' ').title()} recorded for {user.name}",
        "attendance": {
            "id": record.id,
            "user_id": record.user_id,
            "user_name": user.name,
            "timestamp": record.timestamp.isoformat(),
            "check_type": record.check_type,
            "similarity": record.similarity,
        },
    }


@router.get("/attendance")
def list_attendance(
    limit: int = 100,
    db: Session = Depends(get_db),
):
    """List recent attendance records."""
    records = (
        db.query(Attendance)
        .order_by(Attendance.timestamp.desc())
        .limit(limit)
        .all()
    )

    result = []
    for r in records:
        user = db.query(User).filter(User.id == r.user_id).first()
        result.append(
            {
                "id": r.id,
                "user_id": r.user_id,
                "user_name": user.name if user else "Unknown",
                "timestamp": r.timestamp.isoformat(),
                "check_type": r.check_type,
                "similarity": r.similarity,
            }
        )

    return {"count": len(result), "records": result}