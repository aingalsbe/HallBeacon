from datetime import datetime, timedelta, timezone
from pathlib import Path
import re
import secrets
import shutil
import sqlite3

from app.db import connect, init_db, utc_now_iso, write_transaction
from app.services.users import bootstrap_initial_admin


TENANT_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,47}$")
RESERVED_SLUGS = {"api", "assets", "admin", "pair", "health", "d", "a", "t", "static"}


def normalize_tenant_slug(raw_slug: str) -> str | None:
    slug = str(raw_slug or "").strip().lower()
    if not TENANT_SLUG_RE.match(slug) or slug in RESERVED_SLUGS:
        return None
    return slug


def tenant_paths(data_dir: Path, slug: str) -> tuple[Path, Path]:
    tenants_root = Path(data_dir) / "tenants"
    db_path = tenants_root / f"{slug}.db"
    assets_dir = tenants_root / slug / "theme_assets"
    return db_path, assets_dir


def get_tenant(registry_conn: sqlite3.Connection, raw_slug: str) -> sqlite3.Row | None:
    slug = normalize_tenant_slug(raw_slug)
    if not slug:
        return None
    return registry_conn.execute(
        "SELECT * FROM tenants WHERE slug = ? AND is_active = 1",
        (slug,),
    ).fetchone()


def list_tenants(registry_conn: sqlite3.Connection) -> list[dict]:
    rows = registry_conn.execute(
        "SELECT id, slug, name, db_filename, is_active, created_at FROM tenants ORDER BY slug ASC"
    ).fetchall()
    return [dict(r) for r in rows]


def create_tenant(
    registry_conn: sqlite3.Connection,
    data_dir: Path,
    slug: str,
    name: str,
    *,
    app_config: dict | None = None,
    default_timezone: str = "America/Chicago",
    source_db_path: Path | None = None,
    source_assets_dir: Path | None = None,
) -> dict:
    clean_slug = normalize_tenant_slug(slug)
    if not clean_slug:
        raise ValueError(f"Invalid organization slug: {slug!r}. Use 2-48 lowercase letters, digits, or hyphens.")
    clean_name = str(name or "").strip() or clean_slug.upper()

    existing = registry_conn.execute("SELECT id FROM tenants WHERE slug = ?", (clean_slug,)).fetchone()
    if existing:
        raise ValueError(f"Tenant '{clean_slug}' already exists.")

    db_path, assets_dir = tenant_paths(data_dir, clean_slug)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    assets_dir.mkdir(parents=True, exist_ok=True)

    if source_db_path is not None:
        src = Path(source_db_path)
        if not src.exists():
            raise FileNotFoundError(f"Source database not found: {src}")
        src_conn = connect(src)
        try:
            dst_conn = sqlite3.connect(str(db_path))
            try:
                src_conn.backup(dst_conn)
            finally:
                dst_conn.close()
        finally:
            src_conn.close()
        init_db(db_path=db_path, default_timezone=default_timezone)
        if source_assets_dir is not None and Path(source_assets_dir).exists():
            shutil.copytree(source_assets_dir, assets_dir, dirs_exist_ok=True)
    else:
        init_db(db_path=db_path, default_timezone=default_timezone)
        if app_config:
            t_conn = connect(db_path)
            try:
                bootstrap_initial_admin(t_conn, app_config)
            finally:
                t_conn.close()

    now = utc_now_iso()
    with write_transaction(registry_conn):
        registry_conn.execute(
            """
            INSERT INTO tenants (slug, name, db_filename, is_active, created_at)
            VALUES (?, ?, ?, 1, ?)
            """,
            (clean_slug, clean_name, db_path.name, now),
        )

    return {
        "slug": clean_slug,
        "name": clean_name,
        "dbPath": str(db_path),
        "assetsDir": str(assets_dir),
    }


def create_pairing_code(
    registry_conn: sqlite3.Connection,
    org_slug: str,
    room_id: str,
    ttl_minutes: int = 15,
) -> dict:
    clean_slug = normalize_tenant_slug(org_slug)
    if not clean_slug:
        raise ValueError("Invalid organization slug")
    clean_room = str(room_id or "").strip()
    if not clean_room:
        raise ValueError("Room ID is required")

    now_dt = datetime.now(timezone.utc)
    now_iso = now_dt.isoformat()
    expires_iso = (now_dt + timedelta(minutes=max(1, ttl_minutes))).isoformat()

    with write_transaction(registry_conn):
        registry_conn.execute("DELETE FROM pairing_codes WHERE expires_at <= ?", (now_iso,))
        code = ""
        for _ in range(10):
            candidate = f"{secrets.randbelow(900000) + 100000}"
            exists = registry_conn.execute(
                "SELECT 1 FROM pairing_codes WHERE code = ?",
                (candidate,),
            ).fetchone()
            if not exists:
                code = candidate
                break
        if not code:
            raise RuntimeError("Could not allocate a unique pairing code")
        registry_conn.execute(
            """
            INSERT INTO pairing_codes (code, org_slug, room_id, created_at, expires_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (code, clean_slug, clean_room, now_iso, expires_iso),
        )

    return {
        "code": code,
        "orgSlug": clean_slug,
        "roomId": clean_room,
        "expiresAt": expires_iso,
    }


def resolve_pairing_code(registry_conn: sqlite3.Connection, raw_code: str) -> dict | None:
    code = re.sub(r"\D", "", str(raw_code or ""))
    if len(code) != 6:
        return None
    now_iso = datetime.now(timezone.utc).isoformat()
    row = registry_conn.execute(
        "SELECT code, org_slug, room_id, expires_at FROM pairing_codes WHERE code = ? AND expires_at > ?",
        (code, now_iso),
    ).fetchone()
    if not row:
        return None
    tenant = get_tenant(registry_conn, row["org_slug"])
    if not tenant:
        return None
    return {
        "code": row["code"],
        "orgSlug": tenant["slug"],
        "orgName": tenant["name"],
        "roomId": row["room_id"],
        "expiresAt": row["expires_at"],
    }
