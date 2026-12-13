"""
FaceTrack Pro - User Model
Stores user info and face embeddings.
"""

from datetime import datetime
from typing import TYPE_CHECKING

import numpy as np
from sqlalchemy import DateTime, Integer, LargeBinary, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.time_utils import utcnow
from app.db.database import Base

if TYPE_CHECKING:
    from app.models.attendance import Attendance

EMBEDDING_DIM = 512


class User(Base):
    """
    User model with face embedding.

    The embedding is stored as binary (float32 numpy array, L2-normalised), or NULL
    after the user is archived and biometric data is erased.
    ``is_active=False`` means "pending approval" or "disabled": such users cannot check in.
    """

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    email: Mapped[str | None] = mapped_column(String(255), unique=True, nullable=True, index=True)
    employee_id: Mapped[str | None] = mapped_column(
        String(50), unique=True, nullable=True, index=True
    )

    # Face embedding (512-dim float32 = 2048 bytes)
    embedding: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)

    # Metadata
    is_active: Mapped[bool] = mapped_column(default=True)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    attendances: Mapped[list["Attendance"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )

    def set_embedding(self, embedding: np.ndarray) -> None:
        """Store numpy embedding as binary."""
        self.embedding = embedding.astype(np.float32).tobytes()

    def get_embedding(self) -> np.ndarray | None:
        """Load embedding from binary as numpy array."""
        return None if self.embedding is None else np.frombuffer(self.embedding, dtype=np.float32)

    def __repr__(self) -> str:
        return f"<User(id={self.id}, name='{self.name}')>"
