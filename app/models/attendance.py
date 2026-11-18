"""
FaceTrack Pro - Attendance Model
Records user attendance (check-in/check-out).
"""

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base


class Attendance(Base):
    """Attendance record for a user."""

    __tablename__ = "attendance"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id"), nullable=False, index=True
    )
    timestamp: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), index=True
    )
    check_type: Mapped[str] = mapped_column(
        String(20), default="check_in"
    )  # check_in / check_out
    similarity: Mapped[float] = mapped_column(default=0.0)
    notes: Mapped[str | None] = mapped_column(String(255), nullable=True)

    # Relationship
    user: Mapped["User"] = relationship("User", backref="attendances")

    def __repr__(self) -> str:
        return f"<Attendance(id={self.id}, user_id={self.user_id}, type='{self.check_type}')>"