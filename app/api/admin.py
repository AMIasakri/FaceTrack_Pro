"""
FaceTrack Pro - Admin API
Stats and management endpoints.
"""

from datetime import datetime, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.models.attendance import Attendance
from app.models.user import User

router = APIRouter(prefix="/api/v1/admin", tags=["admin"])


@router.get("/stats")
def get_stats(db: Session = Depends(get_db)):
    """Get dashboard statistics."""
    total_users = db.query(User).filter(User.is_active == True).count()  # noqa: E712

    today_start = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    today_attendance = (
        db.query(Attendance).filter(Attendance.timestamp >= today_start).count()
    )

    week_start = datetime.now() - timedelta(days=7)
    week_attendance = (
        db.query(Attendance).filter(Attendance.timestamp >= week_start).count()
    )

    return {
        "total_users": total_users,
        "today_attendance": today_attendance,
        "week_attendance": week_attendance,
    }


@router.get("/users")
def list_users(db: Session = Depends(get_db)):
    """List all users."""
    users = db.query(User).order_by(User.id.desc()).all()
    return {
        "count": len(users),
        "users": [
            {
                "id": u.id,
                "name": u.name,
                "email": u.email,
                "employee_id": u.employee_id,
                "is_active": u.is_active,
                "created_at": u.created_at.isoformat() if u.created_at else None,
            }
            for u in users
        ],
    }