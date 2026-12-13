"""Internal company calendar and HR leave-entry tests."""

from app.models.calendar import CalendarSettings, CompanyHoliday, EmployeeLeave


def test_calendar_defaults_and_work_schedule_update(client, admin_headers, db):
    response = client.get(
        "/api/v1/admin/calendar?start_date=2026-12-01&end_date=2026-12-31",
        headers=admin_headers,
    )
    assert response.status_code == 200
    assert response.json()["settings"] == {
        "work_days": [0, 1, 2, 5, 6],
        "start_time": "08:00",
        "end_time": "14:00",
    }
    assert response.json()["timezone"] == "UTC"

    updated = client.put(
        "/api/v1/admin/calendar/settings",
        headers=admin_headers,
        json={"work_days": [5, 6, 0, 1, 2], "start_time": "08:00", "end_time": "14:00"},
    )
    assert updated.status_code == 200
    assert updated.json()["work_days"] == [0, 1, 2, 5, 6]
    assert db.query(CalendarSettings).count() == 1


def test_calendar_rejects_invalid_ranges_and_work_schedules(client, admin_headers):
    assert (
        client.get(
            "/api/v1/admin/calendar?start_date=2026-12-10&end_date=2026-12-01",
            headers=admin_headers,
        ).status_code
        == 422
    )
    assert (
        client.get(
            "/api/v1/admin/calendar?start_date=2026-01-01&end_date=2027-01-02",
            headers=admin_headers,
        ).status_code
        == 422
    )
    for payload in (
        {"work_days": [], "start_time": "08:00", "end_time": "14:00"},
        {"work_days": [5, 5], "start_time": "08:00", "end_time": "14:00"},
        {"work_days": [7], "start_time": "08:00", "end_time": "14:00"},
        {"work_days": [5], "start_time": "14:00", "end_time": "08:00"},
        {"work_days": [5], "start_time": "08:00:30", "end_time": "14:00"},
    ):
        response = client.put(
            "/api/v1/admin/calendar/settings",
            headers=admin_headers,
            json=payload,
        )
        assert response.status_code == 422


def test_hr_can_add_and_remove_employee_leave_and_company_holiday(
    client, admin_headers, make_user, db
):
    employee = make_user("Alice Smith", employee_id="E-100")
    search = client.get(
        "/api/v1/admin/calendar/employees?q=alice",
        headers=admin_headers,
    )
    assert search.status_code == 200
    assert search.json()["employees"][0]["id"] == employee.id

    leave = client.post(
        "/api/v1/admin/calendar/leaves",
        headers=admin_headers,
        json={"user_id": employee.id, "start_date": "2026-12-15", "end_date": "2026-12-17"},
    )
    assert leave.status_code == 201
    assert leave.json()["employee_id"] == "E-100"

    holiday = client.post(
        "/api/v1/admin/calendar/holidays",
        headers=admin_headers,
        json={"holiday_date": "2026-12-16", "name": "Company holiday"},
    )
    assert holiday.status_code == 201
    assert (
        client.post(
            "/api/v1/admin/calendar/holidays",
            headers=admin_headers,
            json={"holiday_date": "2026-12-16", "name": "Duplicate holiday"},
        ).status_code
        == 409
    )

    calendar = client.get(
        "/api/v1/admin/calendar?start_date=2026-12-16&end_date=2026-12-16",
        headers=admin_headers,
    )
    assert [entry["id"] for entry in calendar.json()["leaves"]] == [leave.json()["id"]]
    assert calendar.json()["holidays"][0]["name"] == "Company holiday"

    assert (
        client.delete(
            f"/api/v1/admin/calendar/leaves/{leave.json()['id']}",
            headers=admin_headers,
        ).status_code
        == 204
    )
    assert (
        client.delete(
            f"/api/v1/admin/calendar/holidays/{holiday.json()['id']}",
            headers=admin_headers,
        ).status_code
        == 204
    )
    assert db.query(EmployeeLeave).count() == 0
    assert db.query(CompanyHoliday).count() == 0
    audit = client.get("/api/v1/admin/audit-logs", headers=admin_headers).json()["events"]
    assert any(event["action"] == "calendar.leave_created" for event in audit)


def test_leave_validation_and_overlap_conflict(client, admin_headers, make_user):
    employee = make_user()
    invalid = client.post(
        "/api/v1/admin/calendar/leaves",
        headers=admin_headers,
        json={"user_id": employee.id, "start_date": "2026-12-20", "end_date": "2026-12-19"},
    )
    assert invalid.status_code == 422

    payload = {"user_id": employee.id, "start_date": "2026-12-15", "end_date": "2026-12-17"}
    assert (
        client.post(
            "/api/v1/admin/calendar/leaves", headers=admin_headers, json=payload
        ).status_code
        == 201
    )
    overlap = client.post(
        "/api/v1/admin/calendar/leaves",
        headers=admin_headers,
        json={"user_id": employee.id, "start_date": "2026-12-17", "end_date": "2026-12-18"},
    )
    assert overlap.status_code == 409


def test_calendar_is_hr_only_and_archived_users_cannot_receive_leave(
    client, admin_headers, make_user
):
    account = client.post(
        "/api/v1/admin/admin-accounts",
        headers=admin_headers,
        json={
            "email": "calendar-auditor@example.com",
            "display_name": "Calendar Auditor",
            "password": "calendar-admin-password-123",
            "role": "auditor",
        },
    )
    assert account.status_code == 201
    login = client.post(
        "/api/v1/auth/login",
        json={
            "email": "calendar-auditor@example.com",
            "password": "calendar-admin-password-123",
        },
    )
    assert login.status_code == 200
    auditor_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    assert (
        client.get(
            "/api/v1/admin/calendar?start_date=2026-12-01&end_date=2026-12-31",
            headers=auditor_headers,
        ).status_code
        == 403
    )

    employee = make_user()
    assert (
        client.post(
            f"/api/v1/admin/users/{employee.id}/archive",
            headers=admin_headers,
        ).status_code
        == 204
    )
    response = client.post(
        "/api/v1/admin/calendar/leaves",
        headers=admin_headers,
        json={"user_id": employee.id, "start_date": "2026-12-15", "end_date": "2026-12-17"},
    )
    assert response.status_code == 409


def test_inactive_employee_cannot_receive_leave(client, admin_headers, make_user):
    employee = make_user(active=False)
    response = client.post(
        "/api/v1/admin/calendar/leaves",
        headers=admin_headers,
        json={"user_id": employee.id, "start_date": "2026-12-15", "end_date": "2026-12-17"},
    )
    assert response.status_code == 409
