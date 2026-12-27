from contextlib import contextmanager
from datetime import datetime, timezone
import json
from pathlib import Path
import random
import shutil
import sqlite3
import time

from flask import current_app, g


SCHEMA_VERSION = 10

DEFAULT_AGE_GROUPS = [
    {
        "id": "kids",
        "label": "Kids",
        "banner_bg": "#0369a1",
        "banner_text": "#ffffff",
        "badge_bg": "rgba(14, 165, 233, 0.2)",
        "badge_text": "#7dd3fc",
        "sort_order": 1,
        "aliases": ["Kids", "Children", "Elementary", "Nursery", "Preschool"],
        "is_default": 0,
    },
    {
        "id": "teen",
        "label": "Teen",
        "banner_bg": "#d97706",
        "banner_text": "#ffffff",
        "badge_bg": "rgba(245, 158, 11, 0.2)",
        "badge_text": "#fcd34d",
        "sort_order": 2,
        "aliases": ["Teen", "Teens", "Youth", "Students", "Middle School", "High School"],
        "is_default": 0,
    },
    {
        "id": "college",
        "label": "College",
        "banner_bg": "#0f766e",
        "banner_text": "#ffffff",
        "badge_bg": "rgba(20, 184, 166, 0.2)",
        "badge_text": "#5eead4",
        "sort_order": 3,
        "aliases": ["College", "Young Adults", "Young Adult"],
        "is_default": 0,
    },
    {
        "id": "adults",
        "label": "Adults",
        "banner_bg": "#4338ca",
        "banner_text": "#ffffff",
        "badge_bg": "rgba(99, 102, 241, 0.2)",
        "badge_text": "#a5b4fc",
        "sort_order": 4,
        "aliases": ["Adults", "Adult", "Family", "Young Marrieds", "Empty Nesters"],
        "is_default": 1,
    },
    {
        "id": "seniors",
        "label": "Seniors",
        "banner_bg": "#047857",
        "banner_text": "#ffffff",
        "badge_bg": "rgba(16, 185, 129, 0.2)",
        "badge_text": "#6ee7b7",
        "sort_order": 5,
        "aliases": ["Seniors", "Senior Adults", "Senior Ladies", "Senior Men"],
        "is_default": 0,
    },
    {
        "id": "special",
        "label": "Special Event",
        "banner_bg": "#7e22ce",
        "banner_text": "#ffffff",
        "badge_bg": "rgba(168, 85, 247, 0.2)",
        "badge_text": "#d8b4fe",
        "sort_order": 6,
        "aliases": ["Special", "Special Event", "Event"],
        "is_default": 0,
    },
]

DEFAULT_SAMPLE_STATE = {
    "roomsMap": {
        "101": {"name": "Room 101 — Chapel", "ageGroup": "Adults", "note": ""},
        "102": {"name": "Room 102 — Youth Loft", "ageGroup": "Teen", "note": ""},
        "204": {"name": "Room 204 — College Lounge", "ageGroup": "College", "note": ""},
        "105": {"name": "Room 105 — Kids Zone", "ageGroup": "Kids", "note": ""},
    },
    "scheduleList": [
        {"room": "101", "day": "Sunday", "start": "09:00", "end": "10:15", "title": "Foundations of Faith", "leader": "Pastor Mark Davis", "cancelled": False},
        {"room": "101", "day": "Sunday", "start": "10:45", "end": "12:00", "title": "Men's & Women's Roundtable", "leader": "Sarah Jenkins", "cancelled": False},
        {"room": "102", "day": "Sunday", "start": "09:00", "end": "10:15", "title": "High School Morning Hangout", "leader": "Tyler Brooks", "cancelled": False},
        {"room": "102", "day": "Sunday", "start": "10:45", "end": "12:00", "title": "Middle School Small Groups", "leader": "Hannah Cole", "cancelled": False},
        {"room": "204", "day": "Sunday", "start": "09:30", "end": "10:45", "title": "College Coffee & Study", "leader": "Alex Rivera", "cancelled": False},
        {"room": "204", "day": "Sunday", "start": "11:00", "end": "12:15", "title": "Young Adults Discussion", "leader": "Jordan Lee", "cancelled": False},
        {"room": "105", "day": "Sunday", "start": "09:00", "end": "10:30", "title": "Elementary Worship & Crafts", "leader": "Emily Watson", "cancelled": False},
        {"room": "105", "day": "Sunday", "start": "10:45", "end": "12:00", "title": "Kids Bible Adventure", "leader": "Emily Watson", "cancelled": False},
        {"room": "101", "day": "Wednesday", "start": "18:00", "end": "19:30", "title": "Midweek Adult Prayer & Study", "leader": "Pastor Mark Davis", "cancelled": False},
        {"room": "102", "day": "Wednesday", "start": "18:15", "end": "19:45", "title": "Wednesday Night Youth Live", "leader": "Tyler Brooks", "cancelled": False},
        {"room": "204", "day": "Wednesday", "start": "18:30", "end": "20:00", "title": "College Midweek Worship", "leader": "Alex Rivera", "cancelled": False},
        {"room": "105", "day": "Wednesday", "start": "18:00", "end": "19:30", "title": "Kids Midweek Club", "leader": "Emily Watson", "cancelled": False},
    ],
}

MIGRATION_V1_SQL = """
CREATE TABLE IF NOT EXISTS age_groups (
    id TEXT PRIMARY KEY,
    label TEXT NOT NULL UNIQUE,
    banner_bg TEXT NOT NULL,
    banner_text TEXT NOT NULL,
    badge_bg TEXT NOT NULL,
    badge_text TEXT NOT NULL,
    sort_order INTEGER NOT NULL DEFAULT 0,
    aliases_json TEXT NOT NULL DEFAULT '[]',
    is_default INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS rooms (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    default_age_group_id TEXT REFERENCES age_groups(id) ON DELETE SET NULL,
    override_age_group_id TEXT REFERENCES age_groups(id) ON DELETE SET NULL,
    version INTEGER NOT NULL DEFAULT 1,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS classes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    age_group_id TEXT NOT NULL REFERENCES age_groups(id) ON DELETE RESTRICT,
    room_id TEXT REFERENCES rooms(id) ON DELETE SET NULL,
    day TEXT NOT NULL,
    date TEXT,
    start_time TEXT NOT NULL,
    end_time TEXT NOT NULL,
    title TEXT NOT NULL,
    topic TEXT NOT NULL DEFAULT '',
    leader TEXT NOT NULL DEFAULT '',
    cancelled INTEGER NOT NULL DEFAULT 0,
    source TEXT NOT NULL DEFAULT 'upload',
    version INTEGER NOT NULL DEFAULT 1,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    display_name TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'admin',
    is_active INTEGER NOT NULL DEFAULT 1,
    must_change_password INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    last_login_at TEXT
);

CREATE TABLE IF NOT EXISTS app_settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS import_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    filename TEXT NOT NULL,
    source_type TEXT NOT NULL DEFAULT 'xlsx',
    summary_json TEXT NOT NULL DEFAULT '{}',
    payload_json TEXT NOT NULL,
    created_by_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_by_ip TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp TEXT NOT NULL,
    user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    username TEXT NOT NULL DEFAULT '',
    actor_ip TEXT NOT NULL DEFAULT '',
    action TEXT NOT NULL,
    target_type TEXT NOT NULL DEFAULT '',
    target_id TEXT NOT NULL DEFAULT '',
    details_json TEXT NOT NULL DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS auth_rate_limits (
    bucket_key TEXT PRIMARY KEY,
    failed_attempts INTEGER NOT NULL DEFAULT 0,
    window_start TEXT NOT NULL,
    locked_until TEXT
);

CREATE INDEX IF NOT EXISTS idx_classes_room_day ON classes(room_id, day, start_time);
CREATE INDEX IF NOT EXISTS idx_classes_age_group ON classes(age_group_id);
CREATE INDEX IF NOT EXISTS idx_audit_timestamp ON audit_log(timestamp DESC);
"""

MIGRATION_V2_SQL = """
CREATE TABLE IF NOT EXISTS staged_imports (
    token TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    filename TEXT NOT NULL,
    source_type TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    summary_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_staged_imports_expires ON staged_imports(expires_at);
"""


def _ensure_column(conn: sqlite3.Connection, table_name: str, column_name: str, column_def: str):
    existing_cols = {row["name"] for row in conn.execute(f"PRAGMA table_info({table_name})").fetchall()}
    if column_name not in existing_cols:
        conn.execute(f"ALTER TABLE {table_name} ADD COLUMN {column_name} {column_def}")


def _apply_migration_v3(conn: sqlite3.Connection):
    _ensure_column(conn, "classes", "start_date", "TEXT")
    _ensure_column(conn, "classes", "end_date", "TEXT")
    _ensure_column(conn, "classes", "archived", "INTEGER NOT NULL DEFAULT 0")
    _ensure_column(conn, "auth_rate_limits", "last_ip", "TEXT")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_classes_active_dates ON classes(archived, start_date, end_date)")


def _apply_migration_v4(conn: sqlite3.Connection):
    _ensure_column(conn, "users", "email", "TEXT NOT NULL DEFAULT ''")
    _ensure_column(conn, "users", "session_version", "INTEGER NOT NULL DEFAULT 1")
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS password_reset_tokens (
            token_hash TEXT PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            created_by_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
            created_at TEXT NOT NULL,
            expires_at TEXT NOT NULL,
            used_at TEXT
        )
        """
    )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_reset_tokens_user ON password_reset_tokens(user_id)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_reset_tokens_expires ON password_reset_tokens(expires_at)")


def _apply_migration_v5(conn: sqlite3.Connection):
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS themes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            custom_badge TEXT NOT NULL DEFAULT '',
            start_date TEXT NOT NULL,
            end_date TEXT NOT NULL,
            archived INTEGER NOT NULL DEFAULT 0,
            apply_all_rooms INTEGER NOT NULL DEFAULT 0,
            override_age_banner INTEGER NOT NULL DEFAULT 1,
            banner_bg TEXT NOT NULL DEFAULT '#4338ca',
            banner_text TEXT NOT NULL DEFAULT '#ffffff',
            accent_color TEXT NOT NULL DEFAULT '#6366f1',
            page_bg TEXT NOT NULL DEFAULT '#0f172a',
            card_surface TEXT NOT NULL DEFAULT 'dark',
            card_bg TEXT NOT NULL DEFAULT '#1e293b',
            card_opacity REAL NOT NULL DEFAULT 0.84,
            card_text TEXT NOT NULL DEFAULT '#ffffff',
            card_muted_text TEXT NOT NULL DEFAULT '#cbd5e1',
            font_heading TEXT NOT NULL DEFAULT 'modern',
            font_body TEXT NOT NULL DEFAULT 'clean',
            bg_image_filename TEXT,
            bg_overlay_color TEXT NOT NULL DEFAULT '#0f172a',
            bg_overlay_opacity REAL NOT NULL DEFAULT 0.45,
            extracted_palette_json TEXT NOT NULL DEFAULT '[]',
            version INTEGER NOT NULL DEFAULT 1,
            updated_at TEXT NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS theme_rooms (
            theme_id INTEGER NOT NULL REFERENCES themes(id) ON DELETE CASCADE,
            room_id TEXT NOT NULL REFERENCES rooms(id) ON DELETE CASCADE,
            PRIMARY KEY (theme_id, room_id)
        )
        """
    )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_themes_active_dates ON themes(archived, start_date, end_date)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_theme_rooms_room ON theme_rooms(room_id)")


def _apply_migration_v6(conn: sqlite3.Connection):
    _ensure_column(conn, "themes", "replace_church_logo", "INTEGER NOT NULL DEFAULT 0")
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS theme_assets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            theme_id INTEGER NOT NULL REFERENCES themes(id) ON DELETE CASCADE,
            slot TEXT NOT NULL DEFAULT 'background',
            label TEXT NOT NULL DEFAULT 'Background',
            filename TEXT NOT NULL,
            sort_order INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        )
        """
    )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_theme_assets_theme ON theme_assets(theme_id, sort_order)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_theme_assets_filename ON theme_assets(filename)")

    # Migrate any existing single bg_image_filename into theme_assets
    now = utc_now_iso()
    rows = conn.execute(
        """
        SELECT id, bg_image_filename FROM themes
        WHERE bg_image_filename IS NOT NULL AND TRIM(bg_image_filename) != ''
        """
    ).fetchall()
    for row in rows:
        exists = conn.execute(
            "SELECT 1 FROM theme_assets WHERE theme_id = ? AND filename = ? LIMIT 1",
            (row["id"], row["bg_image_filename"]),
        ).fetchone()
        if not exists:
            conn.execute(
                """
                INSERT INTO theme_assets (theme_id, slot, label, filename, sort_order, created_at)
                VALUES (?, 'background', 'Background', ?, 0, ?)
                """,
                (row["id"], row["bg_image_filename"], now),
            )


def _apply_migration_v7(conn: sqlite3.Connection):
    _ensure_column(conn, "rooms", "force_unoccupied", "INTEGER NOT NULL DEFAULT 0")


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def connect(db_path: Path) -> sqlite3.Connection:
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), timeout=30.0, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout = 5000;")
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA synchronous = NORMAL;")
    return conn


def _apply_migration_v9(conn: sqlite3.Connection):
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS schedule_exceptions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            exception_date TEXT NOT NULL,
            scope TEXT NOT NULL,
            room_id TEXT,
            kind TEXT NOT NULL,
            label TEXT NOT NULL DEFAULT '',
            version INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS idx_schedule_exceptions_org_date
        ON schedule_exceptions(exception_date)
        WHERE scope = 'org'
        """
    )
    conn.execute(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS idx_schedule_exceptions_room_date
        ON schedule_exceptions(exception_date, room_id)
        WHERE scope = 'room'
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_schedule_exceptions_date ON schedule_exceptions(exception_date)"
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS schedule_exception_slots (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            exception_id INTEGER NOT NULL REFERENCES schedule_exceptions(id) ON DELETE CASCADE,
            age_group_id TEXT NOT NULL REFERENCES age_groups(id) ON DELETE RESTRICT,
            start_time TEXT NOT NULL,
            end_time TEXT NOT NULL,
            title TEXT NOT NULL,
            topic TEXT NOT NULL DEFAULT '',
            leader TEXT NOT NULL DEFAULT '',
            cancelled INTEGER NOT NULL DEFAULT 0
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_schedule_exception_slots_exc ON schedule_exception_slots(exception_id, start_time)"
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS room_notices (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            scope TEXT NOT NULL,
            room_id TEXT,
            message TEXT NOT NULL,
            expires_at TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_room_notices_expires ON room_notices(expires_at)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_room_notices_room ON room_notices(scope, room_id)")


def _apply_migration_v10(conn: sqlite3.Connection):
    tables = {
        row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
    }
    if "tenants" in tables:
        _ensure_column(conn, "tenants", "plan_tier", "TEXT NOT NULL DEFAULT 'comped'")
        _ensure_column(conn, "tenants", "max_rooms", "INTEGER")
        _ensure_column(conn, "tenants", "billing_status", "TEXT NOT NULL DEFAULT 'comped'")
        _ensure_column(conn, "tenants", "billing_method", "TEXT NOT NULL DEFAULT 'none'")
        _ensure_column(conn, "tenants", "po_number", "TEXT")
        _ensure_column(conn, "tenants", "billing_email", "TEXT")
        _ensure_column(conn, "tenants", "trial_ends_at", "TEXT")
        _ensure_column(conn, "tenants", "grace_until", "TEXT")
        _ensure_column(conn, "tenants", "current_period_end", "TEXT")
        _ensure_column(conn, "tenants", "stripe_customer_id", "TEXT")
        _ensure_column(conn, "tenants", "stripe_subscription_id", "TEXT")
        conn.execute(
            """
            UPDATE tenants
            SET plan_tier = 'comped', billing_status = 'comped', max_rooms = NULL,
                billing_method = COALESCE(NULLIF(billing_method, ''), 'none')
            WHERE slug = 'lbc'
            """
        )
        conn.execute(
            """
            UPDATE tenants
            SET plan_tier = 'demo', billing_status = 'demo', max_rooms = NULL,
                billing_method = COALESCE(NULLIF(billing_method, ''), 'none')
            WHERE slug = 'demo'
            """
        )

    if "users" in tables:
        _ensure_column(conn, "users", "is_billing_contact", "INTEGER NOT NULL DEFAULT 0")
        conn.execute("UPDATE users SET role = 'owner' WHERE role = 'super_admin'")
        conn.execute(
            """
            UPDATE users
            SET is_billing_contact = 1
            WHERE role = 'billing_contact' AND is_billing_contact = 0
            """
        )


def _apply_migration_v8(conn: sqlite3.Connection):
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS tenants (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            slug TEXT NOT NULL UNIQUE,
            name TEXT NOT NULL,
            db_filename TEXT NOT NULL,
            is_active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS pairing_codes (
            code TEXT PRIMARY KEY,
            org_slug TEXT NOT NULL,
            room_id TEXT NOT NULL,
            created_at TEXT NOT NULL,
            expires_at TEXT NOT NULL
        )
        """
    )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_pairing_codes_expires ON pairing_codes(expires_at)")


def get_registry_db() -> sqlite3.Connection:
    if "registry_db" not in g:
        g.registry_db = connect(current_app.config["DB_PATH"])
    return g.registry_db


def get_theme_assets_dir() -> Path:
    tenant_dir = g.get("tenant_assets_dir")
    if tenant_dir is not None:
        return Path(tenant_dir)
    return Path(current_app.config["THEME_ASSETS_DIR"])


def api_url(path: str) -> str:
    slug = g.get("tenant_slug")
    if slug and path.startswith("/api/"):
        return f"/api/t/{slug}/{path[5:]}"
    return path


def get_db() -> sqlite3.Connection:
    if "db" not in g:
        db_path = g.get("tenant_db_path") or current_app.config["DB_PATH"]
        g.db = connect(db_path)
    return g.db


def close_db(_exc=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()
    reg_db = g.pop("registry_db", None)
    if reg_db is not None:
        reg_db.close()


@contextmanager
def write_transaction(conn: sqlite3.Connection, max_retries: int = 8):
    attempt = 0
    while True:
        try:
            conn.execute("BEGIN IMMEDIATE;")
            break
        except sqlite3.OperationalError as exc:
            if "locked" not in str(exc).lower() or attempt >= max_retries:
                raise
            attempt += 1
            time.sleep(0.02 * attempt + random.uniform(0.0, 0.02))
    try:
        yield conn
        conn.execute("COMMIT;")
    except Exception:
        if conn.in_transaction:
            conn.execute("ROLLBACK;")
        raise


def get_state_version(conn: sqlite3.Connection) -> int:
    row = conn.execute("SELECT value FROM app_settings WHERE key = 'state_version'").fetchone()
    return int(row["value"]) if row else 1


def bump_state_version(conn: sqlite3.Connection) -> int:
    conn.execute(
        """
        INSERT INTO app_settings (key, value) VALUES ('state_version', '1')
        ON CONFLICT(key) DO UPDATE SET value = CAST(CAST(value AS INTEGER) + 1 AS TEXT)
        """
    )
    return get_state_version(conn)


def _match_age_group_slug(conn: sqlite3.Connection, raw_value: str) -> str:
    candidate = (raw_value or "").strip().lower()
    rows = conn.execute(
        "SELECT id, label, aliases_json, is_default FROM age_groups ORDER BY sort_order ASC, id ASC"
    ).fetchall()
    default_id = None
    for row in rows:
        if row["is_default"]:
            default_id = row["id"]
        if candidate == row["id"].lower() or candidate == row["label"].lower():
            return row["id"]
    for row in rows:
        try:
            aliases = json.loads(row["aliases_json"] or "[]")
        except json.JSONDecodeError:
            aliases = []
        if any(candidate == str(a).strip().lower() for a in aliases):
            return row["id"]
    return default_id or (rows[0]["id"] if rows else "adults")


def _seed_from_payload(conn: sqlite3.Connection, payload: dict, source: str = "upload"):
    now = utc_now_iso()
    rooms_map = payload.get("roomsMap") or {}
    schedule_list = payload.get("scheduleList") or []

    room_age_lookup = {}
    for room_id, room_info in rooms_map.items():
        rid = str(room_id).strip()
        if not rid or not isinstance(room_info, dict):
            continue
        name = str(room_info.get("name") or f"Room {rid}").strip()
        note = str(room_info.get("note") or "").strip()
        raw_age = str(room_info.get("ageGroup") or "Adults").strip()
        age_id = _match_age_group_slug(conn, raw_age)
        room_age_lookup[rid] = age_id
        conn.execute(
            """
            INSERT OR IGNORE INTO rooms
                (id, name, note, default_age_group_id, override_age_group_id, version, updated_at)
            VALUES (?, ?, ?, ?, NULL, 1, ?)
            """,
            (rid, name, note, age_id, now),
        )

    for item in schedule_list:
        if not isinstance(item, dict):
            continue
        rid = str(item.get("room") or "").strip() or None
        raw_age = item.get("ageGroupId") or item.get("ageGroup")
        if raw_age:
            age_id = _match_age_group_slug(conn, str(raw_age))
        elif rid and rid in room_age_lookup:
            age_id = room_age_lookup[rid]
        else:
            age_id = _match_age_group_slug(conn, "Adults")

        if rid and rid not in room_age_lookup:
            conn.execute(
                """
                INSERT OR IGNORE INTO rooms
                    (id, name, note, default_age_group_id, override_age_group_id, version, updated_at)
                VALUES (?, ?, '', ?, NULL, 1, ?)
                """,
                (rid, f"Room {rid}", age_id, now),
            )
            room_age_lookup[rid] = age_id

        conn.execute(
            """
            INSERT INTO classes
                (age_group_id, room_id, day, date, start_date, end_date, archived, start_time, end_time, title, topic, leader, cancelled, source, version, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)
            """,
            (
                age_id,
                rid,
                str(item.get("day") or "Sunday").strip(),
                item.get("date") or None,
                item.get("startDate") or item.get("start_date") or None,
                item.get("endDate") or item.get("end_date") or None,
                1 if item.get("archived") else 0,
                str(item.get("start") or "09:00").strip(),
                str(item.get("end") or "10:00").strip(),
                str(item.get("title") or "Scheduled Class").strip(),
                str(item.get("topic") or "").strip(),
                str(item.get("leader") or "").strip(),
                1 if item.get("cancelled") else 0,
                source,
                now,
            ),
        )


def init_db(
    db_path: Path,
    legacy_json_path: Path | None = None,
    default_timezone: str = "America/Chicago",
    seed_sample: bool = True,
):
    conn = connect(db_path)
    migrated_backup_needed = False
    try:
        with write_transaction(conn):
            version = conn.execute("PRAGMA user_version;").fetchone()[0]
            if version < 1:
                for stmt in MIGRATION_V1_SQL.split(";"):
                    sql = stmt.strip()
                    if sql:
                        conn.execute(sql)
                conn.execute("PRAGMA user_version = 1;")
                version = 1
            if version < 2:
                for stmt in MIGRATION_V2_SQL.split(";"):
                    sql = stmt.strip()
                    if sql:
                        conn.execute(sql)
                conn.execute("PRAGMA user_version = 2;")
                version = 2
            if version < 3:
                _apply_migration_v3(conn)
                conn.execute("PRAGMA user_version = 3;")
                version = 3
            if version < 4:
                _apply_migration_v4(conn)
                conn.execute("PRAGMA user_version = 4;")
                version = 4
            if version < 5:
                _apply_migration_v5(conn)
                conn.execute("PRAGMA user_version = 5;")
                version = 5
            if version < 6:
                _apply_migration_v6(conn)
                conn.execute("PRAGMA user_version = 6;")
                version = 6
            if version < 7:
                _apply_migration_v7(conn)
                conn.execute("PRAGMA user_version = 7;")
                version = 7
            if version < 8:
                _apply_migration_v8(conn)
                conn.execute("PRAGMA user_version = 8;")
                version = 8
            if version < 9:
                _apply_migration_v9(conn)
                conn.execute("PRAGMA user_version = 9;")
                version = 9
            if version < 10:
                _apply_migration_v10(conn)
                conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION};")

            now = utc_now_iso()
            existing_groups = conn.execute("SELECT COUNT(*) FROM age_groups").fetchone()[0]
            if existing_groups == 0:
                for ag in DEFAULT_AGE_GROUPS:
                    conn.execute(
                        """
                        INSERT INTO age_groups
                            (id, label, banner_bg, banner_text, badge_bg, badge_text, sort_order, aliases_json, is_default, updated_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            ag["id"],
                            ag["label"],
                            ag["banner_bg"],
                            ag["banner_text"],
                            ag["badge_bg"],
                            ag["badge_text"],
                            ag["sort_order"],
                            json.dumps(ag["aliases"]),
                            ag["is_default"],
                            now,
                        ),
                    )

            conn.execute(
                "INSERT OR IGNORE INTO app_settings (key, value) VALUES ('theme', 'dark')"
            )
            conn.execute(
                "INSERT OR IGNORE INTO app_settings (key, value) VALUES ('timezone', ?)",
                (default_timezone,),
            )
            conn.execute(
                "INSERT OR IGNORE INTO app_settings (key, value) VALUES ('state_version', '1')"
            )

            initialized = conn.execute(
                "SELECT value FROM app_settings WHERE key = 'data_initialized'"
            ).fetchone()
            if not initialized:
                room_count = conn.execute("SELECT COUNT(*) FROM rooms").fetchone()[0]
                class_count = conn.execute("SELECT COUNT(*) FROM classes").fetchone()[0]
                # seed_sample is False for the registry DB when MULTI_TENANT_ONLY is on,
                # so a fresh HallBeacon boot does not create the legacy 101/102/105/204 sample.
                if seed_sample and room_count == 0 and class_count == 0:
                    if legacy_json_path and Path(legacy_json_path).exists():
                        with Path(legacy_json_path).open("r", encoding="utf-8") as fh:
                            legacy_payload = json.load(fh)
                        _seed_from_payload(conn, legacy_payload, source="migrated_json")
                        migrated_backup_needed = True
                    else:
                        _seed_from_payload(conn, DEFAULT_SAMPLE_STATE, source="seed")
                conn.execute(
                    "INSERT OR REPLACE INTO app_settings (key, value) VALUES ('data_initialized', '1')"
                )
                bump_state_version(conn)
    finally:
        conn.close()

    if migrated_backup_needed and legacy_json_path and Path(legacy_json_path).exists():
        backup_path = Path(legacy_json_path).with_name(f"{Path(legacy_json_path).name}.migrated.bak")
        if not backup_path.exists():
            shutil.copy2(legacy_json_path, backup_path)


def migrate_tenant_databases(data_dir: Path, default_timezone: str = "America/Chicago") -> list[str]:
    """Apply idempotent schema migrations to every existing per-tenant SQLite file."""
    tenants_root = Path(data_dir) / "tenants"
    if not tenants_root.is_dir():
        return []
    migrated = []
    for db_path in sorted(tenants_root.glob("*.db")):
        init_db(db_path=db_path, default_timezone=default_timezone, seed_sample=False)
        migrated.append(str(db_path))
    return migrated
