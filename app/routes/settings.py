from datetime import datetime, timedelta, timezone
import json
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from flask import Blueprint, current_app, jsonify, request

from app.db import bump_state_version, get_db, write_transaction
from app.routes.auth import require_admin
from app.services.audit import log_audit
from app.services.schedule import (
    VALID_OVERNIGHT_OVERRIDES,
    get_settings_dict,
    normalize_overnight_config,
)


settings_bp = Blueprint("settings", __name__)


@settings_bp.route("/api/settings", methods=["GET"])
def get_settings():
    db = get_db()
    return jsonify(get_settings_dict(db, default_tz=current_app.config["CHURCH_TIMEZONE"]))


@settings_bp.route("/api/settings", methods=["PATCH"])
@require_admin
def update_settings():
    body = request.get_json(silent=True) or {}
    if not isinstance(body, dict):
        return jsonify({"error": "Invalid JSON body"}), 400

    db = get_db()
    updates = {}
    if "theme" in body:
        theme = str(body["theme"] or "").strip().lower()
        if theme not in ("dark", "light"):
            return jsonify({"error": "Theme must be 'dark' or 'light'"}), 400
        updates["theme"] = theme

    if "timezone" in body:
        tz = str(body["timezone"] or "").strip()
        try:
            ZoneInfo(tz)
        except (ZoneInfoNotFoundError, ValueError):
            return jsonify({"error": f"Invalid IANA timezone: {tz!r}"}), 400
        updates["timezone"] = tz

    if "showLogo" in body:
        updates["show_logo"] = "1" if body["showLogo"] else "0"

    if "overnight" in body:
        current_overnight = get_settings_dict(
            db, default_tz=current_app.config["CHURCH_TIMEZONE"]
        )["overnight"]
        merged = dict(current_overnight)
        if isinstance(body["overnight"], dict):
            merged.update(body["overnight"])
        else:
            return jsonify({"error": "overnight must be an object"}), 400
        norm_overnight, err = normalize_overnight_config(merged, strict=True)
        if err:
            return jsonify({"error": err}), 400
        updates["overnight_config"] = json.dumps(norm_overnight)

    with write_transaction(db):
        for key, value in updates.items():
            db.execute(
                "INSERT INTO app_settings (key, value) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, value),
            )
        state_version = bump_state_version(db)
        if updates:
            audit_details = {
                k: ("[updated]" if k == "overnight_config" else v) for k, v in updates.items()
            }
            log_audit(
                db,
                action="settings_updated",
                target_type="settings",
                target_id="app",
                details=audit_details,
            )

    return jsonify(
        {
            "ok": True,
            "settings": get_settings_dict(db, default_tz=current_app.config["CHURCH_TIMEZONE"]),
            "stateVersion": state_version,
        }
    )


@settings_bp.route("/api/settings/overnight", methods=["PATCH"])
@require_admin
def update_overnight_schedule():
    body = request.get_json(silent=True) or {}
    if not isinstance(body, dict):
        return jsonify({"error": "Invalid JSON body"}), 400

    db = get_db()
    current_overnight = get_settings_dict(
        db, default_tz=current_app.config["CHURCH_TIMEZONE"]
    )["overnight"]

    merged = dict(current_overnight)
    if "enabled" in body:
        merged["enabled"] = bool(body["enabled"])
    if "days" in body:
        if not isinstance(body["days"], dict):
            return jsonify({"error": "overnight.days must be an object keyed by day of week"}), 400
        merged_days = dict(current_overnight["days"])
        merged_days.update(body["days"])
        merged["days"] = merged_days
    if "overrideMode" in body:
        merged["overrideMode"] = body["overrideMode"]
    if "overrideUntil" in body:
        merged["overrideUntil"] = body["overrideUntil"]

    norm_overnight, err = normalize_overnight_config(merged, strict=True)
    if err:
        return jsonify({"error": err}), 400

    with write_transaction(db):
        db.execute(
            "INSERT INTO app_settings (key, value) VALUES ('overnight_config', ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (json.dumps(norm_overnight),),
        )
        state_version = bump_state_version(db)
        log_audit(
            db,
            action="overnight_schedule_updated",
            target_type="settings",
            target_id="overnight",
            details={
                "enabled": norm_overnight["enabled"],
                "enabledDays": [d for d, cfg in norm_overnight["days"].items() if cfg["enabled"]],
            },
        )

    settings = get_settings_dict(db, default_tz=current_app.config["CHURCH_TIMEZONE"])
    return jsonify(
        {
            "ok": True,
            "overnight": settings["overnight"],
            "settings": settings,
            "stateVersion": state_version,
        }
    )


@settings_bp.route("/api/settings/overnight/override", methods=["POST"])
@require_admin
def update_overnight_override():
    body = request.get_json(silent=True) or {}
    if not isinstance(body, dict):
        return jsonify({"error": "Invalid JSON body"}), 400

    mode = str(body.get("mode") or "").strip().lower()
    if mode not in VALID_OVERNIGHT_OVERRIDES:
        return (
            jsonify(
                {"error": f"mode must be one of: {', '.join(VALID_OVERNIGHT_OVERRIDES)}"}
            ),
            400,
        )

    override_until = None
    duration_minutes = body.get("durationMinutes")
    if mode != "auto" and duration_minutes not in (None, ""):
        if isinstance(duration_minutes, bool):
            return jsonify({"error": "durationMinutes must be a positive number of minutes"}), 400
        try:
            mins = int(duration_minutes)
        except (TypeError, ValueError):
            return jsonify({"error": "durationMinutes must be a positive number of minutes"}), 400
        if mins < 1 or mins > 10080:
            return jsonify({"error": "durationMinutes must be between 1 and 10080 (7 days)"}), 400
        override_until = (
            datetime.now(timezone.utc) + timedelta(minutes=mins)
        ).replace(microsecond=0).isoformat()

    db = get_db()
    current_overnight = get_settings_dict(
        db, default_tz=current_app.config["CHURCH_TIMEZONE"]
    )["overnight"]
    merged = dict(current_overnight)
    merged["overrideMode"] = mode
    merged["overrideUntil"] = override_until

    norm_overnight, err = normalize_overnight_config(merged, strict=True)
    if err:
        return jsonify({"error": err}), 400

    with write_transaction(db):
        db.execute(
            "INSERT INTO app_settings (key, value) VALUES ('overnight_config', ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (json.dumps(norm_overnight),),
        )
        state_version = bump_state_version(db)
        log_audit(
            db,
            action="overnight_override_updated",
            target_type="settings",
            target_id="overnight",
            details={
                "mode": norm_overnight["overrideMode"],
                "overrideUntil": norm_overnight["overrideUntil"],
            },
        )

    settings = get_settings_dict(db, default_tz=current_app.config["CHURCH_TIMEZONE"])
    return jsonify(
        {
            "ok": True,
            "overnight": settings["overnight"],
            "settings": settings,
            "stateVersion": state_version,
        }
    )
