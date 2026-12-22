from io import BytesIO
from pathlib import Path

import openpyxl
import pytest

from app import create_app
from app.services.schedule import compute_default_end_date, get_church_today


def _login(client, username="admin", password="TestPassword123!", extra_headers=None):
    return client.post(
        "/api/login",
        json={"username": username, "password": password},
        headers=extra_headers or {},
    )


def _auth_headers(client, username="admin", password="TestPassword123!"):
    res = _login(client, username=username, password=password)
    assert res.status_code == 200, res.get_data(as_text=True)
    return {"X-CSRF-Token": res.get_json()["csrfToken"]}


def _make_xlsx(rows, sheet_name="Schedule") -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = sheet_name
    for row in rows:
        ws.append(row)
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


@pytest.fixture
def app_instance(tmp_path):
    return create_app(
        {
            "TESTING": True,
            "DB_PATH": tmp_path / "features.db",
            "LEGACY_JSON_PATH": tmp_path / "none.json",
            "INITIAL_ADMIN_USERNAME": "admin",
            "INITIAL_ADMIN_PASSWORD": "TestPassword123!",
            "SECRET_KEY": "feature-test-secret-key-at-least-32-bytes!",
            "TRUSTED_PROXY_COUNT": 1,
            "LOGIN_USER_MAX_ATTEMPTS": 3,
            "LOGIN_IP_MAX_ATTEMPTS": 5,
            "LOGIN_LOCKOUT_SECONDS": 600,
        }
    )


def test_compute_default_end_date_snaps_on_or_after_six_months_to_class_day():
    # Wed Dec 9, 2026 + 6 mo = Wed Jun 9, 2027 -> next Sunday is Jun 13, 2027
    assert compute_default_end_date("2026-12-09", "Sunday") == "2027-06-13"
    # Sun Dec 6, 2026 + 6 mo = Sun Jun 6, 2027 (already Sunday -> stays Jun 6)
    assert compute_default_end_date("2026-12-06", "Sunday") == "2027-06-06"
    # Thu Dec 10, 2026 + 6 mo = Thu Jun 10, 2027 -> next Wednesday is Jun 16, 2027
    assert compute_default_end_date("2026-12-10", "Wednesday") == "2027-06-16"
    # Month-end clamping: Mon Aug 31, 2026 + 6 mo = Sun Feb 28, 2027 -> already Sunday
    assert compute_default_end_date("2026-08-31", "Sunday") == "2027-02-28"
    # Leap year clamping: Thu Aug 31, 2023 + 6 mo = Thu Feb 29, 2024 -> next Sunday is Mar 3, 2024
    assert compute_default_end_date("2023-08-31", "Sunday") == "2024-03-03"


def test_class_date_defaults_continuous_validation_and_archiving(app_instance):
    c = app_instance.test_client()
    headers = _auth_headers(c)
    today = get_church_today()

    # 1. Create class without dates -> defaults to start=today, end=6mo-scheduled-day
    res = c.post(
        "/api/classes",
        json={
            "ageGroupId": "adults",
            "roomId": "101",
            "day": "Tuesday",
            "start": "18:00",
            "end": "19:30",
            "title": "Default Dated Study",
            "leader": "Pastor Mark",
        },
        headers=headers,
    )
    assert res.status_code == 201
    cls = res.get_json()["class"]
    assert cls["startDate"] == today
    assert cls["endDate"] == compute_default_end_date(today, "Tuesday")
    assert cls["isContinuous"] is False
    assert cls["isArchived"] is False

    # 2. Continuous class removes endDate restriction
    cont_res = c.post(
        "/api/classes",
        json={
            "ageGroupId": "kids",
            "roomId": "105",
            "day": "Thursday",
            "start": "18:00",
            "end": "19:30",
            "title": "Continuous Kids Group",
            "isContinuous": True,
        },
        headers=headers,
    )
    assert cont_res.status_code == 201
    cont_cls = cont_res.get_json()["class"]
    assert cont_cls["startDate"] == today
    assert cont_cls["endDate"] is None
    assert cont_cls["isContinuous"] is True
    assert cont_cls["isArchived"] is False

    # 3. End date before start date is rejected
    bad_dates = c.post(
        "/api/classes",
        json={
            "ageGroupId": "adults",
            "roomId": "101",
            "day": "Friday",
            "start": "10:00",
            "end": "11:00",
            "title": "Bad Range",
            "startDate": "2027-05-10",
            "endDate": "2027-05-01",
        },
        headers=headers,
    )
    assert bad_dates.status_code == 400

    # 4. Past end date auto-archives the class and does NOT block a new active class in same slot
    past_res = c.post(
        "/api/classes",
        json={
            "ageGroupId": "adults",
            "roomId": "101",
            "day": "Friday",
            "start": "10:00",
            "end": "11:00",
            "title": "Expired Study",
            "startDate": "2020-01-01",
            "endDate": "2020-06-07",
        },
        headers=headers,
    )
    assert past_res.status_code == 201
    past_cls = past_res.get_json()["class"]
    assert past_cls["isArchived"] is True

    # New active class in same Friday 10:00-11:00 slot succeeds because Expired Study is archived
    replacement = c.post(
        "/api/classes",
        json={
            "ageGroupId": "adults",
            "roomId": "101",
            "day": "Friday",
            "start": "10:00",
            "end": "11:00",
            "title": "New Friday Study",
            "startDate": "2026-01-01",
            "endDate": "2026-06-05",
        },
        headers=headers,
    )
    assert replacement.status_code == 201

    # Non-overlapping future date range in same room/day/time is allowed!
    future_slot = c.post(
        "/api/classes",
        json={
            "ageGroupId": "adults",
            "roomId": "101",
            "day": "Friday",
            "start": "10:00",
            "end": "11:00",
            "title": "Fall Friday Study",
            "startDate": "2026-06-12",
            "endDate": "2026-12-11",
        },
        headers=headers,
    )
    assert future_slot.status_code == 201

    # 5. Manual archive sets end_date=today by default and immediately hides from active list
    arch_res = c.post(f"/api/classes/{cls['id']}/archive", json={}, headers=headers)
    assert arch_res.status_code == 200
    arch_cls = arch_res.get_json()["class"]
    assert arch_cls["archived"] is True
    assert arch_cls["isArchived"] is True
    assert arch_cls["endDate"] == today

    active_ids = {x["id"] for x in c.get("/api/classes?status=active").get_json()["classes"]}
    archived_ids = {x["id"] for x in c.get("/api/classes?status=archived").get_json()["classes"]}
    assert cls["id"] not in active_ids
    assert cls["id"] in archived_ids
    assert past_cls["id"] in archived_ids

    # Archived class no longer blocks a new class in the exact same Tuesday 18:00-19:30 slot
    reused_slot = c.post(
        "/api/classes",
        json={
            "ageGroupId": "adults",
            "roomId": "101",
            "day": "Tuesday",
            "start": "18:00",
            "end": "19:30",
            "title": "Replacement Tuesday Study",
        },
        headers=headers,
    )
    assert reused_slot.status_code == 201

    # 6. Manual archive with custom end date + unarchive restores to active
    arch_cont = c.post(
        f"/api/classes/{cont_cls['id']}/archive",
        json={"endDate": "2025-12-31"},
        headers=headers,
    )
    assert arch_cont.status_code == 200
    assert arch_cont.get_json()["class"]["endDate"] == "2025-12-31"
    assert arch_cont.get_json()["class"]["isArchived"] is True

    unarch = c.post(f"/api/classes/{cont_cls['id']}/unarchive", json={}, headers=headers)
    assert unarch.status_code == 200
    restored = unarch.get_json()["class"]
    assert restored["archived"] is False
    assert restored["isArchived"] is False
    assert restored["endDate"] == compute_default_end_date(today, "Thursday")


def test_spreadsheet_import_export_template_with_dates_and_continuous(app_instance):
    c = app_instance.test_client()
    headers = _auth_headers(c)
    today = get_church_today()

    # 1. Template includes StartDate and EndDate headers
    tpl_res = c.get("/api/template.xlsx", headers=headers)
    assert tpl_res.status_code == 200
    wb_tpl = openpyxl.load_workbook(BytesIO(tpl_res.data))
    tpl_headers = [cell.value for cell in wb_tpl["Schedule"][1]]
    assert "StartDate" in tpl_headers
    assert "EndDate" in tpl_headers

    # 2. Import workbook with explicit dates, Continuous, defaulted blanks, and an ended/archived row
    rows = [
        ["Room", "RoomName", "AgeGroup", "Day", "StartTime", "EndTime", "ClassTitle", "Leader", "Cancelled", "StartDate", "EndDate"],
        ["101", "Room 101", "Adults", "Sunday", "09:00", "10:15", "Dated Class", "Mark", "NO", "2026-12-06", "2027-06-06"],
        ["102", "Room 102", "Teen", "Sunday", "09:00", "10:15", "Continuous Youth", "Tyler", "NO", "2026-12-06", "Continuous"],
        ["105", "Room 105", "Kids", "Wednesday", "18:00", "19:30", "Blank Default Dates", "Emily", "NO", "", ""],
        ["204", "Room 204", "College", "Sunday", "11:00", "12:15", "Ended Class", "Alex", "NO", "2020-01-05", "2020-07-05"],
    ]
    prev_res = c.post(
        "/api/import/preview",
        data={"file": (BytesIO(_make_xlsx(rows)), "dated_schedule.xlsx")},
        content_type="multipart/form-data",
        headers=headers,
    )
    assert prev_res.status_code == 200
    prev = prev_res.get_json()
    assert prev["canCommit"] is True
    by_title = {r["title"]: r for r in prev["previewRows"]}
    assert by_title["Dated Class"]["startDate"] == "2026-12-06"
    assert by_title["Dated Class"]["endDate"] == "2027-06-06"
    assert by_title["Continuous Youth"]["endDate"] is None
    assert by_title["Continuous Youth"]["isContinuous"] is True
    assert by_title["Blank Default Dates"]["startDate"] == today
    assert by_title["Blank Default Dates"]["endDate"] == compute_default_end_date(today, "Wednesday")
    assert by_title["Ended Class"]["isArchived"] is True
    assert any("archived" in w["message"].lower() for w in prev["warnings"])

    commit = c.post(
        "/api/import/commit",
        json={"previewToken": prev["previewToken"], "mode": "replace", "preserveAdminClasses": False},
        headers=headers,
    )
    assert commit.status_code == 200

    # 3. Export separates active Schedule (with StartDate/EndDate/Continuous) and Archived Classes tab
    exp_res = c.get("/api/export.xlsx", headers=headers)
    assert exp_res.status_code == 200
    wb_exp = openpyxl.load_workbook(BytesIO(exp_res.data))
    assert "Schedule" in wb_exp.sheetnames
    assert "Archived Classes" in wb_exp.sheetnames

    sched_rows = list(wb_exp["Schedule"].iter_rows(values_only=True))
    sched_headers = list(sched_rows[0])
    s_idx = sched_headers.index("StartDate")
    e_idx = sched_headers.index("EndDate")
    t_idx = sched_headers.index("ClassTitle")
    exported_active = {r[t_idx]: (r[s_idx], r[e_idx]) for r in sched_rows[1:]}
    assert exported_active["Dated Class"] == ("2026-12-06", "2027-06-06")
    assert exported_active["Continuous Youth"] == ("2026-12-06", "Continuous")
    assert "Ended Class" not in exported_active

    arch_rows = list(wb_exp["Archived Classes"].iter_rows(values_only=True))
    arch_titles = [r[6] for r in arch_rows[1:]]
    assert "Ended Class" in arch_titles


def test_account_lockout_unlock_temp_password_reset_and_no_autofill(app_instance):
    super_client = app_instance.test_client()
    super_headers = _auth_headers(super_client)

    # Create staff account
    cr = super_client.post(
        "/api/users",
        json={
            "username": "staff1",
            "displayName": "Staff One",
            "password": "InitialStaffPassword1!",
            "role": "admin",
            "mustChangePassword": False,
        },
        headers=super_headers,
    )
    assert cr.status_code == 201
    staff_id = cr.get_json()["user"]["id"]

    # Lock out staff1 with 3 failed attempts from a distinct IP
    staff_client = app_instance.test_client()
    staff_ip = {"X-Forwarded-For": "198.51.100.77"}
    assert _login(staff_client, "staff1", "wrong1", staff_ip).status_code == 401
    assert _login(staff_client, "staff1", "wrong2", staff_ip).status_code == 401
    assert _login(staff_client, "staff1", "wrong3", staff_ip).status_code == 429

    # GET /api/users reports staff1 as locked out
    users = super_client.get("/api/users").get_json()["users"]
    staff_entry = next(u for u in users if u["id"] == staff_id)
    assert staff_entry["isLockedOut"] is True
    assert staff_entry["retryAfterSeconds"] > 0

    # Option A: Unlock endpoint clears lockout so staff1 can log in again
    unlock_res = super_client.post(f"/api/users/{staff_id}/unlock", headers=super_headers)
    assert unlock_res.status_code == 200
    assert unlock_res.get_json()["user"]["isLockedOut"] is False
    ok_login = _login(staff_client, "staff1", "InitialStaffPassword1!", staff_ip)
    assert ok_login.status_code == 200

    # Lock out again, then super_admin resets temp password + forces password change + unlocks atomically
    staff_client2 = app_instance.test_client()
    assert _login(staff_client2, "staff1", "bad1", staff_ip).status_code == 401
    assert _login(staff_client2, "staff1", "bad2", staff_ip).status_code == 401
    assert _login(staff_client2, "staff1", "bad3", staff_ip).status_code == 429

    reset_res = super_client.patch(
        f"/api/users/{staff_id}",
        json={"password": "NewTempPassword2027!", "mustChangePassword": True, "unlock": True},
        headers=super_headers,
    )
    assert reset_res.status_code == 200
    reset_user = reset_res.get_json()["user"]
    assert reset_user["isLockedOut"] is False
    assert reset_user["mustChangePassword"] is True

    # Staff logs in with new temp password and is flagged to change password
    login_after_reset = _login(staff_client2, "staff1", "NewTempPassword2027!", staff_ip)
    assert login_after_reset.status_code == 200
    assert login_after_reset.get_json()["user"]["mustChangePassword"] is True

    # Verify Add Staff Account form disables browser autofill and uses non-password text input
    html = Path("public/index.html").read_text(encoding="utf-8")
    assert 'id="createUserForm" autocomplete="off"' in html
    assert 'id="newUsername" name="staff_create_username" type="text" autocomplete="off"' in html
    assert 'id="newUserPassword" name="staff_create_temp_pwd" type="text" autocomplete="off"' in html
    assert 'id="viewResetPassword"' in html


def test_single_use_recovery_link_smtp_delivery_and_session_invalidation(tmp_path, monkeypatch):
    sent_messages = []

    class FakeSMTP:
        def __init__(self, host, port, timeout=10):
            self.host = host
            self.port = port

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def ehlo(self):
            pass

        def starttls(self, context=None):
            pass

        def login(self, user, pwd):
            self.logged_in = (user, pwd)

        def send_message(self, msg):
            sent_messages.append(msg)

    monkeypatch.setattr("app.services.mailer.smtplib.SMTP", FakeSMTP)

    app = create_app(
        {
            "TESTING": True,
            "DB_PATH": tmp_path / "recovery.db",
            "LEGACY_JSON_PATH": tmp_path / "none.json",
            "INITIAL_ADMIN_USERNAME": "admin",
            "INITIAL_ADMIN_PASSWORD": "SuperAdminPassword1!",
            "SECRET_KEY": "recovery-test-secret-key-at-least-32-bytes!",
            "TRUSTED_PROXY_COUNT": 1,
            "LOGIN_USER_MAX_ATTEMPTS": 2,
            "LOGIN_LOCKOUT_SECONDS": 600,
            "APP_BASE_URL": "https://lbcsigns.hipfog.com",
            "SMTP_HOST": "smtp.example.org",
            "SMTP_PORT": 587,
            "SMTP_USERNAME": "signs@example.org",
            "SMTP_PASSWORD": "smtp-secret-password",
            "SMTP_FROM_EMAIL": "signs@example.org",
            "SMTP_USE_TLS": True,
        }
    )

    super_client = app.test_client()
    super_headers = _auth_headers(super_client, "admin", "SuperAdminPassword1!")

    # Create staff account with email
    cr = super_client.post(
        "/api/users",
        json={
            "username": "justin",
            "displayName": "Justin Pedigo",
            "email": "justin@example.org",
            "password": "JustinInitialPassword1!",
            "role": "admin",
            "mustChangePassword": False,
        },
        headers=super_headers,
    )
    assert cr.status_code == 201
    justin_id = cr.get_json()["user"]["id"]

    # Justin has an active session on device 1
    justin_device1 = app.test_client()
    j1_headers = _auth_headers(justin_device1, "justin", "JustinInitialPassword1!")
    assert justin_device1.patch("/api/rooms/101", json={"note": "Before reset"}, headers=j1_headers).status_code == 200

    # Standard admin CANNOT issue recovery links or unlock accounts (403)
    assert justin_device1.post(f"/api/users/{justin_id}/reset-link", json={}, headers=j1_headers).status_code == 403
    assert justin_device1.post(f"/api/users/{justin_id}/unlock", headers=j1_headers).status_code == 403

    # Lock Justin out from another device
    justin_device2 = app.test_client()
    j2_ip = {"X-Forwarded-For": "198.51.100.88"}
    assert _login(justin_device2, "justin", "wrong1", j2_ip).status_code == 401
    assert _login(justin_device2, "justin", "wrong2", j2_ip).status_code == 429

    # Super admin issues single-use recovery link -> emails via SMTP, unlocks, invalidates device 1 session
    rec_res = super_client.post(
        f"/api/users/{justin_id}/reset-link",
        json={"sendEmail": True},
        headers=super_headers,
    )
    assert rec_res.status_code == 200
    rec_data = rec_res.get_json()
    assert rec_data["emailSent"] is True
    assert rec_data["smtpConfigured"] is True
    assert rec_data["user"]["isLockedOut"] is False
    assert rec_data["resetUrl"].startswith("https://lbcsigns.hipfog.com/?reset=")
    assert len(sent_messages) == 1
    assert sent_messages[0]["To"] == "justin@example.org"

    # Device 1's old session is immediately invalidated by session_version bump!
    assert justin_device1.patch("/api/rooms/101", json={"note": "Stale session"}, headers=j1_headers).status_code == 401

    raw_token = rec_data["resetUrl"].split("?reset=", 1)[1]

    # Token validates cleanly
    val_res = justin_device2.get(f"/api/auth/reset-token/{raw_token}", headers=j2_ip)
    assert val_res.status_code == 200
    assert val_res.get_json()["valid"] is True
    assert val_res.get_json()["username"] == "justin"

    # Complete recovery with new strong password -> signs user in & burns token
    comp_res = justin_device2.post(
        "/api/auth/complete-reset",
        json={"token": raw_token, "newPassword": "JustinBrandNewPassword2027!"},
        headers=j2_ip,
    )
    assert comp_res.status_code == 200
    comp_data = comp_res.get_json()
    assert comp_data["user"]["username"] == "justin"
    assert comp_data["user"]["mustChangePassword"] is False

    # Reusing the single-use token is rejected
    assert justin_device2.get(f"/api/auth/reset-token/{raw_token}", headers=j2_ip).status_code == 400
    assert (
        justin_device2.post(
            "/api/auth/complete-reset",
            json={"token": raw_token, "newPassword": "AnotherStrongPassword2027!"},
            headers=j2_ip,
        ).status_code
        == 400
    )

    # New session works immediately
    new_headers = {"X-CSRF-Token": comp_data["csrfToken"]}
    assert justin_device2.patch("/api/rooms/101", json={"note": "Recovered!"}, headers=new_headers).status_code == 200


def test_resend_http_email_api_delivery_and_error_fallback(tmp_path, monkeypatch):
    import json as _json
    import urllib.error as _urllib_error

    captured = []

    class FakeResp:
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return b'{"id":"re_test_123"}'

    def fake_urlopen(req, timeout=10):
        captured.append(
            {
                "url": req.full_url,
                "method": req.get_method(),
                "headers": dict(req.header_items()),
                "body": _json.loads(req.data.decode("utf-8")),
                "timeout": timeout,
            }
        )
        return FakeResp()

    monkeypatch.setattr("app.services.mailer.urllib.request.urlopen", fake_urlopen)

    app = create_app(
        {
            "TESTING": True,
            "DB_PATH": tmp_path / "resend.db",
            "LEGACY_JSON_PATH": tmp_path / "none.json",
            "INITIAL_ADMIN_USERNAME": "admin",
            "INITIAL_ADMIN_PASSWORD": "SuperAdminPassword1!",
            "SECRET_KEY": "resend-test-secret-key-at-least-32-bytes!",
            "APP_BASE_URL": "https://lbcsigns.hipfog.com",
            "RESEND_API_KEY": "re_test_fake_key",
            "EMAIL_FROM": "noreply@hipfog.com",
            "EMAIL_FROM_NAME": "LBC Classroom Signs",
        }
    )

    c = app.test_client()
    headers = _auth_headers(c, "admin", "SuperAdminPassword1!")

    # GET /api/users reports Resend ready
    users_res = c.get("/api/users", headers=headers).get_json()
    assert users_res["smtpConfigured"] is True
    assert users_res["emailProvider"] == "resend"

    # Create staff account & send recovery link via Resend
    create_res = c.post(
        "/api/users",
        json={
            "username": "sarah",
            "displayName": "Sarah Miller",
            "email": "sarah@church.org",
            "password": "SarahTempPassword1!",
            "role": "admin",
        },
        headers=headers,
    )
    assert create_res.status_code == 201
    sarah_id = create_res.get_json()["user"]["id"]

    link_res = c.post(
        f"/api/users/{sarah_id}/reset-link",
        json={"sendEmail": True},
        headers=headers,
    )
    assert link_res.status_code == 200
    link_data = link_res.get_json()
    assert link_data["emailSent"] is True
    assert link_data["recipientEmail"] == "sarah@church.org"
    assert len(captured) == 1
    req = captured[0]
    assert req["url"] == "https://api.resend.com/emails"
    assert req["headers"]["Authorization"] == "Bearer re_test_fake_key"
    assert req["headers"]["User-agent"] == "HallBeacon/1.1"
    assert req["body"]["from"] == "LBC Classroom Signs <noreply@hipfog.com>"
    assert req["body"]["subject"] == "Password Recovery — LBC Classroom Signs"
    assert "unlocked your LBC Classroom Signs account" in req["body"]["text"]
    assert "LBC Classroom Signs — Password Recovery" in req["body"]["html"]
    assert req["body"]["to"] == ["sarah@church.org"]
    assert link_data["resetUrl"] in req["body"]["text"]
    assert link_data["resetUrl"] in req["body"]["html"]

    from app.config import load_config
    from app.services.mailer import send_recovery_email

    monkeypatch.delenv("EMAIL_FROM_NAME", raising=False)
    monkeypatch.delenv("SMTP_FROM_NAME", raising=False)
    assert load_config()["SMTP_FROM_NAME"] == "HallBeacon"

    captured.clear()
    send_recovery_email(
        {
            "RESEND_API_KEY": "re_test_fake_key",
            "EMAIL_FROM": "noreply@hipfog.com",
            "RESEND_API_URL": "https://api.resend.com/emails",
        },
        to_email="sarah@church.org",
        display_name="Sarah Miller",
        username="sarah",
        reset_url="https://hallbeacon.app/?reset=default-name",
    )
    default_req = captured[0]
    assert default_req["headers"]["User-agent"] == "HallBeacon/1.1"
    assert default_req["body"]["from"] == "HallBeacon <noreply@hipfog.com>"
    assert default_req["body"]["subject"] == "Password Recovery — HallBeacon"
    assert "unlocked your HallBeacon account" in default_req["body"]["text"]
    assert "HallBeacon — Password Recovery" in default_req["body"]["html"]

    # If Resend rejects with HTTP 403/422, endpoint still returns copyable recovery link + clear error
    def failing_urlopen(req, timeout=10):
        raise _urllib_error.HTTPError(
            req.full_url,
            403,
            "Forbidden",
            {},
            BytesIO(b'{"message":"Domain is not verified"}'),
        )

    monkeypatch.setattr("app.services.mailer.urllib.request.urlopen", failing_urlopen)
    link_res2 = c.post(
        f"/api/users/{sarah_id}/reset-link",
        json={"sendEmail": True},
        headers=headers,
    )
    assert link_res2.status_code == 200
    d2 = link_res2.get_json()
    assert d2["emailSent"] is False
    assert "Domain is not verified" in d2["emailError"]
    assert d2["resetUrl"].startswith("https://lbcsigns.hipfog.com/?reset=")


