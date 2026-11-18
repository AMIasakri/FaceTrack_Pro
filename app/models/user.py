"""
FaceTrack Pro - User Model
Stores user info and face embeddings.
"""

from datetime import datetime

import numpy as np
from sqlalchemy import DateTime, Integer, LargeBinary, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base


class User(Base):
    """
    User model with face embedding.

    The embedding is stored as binary (float32 numpy array).
    """

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    email: Mapped[str | None] = mapped_column(String(255), unique=True, nullable=True, index=True)
    employee_id: Mapped[str | None] = mapped_column(
        String(50), unique=True, nullable=True, index=True
    )

    # Face embedding (512-dim float32 = 2048 bytes)
    embedding: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)

    # Metadata
    is_active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now()
    )

    def set_embedding(self, embedding: np.ndarray) -> None:
        """Store numpy embedding as binary."""
        self.embedding = embedding.astype(np.float32).tobytes()

    def get_embedding(self) -> np.ndarray:
        """Load embedding from binary as numpy array."""
        return np.frombuffer(self.embedding, dtype=np.float32)

    def __repr__(self) -> str:
        return f"<User(id={self.id}, name='{self.name}')>"
