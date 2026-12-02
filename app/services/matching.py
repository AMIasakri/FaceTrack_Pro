"""
FaceTrack Pro - Face matching against stored embeddings.
"""

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.user import EMBEDDING_DIM, User


def find_best_match(
    db: Session,
    embedding: np.ndarray,
    threshold: float,
    only_active: bool = True,
) -> tuple[User | None, float]:
    """
    Compare an L2-normalised embedding with all stored users (vectorised).

    Returns:
        (matched user or None, best similarity found - even if below the threshold)
    """
    stmt = select(User)
    if only_active:
        stmt = stmt.where(User.is_active.is_(True))

    users: list[User] = []
    vectors: list[np.ndarray] = []
    for user in db.scalars(stmt):
        stored = user.get_embedding()
        if stored.shape[0] == EMBEDDING_DIM:  # skip rows from a different model
            users.append(user)
            vectors.append(stored)

    if not users:
        return None, 0.0

    similarities = np.vstack(vectors) @ embedding.astype(np.float32)
    best_index = int(np.argmax(similarities))
    best = float(similarities[best_index])
    return (users[best_index] if best >= threshold else None), best
