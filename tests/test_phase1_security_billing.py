from datetime import datetime, timedelta, timezone
from io import BytesIO
from pathlib import Path
import os
import sqlite3
import stat
import subprocess
import sys

import openpyxl
import pytest

from app import create_app
from app.billing import can_change_plan, evaluate_billing_access
from app.db import SCHEMA_VERSION, connect, init_db
from app.services.users import create_password_reset_token, hash_password
from app.tenants import create_tenant, get_tenant, normalize_tenant_slug, parse_tenant_slug
from docker_entrypoint import DATA_DIR_MODE, DATA_FILE_MODE, apply_data_permissions


PASSWORD = "TestPassword123!"


def _xlsx(room_ids):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Room", "RoomName", "AgeGroup", "Day", "StartTime", "EndTime", "ClassTitle", "Leader", "Cancelled"])
    for rid in room_ids:
        ws.append([rid, f"Room {rid}", "Adults", "Sunday", "09:00", "10:00", f"Class {rid}", "Leader", "NO"])
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _app(tmp_path, **extra):
    cfg = {
        "TESTING": True,
        "DATA_DIR": tmp_path,
        "DB_PATH": tmp_path / "registry.db",
        "LEGACY_JSON_PATH": tmp_path / "none.json",
        "THEME_ASSETS_DIR": tmp_path / "theme_assets",
        "INITIAL_ADMIN_USERNAME": "admin",
        "INITIAL_ADMIN_PASSWORD": PASSWORD,
        "SECRET_KEY": "phase1-test-secret-key-32-chars!!",
        "MULTI_TENANT_ONLY": True,
        "LOGIN_IP_MAX_ATTEMPTS": 100,
    }
    cfg.update(extra)
    return create_app(cfg)


def _seed(app, tmp_path, slug="grace", **kwargs):
    conn = connect(app.config["DB_PATH"])
    try:
        return create_tenant(
            conn,
            tmp_path,
            slug=slug,
            name=slug.upper(),
            app_config=app.config,
            **kwargs,
        )
    finally:
        conn.close()


def _login(client, slug, username="admin", password=PASSWORD):
    res = client.post(f"/api/t/{slug}/login", json={"username": username, "password": password})
    assert res.status_code == 200, res.get_data(as_text=True)
    return {"X-CSRF-Token": res.get_json()["csrfToken"]}


def test_complete_password_reset_binds_tenant_session(tmp_path):
    app = _app(tmp_path)
    _seed(app, tmp_path, slug="grace")
    tenant_db = tmp_path / "tenants" / "grace.db"
    conn = connect(tenant_db)
    try:
        user = conn.execute("SELECT id FROM users WHERE username = 'admin'").fetchone()
        raw_token, _expires = create_password_reset_token(conn, user_id=user["id"], created_by_user_id=user["id"])
    finally:
        conn.close()

    client = app.test_client()
    reset = client.post(
        "/api/t/grace/auth/complete-reset",
        json={"token": raw_token, "newPassword": "BrandNewPassword2027!"},
    )
    assert reset.status_code == 200, reset.get_data(as_text=True)
    csrf = reset.get_json()["csrfToken"]

    status = client.get("/api/t/grace/auth")
    assert status.status_code == 200
    assert status.get_json()["authenticated"] is True
    assert status.get_json()["user"]["username"] == "admin"

    patched = client.patch(
        "/api/t/grace/rooms/101",
        json={"note": "Reset session works"},
        headers={"X-CSRF-Token": csrf},
    )
    assert patched.status_code == 200, patched.get_data(as_text=True)


def test_docker_entrypoint_least_privilege_permissions(tmp_path):
    data_dir = tmp_path / "data"
    nested = data_dir / "tenants"
    nested.mkdir(parents=True)
    db_file = nested / "lbc.db"
    db_file.write_bytes(b"sqlite")
    apply_data_permissions(data_dir, os.getuid(), os.getgid())
    assert stat.S_IMODE(data_dir.stat().st_mode) == DATA_DIR_MODE == 0o750
    assert stat.S_IMODE(nested.stat().st_mode) == 0o750
    assert stat.S_IMODE(db_file.stat().st_mode) == DATA_FILE_MODE == 0o640
    source = Path("docker_entrypoint.py").read_text(encoding="utf-8")
    assert "0o777" not in source
    assert "0o666" not in source


def test_demo_tenant_is_read_only_but_views_still_work(tmp_path):
    app = _app(tmp_path)
    _seed(app, tmp_path, slug="demo", allow_reserved=True)
    client = app.test_client()

    assert client.get("/d/demo/101").status_code == 200
    assert client.get("/a/demo").status_code == 200
    state = client.get("/api/t/demo/state")
    assert state.status_code == 200
    assert "101" in state.get_json()["roomsMap"]

    headers = _login(client, "demo")
    blocked = client.post(
        "/api/t/demo/rooms",
        json={"id": "999", "name": "Nope", "defaultAgeGroupId": "adults"},
        headers=headers,
    )
    assert blocked.status_code == 403
    assert blocked.get_json()["error"] == "The public demo organization is read-only."

    for path, payload in (
        ("/api/t/demo/rooms/101", {"note": "edit"}),
        ("/api/t/demo/settings", {"theme": "light"}),
        ("/api/t/demo/users", {"username": "other", "displayName": "Other", "password": "AnotherPassword1!"}),
    ):
        method = client.patch if path.endswith("101") or path.endswith("settings") else client.post
        res = method(path, json=payload, headers=headers)
        assert res.status_code == 403, path

    # CLI/direct DB setup is still allowed.
    conn = connect(tmp_path / "tenants" / "demo.db")
    try:
        conn.execute("UPDATE rooms SET note = 'cli-setup' WHERE id = '101'")
        conn.commit()
        assert conn.execute("SELECT note FROM rooms WHERE id = '101'").fetchone()[0] == "cli-setup"
    finally:
        conn.close()


def _demo_auth_snapshot(db_path):
    conn = connect(db_path)
    try:
        user = conn.execute(
            "SELECT password_hash, session_version, must_change_password FROM users WHERE username = 'admin'"
        ).fetchone()
        token = conn.execute(
            "SELECT token_hash, used_at FROM password_reset_tokens ORDER BY created_at DESC LIMIT 1"
        ).fetchone()
        audits = [
            row["action"]
            for row in conn.execute(
                "SELECT action FROM audit_log WHERE action IN ('password_changed', 'password_reset_completed')"
            ).fetchall()
        ]
        return {
            "password_hash": user["password_hash"],
            "session_version": user["session_version"],
            "must_change_password": user["must_change_password"],
            "token_hash": token["token_hash"] if token else None,
            "token_used_at": token["used_at"] if token else None,
            "password_audits": audits,
        }
    finally:
        conn.close()


def test_demo_password_change_and_reset_are_blocked(tmp_path):
    app = _app(tmp_path)
    _seed(app, tmp_path, slug="demo", allow_reserved=True)
    demo_db = tmp_path / "tenants" / "demo.db"

    conn = connect(demo_db)
    try:
        user = conn.execute("SELECT id FROM users WHERE username = 'admin'").fetchone()
        raw_token, _expires = create_password_reset_token(
            conn, user_id=user["id"], created_by_user_id=user["id"]
        )
    finally:
        conn.close()

    before = _demo_auth_snapshot(demo_db)
    client = app.test_client()
    headers = _login(client, "demo")

    change = client.post(
        "/api/t/demo/auth/change-password",
        json={"currentPassword": PASSWORD, "newPassword": "HackedDemoPassword2027!"},
        headers=headers,
    )
    assert change.status_code == 403
    assert change.get_json()["code"] == "DEMO_READ_ONLY"
    assert change.get_json()["error"] == "The public demo organization is read-only."

    reset = client.post(
        "/api/t/demo/auth/complete-reset",
        json={"token": raw_token, "newPassword": "HackedDemoPassword2027!"},
    )
    assert reset.status_code == 403
    assert reset.get_json()["code"] == "DEMO_READ_ONLY"
    assert reset.get_json()["error"] == "The public demo organization is read-only."

    after = _demo_auth_snapshot(demo_db)
    assert after == before

    # Shared demo password still works for App Review.
    relogin = client.post("/api/t/demo/login", json={"username": "admin", "password": PASSWORD})
    assert relogin.status_code == 200


def test_reserved_slugs_block_creation_but_existing_demo_and_lbc_resolve(tmp_path):
    app = _app(tmp_path)
    conn = connect(app.config["DB_PATH"])
    try:
        create_tenant(conn, tmp_path, slug="lbc", name="Lenexa Baptist Church", app_config=app.config, allow_reserved=True)
        create_tenant(conn, tmp_path, slug="demo", name="HallBeacon Demo", app_config=app.config, allow_reserved=True)
        with pytest.raises(ValueError, match="reserved"):
            create_tenant(conn, tmp_path, slug="billing", name="Nope", app_config=app.config)
        with pytest.raises(ValueError, match="reserved"):
            create_tenant(conn, tmp_path, slug="lbc", name="Nope", app_config=app.config)
        assert get_tenant(conn, "lbc")["slug"] == "lbc"
        assert get_tenant(conn, "demo")["slug"] == "demo"
    finally:
        conn.close()

    assert parse_tenant_slug("demo") == "demo"
    assert parse_tenant_slug("lbc") == "lbc"
    assert normalize_tenant_slug("demo") is None
    assert normalize_tenant_slug("signup") is None
    assert normalize_tenant_slug("grace") == "grace"

    client = app.test_client()
    assert client.get("/d/lbc/101").status_code == 200
    assert client.get("/d/demo/101").status_code == 200
    assert client.get("/a/lbc").status_code == 200
    assert client.get("/a/demo").status_code == 200
    assert client.get("/api/t/lbc/state").status_code == 200
    assert client.get("/api/t/demo/state").status_code == 200
    assert client.get("/api/tenants/lbc").get_json()["slug"] == "lbc"
    assert client.get("/api/tenants/demo").get_json()["slug"] == "demo"


def test_owner_billing_contact_and_admin_rbac(tmp_path):
    app = _app(tmp_path)
    _seed(app, tmp_path, slug="grace")
    owner = app.test_client()
    owner_headers = _login(owner, "grace")

    created_admin = owner.post(
        "/api/t/grace/users",
        json={
            "username": "staff",
            "displayName": "Staff Admin",
            "password": "StaffPassword123!",
            "role": "admin",
            "mustChangePassword": False,
        },
        headers=owner_headers,
    )
    assert created_admin.status_code == 201
    created_billing = owner.post(
        "/api/t/grace/users",
        json={
            "username": "treasurer",
            "displayName": "Treasurer",
            "password": "TreasurerPass123!",
            "role": "billing_contact",
            "mustChangePassword": False,
        },
        headers=owner_headers,
    )
    assert created_billing.status_code == 201
    staff_id = created_admin.get_json()["user"]["id"]

    billing = owner.get("/api/t/grace/billing")
    assert billing.status_code == 200
    body = billing.get_json()
    for key in (
        "planTier",
        "maxRooms",
        "currentRooms",
        "billingStatus",
        "billingMethod",
        "poNumber",
        "trialEndsAt",
        "graceUntil",
        "currentPeriodEnd",
    ):
        assert key in body

    admin_client = app.test_client()
    admin_headers = _login(admin_client, "grace", "staff", "StaffPassword123!")
    assert admin_client.get("/api/t/grace/billing").status_code == 403
    assert admin_client.post(
        "/api/t/grace/rooms",
        json={"id": "A1", "name": "Admin Room", "defaultAgeGroupId": "adults"},
        headers=admin_headers,
    ).status_code == 201

    designated = owner.patch(
        f"/api/t/grace/users/{staff_id}",
        json={"isBillingContact": True},
        headers=owner_headers,
    )
    assert designated.status_code == 200
    # Role/flag change bumps session_version, so the staff user must sign in again.
    admin_headers = _login(admin_client, "grace", "staff", "StaffPassword123!")
    assert admin_client.get("/api/t/grace/billing").status_code == 200

    treasurer = app.test_client()
    treasurer_headers = _login(treasurer, "grace", "treasurer", "TreasurerPass123!")
    assert treasurer.get("/api/t/grace/billing").status_code == 200
    assert treasurer.post(
        "/api/t/grace/rooms",
        json={"id": "B1", "name": "Blocked", "defaultAgeGroupId": "adults"},
        headers=treasurer_headers,
    ).status_code == 403

    anon = app.test_client()
    assert anon.get("/api/t/grace/billing").status_code == 401


def test_registry_migration_backfills_lbc_and_demo_and_owner_role(tmp_path):
    registry = tmp_path / "registry.db"
    init_db(registry, seed_sample=False)
    conn = connect(registry)
    try:
        conn.execute(
            """
            INSERT INTO tenants (slug, name, db_filename, is_active, created_at)
            VALUES ('lbc', 'Lenexa Baptist Church', 'lbc.db', 1, '2026-01-01T00:00:00Z')
            """
        )
        conn.execute(
            """
            INSERT INTO tenants (slug, name, db_filename, is_active, created_at)
            VALUES ('demo', 'Demo', 'demo.db', 1, '2026-01-01T00:00:00Z')
            """
        )
        # Simulate a v9 registry by dropping additive billing columns.
        conn.execute("PRAGMA user_version = 9")
        for column in (
            "plan_tier",
            "max_rooms",
            "billing_status",
            "billing_method",
            "po_number",
            "billing_email",
            "trial_ends_at",
            "grace_until",
            "current_period_end",
            "stripe_customer_id",
            "stripe_subscription_id",
        ):
            conn.execute(f"ALTER TABLE tenants DROP COLUMN {column}")
        conn.commit()
    finally:
        conn.close()

    init_db(registry, seed_sample=False)
    init_db(registry, seed_sample=False)
    conn = connect(registry)
    try:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION == 10
        lbc = conn.execute("SELECT * FROM tenants WHERE slug = 'lbc'").fetchone()
        demo = conn.execute("SELECT * FROM tenants WHERE slug = 'demo'").fetchone()
        assert lbc["plan_tier"] == "comped"
        assert lbc["billing_status"] == "comped"
        assert lbc["max_rooms"] is None
        assert demo["plan_tier"] == "demo"
        assert demo["billing_status"] == "demo"
        assert demo["max_rooms"] is None
    finally:
        conn.close()

    tenant_db = tmp_path / "legacy-tenant.db"
    init_db(tenant_db, seed_sample=True)
    conn = connect(tenant_db)
    try:
        conn.execute(
            """
            INSERT INTO users
                (username, display_name, email, password_hash, role, is_active, must_change_password, session_version, created_at)
            VALUES ('legacy', 'Legacy Owner', '', ?, 'super_admin', 1, 0, 1, '2026-01-01T00:00:00Z')
            """,
            (hash_password(PASSWORD),),
        )
        conn.execute("ALTER TABLE users DROP COLUMN is_billing_contact")
        conn.execute("PRAGMA user_version = 8")
        conn.commit()
        room_count = conn.execute("SELECT COUNT(*) FROM rooms").fetchone()[0]
    finally:
        conn.close()

    init_db(tenant_db, seed_sample=False)
    init_db(tenant_db, seed_sample=False)
    conn = connect(tenant_db)
    try:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == 10
        assert conn.execute("SELECT role FROM users WHERE username = 'legacy'").fetchone()[0] == "owner"
        assert conn.execute("SELECT COUNT(*) FROM rooms").fetchone()[0] == room_count
    finally:
        conn.close()


def _set_tenant_fields(app, slug, **fields):
    conn = connect(app.config["DB_PATH"])
    try:
        assignments = ", ".join(f"{key} = ?" for key in fields)
        conn.execute(f"UPDATE tenants SET {assignments} WHERE slug = ?", [*fields.values(), slug])
        conn.commit()
    finally:
        conn.close()


def test_room_cap_enforced_on_all_six_paths(tmp_path):
    app = _app(tmp_path)
    _seed(app, tmp_path, slug="grace", plan_tier="starter", max_rooms=5, billing_status="active")
    client = app.test_client()
    headers = _login(client, "grace")

    # Seed sample already has 4 rooms.
    assert client.post(
        "/api/t/grace/rooms",
        json={"id": "R5", "name": "Room 5", "defaultAgeGroupId": "adults"},
        headers=headers,
    ).status_code == 201
    sixth = client.post(
        "/api/t/grace/rooms",
        json={"id": "R6", "name": "Room 6", "defaultAgeGroupId": "adults"},
        headers=headers,
    )
    assert sixth.status_code == 409
    payload = sixth.get_json()
    assert payload["code"] == "ROOM_LIMIT_EXCEEDED"
    assert payload["maxRooms"] == 5
    assert payload["planTier"] == "starter"
    assert payload["currentRooms"] == 6

    replace_preview = client.post(
        "/api/t/grace/import/preview",
        data={"file": (BytesIO(_xlsx(["A", "B", "C", "D", "E", "F"])), "too-many.xlsx")},
        content_type="multipart/form-data",
        headers=headers,
    )
    assert replace_preview.status_code == 200
    replace_commit = client.post(
        "/api/t/grace/import/commit",
        json={"previewToken": replace_preview.get_json()["previewToken"], "mode": "replace"},
        headers=headers,
    )
    assert replace_commit.status_code == 409
    assert replace_commit.get_json()["code"] == "ROOM_LIMIT_EXCEEDED"
    assert len(client.get("/api/t/grace/state").get_json()["rooms"]) == 5

    merge_preview = client.post(
        "/api/t/grace/import/preview",
        data={"file": (BytesIO(_xlsx(["R5", "NEW1"])), "merge.xlsx")},
        content_type="multipart/form-data",
        headers=headers,
    )
    merge_commit = client.post(
        "/api/t/grace/import/commit",
        json={"previewToken": merge_preview.get_json()["previewToken"], "mode": "merge"},
        headers=headers,
    )
    assert merge_commit.status_code == 409
    assert "NEW1" not in client.get("/api/t/grace/state").get_json()["roomsMap"]

    # Build an over-cap snapshot while temporarily unlimited, then restore the cap.
    _set_tenant_fields(app, "grace", max_rooms=None)
    unlimited_preview = client.post(
        "/api/t/grace/import/preview",
        data={"file": (BytesIO(_xlsx(["A", "B", "C", "D", "E", "F"])), "six.xlsx")},
        content_type="multipart/form-data",
        headers=headers,
    )
    unlimited_commit = client.post(
        "/api/t/grace/import/commit",
        json={"previewToken": unlimited_preview.get_json()["previewToken"], "mode": "replace"},
        headers=headers,
    )
    assert unlimited_commit.status_code == 200
    snap_id = unlimited_commit.get_json()["snapshotId"]
    # Snapshot is the pre-import 5-room state; import a 6-room file after shrinking back to 5 rooms.
    _set_tenant_fields(app, "grace", max_rooms=5)
    # Recreate a 6-room snapshot payload by rolling is blocked after we first restore 5 rooms.
    # Use the snapshot captured before the 6-room replace: it has 5 rooms, which is allowed.
    # Create a dedicated over-cap snapshot row.
    tenant_conn = connect(tmp_path / "tenants" / "grace.db")
    try:
        rooms = [dict(r) for r in tenant_conn.execute("SELECT * FROM rooms").fetchall()]
        extra = dict(rooms[0])
        extra["id"] = "ZZZ"
        extra["name"] = "Overflow"
        payload = {"rooms": rooms + [extra], "classes": []}
        import json

        tenant_conn.execute(
            """
            INSERT INTO import_snapshots (filename, source_type, summary_json, payload_json, created_by_ip, created_at)
            VALUES ('overflow.json', 'xlsx', '{}', ?, '', '2026-01-01T00:00:00Z')
            """,
            (json.dumps(payload),),
        )
        tenant_conn.commit()
        overflow_id = tenant_conn.execute("SELECT MAX(id) FROM import_snapshots").fetchone()[0]
        before_rooms = tenant_conn.execute("SELECT COUNT(*) FROM rooms").fetchone()[0]
    finally:
        tenant_conn.close()

    rollback = client.post(f"/api/t/grace/import/rollback/{overflow_id}", headers=headers)
    assert rollback.status_code == 409
    tenant_conn = connect(tmp_path / "tenants" / "grace.db")
    try:
        assert tenant_conn.execute("SELECT COUNT(*) FROM rooms").fetchone()[0] == before_rooms
    finally:
        tenant_conn.close()

    replace_sched = client.post(
        "/api/t/grace/schedule/replace",
        json={
            "roomsMap": {f"X{i}": {"name": f"X{i}", "ageGroup": "Adults"} for i in range(1, 8)},
            "scheduleList": [
                {"room": "X1", "day": "Sunday", "start": "09:00", "end": "10:00", "title": "Too many"}
            ],
        },
        headers=headers,
    )
    assert replace_sched.status_code == 409
    assert replace_sched.get_json()["code"] == "ROOM_LIMIT_EXCEEDED"

    # CLI import-db path: source DB with more rooms than --max-rooms.
    source_db = tmp_path / "source.db"
    init_db(source_db, seed_sample=True)
    env = os.environ.copy()
    env.update(
        {
            "DATA_DIR": str(tmp_path / "cli-data"),
            "DB_PATH": str(tmp_path / "cli-data" / "registry.db"),
            "MULTI_TENANT_ONLY": "true",
        }
    )
    (tmp_path / "cli-data").mkdir()
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "app.cli",
            "create-tenant",
            "--slug",
            "capped",
            "--name",
            "Capped",
            "--import-db",
            str(source_db),
            "--max-rooms",
            "2",
            "--plan-tier",
            "starter",
        ],
        cwd=str(Path(__file__).resolve().parent.parent),
        env=env,
        capture_output=True,
        text=True,
    )
    assert proc.returncode != 0
    assert "ROOM_LIMIT_EXCEEDED" in (proc.stderr + proc.stdout) or "limited to" in (proc.stderr + proc.stdout)


def test_can_change_plan_pre_downgrade_gate():
    assert can_change_plan(5, 5)["ok"] is True
    assert can_change_plan(4, None)["ok"] is True
    blocked = can_change_plan(6, 5)
    assert blocked["ok"] is False
    assert blocked["roomsToRemove"] == 1
    assert blocked["code"] == "ROOM_LIMIT_EXCEEDED"


def test_cli_can_view_and_update_tenant_plan(tmp_path):
    env = os.environ.copy()
    data_dir = tmp_path / "cli"
    data_dir.mkdir()
    env.update(
        {
            "DATA_DIR": str(data_dir),
            "DB_PATH": str(data_dir / "registry.db"),
            "INITIAL_ADMIN_PASSWORD": PASSWORD,
        }
    )
    root = str(Path(__file__).resolve().parent.parent)
    created = subprocess.run(
        [sys.executable, "-m", "app.cli", "create-tenant", "--slug", "grace", "--name", "Grace", "--admin-password", PASSWORD],
        cwd=root,
        env=env,
        capture_output=True,
        text=True,
    )
    assert created.returncode == 0, created.stderr
    updated = subprocess.run(
        [
            sys.executable,
            "-m",
            "app.cli",
            "update-tenant",
            "--slug",
            "grace",
            "--plan-tier",
            "standard",
            "--max-rooms",
            "15",
            "--billing-status",
            "active",
            "--billing-method",
            "invoice_po",
            "--po-number",
            "PO-100",
        ],
        cwd=root,
        env=env,
        capture_output=True,
        text=True,
    )
    assert updated.returncode == 0, updated.stderr
    shown = subprocess.run(
        [sys.executable, "-m", "app.cli", "show-tenant", "--slug", "grace"],
        cwd=root,
        env=env,
        capture_output=True,
        text=True,
    )
    assert shown.returncode == 0, shown.stderr
    assert "standard" in shown.stdout
    assert "15" in shown.stdout
    assert "invoice_po" in shown.stdout
    assert "PO-100" in shown.stdout


def _tenant(**kwargs):
    base = {
        "billing_status": "past_due",
        "billing_method": "card",
        "plan_tier": "standard",
        "grace_until": None,
        "trial_ends_at": None,
        "current_period_end": None,
    }
    base.update(kwargs)
    return base


def test_grace_period_state_evaluation():
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    tenant = _tenant(current_period_end=start.isoformat())

    day_1 = evaluate_billing_access(tenant, now=start + timedelta(hours=2))
    assert day_1["state"] == "warning"
    assert day_1["writesAllowed"] is True
    assert day_1["displaysLive"] is True

    day_14 = evaluate_billing_access(tenant, now=start + timedelta(days=13, hours=1))
    assert day_14["state"] == "warning"
    assert day_14["writesAllowed"] is True

    day_15 = evaluate_billing_access(tenant, now=start + timedelta(days=14, hours=1))
    assert day_15["state"] == "read_only"
    assert day_15["writesAllowed"] is False
    assert day_15["displaysLive"] is True

    day_30 = evaluate_billing_access(tenant, now=start + timedelta(days=30, hours=1))
    assert day_30["state"] == "suspended"
    assert day_30["displaysLive"] is False

    trial = _tenant(
        billing_status="trialing",
        trial_ends_at=start.isoformat(),
        current_period_end=None,
    )
    assert evaluate_billing_access(trial, now=start + timedelta(days=2))["state"] == "warning"

    canceled = _tenant(
        billing_status="canceled",
        current_period_end=start.isoformat(),
    )
    assert evaluate_billing_access(canceled, now=start - timedelta(days=1))["displaysLive"] is True
    assert evaluate_billing_access(canceled, now=start + timedelta(days=20))["state"] == "read_only"

    assert evaluate_billing_access(_tenant(billing_status="comped"))["displaysLive"] is True
    assert evaluate_billing_access(_tenant(billing_status="demo"))["exempt"] is True
    ach = evaluate_billing_access(
        _tenant(billing_method="ach", current_period_end=start.isoformat()),
        now=start + timedelta(days=40),
    )
    assert ach["displaysLive"] is True
    assert ach["reason"] == "ach_processing"


def test_grace_read_only_blocks_admin_writes(tmp_path):
    app = _app(tmp_path)
    _seed(app, tmp_path, slug="grace")
    start = datetime.now(timezone.utc) - timedelta(days=16)
    _set_tenant_fields(
        app,
        "grace",
        billing_status="past_due",
        billing_method="card",
        current_period_end=start.isoformat(),
        plan_tier="standard",
        max_rooms=15,
    )
    client = app.test_client()
    headers = _login(client, "grace")
    blocked = client.post(
        "/api/t/grace/rooms",
        json={"id": "LATE", "name": "Late", "defaultAgeGroupId": "adults"},
        headers=headers,
    )
    assert blocked.status_code == 403
    assert blocked.get_json()["code"] == "BILLING_READ_ONLY"
    state = client.get("/api/t/grace/state").get_json()
    assert state["displaySuspended"] is False
