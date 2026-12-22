from flask import Blueprint, Response, current_app, g, jsonify, request, send_from_directory

from app.db import get_registry_db
from app.routes.auth import require_admin
from app.tenants import create_pairing_code, get_tenant, resolve_pairing_code


tenants_bp = Blueprint("tenants", __name__)


def _org_not_found():
    return send_from_directory(current_app.static_folder, "org-not-found.html"), 404


def _tenant_shell():
    html = current_app.config.get("TENANT_INDEX_HTML")
    if not html:
        from app.branding import tenant_index_html

        html = tenant_index_html()
    resp = Response(html, mimetype="text/html; charset=utf-8")
    # The shell carries the cache-busted app.js/styles.css URLs. Revalidate it
    # so a kiosk reload cannot keep yesterday's script tag for hours.
    resp.headers["Cache-Control"] = "no-cache"
    return resp


@tenants_bp.route("/d/<org_slug>/<path:room_id>", methods=["GET"])
def tenant_display_page(org_slug, room_id):
    tenant = get_tenant(get_registry_db(), org_slug)
    if not tenant:
        return _org_not_found()
    return _tenant_shell()


@tenants_bp.route("/a/<org_slug>", methods=["GET"])
@tenants_bp.route("/a/<org_slug>/admin", methods=["GET"])
def tenant_admin_page(org_slug):
    tenant = get_tenant(get_registry_db(), org_slug)
    if not tenant:
        return _org_not_found()
    return _tenant_shell()


@tenants_bp.route("/pair", methods=["GET"])
def pair_page():
    return send_from_directory(current_app.static_folder, "pair.html")


@tenants_bp.route("/api/tenants/<org_slug>", methods=["GET"])
def get_tenant_info(org_slug):
    tenant = get_tenant(get_registry_db(), org_slug)
    if not tenant:
        return jsonify({"error": "Organization not found"}), 404
    return jsonify({"slug": tenant["slug"], "name": tenant["name"]})


@tenants_bp.route("/api/pair", methods=["POST"])
def resolve_pair_code():
    body = request.get_json(silent=True) or {}
    if not isinstance(body, dict):
        return jsonify({"error": "Invalid JSON body"}), 400
    code = str(body.get("code") or "").strip()
    resolved = resolve_pairing_code(get_registry_db(), code)
    if not resolved:
        return jsonify({"error": "Invalid or expired pairing code"}), 404
    return jsonify(
        {
            "ok": True,
            "code": resolved["code"],
            "orgSlug": resolved["orgSlug"],
            "orgName": resolved["orgName"],
            "roomId": resolved["roomId"],
            "displayUrl": f"/d/{resolved['orgSlug']}/{resolved['roomId']}",
        }
    )


@tenants_bp.route("/api/pairing-codes", methods=["POST"])
@require_admin
def generate_pair_code():
    slug = g.get("tenant_slug")
    if not slug:
        return jsonify({"error": "Pairing codes require a tenant organization context (/api/t/<org_slug>/pairing-codes)"}), 400
    body = request.get_json(silent=True) or {}
    if not isinstance(body, dict):
        return jsonify({"error": "Invalid JSON body"}), 400
    room_id = str(body.get("roomId") or "").strip()
    if not room_id:
        return jsonify({"error": "roomId is required"}), 400
    ttl_minutes = int(body.get("ttlMinutes") or 15)
    try:
        created = create_pairing_code(get_registry_db(), slug, room_id, ttl_minutes=ttl_minutes)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    return jsonify({"ok": True, **created}), 201
