import sqlite3

from flask import Blueprint, current_app, g, jsonify, request

from app.db import get_db, utc_now_iso, write_transaction
from app.routes.auth import require_super_admin
from app.security import get_user_lockout_map, unlock_user_account
from app.services.audit import log_audit
from app.services.mailer import EmailDeliveryError, get_email_provider, is_smtp_configured, send_recovery_email
from app.rbac import VALID_ROLES, is_owner_role, normalize_assignable_role
from app.services.users import (
    create_password_reset_token,
    hash_password,
    normalize_email,
    normalize_username,
    serialize_user,
    validate_password_strength,
)


users_bp = Blueprint("users", __name__)


@users_bp.route("/api/users", methods=["GET"])
@require_super_admin
def list_users():
    db = get_db()
    rows = db.execute(
        "SELECT * FROM users ORDER BY CASE role WHEN 'owner' THEN 0 WHEN 'super_admin' THEN 0 ELSE 1 END, username ASC"
    ).fetchall()
    lockouts = get_user_lockout_map(db)
    provider = get_email_provider(current_app.config)
    return jsonify(
        {
            "users": [serialize_user(r, lockouts.get(r["username"].lower())) for r in rows],
            "smtpConfigured": provider is not None,
            "emailProvider": provider,
            "resetTtlMinutes": int(current_app.config.get("PASSWORD_RESET_TTL_MINUTES", 60)),
        }
    )


@users_bp.route("/api/users", methods=["POST"])
@require_super_admin
def create_user():
    body = request.get_json(silent=True) or {}
    if not isinstance(body, dict):
        return jsonify({"error": "Invalid JSON body"}), 400

    username = normalize_username(body.get("username"))
    if not username:
        return (
            jsonify(
                {
                    "error": "Username must be 3-40 characters (lowercase letters, numbers, '.', '_', '-')"
                }
            ),
            400,
        )

    display_name = str(body.get("displayName") or "").strip()[:80]
    if not display_name:
        return jsonify({"error": "Display name is required"}), 400

    email = normalize_email(body.get("email"))
    if email is None:
        return jsonify({"error": "Invalid email address format"}), 400

    role = normalize_assignable_role(body.get("role") or "admin")
    if role not in VALID_ROLES:
        return jsonify({"error": "Role must be 'owner', 'admin', or 'billing_contact'"}), 400
    is_billing_contact = 1 if (role == "billing_contact" or body.get("isBillingContact")) else 0

    password = str(body.get("password") or "")
    min_len = int(current_app.config.get("MIN_PASSWORD_LENGTH", 10))
    pwd_err = validate_password_strength(password, min_length=min_len)
    if pwd_err:
        return jsonify({"error": pwd_err}), 400

    must_change = 1 if body.get("mustChangePassword", True) else 0
    db = get_db()
    now = utc_now_iso()

    try:
        with write_transaction(db):
            cur = db.execute(
                """
                INSERT INTO users
                    (username, display_name, email, password_hash, role, is_active, must_change_password, session_version, is_billing_contact, created_at)
                VALUES (?, ?, ?, ?, ?, 1, ?, 1, ?, ?)
                """,
                (username, display_name, email, hash_password(password), role, must_change, is_billing_contact, now),
            )
            new_id = cur.lastrowid
            log_audit(
                db,
                action="user_created",
                target_type="user",
                target_id=str(new_id),
                details={
                "username": username,
                "displayName": display_name,
                "email": email,
                "role": role,
                "isBillingContact": bool(is_billing_contact),
            },
            )
            row = db.execute("SELECT * FROM users WHERE id = ?", (new_id,)).fetchone()
    except sqlite3.IntegrityError:
        return jsonify({"error": f"Username '{username}' already exists"}), 409

    return jsonify({"ok": True, "user": serialize_user(row)}), 201


@users_bp.route("/api/users/<int:user_id>", methods=["PATCH"])
@require_super_admin
def update_user(user_id: int):
    body = request.get_json(silent=True) or {}
    if not isinstance(body, dict):
        return jsonify({"error": "Invalid JSON body"}), 400

    db = get_db()
    with write_transaction(db):
        existing = db.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if not existing:
            return jsonify({"error": f"User #{user_id} not found"}), 404

        display_name = existing["display_name"]
        if "displayName" in body:
            display_name = str(body["displayName"] or "").strip()[:80]
            if not display_name:
                return jsonify({"error": "Display name cannot be empty"}), 400

        email = existing["email"] if "email" in existing.keys() else ""
        if "email" in body:
            email = normalize_email(body.get("email"))
            if email is None:
                return jsonify({"error": "Invalid email address format"}), 400

        role = existing["role"]
        if "role" in body:
            role = normalize_assignable_role(body.get("role"))
            if role not in VALID_ROLES:
                return jsonify({"error": "Role must be 'owner', 'admin', or 'billing_contact'"}), 400

        is_billing_contact = existing["is_billing_contact"] if "is_billing_contact" in existing.keys() else 0
        if "isBillingContact" in body:
            is_billing_contact = 1 if body.get("isBillingContact") else 0
        if role == "billing_contact":
            is_billing_contact = 1

        is_active = existing["is_active"]
        if "isActive" in body:
            is_active = 1 if body["isActive"] else 0

        # Protect against locking out the system by removing the last active owner
        was_active_owner = is_owner_role(existing["role"]) and existing["is_active"] == 1
        will_be_active_owner = is_owner_role(role) and is_active == 1
        if was_active_owner and not will_be_active_owner:
            other_owners = db.execute(
                """
                SELECT COUNT(*) FROM users
                WHERE role IN ('owner', 'super_admin') AND is_active = 1 AND id != ?
                """,
                (user_id,),
            ).fetchone()[0]
            if other_owners == 0:
                return (
                    jsonify({"error": "Cannot deactivate or demote the last active owner"}),
                    400,
                )

        if user_id == g.current_user["id"] and not is_active:
            return jsonify({"error": "You cannot deactivate your own active account"}), 400

        must_change = existing["must_change_password"]
        if "mustChangePassword" in body:
            must_change = 1 if body["mustChangePassword"] else 0

        password_hash = existing["password_hash"]
        password_reset = False
        if "password" in body and body["password"]:
            min_len = int(current_app.config.get("MIN_PASSWORD_LENGTH", 10))
            pwd_err = validate_password_strength(str(body["password"]), min_length=min_len)
            if pwd_err:
                return jsonify({"error": pwd_err}), 400
            password_hash = hash_password(str(body["password"]))
            password_reset = True
            if "mustChangePassword" not in body:
                must_change = 1

        unlocked = False
        if body.get("unlock"):
            unlock_res = unlock_user_account(db, existing["username"], in_transaction=True)
            unlocked = bool(unlock_res["clearedUserBucket"] or unlock_res["clearedIpBucket"])

        bump_sess = (
            password_reset
            or (role != existing["role"])
            or (is_active != existing["is_active"])
            or (
                int(is_billing_contact)
                != int(existing["is_billing_contact"] if "is_billing_contact" in existing.keys() else 0)
            )
        )
        session_version = (existing["session_version"] if "session_version" in existing.keys() else 1) + (1 if bump_sess else 0)

        db.execute(
            """
            UPDATE users
            SET display_name = ?, email = ?, role = ?, is_active = ?, must_change_password = ?, password_hash = ?, session_version = ?, is_billing_contact = ?
            WHERE id = ?
            """,
            (display_name, email, role, is_active, must_change, password_hash, session_version, is_billing_contact, user_id),
        )
        log_audit(
            db,
            action="user_updated",
            target_type="user",
            target_id=str(user_id),
            details={
                "username": existing["username"],
                "email": email,
                "role": role,
                "isBillingContact": bool(is_billing_contact),
                "isActive": bool(is_active),
                "passwordReset": password_reset,
                "mustChangePassword": bool(must_change),
                "unlocked": unlocked,
            },
        )
        updated = db.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        lockouts = get_user_lockout_map(db)

    return jsonify({"ok": True, "user": serialize_user(updated, lockouts.get(updated["username"].lower()))})


@users_bp.route("/api/users/<int:user_id>/reset-link", methods=["POST"])
@require_super_admin
def issue_recovery_link(user_id: int):
    body = request.get_json(silent=True) or {}
    if not isinstance(body, dict):
        return jsonify({"error": "Invalid JSON body"}), 400

    send_email_flag = bool(body.get("sendEmail", True))
    ttl_minutes = int(current_app.config.get("PASSWORD_RESET_TTL_MINUTES", 60))

    db = get_db()
    with write_transaction(db):
        existing = db.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if not existing:
            return jsonify({"error": f"User #{user_id} not found"}), 404
        if not existing["is_active"]:
            return jsonify({"error": "Reactivate this account before sending a recovery link."}), 400

        target_email = existing["email"] if "email" in existing.keys() else ""
        if "email" in body:
            parsed_email = normalize_email(body.get("email"))
            if parsed_email is None:
                return jsonify({"error": "Invalid email address format"}), 400
            target_email = parsed_email
            db.execute("UPDATE users SET email = ? WHERE id = ?", (target_email, user_id))

        unlock_res = unlock_user_account(db, existing["username"], in_transaction=True)
        db.execute(
            "UPDATE users SET must_change_password = 1, session_version = session_version + 1 WHERE id = ?",
            (user_id,),
        )
        raw_token, expires_at = create_password_reset_token(
            db,
            user_id=user_id,
            created_by_user_id=g.current_user["id"],
            ttl_minutes=ttl_minutes,
            in_transaction=True,
        )
        updated = db.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()

    base_url = str(current_app.config.get("APP_BASE_URL") or "").strip().rstrip("/")
    if not base_url:
        base_url = request.url_root.rstrip("/")
    tenant_slug = g.get("tenant_slug")
    if tenant_slug:
        reset_url = f"{base_url}/a/{tenant_slug}?reset={raw_token}"
    else:
        reset_url = f"{base_url}/?reset={raw_token}"

    smtp_ready = is_smtp_configured(current_app.config)
    email_sent = False
    email_error = None
    if send_email_flag and target_email and smtp_ready:
        try:
            send_recovery_email(
                current_app.config,
                to_email=target_email,
                display_name=updated["display_name"],
                username=updated["username"],
                reset_url=reset_url,
                expires_minutes=ttl_minutes,
            )
            email_sent = True
        except EmailDeliveryError as exc:
            email_error = str(exc)
    elif send_email_flag and not target_email:
        email_error = "No email address on file for this account."
    elif send_email_flag and not smtp_ready:
        email_error = "SMTP is not configured on the server (.env)."

    with write_transaction(db):
        log_audit(
            db,
            action="password_reset_link_created",
            target_type="user",
            target_id=str(user_id),
            details={
                "username": updated["username"],
                "emailSent": email_sent,
                "recipientEmail": target_email,
                "unlocked": bool(unlock_res["clearedUserBucket"] or unlock_res["clearedIpBucket"]),
                "expiresMinutes": ttl_minutes,
            },
        )
        lockouts = get_user_lockout_map(db)

    return jsonify(
        {
            "ok": True,
            "resetUrl": reset_url,
            "expiresAt": expires_at,
            "expiresMinutes": ttl_minutes,
            "emailSent": email_sent,
            "emailError": email_error,
            "recipientEmail": target_email,
            "smtpConfigured": smtp_ready,
            "user": serialize_user(updated, lockouts.get(updated["username"].lower())),
        }
    )


@users_bp.route("/api/users/<int:user_id>/unlock", methods=["POST"])
@require_super_admin
def unlock_user(user_id: int):
    db = get_db()
    with write_transaction(db):
        existing = db.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if not existing:
            return jsonify({"error": f"User #{user_id} not found"}), 404

        unlock_res = unlock_user_account(db, existing["username"], in_transaction=True)
        log_audit(
            db,
            action="user_unlocked",
            target_type="user",
            target_id=str(user_id),
            details={
                "username": existing["username"],
                "clearedUserBucket": unlock_res["clearedUserBucket"],
                "clearedIpBucket": unlock_res["clearedIpBucket"],
            },
        )
        lockouts = get_user_lockout_map(db)

    return jsonify(
        {
            "ok": True,
            "unlocked": True,
            "user": serialize_user(existing, lockouts.get(existing["username"].lower())),
        }
    )
