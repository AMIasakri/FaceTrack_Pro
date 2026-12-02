"""
FaceTrack Pro - Attendance Model
Records user attendance (check-in/check-out).
"""

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.time_utils import utcnow
from app.db.database import Base
from app.models.user import User


class Attendance(Base):
    """Attendance record for a user."""

    __tablename__ = "attendance"
    __table_args__ = (Index("ix_attendance_user_ts", "user_id", "timestamp"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    timestamp: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    check_type: Mapped[str] = mapped_column(String(20), default="check_in")
    similarity: Mapped[float] = mapped_column(default=0.0)
    notes: Mapped[str | None] = mapped_column(String(255), nullable=True)

    user: Mapped[User] = relationship(back_populates="attendances")

    def __repr__(self) -> str:
        return f"<Attendance(id={self.id}, user_id={self.user_id}, type='{self.check_type}')>"
