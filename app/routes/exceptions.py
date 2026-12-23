import sqlite3

from flask import Blueprint, current_app, jsonify, request

from app.db import bump_state_version, get_db, utc_now_iso, write_transaction
from app.routes.auth import require_admin
from app.services.audit import log_audit
from app.services.exceptions import (
    EXCEPTION_LABEL_MAX,
    NOTICE_MESSAGE_MAX,
    VALID_EXCEPTION_KINDS,
    list_exception_slots,
    list_room_notices,
    list_schedule_exceptions,
    replace_exception_slots,
    require_max_length,
    resolve_notice_expiry,
    serialize_exception,
    serialize_notice,
    validate_override_slots,
    validate_scope_and_room,
)
from app.services.schedule import get_church_today, normalize_date


exceptions_bp = Blueprint("exceptions", __name__)


def _load_exception(db, exception_id: int):
    row = db.execute("SELECT * FROM schedule_exceptions WHERE id = ?", (exception_id,)).fetchone()
    if not row:
        return None
    slots = list_exception_slots(db, exception_id) if row["kind"] == "override" else []
    return serialize_exception(row, slots=slots)


@exceptions_bp.route("/api/schedule-exceptions", methods=["GET"])
def list_exceptions_route():
    db = get_db()
    return jsonify({"exceptions": list_schedule_exceptions(db)})


@exceptions_bp.route("/api/schedule-exceptions", methods=["POST"])
@require_admin
def create_exception():
    body = request.get_json(silent=True) or {}
    if not isinstance(body, dict):
        return jsonify({"error": "Invalid JSON body"}), 400

    db = get_db()
    date_val = normalize_date(body.get("date"))
    if not date_val:
        return jsonify({"error": "date must be YYYY-MM-DD"}), 400

    kind = str(body.get("kind") or "").strip().lower()
    if kind not in VALID_EXCEPTION_KINDS:
        return jsonify({"error": "kind must be 'closed' or 'override'"}), 400

    scope, room_id, scope_err = validate_scope_and_room(db, body)
    if scope_err:
        return jsonify({"error": scope_err}), 400
    if scope == "org" and kind != "closed":
        return jsonify({"error": "Organization-wide exceptions can only mark the campus closed"}), 400

    label, label_err = require_max_length(body.get("label"), EXCEPTION_LABEL_MAX, "label")
    if label_err:
        return jsonify({"error": label_err}), 400
    slots = []
    if kind == "override":
        slots, slot_err = validate_override_slots(db, body.get("slots"))
        if slot_err:
            return jsonify({"error": slot_err}), 400

    now = utc_now_iso()
    try:
        with write_transaction(db):
            cur = db.execute(
                """
                INSERT INTO schedule_exceptions
                    (exception_date, scope, room_id, kind, label, version, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, 1, ?, ?)
                """,
                (date_val, scope, room_id, kind, label, now, now),
            )
            exception_id = cur.lastrowid
            if kind == "override":
                replace_exception_slots(db, exception_id, slots)
            state_version = bump_state_version(db)
            log_audit(
                db,
                action="schedule_exception_created",
                target_type="schedule_exception",
                target_id=str(exception_id),
                details={"date": date_val, "scope": scope, "roomId": room_id, "kind": kind, "label": label},
            )
            payload = _load_exception(db, exception_id)
    except sqlite3.IntegrityError:
        target = "organization" if scope == "org" else f"room '{room_id}'"
        return jsonify({"error": f"A {kind} exception already exists for this {target} on {date_val}"}), 409

    return jsonify({"ok": True, "exception": payload, "stateVersion": state_version}), 201


@exceptions_bp.route("/api/schedule-exceptions/<int:exception_id>", methods=["PATCH"])
@require_admin
def update_exception(exception_id: int):
    body = request.get_json(silent=True) or {}
    if not isinstance(body, dict):
        return jsonify({"error": "Invalid JSON body"}), 400

    db = get_db()
    existing = db.execute("SELECT * FROM schedule_exceptions WHERE id = ?", (exception_id,)).fetchone()
    if not existing:
        return jsonify({"error": "Schedule exception not found"}), 404

    date_val = existing["exception_date"]
    if "date" in body:
        date_val = normalize_date(body.get("date"))
        if not date_val:
            return jsonify({"error": "date must be YYYY-MM-DD"}), 400

    kind = existing["kind"]
    if "kind" in body:
        kind = str(body.get("kind") or "").strip().lower()
        if kind not in VALID_EXCEPTION_KINDS:
            return jsonify({"error": "kind must be 'closed' or 'override'"}), 400

    scope = existing["scope"]
    room_id = existing["room_id"]
    if "scope" in body or "roomId" in body or "room" in body:
        merged = {"scope": body.get("scope", scope), "roomId": body.get("roomId", body.get("room", room_id))}
        scope, room_id, scope_err = validate_scope_and_room(db, merged)
        if scope_err:
            return jsonify({"error": scope_err}), 400
    if scope == "org" and kind != "closed":
        return jsonify({"error": "Organization-wide exceptions can only mark the campus closed"}), 400

    label = existing["label"]
    if "label" in body:
        label, label_err = require_max_length(body.get("label"), EXCEPTION_LABEL_MAX, "label")
        if label_err:
            return jsonify({"error": label_err}), 400

    slots = None
    if kind == "override":
        raw_slots = body.get("slots")
        if raw_slots is None:
            raw_slots = list_exception_slots(db, exception_id)
        slots, slot_err = validate_override_slots(db, raw_slots)
        if slot_err:
            return jsonify({"error": slot_err}), 400

    now = utc_now_iso()
    try:
        with write_transaction(db):
            db.execute(
                """
                UPDATE schedule_exceptions
                SET exception_date = ?, scope = ?, room_id = ?, kind = ?, label = ?,
                    version = version + 1, updated_at = ?
                WHERE id = ?
                """,
                (date_val, scope, room_id, kind, label, now, exception_id),
            )
            if kind == "override":
                replace_exception_slots(db, exception_id, slots or [])
            else:
                db.execute("DELETE FROM schedule_exception_slots WHERE exception_id = ?", (exception_id,))
            state_version = bump_state_version(db)
            log_audit(
                db,
                action="schedule_exception_updated",
                target_type="schedule_exception",
                target_id=str(exception_id),
                details={"date": date_val, "scope": scope, "roomId": room_id, "kind": kind},
            )
            payload = _load_exception(db, exception_id)
    except sqlite3.IntegrityError:
        target = "organization" if scope == "org" else f"room '{room_id}'"
        return jsonify({"error": f"An exception already exists for this {target} on {date_val}"}), 409

    return jsonify({"ok": True, "exception": payload, "stateVersion": state_version})


@exceptions_bp.route("/api/schedule-exceptions/<int:exception_id>", methods=["DELETE"])
@require_admin
def delete_exception(exception_id: int):
    db = get_db()
    with write_transaction(db):
        existing = db.execute("SELECT * FROM schedule_exceptions WHERE id = ?", (exception_id,)).fetchone()
        if not existing:
            return jsonify({"error": "Schedule exception not found"}), 404
        db.execute("DELETE FROM schedule_exceptions WHERE id = ?", (exception_id,))
        state_version = bump_state_version(db)
        log_audit(
            db,
            action="schedule_exception_deleted",
            target_type="schedule_exception",
            target_id=str(exception_id),
            details={"date": existing["exception_date"], "scope": existing["scope"], "roomId": existing["room_id"]},
        )
    return jsonify({"ok": True, "deletedId": exception_id, "stateVersion": state_version})


@exceptions_bp.route("/api/room-notices", methods=["GET"])
def list_notices_route():
    db = get_db()
    return jsonify({"notices": list_room_notices(db)})


@exceptions_bp.route("/api/room-notices", methods=["POST"])
@require_admin
def create_notice():
    body = request.get_json(silent=True) or {}
    if not isinstance(body, dict):
        return jsonify({"error": "Invalid JSON body"}), 400

    db = get_db()
    scope, room_id, scope_err = validate_scope_and_room(db, body)
    if scope_err:
        return jsonify({"error": scope_err}), 400

    message, message_err = require_max_length(body.get("message"), NOTICE_MESSAGE_MAX, "message")
    if message_err:
        return jsonify({"error": message_err}), 400
    if not message:
        return jsonify({"error": "message is required"}), 400

    today_str = get_church_today(db, default_tz=current_app.config["CHURCH_TIMEZONE"])
    expires_at, exp_err = resolve_notice_expiry(
        db, body, today_str, default_tz=current_app.config["CHURCH_TIMEZONE"]
    )
    if exp_err:
        return jsonify({"error": exp_err}), 400

    now = utc_now_iso()
    with write_transaction(db):
        cur = db.execute(
            """
            INSERT INTO room_notices (scope, room_id, message, expires_at, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (scope, room_id, message, expires_at, now, now),
        )
        notice_id = cur.lastrowid
        state_version = bump_state_version(db)
        log_audit(
            db,
            action="room_notice_created",
            target_type="room_notice",
            target_id=str(notice_id),
            details={"scope": scope, "roomId": room_id, "expiresAt": expires_at},
        )
        row = db.execute("SELECT * FROM room_notices WHERE id = ?", (notice_id,)).fetchone()

    return jsonify({"ok": True, "notice": serialize_notice(row), "stateVersion": state_version}), 201


@exceptions_bp.route("/api/room-notices/<int:notice_id>", methods=["PATCH"])
@require_admin
def update_notice(notice_id: int):
    body = request.get_json(silent=True) or {}
    if not isinstance(body, dict):
        return jsonify({"error": "Invalid JSON body"}), 400

    db = get_db()
    existing = db.execute("SELECT * FROM room_notices WHERE id = ?", (notice_id,)).fetchone()
    if not existing:
        return jsonify({"error": "Room notice not found"}), 404

    scope = existing["scope"]
    room_id = existing["room_id"]
    if "scope" in body or "roomId" in body or "room" in body:
        merged = {"scope": body.get("scope", scope), "roomId": body.get("roomId", body.get("room", room_id))}
        scope, room_id, scope_err = validate_scope_and_room(db, merged)
        if scope_err:
            return jsonify({"error": scope_err}), 400

    message = existing["message"]
    if "message" in body:
        message, message_err = require_max_length(body.get("message"), NOTICE_MESSAGE_MAX, "message")
        if message_err:
            return jsonify({"error": message_err}), 400
        if not message:
            return jsonify({"error": "message is required"}), 400

    expires_at = existing["expires_at"]
    if any(k in body for k in ("expiresAt", "expiresPreset", "expiresLocal")):
        today_str = get_church_today(db, default_tz=current_app.config["CHURCH_TIMEZONE"])
        expires_at, exp_err = resolve_notice_expiry(
            db, body, today_str, default_tz=current_app.config["CHURCH_TIMEZONE"]
        )
        if exp_err:
            return jsonify({"error": exp_err}), 400

    now = utc_now_iso()
    with write_transaction(db):
        db.execute(
            """
            UPDATE room_notices
            SET scope = ?, room_id = ?, message = ?, expires_at = ?, updated_at = ?
            WHERE id = ?
            """,
            (scope, room_id, message, expires_at, now, notice_id),
        )
        state_version = bump_state_version(db)
        log_audit(
            db,
            action="room_notice_updated",
            target_type="room_notice",
            target_id=str(notice_id),
            details={"scope": scope, "roomId": room_id, "expiresAt": expires_at},
        )
        row = db.execute("SELECT * FROM room_notices WHERE id = ?", (notice_id,)).fetchone()

    return jsonify({"ok": True, "notice": serialize_notice(row), "stateVersion": state_version})


@exceptions_bp.route("/api/room-notices/<int:notice_id>", methods=["DELETE"])
@require_admin
def delete_notice(notice_id: int):
    db = get_db()
    with write_transaction(db):
        existing = db.execute("SELECT id FROM room_notices WHERE id = ?", (notice_id,)).fetchone()
        if not existing:
            return jsonify({"error": "Room notice not found"}), 404
        db.execute("DELETE FROM room_notices WHERE id = ?", (notice_id,))
        state_version = bump_state_version(db)
        log_audit(
            db,
            action="room_notice_deleted",
            target_type="room_notice",
            target_id=str(notice_id),
            details={},
        )
    return jsonify({"ok": True, "deletedId": notice_id, "stateVersion": state_version})
