"""Admin API tests: stats, users, attendance, CSV export."""

from datetime import timedelta

import numpy as np

from app.core.time_utils import utcnow
from app.models.attendance import Attendance
from app.models.user import User
from app.services.matching import find_best_match
from app.services.photos import photo_path


def add_record(db, user, minutes_ago=0, check_type="check_in", similarity=0.9):
    record = Attendance(
        user_id=user.id,
        check_type=check_type,
        similarity=similarity,
        timestamp=utcnow() - timedelta(minutes=minutes_ago),
    )
    db.add(record)
    db.commit()
    return record


def test_stats_empty(client, admin_headers):
    data = client.get("/api/v1/admin/stats", headers=admin_headers).json()
    assert data["active_users"] == 0
    assert data["pending_users"] == 0
    assert data["today_attendance"] == 0
    assert len(data["daily"]) == 7


def test_stats_counts(client, admin_headers, make_user, db):
    alice = make_user("Alice", 1)
    bob = make_user("Bob", 2)
    make_user("Pending", 3, active=False)
    add_record(db, alice)
    add_record(db, alice, minutes_ago=30, check_type="check_out")
    add_record(db, bob, minutes_ago=10)
    data = client.get("/api/v1/admin/stats", headers=admin_headers).json()
    assert data["active_users"] == 2
    assert data["pending_users"] == 1
    assert data["present_today"] == 2
    assert data["week_attendance"] == data["daily"][-1]["count"] + sum(
        d["count"] for d in data["daily"][:-1]
    )
    assert data["week_attendance"] >= 3


def test_users_list_filter_search_pagination(client, admin_headers, make_user):
    make_user("Alice Smith", 1, email="alice@x.com", employee_id="E1")
    make_user("Bob Jones", 2, active=False, employee_id="E2")
    make_user("100%_user", 3)

    def get(**p):
        return client.get("/api/v1/admin/users", params=p, headers=admin_headers).json()

    assert get()["count"] == 3
    assert get(status="active")["count"] == 2
    assert get(status="inactive")["users"][0]["name"] == "Bob Jones"
    assert get(q="alice")["count"] == 1
    assert get(q="e2")["count"] == 1
    assert get(q="%")["count"] == 1  # LIKE wildcards are escaped
    page = get(page=2, page_size=2)
    assert page["count"] == 3 and len(page["users"]) == 1
    assert "embedding" not in get()["users"][0]


def test_users_list_validates_params(client, admin_headers):
    assert client.get("/api/v1/admin/users?status=bogus", headers=admin_headers).status_code == 422
    assert (
        client.get("/api/v1/admin/users?page_size=1000", headers=admin_headers).status_code == 422
    )


def test_approve_and_edit_user(client, admin_headers, make_user):
    user = make_user("Pending", 1, active=False)
    response = client.patch(
        f"/api/v1/admin/users/{user.id}",
        json={"is_active": True, "name": "  New   Name "},
        headers=admin_headers,
    )
    assert response.status_code == 200
    assert response.json()["is_active"] is True
    assert response.json()["name"] == "New Name"


def test_patch_conflict_and_missing(client, admin_headers, make_user):
    make_user("A", 1, email="a@x.com")
    b = make_user("B", 2, email="b@x.com")
    conflict = client.patch(
        f"/api/v1/admin/users/{b.id}", json={"email": "a@x.com"}, headers=admin_headers
    )
    assert conflict.status_code == 409
    assert (
        client.patch("/api/v1/admin/users/999", json={}, headers=admin_headers).status_code == 404
    )


def test_delete_user_cascades_attendance(client, admin_headers, make_user, db):
    user = make_user()
    add_record(db, user)
    assert client.delete(f"/api/v1/admin/users/{user.id}", headers=admin_headers).status_code == 204
    assert db.query(Attendance).count() == 0
    assert client.delete(f"/api/v1/admin/users/{user.id}", headers=admin_headers).status_code == 404


def test_archive_user_removes_biometrics_and_preserves_attendance(
    client, admin_headers, make_user, db
):
    user = make_user("Alice", employee_id="E1")
    add_record(db, user)
    photo = photo_path(user.id)
    photo.write_bytes(b"registration-photo")

    response = client.post(f"/api/v1/admin/users/{user.id}/archive", headers=admin_headers)

    assert response.status_code == 204
    db.expire_all()
    archived = db.get(User, user.id)
    assert archived is not None
    assert archived.is_active is False
    assert archived.archived_at is not None
    assert archived.embedding is None
    assert not photo.exists()
    assert db.query(Attendance).count() == 1
    match, similarity = find_best_match(db, np.ones(512, dtype=np.float32), 0.5, only_active=False)
    assert match is None and similarity == 0.0
    archived_users = client.get(
        "/api/v1/admin/users?status=archived", headers=admin_headers
    ).json()["users"]
    assert len(archived_users) == 1 and archived_users[0]["is_archived"] is True
    assert client.get("/api/v1/admin/stats", headers=admin_headers).json()["pending_users"] == 0


def test_archived_user_cannot_be_reactivated(client, admin_headers, make_user):
    user = make_user()
    response = client.post(f"/api/v1/admin/users/{user.id}/archive", headers=admin_headers)
    assert response.status_code == 204
    response = client.patch(
        f"/api/v1/admin/users/{user.id}",
        json={"is_active": True},
        headers=admin_headers,
    )
    assert response.status_code == 409
    assert response.json()["detail"] == "Archived users cannot be reactivated"


def test_attendance_list_filters(client, admin_headers, make_user, db):
    alice, bob = make_user("Alice", 1, employee_id="E1"), make_user("Bob", 2)
    add_record(db, alice, 5)
    add_record(db, alice, 60, "check_out")
    add_record(db, bob, 10)

    def get(**p):
        return client.get("/api/v1/admin/attendance", params=p, headers=admin_headers).json()

    data = get()
    assert data["count"] == 3
    assert data["records"][0]["user_name"] == "Alice"  # newest first
    assert data["records"][0]["employee_id"] == "E1"
    assert get(user_id=bob.id)["count"] == 1
    assert get(check_type="check_out")["count"] == 1
    assert get(page=2, page_size=2)["records"][0]["user_name"] in ("Alice", "Bob")
    assert get(date_from="2000-01-01", date_to="2000-01-02")["count"] == 0
    bad = client.get("/api/v1/admin/attendance?check_type=nope", headers=admin_headers)
    assert bad.status_code == 422


def test_csv_export_and_formula_injection(client, admin_headers, make_user, db):
    user = make_user('=HYPERLINK("http://evil")', 1, employee_id="-1+1")
    add_record(db, user)
    response = client.get("/api/v1/admin/attendance/export.csv", headers=admin_headers)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    body = response.text.lstrip("\ufeff")
    assert body.splitlines()[0] == "id,name,employee_id,local_time,type,similarity"
    assert "'=HYPERLINK" in body
    assert ",'-1+1," in body
    audit = client.get("/api/v1/admin/audit-logs", headers=admin_headers).json()["events"]
    assert any(event["action"] == "attendance.exported" for event in audit)


def test_delete_attendance(client, admin_headers, make_user, db):
    record = add_record(db, make_user())
    assert (
        client.delete(f"/api/v1/admin/attendance/{record.id}", headers=admin_headers).status_code
        == 204
    )
    assert client.delete("/api/v1/admin/attendance/999", headers=admin_headers).status_code == 404


def create_account(client, owner_headers, email, role):
    return client.post(
        "/api/v1/admin/admin-accounts",
        headers=owner_headers,
        json={
            "email": email,
            "display_name": role.title(),
            "password": "company-admin-password-123",
            "role": role,
        },
    )


def token_headers(client, email):
    response = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "company-admin-password-123"},
    )
    assert response.status_code == 200
    data = response.json()
    if data["admin"]["must_change_password"]:
        password_change = client.post(
            "/api/v1/auth/password",
            headers={"Authorization": f"Bearer {data['access_token']}"},
            json={
                "current_password": "company-admin-password-123",
                "new_password": "company-new-password-456",
            },
        )
        assert password_change.status_code == 200
        response = client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": "company-new-password-456"},
        )
        assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_role_permissions_and_admin_audit_log(client, admin_headers, make_user):
    created_hr = create_account(client, admin_headers, "hr@example.com", "hr")
    assert created_hr.status_code == 201
    assert (
        create_account(client, admin_headers, "auditor@example.com", "auditor").status_code == 201
    )
    hr_headers = token_headers(client, "hr@example.com")
    auditor_headers = token_headers(client, "auditor@example.com")
    user = make_user("Pending", 1, active=False)

    assert (
        client.patch(
            f"/api/v1/admin/users/{user.id}",
            json={"is_active": True},
            headers=hr_headers,
        ).status_code
        == 200
    )
    assert (
        client.post(
            "/api/v1/admin/admin-accounts",
            headers=hr_headers,
            json={
                "email": "other@example.com",
                "display_name": "Other Admin",
                "password": "company-admin-password-123",
                "role": "hr",
            },
        ).status_code
        == 403
    )
    assert client.get("/api/v1/admin/attendance", headers=auditor_headers).status_code == 200
    assert (
        client.patch(
            f"/api/v1/admin/users/{user.id}",
            json={"is_active": False},
            headers=auditor_headers,
        ).status_code
        == 403
    )
    assert (
        client.get(
            f"/api/v1/admin/users/{user.id}/photo",
            headers=auditor_headers,
        ).status_code
        == 403
    )
    assert client.get("/api/v1/admin/audit-logs", headers=auditor_headers).status_code == 403
    changed_role = client.patch(
        f"/api/v1/admin/admin-accounts/{created_hr.json()['id']}",
        headers=admin_headers,
        json={"role": "auditor"},
    )
    assert changed_role.status_code == 200
    assert client.get("/api/v1/admin/attendance", headers=hr_headers).status_code == 401

    logs = client.get("/api/v1/admin/audit-logs", headers=admin_headers)
    assert logs.status_code == 200
    assert any(event["action"] == "user.updated" for event in logs.json()["events"])
    assert all("password" not in str(event["details"]).lower() for event in logs.json()["events"])


def test_new_admin_must_change_temporary_password(client, admin_headers):
    create_account(client, admin_headers, "newhr@example.com", "hr")
    login_response = client.post(
        "/api/v1/auth/login",
        json={"email": "newhr@example.com", "password": "company-admin-password-123"},
    )
    assert login_response.status_code == 200
    data = login_response.json()
    headers = {"Authorization": f"Bearer {data['access_token']}"}
    assert data["admin"]["must_change_password"] is True
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 403
    changed = client.post(
        "/api/v1/auth/password",
        headers=headers,
        json={
            "current_password": "company-admin-password-123",
            "new_password": "company-new-password-456",
        },
    )
    assert changed.status_code == 200
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 401


def test_owner_cannot_disable_themselves_or_last_owner(client, admin_headers):
    accounts = client.get("/api/v1/admin/admin-accounts", headers=admin_headers).json()["accounts"]
    owner_id = accounts[0]["id"]
    response = client.patch(
        f"/api/v1/admin/admin-accounts/{owner_id}",
        headers=admin_headers,
        json={"is_active": False},
    )
    assert response.status_code == 409
    assert (
        client.patch(
            f"/api/v1/admin/admin-accounts/{owner_id}",
            headers=admin_headers,
            json={"role": "hr"},
        ).status_code
        == 409
    )
