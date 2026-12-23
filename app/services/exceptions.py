from datetime import datetime, timedelta, timezone
import sqlite3
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.services.schedule import (
    get_church_timezone_name,
    normalize_date,
    normalize_time,
    resolve_age_group_id,
)


VALID_SCOPES = ("org", "room")
VALID_EXCEPTION_KINDS = ("closed", "override")
NOTICE_MESSAGE_MAX = 140
EXCEPTION_LABEL_MAX = 80
SLOT_TITLE_MAX = 140
MAX_OVERRIDE_SLOTS = 12


def parse_utc_iso(raw_value) -> datetime | None:
    if raw_value is None:
        return None
    text = str(raw_value).strip()
    if not text:
        return None
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def church_zoneinfo(conn: sqlite3.Connection, default_tz: str = "America/Chicago") -> ZoneInfo:
    tz_name = get_church_timezone_name(conn, default_tz=default_tz)
    try:
        return ZoneInfo(tz_name)
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo("America/Chicago")


def local_wall_time_to_utc_iso(
    conn: sqlite3.Connection,
    date_str: str,
    time_str: str,
    default_tz: str = "America/Chicago",
) -> str | None:
    date_val = normalize_date(date_str)
    time_val = normalize_time(time_str)
    if not date_val or not time_val:
        return None
    tz = church_zoneinfo(conn, default_tz=default_tz)
    local_dt = datetime.strptime(f"{date_val} {time_val}", "%Y-%m-%d %H:%M").replace(tzinfo=tz)
    return local_dt.astimezone(timezone.utc).replace(microsecond=0).isoformat()


def end_of_local_day_utc_iso(
    conn: sqlite3.Connection,
    date_str: str,
    default_tz: str = "America/Chicago",
) -> str | None:
    date_val = normalize_date(date_str)
    if not date_val:
        return None
    tz = church_zoneinfo(conn, default_tz=default_tz)
    local_end = datetime.strptime(f"{date_val} 23:59:59", "%Y-%m-%d %H:%M:%S").replace(tzinfo=tz)
    return local_end.astimezone(timezone.utc).replace(microsecond=0).isoformat()


def resolve_notice_expiry(
    conn: sqlite3.Connection,
    body: dict,
    today_str: str,
    default_tz: str = "America/Chicago",
) -> tuple[str | None, str | None]:
    preset = str(body.get("expiresPreset") or "").strip().lower()
    if preset in ("end_of_today", "today"):
        expires = end_of_local_day_utc_iso(conn, today_str, default_tz=default_tz)
        return (expires, None) if expires else (None, "Could not compute end of today in the organization timezone")
    if preset in ("end_of_tomorrow", "tomorrow"):
        tomorrow = (datetime.strptime(today_str, "%Y-%m-%d").date() + timedelta(days=1)).strftime("%Y-%m-%d")
        expires = end_of_local_day_utc_iso(conn, tomorrow, default_tz=default_tz)
        return (expires, None) if expires else (None, "Could not compute end of tomorrow in the organization timezone")

    raw_local = body.get("expiresLocal")
    if raw_local:
        text = str(raw_local).strip().replace(" ", "T")
        if "T" not in text:
            return None, "expiresLocal must be YYYY-MM-DDTHH:MM in the organization timezone"
        date_part, time_part = text.split("T", 1)
        expires = local_wall_time_to_utc_iso(conn, date_part, time_part[:5], default_tz=default_tz)
        if not expires:
            return None, "expiresLocal must be a valid local date and time"
        return expires, None

    raw_expires = body.get("expiresAt")
    parsed = parse_utc_iso(raw_expires)
    if parsed is None:
        return None, "Provide expiresPreset, expiresLocal, or a valid expiresAt timestamp"
    expires = parsed.replace(microsecond=0)
    if expires <= datetime.now(timezone.utc):
        return None, "expiresAt must be in the future"
    return expires.isoformat(), None


def require_max_length(raw_value, max_len: int, field_name: str) -> tuple[str | None, str | None]:
    text = str(raw_value or "").strip()
    if len(text) > max_len:
        return None, f"{field_name} must be at most {max_len} characters"
    return text, None


def is_notice_active(expires_at: str | None, now_utc: datetime | None = None) -> bool:
    parsed = parse_utc_iso(expires_at)
    if parsed is None:
        return False
    now_dt = now_utc if now_utc is not None else datetime.now(timezone.utc)
    if now_dt.tzinfo is None:
        now_dt = now_dt.replace(tzinfo=timezone.utc)
    else:
        now_dt = now_dt.astimezone(timezone.utc)
    return now_dt < parsed


def serialize_slot(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "ageGroupId": row["age_group_id"],
        "start": row["start_time"],
        "end": row["end_time"],
        "title": row["title"],
        "topic": row["topic"],
        "leader": row["leader"],
        "cancelled": bool(row["cancelled"]),
    }


def serialize_exception(row: sqlite3.Row, slots: list[dict] | None = None) -> dict:
    return {
        "id": row["id"],
        "date": row["exception_date"],
        "scope": row["scope"],
        "roomId": row["room_id"],
        "kind": row["kind"],
        "label": row["label"],
        "slots": slots if slots is not None else [],
        "version": row["version"],
        "createdAt": row["created_at"],
        "updatedAt": row["updated_at"],
    }


def serialize_notice(row: sqlite3.Row, now_utc: datetime | None = None) -> dict:
    expires_at = row["expires_at"]
    active = is_notice_active(expires_at, now_utc=now_utc)
    return {
        "id": row["id"],
        "scope": row["scope"],
        "roomId": row["room_id"],
        "message": row["message"],
        "expiresAt": expires_at,
        "isActive": active,
        "isExpired": not active,
        "createdAt": row["created_at"],
        "updatedAt": row["updated_at"],
    }


def list_exception_slots(conn: sqlite3.Connection, exception_id: int) -> list[dict]:
    rows = conn.execute(
        """
        SELECT * FROM schedule_exception_slots
        WHERE exception_id = ?
        ORDER BY start_time ASC, id ASC
        """,
        (exception_id,),
    ).fetchall()
    return [serialize_slot(r) for r in rows]


def list_schedule_exceptions(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        "SELECT * FROM schedule_exceptions ORDER BY exception_date ASC, scope ASC, room_id ASC, id ASC"
    ).fetchall()
    result = []
    for row in rows:
        slots = list_exception_slots(conn, row["id"]) if row["kind"] == "override" else []
        result.append(serialize_exception(row, slots=slots))
    return result


def list_room_notices(conn: sqlite3.Connection, now_utc: datetime | None = None) -> list[dict]:
    rows = conn.execute(
        "SELECT * FROM room_notices ORDER BY expires_at ASC, id ASC"
    ).fetchall()
    return [serialize_notice(r, now_utc=now_utc) for r in rows]


def resolve_room_exception(exceptions: list[dict], room_id: str, date_str: str) -> dict | None:
    """Pick the winning date exception for one room on one local calendar date.

    Precedence:
    1. Room-specific exception for that date (closed or override)
    2. Org-wide closed exception for that date
    3. Otherwise the recurring weekly schedule
    """
    room_match = None
    org_match = None
    for item in exceptions or []:
        if item.get("date") != date_str:
            continue
        if item.get("scope") == "room" and item.get("roomId") == room_id:
            room_match = item
        elif item.get("scope") == "org":
            org_match = item
    return room_match or org_match


def notices_for_room(notices: list[dict], room_id: str, now_utc: datetime | None = None) -> list[dict]:
    active = []
    for item in notices or []:
        if not is_notice_active(item.get("expiresAt"), now_utc=now_utc):
            continue
        if item.get("scope") == "org" or (item.get("scope") == "room" and item.get("roomId") == room_id):
            active.append(item)
    active.sort(key=lambda n: (0 if n.get("scope") == "room" else 1, n.get("id") or 0))
    return active


def validate_scope_and_room(conn: sqlite3.Connection, body: dict) -> tuple[str | None, str | None, str | None]:
    scope = str(body.get("scope") or "").strip().lower()
    if scope not in VALID_SCOPES:
        return None, None, "scope must be 'org' or 'room'"
    room_id = str(body.get("roomId") or body.get("room") or "").strip() or None
    if scope == "org":
        return scope, None, None
    if not room_id:
        return None, None, "roomId is required when scope is 'room'"
    exists = conn.execute("SELECT 1 FROM rooms WHERE id = ?", (room_id,)).fetchone()
    if not exists:
        return None, None, f"Room '{room_id}' not found"
    return scope, room_id, None


def validate_override_slots(conn: sqlite3.Connection, raw_slots) -> tuple[list[dict] | None, str | None]:
    if not isinstance(raw_slots, list) or not raw_slots:
        return None, "Special schedule overrides need at least one class slot"
    if len(raw_slots) > MAX_OVERRIDE_SLOTS:
        return None, f"A special schedule can include at most {MAX_OVERRIDE_SLOTS} slots"
    default_age = conn.execute(
        "SELECT id FROM age_groups ORDER BY is_default DESC, sort_order ASC LIMIT 1"
    ).fetchone()
    fallback_age_id = default_age["id"] if default_age else "adults"
    validated = []
    for idx, item in enumerate(raw_slots, start=1):
        if not isinstance(item, dict):
            return None, f"Slot #{idx} is invalid"
        start = normalize_time(item.get("start"))
        end = normalize_time(item.get("end"))
        if not start or not end or start >= end:
            return None, f"Slot #{idx}: invalid time range"
        title = str(item.get("title") or "").strip()[:SLOT_TITLE_MAX]
        if not title:
            return None, f"Slot #{idx}: title is required"
        raw_age = item.get("ageGroupId") or item.get("ageGroup")
        if raw_age:
            age_id = resolve_age_group_id(conn, str(raw_age))
            if not age_id:
                return None, f"Slot #{idx}: unknown age group"
        else:
            age_id = fallback_age_id
        validated.append(
            {
                "age_group_id": age_id,
                "start_time": start,
                "end_time": end,
                "title": title,
                "topic": str(item.get("topic") or "").strip()[:160],
                "leader": str(item.get("leader") or "").strip()[:200],
                "cancelled": 1 if item.get("cancelled") else 0,
            }
        )
    validated.sort(key=lambda s: (s["start_time"], s["end_time"], s["title"]))
    for prev, curr in zip(validated, validated[1:]):
        if curr["start_time"] < prev["end_time"]:
            return None, "Special schedule slots cannot overlap"
    return validated, None


def replace_exception_slots(conn: sqlite3.Connection, exception_id: int, slots: list[dict]):
    conn.execute("DELETE FROM schedule_exception_slots WHERE exception_id = ?", (exception_id,))
    for slot in slots:
        conn.execute(
            """
            INSERT INTO schedule_exception_slots
                (exception_id, age_group_id, start_time, end_time, title, topic, leader, cancelled)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                exception_id,
                slot["age_group_id"],
                slot["start_time"],
                slot["end_time"],
                slot["title"],
                slot["topic"],
                slot["leader"],
                slot["cancelled"],
            ),
        )


def delete_room_scoped_records(conn: sqlite3.Connection, room_id: str):
    conn.execute(
        "DELETE FROM schedule_exceptions WHERE scope = 'room' AND room_id = ?",
        (room_id,),
    )
    conn.execute(
        "DELETE FROM room_notices WHERE scope = 'room' AND room_id = ?",
        (room_id,),
    )


def prune_orphaned_room_records(conn: sqlite3.Connection):
    conn.execute(
        """
        DELETE FROM schedule_exceptions
        WHERE scope = 'room'
          AND (room_id IS NULL OR room_id NOT IN (SELECT id FROM rooms))
        """
    )
    conn.execute(
        """
        DELETE FROM room_notices
        WHERE scope = 'room'
          AND (room_id IS NULL OR room_id NOT IN (SELECT id FROM rooms))
        """
    )
