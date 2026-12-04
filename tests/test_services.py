"""Unit tests for services and helpers."""

import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

import pytest

from app.config import settings
from app.core.time_utils import local_day_bounds, to_iso, utcnow
from app.db.database import SessionLocal
from app.models.attendance import Attendance
from app.models.user import User
from app.services.attendance import record_attendance
from app.services.enrollment import EnrollmentStore
from app.services.matching import find_best_match
from tests.conftest import make_embedding


def test_find_best_match_hit_and_miss(db, make_user):
    alice = make_user("Alice", 1)
    make_user("Bob", 2)
    user, sim = find_best_match(db, make_embedding(1), 0.5)
    assert user.id == alice.id and sim == pytest.approx(1.0, abs=1e-5)
    user, sim = find_best_match(db, make_embedding(99), 0.5)
    assert user is None and sim < 0.5


def test_find_best_match_active_filter(db, make_user):
    make_user("Pending", 1, active=False)
    assert find_best_match(db, make_embedding(1), 0.5, only_active=True)[0] is None
    assert find_best_match(db, make_embedding(1), 0.5, only_active=False)[0] is not None


def test_find_best_match_empty_db(db):
    assert find_best_match(db, make_embedding(1), 0.5) == (None, 0.0)


def test_record_attendance_cooldown(db, make_user):
    user = make_user()
    first, created = record_attendance(db, user, 0.9, "check_in")
    assert created
    again, created = record_attendance(db, user, 0.9, "check_in")
    assert not created and again.id == first.id
    # a different type is not a duplicate
    _, created = record_attendance(db, user, 0.9, "check_out")
    assert created


def test_record_attendance_after_cooldown(db, make_user):
    user = make_user()
    old = Attendance(
        user_id=user.id,
        check_type="check_in",
        timestamp=utcnow() - timedelta(minutes=settings.ATTENDANCE_COOLDOWN_MINUTES + 1),
    )
    db.add(old)
    db.commit()
    assert record_attendance(db, user, 0.8, "check_in")[1] is True


def test_record_attendance_rejects_bad_type(db, make_user):
    with pytest.raises(ValueError):
        record_attendance(db, make_user(), 0.9, "check_sideways")


def test_concurrent_attendance_requests_create_one_record(db, make_user):
    user = make_user()

    def attempt():
        with SessionLocal() as session:
            person = session.get(User, user.id)
            assert person is not None
            return record_attendance(session, person, 0.9, "check_in")[1]

    with ThreadPoolExecutor(max_workers=4) as pool:
        created = list(pool.map(lambda _: attempt(), range(4)))

    assert sum(created) == 1
    assert db.query(Attendance).count() == 1


def test_enrollment_store_ttl_and_capacity():
    store = EnrollmentStore(ttl_seconds=0.05)
    token = store.create(make_embedding(1))
    assert store.get(token) is not None
    time.sleep(0.08)
    assert store.get(token) is None
    token = EnrollmentStore(60).create(make_embedding(1))
    assert token and len(token) > 20


def test_enrollment_token_can_only_be_claimed_once():
    store = EnrollmentStore(ttl_seconds=60)
    token = store.create(make_embedding(2))
    assert token

    with ThreadPoolExecutor(max_workers=4) as pool:
        claims = list(pool.map(lambda _: store.claim(token), range(4)))

    assert sum(claim is not None for claim in claims) == 1


def test_time_helpers():
    assert to_iso(None) is None
    assert to_iso(utcnow()).endswith("Z")
    start, end = local_day_bounds(date(2026, 1, 1))  # TIMEZONE=UTC in tests
    assert end - start == timedelta(days=1)


def test_local_day_bounds_respects_timezone(monkeypatch):
    monkeypatch.setattr(settings, "TIMEZONE", "Asia/Baku")  # UTC+4
    start, _ = local_day_bounds(date(2026, 1, 1))
    assert start.isoformat() == "2025-12-31T20:00:00"
