from datetime import datetime, timedelta, timezone
from io import BytesIO
from zoneinfo import ZoneInfo

from app import create_app
from app.db import SCHEMA_VERSION, connect, init_db
from app.services.exceptions import (
    notices_for_room,
    resolve_room_exception,
)
from app.services.schedule import get_church_today
from app.tenants import create_tenant


def _login(client, username="admin", password="TestPassword123!"):
    res = client.post("/api/login", json={"username": username, "password": password})
    assert res.status_code == 200, res.get_data(as_text=True)
    return {"X-CSRF-Token": res.get_json()["csrfToken"]}


def _make_app(tmp_path, db_name="exceptions.db"):
    return create_app(
        {
            "TESTING": True,
            "DB_PATH": tmp_path / db_name,
            "DATA_DIR": tmp_path,
            "LEGACY_JSON_PATH": tmp_path / "none.json",
            "THEME_ASSETS_DIR": tmp_path / "theme_assets",
            "INITIAL_ADMIN_USERNAME": "admin",
            "INITIAL_ADMIN_PASSWORD": "TestPassword123!",
            "SECRET_KEY": "exceptions-test-secret-key-32bytes!!",
            "CHURCH_TIMEZONE": "America/Chicago",
        }
    )


def test_schema_v9_migration_is_idempotent_and_preserves_existing_rows(tmp_path):
    db_path = tmp_path / "legacy-tenant.db"
    init_db(db_path, seed_sample=True)
    conn = connect(db_path)
    try:
        room_count = conn.execute("SELECT COUNT(*) FROM rooms").fetchone()[0]
        class_count = conn.execute("SELECT COUNT(*) FROM classes").fetchone()[0]
        assert room_count > 0 and class_count > 0
        conn.execute("DROP TABLE IF EXISTS schedule_exception_slots")
        conn.execute("DROP TABLE IF EXISTS schedule_exceptions")
        conn.execute("DROP TABLE IF EXISTS room_notices")
        conn.execute("PRAGMA user_version = 8")
        conn.commit()
    finally:
        conn.close()

    init_db(db_path, seed_sample=False)
    init_db(db_path, seed_sample=False)

    conn = connect(db_path)
    try:
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        assert version == SCHEMA_VERSION == 10
        tables = {
            row[0]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        }
        assert {"schedule_exceptions", "schedule_exception_slots", "room_notices"} <= tables
        assert conn.execute("SELECT COUNT(*) FROM rooms").fetchone()[0] == room_count
        assert conn.execute("SELECT COUNT(*) FROM classes").fetchone()[0] == class_count
    finally:
        conn.close()


def test_boot_migrates_existing_tenant_databases(tmp_path):
    registry = tmp_path / "registry.db"
    app = create_app(
        {
            "TESTING": True,
            "DATA_DIR": tmp_path,
            "DB_PATH": registry,
            "LEGACY_JSON_PATH": tmp_path / "none.json",
            "THEME_ASSETS_DIR": tmp_path / "theme_assets",
            "INITIAL_ADMIN_PASSWORD": "TestPassword123!",
            "SECRET_KEY": "tenant-migrate-secret-key-32-chars!!",
            "MULTI_TENANT_ONLY": True,
        }
    )
    reg_conn = connect(app.config["DB_PATH"])
    try:
        create_tenant(reg_conn, tmp_path, slug="lbc", name="Lake Campus", app_config=app.config, allow_reserved=True)
    finally:
        reg_conn.close()

    tenant_db = tmp_path / "tenants" / "lbc.db"
    conn = connect(tenant_db)
    try:
        conn.execute("DROP TABLE IF EXISTS schedule_exception_slots")
        conn.execute("DROP TABLE IF EXISTS schedule_exceptions")
        conn.execute("DROP TABLE IF EXISTS room_notices")
        conn.execute("PRAGMA user_version = 8")
        room_count = conn.execute("SELECT COUNT(*) FROM rooms").fetchone()[0]
        conn.commit()
    finally:
        conn.close()

    create_app(
        {
            "TESTING": True,
            "DATA_DIR": tmp_path,
            "DB_PATH": registry,
            "LEGACY_JSON_PATH": tmp_path / "none.json",
            "THEME_ASSETS_DIR": tmp_path / "theme_assets",
            "INITIAL_ADMIN_PASSWORD": "TestPassword123!",
            "SECRET_KEY": "tenant-migrate-secret-key-32-chars!!",
            "MULTI_TENANT_ONLY": True,
        }
    )
    conn = connect(tenant_db)
    try:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == 10
        tables = {
            row[0]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        }
        assert "schedule_exceptions" in tables
        assert "room_notices" in tables
        assert conn.execute("SELECT COUNT(*) FROM rooms").fetchone()[0] == room_count
    finally:
        conn.close()


def test_church_today_respects_timezone_date_boundary(tmp_path):
    app = _make_app(tmp_path)
    conn = connect(app.config["DB_PATH"])
    try:
        conn.execute("UPDATE app_settings SET value = 'America/Chicago' WHERE key = 'timezone'")
        # 05:30 UTC on Jan 1 is still Dec 31 evening in America/Chicago (CST, UTC-6).
        still_dec_31 = datetime(2026, 1, 1, 5, 30, tzinfo=timezone.utc)
        jan_1_morning = datetime(2026, 1, 1, 6, 30, tzinfo=timezone.utc)
        assert get_church_today(conn, now=still_dec_31) == "2025-12-31"
        assert get_church_today(conn, now=jan_1_morning) == "2026-01-01"

        conn.execute("UPDATE app_settings SET value = 'Pacific/Auckland' WHERE key = 'timezone'")
        auckland_new_year = datetime(2025, 12, 31, 12, 30, tzinfo=timezone.utc)
        assert get_church_today(conn, now=auckland_new_year) == "2026-01-01"
    finally:
        conn.close()


def test_resolution_prefers_room_exception_over_org_closure():
    exceptions = [
        {"id": 1, "date": "2026-12-25", "scope": "org", "roomId": None, "kind": "closed", "label": "Christmas"},
        {"id": 2, "date": "2026-12-25", "scope": "room", "roomId": "101", "kind": "override", "label": "Youth lock-in", "slots": []},
    ]
    room_101 = resolve_room_exception(exceptions, "101", "2026-12-25")
    room_102 = resolve_room_exception(exceptions, "102", "2026-12-25")
    next_day = resolve_room_exception(exceptions, "101", "2026-12-26")
    assert room_101["kind"] == "override"
    assert room_102["kind"] == "closed"
    assert next_day is None


def test_admin_crud_auth_and_state_payload(tmp_path):
    app = _make_app(tmp_path)
    client = app.test_client()
    today = client.get("/api/state").get_json()["churchToday"]

    assert client.post("/api/schedule-exceptions", json={"date": today, "scope": "org", "kind": "closed"}).status_code == 401
    assert client.post("/api/room-notices", json={"scope": "org", "message": "Lobby coffee", "expiresPreset": "end_of_today"}).status_code == 401

    headers = _login(client)
    no_csrf = client.post(
        "/api/schedule-exceptions",
        json={"date": today, "scope": "org", "kind": "closed", "label": "Snow day"},
    )
    assert no_csrf.status_code == 403

    created = client.post(
        "/api/schedule-exceptions",
        headers=headers,
        json={"date": today, "scope": "org", "kind": "closed", "label": "Closed for New Year's Day"},
    )
    assert created.status_code == 201, created.get_data(as_text=True)
    exception_id = created.get_json()["exception"]["id"]

    override = client.post(
        "/api/schedule-exceptions",
        headers=headers,
        json={
            "date": today,
            "scope": "room",
            "roomId": "101",
            "kind": "override",
            "label": "Class moved to Fellowship Hall",
            "slots": [
                {
                    "title": "Combined Worship",
                    "start": "10:00",
                    "end": "11:15",
                    "ageGroupId": "adults",
                }
            ],
        },
    )
    assert override.status_code == 201, override.get_data(as_text=True)

    notice = client.post(
        "/api/room-notices",
        headers=headers,
        json={"scope": "room", "roomId": "204", "message": "Check-in at East Entrance", "expiresPreset": "end_of_today"},
    )
    assert notice.status_code == 201, notice.get_data(as_text=True)
    notice_id = notice.get_json()["notice"]["id"]
    assert notice.get_json()["notice"]["isActive"] is True

    state = client.get("/api/state").get_json()
    assert any(item["id"] == exception_id for item in state["scheduleExceptions"])
    assert any(item["roomId"] == "101" and item["kind"] == "override" for item in state["scheduleExceptions"])
    assert any(item["id"] == notice_id and item["isActive"] for item in state["roomNotices"])
    version_after_create = state["stateVersion"]

    patched = client.patch(
        f"/api/schedule-exceptions/{exception_id}",
        headers=headers,
        json={"label": "Campus closed"},
    )
    assert patched.status_code == 200
    assert patched.get_json()["exception"]["label"] == "Campus closed"

    patched_notice = client.patch(
        f"/api/room-notices/{notice_id}",
        headers=headers,
        json={"message": "Moved to Room 204 today", "expiresPreset": "end_of_tomorrow"},
    )
    assert patched_notice.status_code == 200
    assert patched_notice.get_json()["notice"]["message"] == "Moved to Room 204 today"

    deleted = client.delete(f"/api/schedule-exceptions/{exception_id}", headers=headers)
    assert deleted.status_code == 200
    deleted_notice = client.delete(f"/api/room-notices/{notice_id}", headers=headers)
    assert deleted_notice.status_code == 200

    state_after = client.get("/api/state").get_json()
    assert state_after["stateVersion"] > version_after_create
    assert all(item["id"] != exception_id for item in state_after["scheduleExceptions"])
    assert all(item["id"] != notice_id for item in state_after["roomNotices"])


def test_org_override_rejected_and_duplicate_date_conflict(tmp_path):
    app = _make_app(tmp_path)
    client = app.test_client()
    headers = _login(client)
    today = client.get("/api/state").get_json()["churchToday"]

    bad_org = client.post(
        "/api/schedule-exceptions",
        headers=headers,
        json={"date": today, "scope": "org", "kind": "override", "slots": [{"title": "Nope", "start": "09:00", "end": "10:00"}]},
    )
    assert bad_org.status_code == 400

    first = client.post(
        "/api/schedule-exceptions",
        headers=headers,
        json={"date": today, "scope": "org", "kind": "closed", "label": "Holiday"},
    )
    assert first.status_code == 201
    dup = client.post(
        "/api/schedule-exceptions",
        headers=headers,
        json={"date": today, "scope": "org", "kind": "closed", "label": "Again"},
    )
    assert dup.status_code == 409


def test_expired_notices_are_inactive_and_hidden_from_room_resolution(tmp_path):
    app = _make_app(tmp_path)
    client = app.test_client()
    headers = _login(client)

    past = (datetime.now(timezone.utc) - timedelta(minutes=5)).replace(microsecond=0).isoformat()
    future = (datetime.now(timezone.utc) + timedelta(hours=2)).replace(microsecond=0).isoformat()

    expired = client.post(
        "/api/room-notices",
        headers=headers,
        json={"scope": "org", "message": "Old notice", "expiresAt": future},
    )
    active = client.post(
        "/api/room-notices",
        headers=headers,
        json={"scope": "org", "message": "Coffee in the lobby", "expiresAt": future},
    )
    assert expired.status_code == 201
    assert active.status_code == 201
    expired_id = expired.get_json()["notice"]["id"]
    conn = connect(app.config["DB_PATH"])
    try:
        conn.execute("UPDATE room_notices SET expires_at = ? WHERE id = ?", (past, expired_id))
        conn.commit()
    finally:
        conn.close()
    assert active.get_json()["notice"]["isActive"] is True

    state = client.get("/api/state").get_json()
    visible = notices_for_room(state["roomNotices"], "101")
    messages = [n["message"] for n in visible]
    assert "Coffee in the lobby" in messages
    assert "Old notice" not in messages


def test_notice_custom_local_expiry_uses_tenant_timezone(tmp_path):
    app = _make_app(tmp_path)
    client = app.test_client()
    headers = _login(client)
    today = client.get("/api/state").get_json()["churchToday"]

    created = client.post(
        "/api/room-notices",
        headers=headers,
        json={
            "scope": "org",
            "message": "Evening rehearsal",
            "expiresLocal": f"{today}T21:15",
        },
    )
    assert created.status_code == 201, created.get_data(as_text=True)
    expires_at = created.get_json()["notice"]["expiresAt"]
    parsed = datetime.fromisoformat(expires_at)
    local = parsed.astimezone(ZoneInfo("America/Chicago"))
    assert local.strftime("%Y-%m-%d %H:%M") == f"{today} 21:15"


def test_public_display_html_and_assets_include_notice_hooks(tmp_path):
    app = _make_app(tmp_path)
    client = app.test_client()
    html = client.get("/").get_data(as_text=True)
    assert 'id="expiringNoticeBanner"' in html
    assert 'id="adminSubDates"' in html
    assert "Special Dates &amp; Notices" in html

    js = client.get("/assets/app.js").get_data(as_text=True)
    assert "scheduleExceptions" in js
    assert "roomNotices" in js
    assert "resolveRoomException" in js
    assert "isNoticeCurrentlyActive" in js

    css = client.get("/assets/styles.css").get_data(as_text=True)
    assert "#expiringNoticeBanner" in css

    state = client.get("/api/state").get_json()
    assert state["scheduleExceptions"] == []
    assert state["roomNotices"] == []
    # Unchanged displays stay empty until an admin posts something.
    assert "roomsMap" in state


def test_multi_tenant_isolation_for_exceptions_and_notices(tmp_path):
    app = create_app(
        {
            "TESTING": True,
            "DATA_DIR": tmp_path,
            "DB_PATH": tmp_path / "registry.db",
            "LEGACY_JSON_PATH": tmp_path / "none.json",
            "THEME_ASSETS_DIR": tmp_path / "theme_assets",
            "INITIAL_ADMIN_PASSWORD": "TestPassword123!",
            "SECRET_KEY": "multi-tenant-exceptions-secret-32ch!",
        }
    )
    reg_conn = connect(app.config["DB_PATH"])
    try:
        create_tenant(reg_conn, tmp_path, slug="lbc", name="Lake Campus", app_config=app.config, allow_reserved=True)
        create_tenant(reg_conn, tmp_path, slug="grace", name="Grace Fellowship", app_config=app.config)
    finally:
        reg_conn.close()

    client = app.test_client()
    login = client.post("/api/t/lbc/login", json={"username": "admin", "password": "TestPassword123!"})
    assert login.status_code == 200
    headers = {"X-CSRF-Token": login.get_json()["csrfToken"]}
    today = client.get("/api/t/lbc/state").get_json()["churchToday"]

    created = client.post(
        "/api/t/lbc/schedule-exceptions",
        headers=headers,
        json={"date": today, "scope": "org", "kind": "closed", "label": "Snow day"},
    )
    assert created.status_code == 201, created.get_data(as_text=True)
    notice = client.post(
        "/api/t/lbc/room-notices",
        headers=headers,
        json={"scope": "org", "message": "Use the north doors", "expiresPreset": "end_of_today"},
    )
    assert notice.status_code == 201

    lbc_state = client.get("/api/t/lbc/state").get_json()
    grace_state = client.get("/api/t/grace/state").get_json()
    assert len(lbc_state["scheduleExceptions"]) == 1
    assert len(lbc_state["roomNotices"]) == 1
    assert grace_state["scheduleExceptions"] == []
    assert grace_state["roomNotices"] == []

    cross = client.post(
        "/api/t/grace/schedule-exceptions",
        headers=headers,
        json={"date": today, "scope": "org", "kind": "closed"},
    )
    assert cross.status_code == 401

    display = client.get("/d/lbc/101")
    assert display.status_code == 200
    assert b"expiringNoticeBanner" in display.data


def test_room_delete_removes_scoped_exceptions_and_notices(tmp_path):
    app = _make_app(tmp_path)
    client = app.test_client()
    headers = _login(client)
    today = client.get("/api/state").get_json()["churchToday"]

    created_room = client.post(
        "/api/rooms",
        headers=headers,
        json={"id": "TMP1", "name": "Temp Room", "defaultAgeGroupId": "adults"},
    )
    assert created_room.status_code == 201
    client.post(
        "/api/schedule-exceptions",
        headers=headers,
        json={"date": today, "scope": "room", "roomId": "TMP1", "kind": "closed", "label": "Paint day"},
    )
    client.post(
        "/api/room-notices",
        headers=headers,
        json={"scope": "room", "roomId": "TMP1", "message": "Use side door", "expiresPreset": "end_of_today"},
    )
    deleted = client.delete("/api/rooms/TMP1", headers=headers)
    assert deleted.status_code == 200
    state = client.get("/api/state").get_json()
    assert all(item.get("roomId") != "TMP1" for item in state["scheduleExceptions"])
    assert all(item.get("roomId") != "TMP1" for item in state["roomNotices"])


def _csv_bytes(rows: str) -> bytes:
    return rows.encode("utf-8")


def _commit_replace_csv(client, headers, csv_text: str):
    preview = client.post(
        "/api/import/preview",
        data={"file": (BytesIO(_csv_bytes(csv_text)), "schedule.csv")},
        content_type="multipart/form-data",
        headers=headers,
    )
    assert preview.status_code == 200, preview.get_data(as_text=True)
    token = preview.get_json()["previewToken"]
    commit = client.post(
        "/api/import/commit",
        json={"previewToken": token, "mode": "replace"},
        headers=headers,
    )
    assert commit.status_code == 200, commit.get_data(as_text=True)
    return commit.get_json()


def test_delete_age_group_used_only_by_special_schedule_slot(tmp_path):
    app = _make_app(tmp_path)
    client = app.test_client()
    headers = _login(client)
    today = client.get("/api/state").get_json()["churchToday"]

    created_ag = client.post(
        "/api/age-groups",
        headers=headers,
        json={"id": "specials", "label": "Specials", "bannerBg": "#7e22ce"},
    )
    assert created_ag.status_code == 201, created_ag.get_data(as_text=True)

    override = client.post(
        "/api/schedule-exceptions",
        headers=headers,
        json={
            "date": today,
            "scope": "room",
            "roomId": "101",
            "kind": "override",
            "slots": [{"title": "Lock-in", "start": "18:00", "end": "20:00", "ageGroupId": "specials"}],
        },
    )
    assert override.status_code == 201, override.get_data(as_text=True)

    blocked = client.delete("/api/age-groups/specials", headers=headers)
    assert blocked.status_code == 409, blocked.get_data(as_text=True)
    blocked_body = blocked.get_json()
    assert blocked_body["code"] == "REASSIGN_REQUIRED"
    assert blocked_body["slotCount"] == 1

    ok = client.delete("/api/age-groups/specials", json={"reassignTo": "adults"}, headers=headers)
    assert ok.status_code == 200, ok.get_data(as_text=True)
    state = client.get("/api/state").get_json()
    assert "specials" not in state["ageGroupsMap"]
    slots = state["scheduleExceptions"][0]["slots"]
    assert slots[0]["ageGroupId"] == "adults"


def test_replace_import_and_rollback_prune_orphaned_room_records(tmp_path):
    app = _make_app(tmp_path)
    client = app.test_client()
    headers = _login(client)
    today = client.get("/api/state").get_json()["churchToday"]

    keep_csv = (
        "Room,RoomName,AgeGroup,Day,StartTime,EndTime,ClassTitle\n"
        "101,Room 101,Adults,Sunday,09:00,10:00,Keep Class\n"
    )
    first = _commit_replace_csv(client, headers, keep_csv)
    snapshot_id = first["snapshotId"]

    created_room = client.post(
        "/api/rooms",
        headers=headers,
        json={"id": "TMP1", "name": "Temp Room", "defaultAgeGroupId": "adults"},
    )
    assert created_room.status_code == 201
    assert client.post(
        "/api/schedule-exceptions",
        headers=headers,
        json={"date": today, "scope": "room", "roomId": "TMP1", "kind": "closed", "label": "Paint day"},
    ).status_code == 201
    assert client.post(
        "/api/room-notices",
        headers=headers,
        json={"scope": "room", "roomId": "TMP1", "message": "Use side door", "expiresPreset": "end_of_today"},
    ).status_code == 201

    _commit_replace_csv(client, headers, keep_csv)
    state_after_import = client.get("/api/state").get_json()
    assert "TMP1" not in state_after_import["roomsMap"]
    assert all(item.get("roomId") != "TMP1" for item in state_after_import["scheduleExceptions"])
    assert all(item.get("roomId") != "TMP1" for item in state_after_import["roomNotices"])

    recreate = client.post(
        "/api/rooms",
        headers=headers,
        json={"id": "TMP1", "name": "Temp Room", "defaultAgeGroupId": "adults"},
    )
    assert recreate.status_code == 201
    state_recreated = client.get("/api/state").get_json()
    assert all(item.get("roomId") != "TMP1" for item in state_recreated["scheduleExceptions"])
    assert all(item.get("roomId") != "TMP1" for item in state_recreated["roomNotices"])

    assert client.post(
        "/api/schedule-exceptions",
        headers=headers,
        json={"date": today, "scope": "room", "roomId": "TMP1", "kind": "closed", "label": "Paint day"},
    ).status_code == 201
    assert client.post(
        "/api/room-notices",
        headers=headers,
        json={"scope": "room", "roomId": "TMP1", "message": "Use side door", "expiresPreset": "end_of_today"},
    ).status_code == 201

    rollback = client.post(f"/api/import/rollback/{snapshot_id}", headers=headers)
    assert rollback.status_code == 200, rollback.get_data(as_text=True)
    state_after_rollback = client.get("/api/state").get_json()
    assert "TMP1" not in state_after_rollback["roomsMap"]
    assert all(item.get("roomId") != "TMP1" for item in state_after_rollback["scheduleExceptions"])
    assert all(item.get("roomId") != "TMP1" for item in state_after_rollback["roomNotices"])

    recreate_again = client.post(
        "/api/rooms",
        headers=headers,
        json={"id": "TMP1", "name": "Temp Room", "defaultAgeGroupId": "adults"},
    )
    assert recreate_again.status_code == 201
    state_final = client.get("/api/state").get_json()
    assert all(item.get("roomId") != "TMP1" for item in state_final["scheduleExceptions"])
    assert all(item.get("roomId") != "TMP1" for item in state_final["roomNotices"])


def test_notice_expiry_and_length_validation(tmp_path):
    app = _make_app(tmp_path)
    client = app.test_client()
    headers = _login(client)
    today = client.get("/api/state").get_json()["churchToday"]

    end_today = client.post(
        "/api/room-notices",
        headers=headers,
        json={"scope": "org", "message": "Coffee in the lobby", "expiresPreset": "end_of_today"},
    )
    assert end_today.status_code == 201, end_today.get_data(as_text=True)
    local_end = datetime.fromisoformat(end_today.get_json()["notice"]["expiresAt"]).astimezone(
        ZoneInfo("America/Chicago")
    )
    assert local_end.strftime("%Y-%m-%d %H:%M:%S") == f"{today} 23:59:59"

    past = (datetime.now(timezone.utc) - timedelta(minutes=1)).replace(microsecond=0).isoformat()
    expired_create = client.post(
        "/api/room-notices",
        headers=headers,
        json={"scope": "org", "message": "Already over", "expiresAt": past},
    )
    assert expired_create.status_code == 400
    assert "future" in expired_create.get_json()["error"]

    long_label = client.post(
        "/api/schedule-exceptions",
        headers=headers,
        json={"date": today, "scope": "org", "kind": "closed", "label": "X" * 81},
    )
    assert long_label.status_code == 400
    assert "80" in long_label.get_json()["error"]

    long_notice = client.post(
        "/api/room-notices",
        headers=headers,
        json={"scope": "org", "message": "Y" * 141, "expiresPreset": "end_of_today"},
    )
    assert long_notice.status_code == 400
    assert "140" in long_notice.get_json()["error"]
