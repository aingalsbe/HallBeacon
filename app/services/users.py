from datetime import datetime, timedelta, timezone
import hashlib
import logging
import re
import secrets
import sqlite3

from werkzeug.security import check_password_hash, generate_password_hash

from app.config import WEAK_PASSWORDS
from app.db import utc_now_iso, write_transaction
from app.rbac import VALID_ROLES, canonical_role, user_is_billing_contact


logger = logging.getLogger(__name__)

USERNAME_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{2,39}$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

# Precomputed hash used for constant-time verification when a username is not found
DUMMY_PASSWORD_HASH = generate_password_hash("dummy-nonexistent-user-secret-padding")


def normalize_username(raw: str) -> str | None:
    candidate = str(raw or "").strip().lower()
    if not USERNAME_RE.match(candidate):
        return None
    return candidate


def normalize_email(raw: str | None) -> str | None:
    if raw is None:
        return ""
    candidate = str(raw).strip().lower()
    if candidate == "":
        return ""
    if len(candidate) > 160 or not EMAIL_RE.match(candidate):
        return None
    return candidate


def hash_reset_token(raw_token: str) -> str:
    return hashlib.sha256(str(raw_token or "").encode("utf-8")).hexdigest()


def create_password_reset_token(
    conn: sqlite3.Connection,
    user_id: int,
    created_by_user_id: int | None,
    ttl_minutes: int = 60,
    in_transaction: bool = False,
) -> tuple[str, str]:
    now = datetime.now(timezone.utc)
    expires = now + timedelta(minutes=max(5, int(ttl_minutes or 60)))
    raw_token = secrets.token_urlsafe(32)
    token_hash = hash_reset_token(raw_token)
    now_iso = now.isoformat()
    expires_iso = expires.isoformat()

    def _insert():
        conn.execute("DELETE FROM password_reset_tokens WHERE expires_at < ?", (now_iso,))
        conn.execute("DELETE FROM password_reset_tokens WHERE user_id = ? AND used_at IS NULL", (user_id,))
        conn.execute(
            """
            INSERT INTO password_reset_tokens
                (token_hash, user_id, created_by_user_id, created_at, expires_at, used_at)
            VALUES (?, ?, ?, ?, ?, NULL)
            """,
            (token_hash, user_id, created_by_user_id, now_iso, expires_iso),
        )

    if in_transaction:
        _insert()
    else:
        with write_transaction(conn):
            _insert()
    return raw_token, expires_iso


def lookup_valid_reset_token(conn: sqlite3.Connection, raw_token: str) -> sqlite3.Row | None:
    candidate = str(raw_token or "").strip()
    if not candidate or len(candidate) > 256:
        return None
    token_hash = hash_reset_token(candidate)
    now_iso = datetime.now(timezone.utc).isoformat()
    return conn.execute(
        """
        SELECT t.token_hash, t.user_id, t.expires_at, t.used_at,
               u.username, u.display_name, u.email, u.role, u.is_active, u.session_version
        FROM password_reset_tokens t
        JOIN users u ON u.id = t.user_id
        WHERE t.token_hash = ?
          AND t.used_at IS NULL
          AND t.expires_at > ?
          AND u.is_active = 1
        """,
        (token_hash, now_iso),
    ).fetchone()


def validate_password_strength(password: str, min_length: int = 10) -> str | None:
    pwd = str(password or "")
    if len(pwd) < min_length:
        return f"Password must be at least {min_length} characters long."
    if pwd.strip().lower() in WEAK_PASSWORDS:
        return "Password is too common. Please choose a stronger password."
    return None


def hash_password(password: str) -> str:
    return generate_password_hash(str(password))


def serialize_user(row: sqlite3.Row, lockout_info: dict | None = None) -> dict:
    info = lockout_info or {}
    keys = row.keys()
    return {
        "id": row["id"],
        "username": row["username"],
        "displayName": row["display_name"],
        "email": row["email"] if "email" in keys else "",
        "role": canonical_role(row["role"]),
        "isBillingContact": user_is_billing_contact(row) or canonical_role(row["role"]) == "owner",
        "isActive": bool(row["is_active"]),
        "mustChangePassword": bool(row["must_change_password"]),
        "isLockedOut": bool(info.get("isLockedOut", False)),
        "lockedUntil": info.get("lockedUntil"),
        "failedAttempts": int(info.get("failedAttempts", 0)),
        "retryAfterSeconds": int(info.get("retryAfterSeconds", 0)),
        "createdAt": row["created_at"],
        "lastLoginAt": row["last_login_at"],
    }


def authenticate_user(conn: sqlite3.Connection, username: str, password: str) -> sqlite3.Row | None:
    uname = str(username or "").strip().lower()
    pwd = str(password or "")
    row = conn.execute("SELECT * FROM users WHERE username = ?", (uname,)).fetchone()
    if not row:
        # Run a dummy check to equalize timing and prevent username enumeration
        check_password_hash(DUMMY_PASSWORD_HASH, pwd)
        return None
    if not row["is_active"]:
        check_password_hash(DUMMY_PASSWORD_HASH, pwd)
        return None
    if not check_password_hash(row["password_hash"], pwd):
        return None
    return row


def bootstrap_initial_admin(conn: sqlite3.Connection, config: dict):
    with write_transaction(conn):
        count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        if count > 0:
            return

        username = normalize_username(config.get("INITIAL_ADMIN_USERNAME", "admin")) or "admin"
        display_name = str(config.get("INITIAL_ADMIN_DISPLAY_NAME") or "Primary Admin").strip()[:80]
        initial_email = normalize_email(config.get("INITIAL_ADMIN_EMAIL")) or ""
        pwd_hash = str(config.get("INITIAL_ADMIN_PASSWORD_HASH") or "").strip()
        raw_pwd = str(config.get("INITIAL_ADMIN_PASSWORD") or "")
        is_prod = config.get("APP_ENV") == "production"

        if pwd_hash:
            final_hash = pwd_hash
        else:
            if is_prod:
                if len(raw_pwd) < int(config.get("MIN_PASSWORD_LENGTH", 10)) or raw_pwd.strip().lower() in WEAK_PASSWORDS:
                    raise RuntimeError(
                        "Refusing to bootstrap initial admin in production: configure "
                        "INITIAL_ADMIN_PASSWORD_HASH (recommended) or a strong INITIAL_ADMIN_PASSWORD."
                    )
                logger.warning(
                    "Bootstrapping initial admin from plaintext INITIAL_ADMIN_PASSWORD. "
                    "Generate a hash via `python -m app.cli hash-password` and use INITIAL_ADMIN_PASSWORD_HASH."
                )
            elif not raw_pwd:
                raw_pwd = "admin123"
            final_hash = hash_password(raw_pwd)

        conn.execute(
            """
            INSERT INTO users
                (username, display_name, email, password_hash, role, is_active, must_change_password, session_version, created_at)
            VALUES (?, ?, ?, ?, 'owner', 1, 0, 1, ?)
            """,
            (username, display_name, initial_email, final_hash, utc_now_iso()),
        )
