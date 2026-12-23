import calendar
from datetime import date, datetime, timedelta, timezone
import json
import re
import sqlite3
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.db import get_state_version


VALID_DAYS = ("Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday")
DAY_TO_PYTHON_WEEKDAY = {
    "Monday": 0,
    "Tuesday": 1,
    "Wednesday": 2,
    "Thursday": 3,
    "Friday": 4,
    "Saturday": 5,
    "Sunday": 6,
}
DAY_ALIASES = {
    "sun": "Sunday",
    "sunday": "Sunday",
    "mon": "Monday",
    "monday": "Monday",
    "tue": "Tuesday",
    "tues": "Tuesday",
    "tuesday": "Tuesday",
    "wed": "Wednesday",
    "weds": "Wednesday",
    "wednesday": "Wednesday",
    "thu": "Thursday",
    "thur": "Thursday",
    "thurs": "Thursday",
    "thursday": "Thursday",
    "fri": "Friday",
    "friday": "Friday",
    "sat": "Saturday",
    "saturday": "Saturday",
}

TIME_RE = re.compile(r"^(\d{1,2}):(\d{2})(?:\s*(AM|PM))?$", re.IGNORECASE)
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
NATURAL_TOKEN_RE = re.compile(r"(\d+)")


def natural_sort_key(value: str):
    parts = NATURAL_TOKEN_RE.split(str(value or "").strip())
    return [(0, int(p)) if p.isdigit() else (1, p.lower()) for p in parts]


def normalize_day(raw_day: str) -> str | None:
    if not isinstance(raw_day, str):
        return None
    return DAY_ALIASES.get(raw_day.strip().lower())


def normalize_time(raw_time) -> str | None:
    if raw_time is None:
        return None
    if isinstance(raw_time, (int, float)) and not isinstance(raw_time, bool):
        if raw_time < 0 or raw_time >= 1.5:
            return None
        total_minutes = round(float(raw_time) * 24 * 60)
        h = (total_minutes // 60) % 24
        m = total_minutes % 60
        return f"{h:02d}:{m:02d}"

    text = str(raw_time).strip()
    match = TIME_RE.match(text)
    if not match:
        return None
    hour = int(match.group(1))
    minute = int(match.group(2))
    ampm = (match.group(3) or "").upper()

    if minute < 0 or minute > 59:
        return None
    if ampm:
        if hour < 1 or hour > 12:
            return None
        if ampm == "PM" and hour < 12:
            hour += 12
        elif ampm == "AM" and hour == 12:
            hour = 0
    else:
        if hour < 0 or hour > 23:
            return None
    return f"{hour:02d}:{minute:02d}"


def normalize_date(raw_date) -> str | None:
    if raw_date is None or str(raw_date).strip() == "":
        return None
    text = str(raw_date).strip()
    if DATE_RE.match(text):
        try:
            datetime.strptime(text, "%Y-%m-%d")
            return text
        except ValueError:
            return None
    for fmt in ("%m/%d/%Y", "%m/%d/%y", "%m-%d-%Y"):
        try:
            return datetime.strptime(text, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return None


def get_church_timezone_name(conn: sqlite3.Connection | None = None, default_tz: str = "America/Chicago") -> str:
    tz_name = default_tz
    if conn is not None:
        row = conn.execute("SELECT value FROM app_settings WHERE key = 'timezone'").fetchone()
        if row and row["value"]:
            tz_name = row["value"]
    try:
        ZoneInfo(tz_name)
        return tz_name
    except (ZoneInfoNotFoundError, ValueError):
        return "America/Chicago"


def get_church_today(
    conn: sqlite3.Connection | None = None,
    default_tz: str = "America/Chicago",
    now: datetime | None = None,
) -> str:
    tz_name = get_church_timezone_name(conn, default_tz=default_tz)
    tz = ZoneInfo(tz_name)
    current = now if now is not None else datetime.now(tz)
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    return current.astimezone(tz).strftime("%Y-%m-%d")


def add_months(base_date: date, months: int) -> date:
    total_months = (base_date.year * 12 + (base_date.month - 1)) + months
    year = total_months // 12
    month = (total_months % 12) + 1
    day = min(base_date.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def compute_default_end_date(start_date_str: str, class_day: str) -> str:
    """Return the class's scheduled day of week on or after 6 months from start_date_str."""
    start_d = datetime.strptime(start_date_str, "%Y-%m-%d").date()
    six_months_out = add_months(start_d, 6)
    norm_day = normalize_day(class_day or "") or class_day
    target_wd = DAY_TO_PYTHON_WEEKDAY.get(norm_day, start_d.weekday())
    offset = (target_wd - six_months_out.weekday()) % 7
    return (six_months_out + timedelta(days=offset)).strftime("%Y-%m-%d")


def is_class_archived(
    archived_flag,
    end_date: str | None,
    today_str: str | None = None,
) -> bool:
    if archived_flag:
        return True
    if end_date and today_str and today_str > end_date:
        return True
    return False


def date_ranges_overlap(
    start_a: str | None,
    end_a: str | None,
    start_b: str | None,
    end_b: str | None,
) -> bool:
    if start_a and end_b and start_a > end_b:
        return False
    if start_b and end_a and start_b > end_a:
        return False
    return True


def resolve_age_group_id(conn: sqlite3.Connection, raw_value: str) -> str | None:
    if not raw_value or not isinstance(raw_value, str):
        return None
    candidate = raw_value.strip().lower()
    rows = conn.execute(
        "SELECT id, label, aliases_json FROM age_groups ORDER BY sort_order ASC, id ASC"
    ).fetchall()
    for row in rows:
        if candidate == row["id"].lower() or candidate == row["label"].lower():
            return row["id"]
    for row in rows:
        try:
            aliases = json.loads(row["aliases_json"] or "[]")
        except json.JSONDecodeError:
            aliases = []
        if any(candidate == str(a).strip().lower() for a in aliases):
            return row["id"]
    return None


def find_overlapping_class(
    conn: sqlite3.Connection,
    room_id: str | None,
    day: str,
    start_time: str,
    end_time: str,
    date: str | None = None,
    exclude_class_id: int | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
    today_str: str | None = None,
):
    if not room_id:
        return None
    params = [room_id, day, end_time, start_time]
    sql = """
        SELECT id, title, start_time, end_time, day, date, start_date, end_date, archived
        FROM classes
        WHERE room_id = ?
          AND day = ?
          AND cancelled = 0
          AND archived = 0
          AND start_time < ?
          AND end_time > ?
    """
    if date is None:
        sql += " AND date IS NULL"
    else:
        sql += " AND date = ?"
        params.append(date)
    if exclude_class_id is not None:
        sql += " AND id != ?"
        params.append(exclude_class_id)
    rows = conn.execute(sql, params).fetchall()
    for row in rows:
        if is_class_archived(row["archived"], row["end_date"], today_str):
            continue
        if not date_ranges_overlap(start_date, end_date, row["start_date"], row["end_date"]):
            continue
        return dict(row)
    return None


def serialize_age_group(row: sqlite3.Row) -> dict:
    try:
        aliases = json.loads(row["aliases_json"] or "[]")
    except json.JSONDecodeError:
        aliases = []
    return {
        "id": row["id"],
        "label": row["label"],
        "bannerBg": row["banner_bg"],
        "bannerText": row["banner_text"],
        "badgeBg": row["badge_bg"],
        "badgeText": row["badge_text"],
        "sortOrder": row["sort_order"],
        "aliases": aliases,
        "isDefault": bool(row["is_default"]),
        "updatedAt": row["updated_at"],
    }


def serialize_room(row: sqlite3.Row) -> dict:
    keys = row.keys()
    force_unoccupied = bool(row["force_unoccupied"]) if "force_unoccupied" in keys else False
    return {
        "id": row["id"],
        "name": row["name"],
        "note": row["note"],
        "defaultAgeGroupId": row["default_age_group_id"],
        "overrideAgeGroupId": row["override_age_group_id"],
        "forceUnoccupied": force_unoccupied,
        # Legacy-friendly alias for UI convenience
        "ageGroup": row["override_age_group_id"] or row["default_age_group_id"],
        "version": row["version"],
        "updatedAt": row["updated_at"],
    }


def serialize_class(row: sqlite3.Row, today_str: str | None = None) -> dict:
    keys = row.keys()
    start_date = row["start_date"] if "start_date" in keys else None
    end_date = row["end_date"] if "end_date" in keys else None
    archived_flag = bool(row["archived"]) if "archived" in keys else False
    effective_archived = is_class_archived(archived_flag, end_date, today_str)
    return {
        "id": row["id"],
        "room": row["room_id"],
        "roomId": row["room_id"],
        "ageGroupId": row["age_group_id"],
        "day": row["day"],
        "date": row["date"],
        "startDate": start_date,
        "endDate": end_date,
        "isContinuous": (end_date is None and not effective_archived),
        "archived": archived_flag,
        "isArchived": effective_archived,
        "start": row["start_time"],
        "end": row["end_time"],
        "title": row["title"],
        "topic": row["topic"],
        "leader": row["leader"],
        "cancelled": bool(row["cancelled"]),
        "source": row["source"],
        "version": row["version"],
        "updatedAt": row["updated_at"],
    }


def get_settings_dict(conn: sqlite3.Connection, default_tz: str = "America/Chicago") -> dict:
    rows = conn.execute("SELECT key, value FROM app_settings").fetchall()
    raw = {r["key"]: r["value"] for r in rows}
    raw_overnight = None
    if raw.get("overnight_config"):
        try:
            raw_overnight = json.loads(raw["overnight_config"])
        except json.JSONDecodeError:
            raw_overnight = None
    overnight_cfg, _ = normalize_overnight_config(raw_overnight, strict=False)
    return {
        "theme": raw.get("theme", "dark"),
        "timezone": raw.get("timezone", default_tz),
        "showLogo": raw.get("show_logo", "1") == "1",
        "overnight": overnight_cfg,
    }


VALID_OVERNIGHT_OVERRIDES = ("auto", "force_awake", "force_blackout")
DEFAULT_OVERNIGHT_DAYS = {
    "Sunday": {"enabled": True, "start": "21:00", "end": "08:00"},
    "Monday": {"enabled": True, "start": "21:00", "end": "08:00"},
    "Tuesday": {"enabled": True, "start": "21:00", "end": "08:00"},
    "Wednesday": {"enabled": True, "start": "21:00", "end": "08:00"},
    "Thursday": {"enabled": True, "start": "21:00", "end": "08:00"},
    "Friday": {"enabled": True, "start": "21:00", "end": "09:00"},
    "Saturday": {"enabled": True, "start": "21:00", "end": "07:30"},
}


def default_overnight_config() -> dict:
    return {
        "enabled": False,
        "overrideMode": "auto",
        "overrideUntil": None,
        "days": {day: dict(cfg) for day, cfg in DEFAULT_OVERNIGHT_DAYS.items()},
    }


def _parse_utc_iso(raw_value) -> datetime | None:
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


def normalize_overnight_config(raw_cfg, strict: bool = False) -> tuple[dict | None, str | None]:
    defaults = default_overnight_config()
    if raw_cfg is None:
        return defaults, None
    if not isinstance(raw_cfg, dict):
        if strict:
            return None, "overnight must be an object"
        return defaults, None

    enabled = bool(raw_cfg.get("enabled", defaults["enabled"]))

    raw_mode = raw_cfg.get("overrideMode", defaults["overrideMode"])
    mode = str(raw_mode or "auto").strip().lower()
    if mode not in VALID_OVERNIGHT_OVERRIDES:
        if strict:
            return None, f"overrideMode must be one of: {', '.join(VALID_OVERNIGHT_OVERRIDES)}"
        mode = "auto"

    override_until = None
    if mode != "auto" and raw_cfg.get("overrideUntil") not in (None, ""):
        parsed_dt = _parse_utc_iso(raw_cfg.get("overrideUntil"))
        if parsed_dt is None:
            if strict:
                return None, "overrideUntil must be a valid ISO-8601 timestamp"
            override_until = None
        else:
            override_until = parsed_dt.replace(microsecond=0).isoformat()

    raw_days = raw_cfg.get("days")
    if raw_days is not None and not isinstance(raw_days, dict):
        if strict:
            return None, "overnight.days must be an object keyed by day of week"
        raw_days = {}

    canonical_raw_days = {}
    if isinstance(raw_days, dict):
        for k, v in raw_days.items():
            norm_k = normalize_day(str(k or ""))
            if not norm_k:
                if strict:
                    return None, f"Invalid day name in overnight schedule: {k!r}"
                continue
            canonical_raw_days[norm_k] = v

    days_out = {}
    for day in VALID_DAYS:
        d_def = defaults["days"][day]
        entry = canonical_raw_days.get(day)
        if entry is None:
            days_out[day] = dict(d_def)
            continue
        if not isinstance(entry, dict):
            if strict:
                return None, f"Overnight entry for {day} must be an object"
            days_out[day] = dict(d_def)
            continue

        day_enabled = bool(entry.get("enabled", d_def["enabled"]))
        raw_start = entry.get("start", d_def["start"])
        raw_end = entry.get("end", d_def["end"])
        norm_start = normalize_time(raw_start)
        norm_end = normalize_time(raw_end)
        if not norm_start:
            if strict:
                return None, f"Invalid start time for {day}: {raw_start!r}"
            norm_start = d_def["start"]
        if not norm_end:
            if strict:
                return None, f"Invalid end time for {day}: {raw_end!r}"
            norm_end = d_def["end"]
        days_out[day] = {
            "enabled": day_enabled,
            "start": norm_start,
            "end": norm_end,
        }

    return {
        "enabled": enabled,
        "overrideMode": mode,
        "overrideUntil": override_until,
        "days": days_out,
    }, None


def is_overnight_blackout_active(
    overnight_cfg: dict | None,
    day_name: str,
    hhmm: str,
    now_utc: datetime | None = None,
) -> tuple[bool, str]:
    """Evaluate whether screens should be blacked out at the given local day & HH:MM time."""
    cfg, _ = normalize_overnight_config(overnight_cfg, strict=False)
    mode = cfg["overrideMode"]
    until_str = cfg["overrideUntil"]

    override_active = mode in ("force_awake", "force_blackout")
    if override_active and until_str:
        until_dt = _parse_utc_iso(until_str)
        now_dt = now_utc if now_utc is not None else datetime.now(timezone.utc)
        if now_dt.tzinfo is None:
            now_dt = now_dt.replace(tzinfo=timezone.utc)
        else:
            now_dt = now_dt.astimezone(timezone.utc)
        if until_dt is not None and now_dt >= until_dt:
            override_active = False

    if override_active:
        if mode == "force_awake":
            return False, "override_awake"
        return True, "override_blackout"

    if not cfg["enabled"]:
        return False, "disabled"

    norm_day = normalize_day(day_name or "")
    norm_time = normalize_time(hhmm)
    if not norm_day or not norm_time:
        return False, "invalid_time"

    today_rule = cfg["days"].get(norm_day)
    if today_rule and today_rule["enabled"]:
        s = today_rule["start"]
        e = today_rule["end"]
        if s == e:
            return True, "schedule_all_day"
        if s < e and s <= norm_time < e:
            return True, "schedule_same_day"
        if s > e and norm_time >= s:
            return True, "schedule_tonight"

    prev_idx = (VALID_DAYS.index(norm_day) - 1) % len(VALID_DAYS)
    prev_day = VALID_DAYS[prev_idx]
    prev_rule = cfg["days"].get(prev_day)
    if prev_rule and prev_rule["enabled"]:
        ps = prev_rule["start"]
        pe = prev_rule["end"]
        if ps > pe and norm_time < pe:
            return True, "schedule_overnight_wrap"

    return False, "awake"


def build_state_payload(conn: sqlite3.Connection, build_id: str, default_tz: str = "America/Chicago") -> dict:
    age_rows = conn.execute(
        "SELECT * FROM age_groups ORDER BY sort_order ASC, label ASC"
    ).fetchall()
    age_groups = [serialize_age_group(r) for r in age_rows]
    age_groups_map = {ag["id"]: ag for ag in age_groups}

    room_rows = conn.execute("SELECT * FROM rooms").fetchall()
    rooms = sorted((serialize_room(r) for r in room_rows), key=lambda r: natural_sort_key(r["id"]))
    rooms_map = {r["id"]: r for r in rooms}

    day_order = {d: i for i, d in enumerate(VALID_DAYS)}
    today_str = get_church_today(conn, default_tz=default_tz)
    class_rows = conn.execute("SELECT * FROM classes").fetchall()
    classes = sorted(
        (serialize_class(r, today_str=today_str) for r in class_rows),
        key=lambda c: (
            natural_sort_key(c["roomId"] or "zzzz"),
            day_order.get(c["day"], 99),
            c["start"],
            c["id"],
        ),
    )

    state_version = get_state_version(conn)
    settings = get_settings_dict(conn, default_tz=default_tz)

    from app.services.exceptions import list_room_notices, list_schedule_exceptions
    from app.services.themes import FONT_PRESETS, GRAPHIC_SLOTS, list_themes_with_rooms

    themes = list_themes_with_rooms(conn, today_str=today_str, status="all")
    now_utc = datetime.now(timezone.utc)
    try:
        schedule_exceptions = list_schedule_exceptions(conn)
        room_notices = list_room_notices(conn, now_utc=now_utc)
    except sqlite3.OperationalError:
        schedule_exceptions = []
        room_notices = []

    return {
        "stateVersion": state_version,
        "buildId": build_id,
        "serverNow": now_utc.isoformat(),
        "churchToday": today_str,
        "settings": settings,
        "ageGroups": age_groups,
        "ageGroupsMap": age_groups_map,
        "rooms": rooms,
        "roomsMap": rooms_map,
        "scheduleList": classes,
        "scheduleExceptions": schedule_exceptions,
        "roomNotices": room_notices,
        "themes": themes,
        "fontPresets": FONT_PRESETS,
        "graphicSlots": GRAPHIC_SLOTS,
    }
