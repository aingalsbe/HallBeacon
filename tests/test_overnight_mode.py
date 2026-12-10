from datetime import datetime, timedelta, timezone

import pytest

from app import create_app
from app.services.schedule import (
    default_overnight_config,
    is_overnight_blackout_active,
    normalize_overnight_config,
)


def _login(client, username="admin", password="TestPassword123!"):
    res = client.post("/api/login", json={"username": username, "password": password})
    assert res.status_code == 200, res.get_data(as_text=True)
    return {"X-CSRF-Token": res.get_json()["csrfToken"]}


@pytest.fixture
def app_instance(tmp_path):
    return create_app(
        {
            "TESTING": True,
            "DB_PATH": tmp_path / "overnight.db",
            "DATA_DIR": tmp_path,
            "LEGACY_JSON_PATH": tmp_path / "none.json",
            "INITIAL_ADMIN_USERNAME": "admin",
            "INITIAL_ADMIN_PASSWORD": "TestPassword123!",
            "SECRET_KEY": "overnight-test-secret-key-at-least-32-bytes!",
        }
    )


def test_overnight_wrap_around_and_day_specific_rules():
    cfg = default_overnight_config()
    # Disabled by default
    active, reason = is_overnight_blackout_active(cfg, "Friday", "22:00")
    assert active is False and reason == "disabled"

    # Enable schedule: Friday 21:00 -> 09:00 (Saturday morning), Saturday 21:00 -> 07:30 (Sunday morning)
    cfg["enabled"] = True
    cfg["days"]["Thursday"] = {"enabled": False, "start": "21:00", "end": "08:00"}
    cfg["days"]["Friday"] = {"enabled": True, "start": "21:00", "end": "09:00"}
    cfg["days"]["Saturday"] = {"enabled": True, "start": "21:00", "end": "07:30"}
    cfg["days"]["Sunday"] = {"enabled": True, "start": "13:00", "end": "15:00"}  # Same-day window
    cfg["days"]["Monday"] = {"enabled": True, "start": "00:00", "end": "00:00"}  # All-day blank

    # Friday morning: Thursday was disabled, so Friday 07:00 is awake
    assert is_overnight_blackout_active(cfg, "Friday", "07:00") == (False, "awake")
    # Friday 20:59 awake, 21:00 blackout starts
    assert is_overnight_blackout_active(cfg, "Friday", "20:59") == (False, "awake")
    assert is_overnight_blackout_active(cfg, "Friday", "21:00") == (True, "schedule_tonight")
    assert is_overnight_blackout_active(cfg, "Friday", "23:59") == (True, "schedule_tonight")

    # Saturday morning inherits Friday's 09:00 wake time!
    assert is_overnight_blackout_active(cfg, "Saturday", "00:00") == (True, "schedule_overnight_wrap")
    assert is_overnight_blackout_active(cfg, "Saturday", "08:59") == (True, "schedule_overnight_wrap")
    assert is_overnight_blackout_active(cfg, "Saturday", "09:00") == (False, "awake")
    assert is_overnight_blackout_active(cfg, "Saturday", "20:59") == (False, "awake")
    assert is_overnight_blackout_active(cfg, "Saturday", "21:00") == (True, "schedule_tonight")

    # Sunday morning inherits Saturday's 07:30 wake time!
    assert is_overnight_blackout_active(cfg, "Sunday", "07:29") == (True, "schedule_overnight_wrap")
    assert is_overnight_blackout_active(cfg, "Sunday", "07:30") == (False, "awake")

    # Sunday same-day window 13:00 - 15:00
    assert is_overnight_blackout_active(cfg, "Sunday", "12:59") == (False, "awake")
    assert is_overnight_blackout_active(cfg, "Sunday", "13:00") == (True, "schedule_same_day")
    assert is_overnight_blackout_active(cfg, "Sunday", "14:59") == (True, "schedule_same_day")
    assert is_overnight_blackout_active(cfg, "Sunday", "15:00") == (False, "awake")

    # Monday all-day (start == end)
    assert is_overnight_blackout_active(cfg, "Monday", "10:00") == (True, "schedule_all_day")


def test_overnight_override_precedence_and_expiration():
    now_utc = datetime(2027, 6, 15, 3, 0, 0, tzinfo=timezone.utc)
    cfg = default_overnight_config()
    cfg["enabled"] = True

    # Normally blacked out at Friday 22:00
    assert is_overnight_blackout_active(cfg, "Friday", "22:00", now_utc=now_utc)[0] is True

    # force_awake overrides schedule until overrideUntil
    cfg["overrideMode"] = "force_awake"
    cfg["overrideUntil"] = (now_utc + timedelta(hours=2)).isoformat()
    assert is_overnight_blackout_active(cfg, "Friday", "22:00", now_utc=now_utc) == (False, "override_awake")

    # Once expired, falls back to schedule automatically
    after_expiry = now_utc + timedelta(hours=2, minutes=1)
    assert is_overnight_blackout_active(cfg, "Friday", "22:00", now_utc=after_expiry) == (True, "schedule_tonight")

    # force_blackout overrides even when master schedule is disabled
    cfg["enabled"] = False
    cfg["overrideMode"] = "force_blackout"
    cfg["overrideUntil"] = None
    assert is_overnight_blackout_active(cfg, "Sunday", "10:00", now_utc=now_utc) == (True, "override_blackout")


def test_overnight_api_endpoints_state_sync_and_audit(app_instance):
    c = app_instance.test_client()

    # Unauthenticated writes blocked
    assert c.patch("/api/settings/overnight", json={"enabled": True}).status_code == 401
    assert c.post("/api/settings/overnight/override", json={"mode": "force_awake"}).status_code == 401

    # Public /api/state includes default overnight config
    init_state = c.get("/api/state").get_json()
    assert "overnight" in init_state["settings"]
    assert init_state["settings"]["overnight"]["enabled"] is False
    assert init_state["settings"]["overnight"]["overrideMode"] == "auto"

    headers = _login(c)

    # Validation rejects bad time or unknown day
    bad_day = c.patch(
        "/api/settings/overnight",
        json={"enabled": True, "days": {"Funday": {"enabled": True, "start": "21:00", "end": "08:00"}}},
        headers=headers,
    )
    assert bad_day.status_code == 400

    bad_time = c.patch(
        "/api/settings/overnight",
        json={"enabled": True, "days": {"Friday": {"enabled": True, "start": "25:99", "end": "09:00"}}},
        headers=headers,
    )
    assert bad_time.status_code == 400

    # Save valid per-day overnight schedule
    save_res = c.patch(
        "/api/settings/overnight",
        json={
            "enabled": True,
            "days": {
                "Friday": {"enabled": True, "start": "21:00", "end": "09:00"},
                "Saturday": {"enabled": True, "start": "22:00", "end": "07:00"},
                "Wednesday": {"enabled": False, "start": "21:00", "end": "08:00"},
            },
        },
        headers=headers,
    )
    assert save_res.status_code == 200
    saved = save_res.get_json()["overnight"]
    assert saved["enabled"] is True
    assert saved["days"]["Friday"] == {"enabled": True, "start": "21:00", "end": "09:00"}
    assert saved["days"]["Saturday"] == {"enabled": True, "start": "22:00", "end": "07:00"}
    assert saved["days"]["Wednesday"]["enabled"] is False

    # Trigger immediate Wake override for 120 minutes
    ov_res = c.post(
        "/api/settings/overnight/override",
        json={"mode": "force_awake", "durationMinutes": 120},
        headers=headers,
    )
    assert ov_res.status_code == 200
    ov = ov_res.get_json()["overnight"]
    assert ov["overrideMode"] == "force_awake"
    assert ov["overrideUntil"] is not None

    # Saving a schedule tweak preserves the active override unless override is explicitly passed
    save_res2 = c.patch(
        "/api/settings/overnight",
        json={"enabled": True, "days": {"Sunday": {"enabled": True, "start": "20:30", "end": "07:45"}}},
        headers=headers,
    )
    assert save_res2.status_code == 200
    assert save_res2.get_json()["overnight"]["overrideMode"] == "force_awake"

    # Public /api/state reflects updated overnight settings immediately
    state = c.get("/api/state").get_json()
    assert state["settings"]["overnight"]["overrideMode"] == "force_awake"
    assert state["settings"]["overnight"]["days"]["Sunday"]["start"] == "20:30"

    # Resume schedule clears override
    resume_res = c.post(
        "/api/settings/overnight/override",
        json={"mode": "auto"},
        headers=headers,
    )
    assert resume_res.status_code == 200
    assert resume_res.get_json()["overnight"]["overrideMode"] == "auto"
    assert resume_res.get_json()["overnight"]["overrideUntil"] is None

    # Audit log recorded both overnight actions
    audit = c.get("/api/audit?limit=10", headers=headers).get_json()["entries"]
    actions = {entry["action"] for entry in audit}
    assert "overnight_schedule_updated" in actions
    assert "overnight_override_updated" in actions


def test_normalize_overnight_config_handles_corrupt_gracefully():
    norm, err = normalize_overnight_config("not-a-dict", strict=False)
    assert err is None
    assert norm["enabled"] is False
    assert len(norm["days"]) == 7
