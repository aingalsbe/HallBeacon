import argparse
import getpass
from pathlib import Path
import sys

from app.config import load_config
from app.db import connect, init_db, utc_now_iso, write_transaction
from app.services.audit import log_audit
from app.billing import RoomLimitExceeded, VALID_BILLING_METHODS, VALID_BILLING_STATUSES, VALID_PLAN_TIERS
from app.rbac import VALID_ROLES, normalize_assignable_role
from app.services.users import (
    hash_password,
    normalize_username,
    validate_password_strength,
)
from app.tenants import create_tenant, get_tenant, list_tenants, update_tenant_billing


def _prompt_password(explicit: str | None, min_length: int) -> str:
    pwd = explicit if explicit is not None else getpass.getpass("Password: ")
    if explicit is None:
        confirm = getpass.getpass("Confirm password: ")
        if pwd != confirm:
            print("Error: passwords do not match.", file=sys.stderr)
            sys.exit(1)
    err = validate_password_strength(pwd, min_length=min_length)
    if err:
        print(f"Error: {err}", file=sys.stderr)
        sys.exit(1)
    return pwd


def cmd_hash_password(args, config):
    pwd = _prompt_password(args.password, int(config["MIN_PASSWORD_LENGTH"]))
    print(hash_password(pwd))


def cmd_create_admin(args, config):
    username = normalize_username(args.username)
    if not username:
        print("Error: invalid username (3-40 lowercase chars, digits, '.', '_', '-').", file=sys.stderr)
        sys.exit(1)
    role = normalize_assignable_role(args.role)
    if role not in VALID_ROLES:
        print("Error: role must be 'owner', 'admin', or 'billing_contact'.", file=sys.stderr)
        sys.exit(1)
    pwd = _prompt_password(args.password, int(config["MIN_PASSWORD_LENGTH"]))
    init_db(config["DB_PATH"], config.get("LEGACY_JSON_PATH"), config["CHURCH_TIMEZONE"])
    conn = connect(config["DB_PATH"])
    try:
        with write_transaction(conn):
            cur = conn.execute(
                """
                INSERT INTO users
                    (username, display_name, password_hash, role, is_active, must_change_password, created_at)
                VALUES (?, ?, ?, ?, 1, 0, ?)
                """,
                (username, args.display_name.strip()[:80], hash_password(pwd), role, utc_now_iso()),
            )
            log_audit(
                conn,
                action="user_created_cli",
                target_type="user",
                target_id=str(cur.lastrowid),
                details={"username": username, "role": role},
                username="cli",
                actor_ip="local",
            )
        print(f"Created {role} user '{username}'.")
    finally:
        conn.close()


def cmd_reset_password(args, config):
    username = normalize_username(args.username)
    if not username:
        print("Error: invalid username.", file=sys.stderr)
        sys.exit(1)
    pwd = _prompt_password(args.password, int(config["MIN_PASSWORD_LENGTH"]))
    init_db(config["DB_PATH"], config.get("LEGACY_JSON_PATH"), config["CHURCH_TIMEZONE"])
    conn = connect(config["DB_PATH"])
    try:
        with write_transaction(conn):
            row = conn.execute("SELECT id FROM users WHERE username = ?", (username,)).fetchone()
            if not row:
                print(f"Error: user '{username}' not found.", file=sys.stderr)
                sys.exit(1)
            conn.execute(
                "UPDATE users SET password_hash = ?, must_change_password = 0 WHERE id = ?",
                (hash_password(pwd), row["id"]),
            )
            conn.execute("DELETE FROM auth_rate_limits WHERE bucket_key = ?", (f"user:{username}",))
            log_audit(
                conn,
                action="password_reset_cli",
                target_type="user",
                target_id=str(row["id"]),
                details={"username": username},
                username="cli",
                actor_ip="local",
            )
        print(f"Reset password for '{username}'.")
    finally:
        conn.close()


def cmd_create_tenant(args, config):
    init_db(config["DB_PATH"], config.get("LEGACY_JSON_PATH"), config["CHURCH_TIMEZONE"])
    conn = connect(config["DB_PATH"])
    try:
        tenant_cfg = dict(config)
        if args.admin_username:
            tenant_cfg["INITIAL_ADMIN_USERNAME"] = args.admin_username.strip().lower()
        if args.admin_password:
            tenant_cfg["INITIAL_ADMIN_PASSWORD"] = args.admin_password
            tenant_cfg["INITIAL_ADMIN_PASSWORD_HASH"] = ""
        create_kwargs = {}
        if args.max_rooms is not None:
            if str(args.max_rooms).strip().lower() in ("none", "unlimited", ""):
                create_kwargs["max_rooms"] = None
            else:
                create_kwargs["max_rooms"] = int(args.max_rooms)
        result = create_tenant(
            conn,
            config["DATA_DIR"],
            slug=args.slug,
            name=args.name,
            app_config=tenant_cfg,
            default_timezone=args.timezone or config["CHURCH_TIMEZONE"],
            source_db_path=Path(args.import_db) if args.import_db else None,
            source_assets_dir=Path(args.import_assets) if args.import_assets else None,
            allow_reserved=True,
            plan_tier=args.plan_tier,
            billing_status=args.billing_status,
            billing_method=args.billing_method,
            po_number=args.po_number,
            **create_kwargs,
        )
        print(f"Created tenant '{result['slug']}' ({result['name']}) -> {result['dbPath']}")
    except RoomLimitExceeded as exc:
        print(f"Error: {exc} ({exc.as_dict()})", file=sys.stderr)
        sys.exit(1)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)
    finally:
        conn.close()


def cmd_list_tenants(_args, config):
    init_db(config["DB_PATH"], config.get("LEGACY_JSON_PATH"), config["CHURCH_TIMEZONE"])
    conn = connect(config["DB_PATH"])
    try:
        rows = list_tenants(conn)
        if not rows:
            print("No tenants registered.")
            return
        for row in rows:
            status = "active" if row["is_active"] else "inactive"
            plan = row.get("plan_tier") or ""
            billing = row.get("billing_status") or ""
            cap = "unlimited" if row.get("max_rooms") is None else str(row.get("max_rooms"))
            print(f"{row['slug']}\t{row['name']}\t{row['db_filename']}\t{status}\t{plan}\t{billing}\t{cap}")
    finally:
        conn.close()


def cmd_show_tenant(args, config):
    init_db(config["DB_PATH"], config.get("LEGACY_JSON_PATH"), config["CHURCH_TIMEZONE"])
    conn = connect(config["DB_PATH"])
    try:
        tenant = get_tenant(conn, args.slug)
        if not tenant:
            print(f"Error: tenant '{args.slug}' not found.", file=sys.stderr)
            sys.exit(1)
        keys = tenant.keys()
        for key in (
            "slug",
            "name",
            "plan_tier",
            "max_rooms",
            "billing_status",
            "billing_method",
            "po_number",
            "billing_email",
            "trial_ends_at",
            "grace_until",
            "current_period_end",
        ):
            value = tenant[key] if key in keys else ""
            print(f"{key}\t{'' if value is None else value}")
    finally:
        conn.close()


def cmd_update_tenant(args, config):
    init_db(config["DB_PATH"], config.get("LEGACY_JSON_PATH"), config["CHURCH_TIMEZONE"])
    conn = connect(config["DB_PATH"])
    try:
        kwargs = {"data_dir": config["DATA_DIR"]}
        if args.plan_tier is not None:
            kwargs["plan_tier"] = args.plan_tier
        if args.max_rooms is not None:
            if str(args.max_rooms).strip().lower() in ("none", "unlimited"):
                kwargs["max_rooms"] = None
            else:
                kwargs["max_rooms"] = int(args.max_rooms)
        if args.billing_status is not None:
            kwargs["billing_status"] = args.billing_status
        if args.billing_method is not None:
            kwargs["billing_method"] = args.billing_method
        if args.po_number is not None:
            kwargs["po_number"] = args.po_number
        updated = update_tenant_billing(conn, args.slug, **kwargs)
        print(
            f"Updated tenant '{updated.get('slug')}' "
            f"plan={updated.get('plan_tier')} max_rooms={updated.get('max_rooms')} "
            f"status={updated.get('billing_status')} method={updated.get('billing_method')} "
            f"po={updated.get('po_number') or ''}"
        )
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)
    finally:
        conn.close()


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m app.cli", description="HallBeacon admin CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    p_hash = sub.add_parser("hash-password", help="Generate a Werkzeug password hash for INITIAL_ADMIN_PASSWORD_HASH")
    p_hash.add_argument("--password", help="Password to hash (omit to prompt securely)")

    p_create = sub.add_parser("create-admin", help="Create a new owner, admin, or billing_contact user in SQLite")
    p_create.add_argument("--username", required=True)
    p_create.add_argument("--display-name", required=True)
    p_create.add_argument(
        "--role",
        default="owner",
        choices=["admin", "owner", "billing_contact", "super_admin"],
    )
    p_create.add_argument("--password", help="Password (omit to prompt securely)")

    p_reset = sub.add_parser("reset-password", help="Reset a user's password and clear lockouts")
    p_reset.add_argument("--username", required=True)
    p_reset.add_argument("--password", help="New password (omit to prompt securely)")

    p_ct = sub.add_parser("create-tenant", help="Create (or import) a multi-tenant organization")
    p_ct.add_argument("--slug", required=True, help="URL slug (e.g. lbc)")
    p_ct.add_argument("--name", required=True, help="Organization display name")
    p_ct.add_argument("--timezone", help="Default timezone (e.g. America/Chicago)")
    p_ct.add_argument("--import-db", help="Optional existing SQLite DB path to migrate into this tenant")
    p_ct.add_argument("--import-assets", help="Optional existing theme_assets directory to copy")
    p_ct.add_argument("--admin-username", help="Initial admin username (for fresh tenants)")
    p_ct.add_argument("--admin-password", help="Initial admin password (for fresh tenants)")
    p_ct.add_argument("--plan-tier", choices=list(VALID_PLAN_TIERS), help="Plan tier for the new tenant")
    p_ct.add_argument("--max-rooms", help="Room cap (integer) or 'unlimited'")
    p_ct.add_argument("--billing-status", choices=list(VALID_BILLING_STATUSES))
    p_ct.add_argument("--billing-method", choices=list(VALID_BILLING_METHODS))
    p_ct.add_argument("--po-number", help="Purchase order number")

    sub.add_parser("list-tenants", help="List registered multi-tenant organizations")

    p_show = sub.add_parser("show-tenant", help="Show a tenant plan and billing fields")
    p_show.add_argument("--slug", required=True)

    p_upd = sub.add_parser("update-tenant", help="Update a tenant plan, room cap, or billing fields")
    p_upd.add_argument("--slug", required=True)
    p_upd.add_argument("--plan-tier", choices=list(VALID_PLAN_TIERS))
    p_upd.add_argument("--max-rooms", help="Room cap (integer) or 'unlimited'")
    p_upd.add_argument("--billing-status", choices=list(VALID_BILLING_STATUSES))
    p_upd.add_argument("--billing-method", choices=list(VALID_BILLING_METHODS))
    p_upd.add_argument("--po-number")

    args = parser.parse_args(argv)
    config = load_config()
    if args.command == "hash-password":
        cmd_hash_password(args, config)
    elif args.command == "create-admin":
        cmd_create_admin(args, config)
    elif args.command == "reset-password":
        cmd_reset_password(args, config)
    elif args.command == "create-tenant":
        cmd_create_tenant(args, config)
    elif args.command == "list-tenants":
        cmd_list_tenants(args, config)
    elif args.command == "show-tenant":
        cmd_show_tenant(args, config)
    elif args.command == "update-tenant":
        cmd_update_tenant(args, config)


if __name__ == "__main__":
    main()
