from datetime import datetime, timedelta, timezone
from pathlib import Path
import re
import secrets
import shutil
import sqlite3

from app.db import connect, init_db, utc_now_iso, write_transaction
from app.services.users import bootstrap_initial_admin


TENANT_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,47}$")
RESERVED_SLUGS = {
    "api",
    "assets",
    "admin",
    "pair",
    "health",
    "d",
    "a",
    "t",
    "static",
    "demo",
    "lbc",
    "billing",
    "stripe",
    "signup",
    "login",
    "logout",
    "pricing",
    "support",
    "www",
    "app",
    "status",
    "webhook",
    "webhooks",
    "account",
    "accounts",
    "org",
    "orgs",
}


def parse_tenant_slug(raw_slug: str) -> str | None:
    """Validate slug format for looking up an already-registered tenant."""
    slug = str(raw_slug or "").strip().lower()
    if not TENANT_SLUG_RE.match(slug):
        return None
    return slug


def normalize_tenant_slug(raw_slug: str) -> str | None:
    """Validate a slug for creating a new tenant. Reserved names are rejected."""
    slug = parse_tenant_slug(raw_slug)
    if not slug or slug in RESERVED_SLUGS:
        return None
    return slug


def tenant_paths(data_dir: Path, slug: str) -> tuple[Path, Path]:
    tenants_root = Path(data_dir) / "tenants"
    db_path = tenants_root / f"{slug}.db"
    assets_dir = tenants_root / slug / "theme_assets"
    return db_path, assets_dir


def get_tenant(registry_conn: sqlite3.Connection, raw_slug: str) -> sqlite3.Row | None:
    slug = parse_tenant_slug(raw_slug)
    if not slug:
        return None
    return registry_conn.execute(
        "SELECT * FROM tenants WHERE slug = ? AND is_active = 1",
        (slug,),
    ).fetchone()


def list_tenants(registry_conn: sqlite3.Connection) -> list[dict]:
    rows = registry_conn.execute(
        """
        SELECT id, slug, name, db_filename, is_active, created_at,
               plan_tier, max_rooms, billing_status, billing_method, po_number,
               billing_email, trial_ends_at, grace_until, current_period_end
        FROM tenants
        ORDER BY slug ASC
        """
    ).fetchall()
    return [dict(r) for r in rows]


def _plan_defaults_for_slug(slug: str) -> dict:
    if slug == "demo":
        return {
            "plan_tier": "demo",
            "max_rooms": None,
            "billing_status": "demo",
            "billing_method": "none",
        }
    if slug == "lbc":
        return {
            "plan_tier": "comped",
            "max_rooms": None,
            "billing_status": "comped",
            "billing_method": "none",
        }
    return {
        "plan_tier": "comped",
        "max_rooms": None,
        "billing_status": "comped",
        "billing_method": "none",
    }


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
    allow_reserved: bool = False,
    plan_tier: str | None = None,
    max_rooms: int | None | object = ...,
    billing_status: str | None = None,
    billing_method: str | None = None,
    po_number: str | None = None,
) -> dict:
    from app.billing import (
        VALID_BILLING_METHODS,
        VALID_BILLING_STATUSES,
        VALID_PLAN_TIERS,
        count_rooms,
        default_max_rooms_for_tier,
        enforce_room_cap,
    )

    lookup_slug = parse_tenant_slug(slug)
    if not lookup_slug:
        raise ValueError(f"Invalid organization slug: {slug!r}. Use 2-48 lowercase letters, digits, or hyphens.")
    if lookup_slug in RESERVED_SLUGS and not allow_reserved:
        raise ValueError(f"Organization slug {lookup_slug!r} is reserved.")
    clean_slug = lookup_slug
    clean_name = str(name or "").strip() or clean_slug.upper()

    defaults = _plan_defaults_for_slug(clean_slug)
    clean_plan = str(plan_tier or defaults["plan_tier"]).strip().lower()
    if clean_plan not in VALID_PLAN_TIERS:
        raise ValueError(f"Invalid plan_tier: {plan_tier!r}")
    clean_status = str(billing_status or defaults["billing_status"]).strip().lower()
    if clean_status not in VALID_BILLING_STATUSES:
        raise ValueError(f"Invalid billing_status: {billing_status!r}")
    clean_method = str(billing_method or defaults["billing_method"]).strip().lower()
    if clean_method not in VALID_BILLING_METHODS:
        raise ValueError(f"Invalid billing_method: {billing_method!r}")
    if max_rooms is ...:
        clean_max_rooms = defaults["max_rooms"] if plan_tier is None else default_max_rooms_for_tier(clean_plan)
    elif max_rooms is None:
        clean_max_rooms = None
    else:
        clean_max_rooms = int(max_rooms)
        if clean_max_rooms < 0:
            raise ValueError("max_rooms must be >= 0 or omitted for unlimited.")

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
        imported = connect(db_path)
        try:
            imported_rooms = count_rooms(imported)
        finally:
            imported.close()
        try:
            enforce_room_cap(imported_rooms, clean_max_rooms, clean_plan)
        except Exception:
            if db_path.exists():
                db_path.unlink()
            raise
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
            INSERT INTO tenants (
                slug, name, db_filename, is_active, created_at,
                plan_tier, max_rooms, billing_status, billing_method, po_number
            )
            VALUES (?, ?, ?, 1, ?, ?, ?, ?, ?, ?)
            """,
            (
                clean_slug,
                clean_name,
                db_path.name,
                now,
                clean_plan,
                clean_max_rooms,
                clean_status,
                clean_method,
                (str(po_number).strip()[:80] if po_number else None),
            ),
        )

    return {
        "slug": clean_slug,
        "name": clean_name,
        "dbPath": str(db_path),
        "assetsDir": str(assets_dir),
        "planTier": clean_plan,
        "maxRooms": clean_max_rooms,
        "billingStatus": clean_status,
    }


def update_tenant_billing(
    registry_conn: sqlite3.Connection,
    slug: str,
    *,
    data_dir: Path | None = None,
    plan_tier: str | None = None,
    max_rooms: int | None | object = ...,
    billing_status: str | None = None,
    billing_method: str | None = None,
    po_number: str | None | object = ...,
    billing_email: str | None | object = ...,
) -> dict:
    from app.billing import (
        VALID_BILLING_METHODS,
        VALID_BILLING_STATUSES,
        VALID_PLAN_TIERS,
        can_change_plan,
        count_rooms,
        default_max_rooms_for_tier,
    )

    tenant = get_tenant(registry_conn, slug)
    if not tenant:
        raise ValueError(f"Tenant '{slug}' not found.")

    next_plan = tenant["plan_tier"] if "plan_tier" in tenant.keys() else "comped"
    next_max = tenant["max_rooms"] if "max_rooms" in tenant.keys() else None
    next_status = tenant["billing_status"] if "billing_status" in tenant.keys() else "comped"
    next_method = tenant["billing_method"] if "billing_method" in tenant.keys() else "none"
    next_po = tenant["po_number"] if "po_number" in tenant.keys() else None
    next_email = tenant["billing_email"] if "billing_email" in tenant.keys() else None

    if plan_tier is not None:
        clean_plan = str(plan_tier).strip().lower()
        if clean_plan not in VALID_PLAN_TIERS:
            raise ValueError(f"Invalid plan_tier: {plan_tier!r}")
        next_plan = clean_plan
        if max_rooms is ...:
            next_max = default_max_rooms_for_tier(clean_plan)

    if max_rooms is not ...:
        if max_rooms is None:
            next_max = None
        else:
            next_max = int(max_rooms)
            if next_max < 0:
                raise ValueError("max_rooms must be >= 0 or unlimited.")

    if billing_status is not None:
        clean_status = str(billing_status).strip().lower()
        if clean_status not in VALID_BILLING_STATUSES:
            raise ValueError(f"Invalid billing_status: {billing_status!r}")
        next_status = clean_status

    if billing_method is not None:
        clean_method = str(billing_method).strip().lower()
        if clean_method not in VALID_BILLING_METHODS:
            raise ValueError(f"Invalid billing_method: {billing_method!r}")
        next_method = clean_method

    if po_number is not ...:
        next_po = None if po_number in (None, "") else str(po_number).strip()[:80]
    if billing_email is not ...:
        next_email = None if billing_email in (None, "") else str(billing_email).strip()[:160]

    current_rooms = 0
    db_path = None
    if data_dir is not None:
        db_path, _assets = tenant_paths(data_dir, tenant["slug"])
    if db_path is not None and db_path.exists():
        t_conn = connect(db_path)
        try:
            current_rooms = count_rooms(t_conn)
        finally:
            t_conn.close()
        gate = can_change_plan(current_rooms, next_max)
        if not gate["ok"]:
            raise ValueError(gate["error"])

    with write_transaction(registry_conn):
        registry_conn.execute(
            """
            UPDATE tenants
            SET plan_tier = ?, max_rooms = ?, billing_status = ?, billing_method = ?,
                po_number = ?, billing_email = ?
            WHERE slug = ?
            """,
            (next_plan, next_max, next_status, next_method, next_po, next_email, tenant["slug"]),
        )

    updated = get_tenant(registry_conn, tenant["slug"])
    return dict(updated) if updated else {}


def create_pairing_code(
    registry_conn: sqlite3.Connection,
    org_slug: str,
    room_id: str,
    ttl_minutes: int = 15,
) -> dict:
    clean_slug = parse_tenant_slug(org_slug)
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
