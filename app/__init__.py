from pathlib import Path

from flask import Flask, Response, g, jsonify, redirect, request, send_from_directory
from werkzeug.middleware.proxy_fix import ProxyFix

from app.config import load_config, validate_security_config
from app.db import close_db, connect, get_registry_db, init_db, migrate_tenant_databases
from app.routes.age_groups import age_groups_bp
from app.routes.audit import audit_bp
from app.routes.auth import auth_bp
from app.routes.billing import billing_bp
from app.routes.classes import classes_bp
from app.routes.exceptions import exceptions_bp
from app.routes.imports import imports_bp
from app.routes.rooms import rooms_bp
from app.routes.settings import settings_bp
from app.routes.state import state_bp
from app.routes.tenants import tenants_bp
from app.routes.themes import themes_bp
from app.routes.users import users_bp
from app.security import apply_security_headers
from app.services.users import bootstrap_initial_admin
from app.branding import legacy_index_html, tenant_index_html
from app.tenants import get_tenant, tenant_paths


ROOT_DIR = Path(__file__).resolve().parent.parent


class TenantPrefixMiddleware:
    """Rewrites /api/t/<org_slug>/<rest> to /api/<rest> with tenant slug in WSGI environ."""

    def __init__(self, wsgi_app):
        self.wsgi_app = wsgi_app

    def __call__(self, environ, start_response):
        environ.pop("hallbeacon.tenant_slug", None)
        path = environ.get("PATH_INFO") or ""
        if path.startswith("/api/t/"):
            remainder = path[len("/api/t/"):]
            if "/" in remainder:
                slug, rest = remainder.split("/", 1)
                if slug and rest:
                    environ["hallbeacon.tenant_slug"] = slug
                    environ["PATH_INFO"] = f"/api/{rest}"
        return self.wsgi_app(environ, start_response)


def create_app(test_config=None) -> Flask:
    config = load_config(test_config)
    validate_security_config(config)

    app = Flask(
        __name__,
        static_folder=str(ROOT_DIR / "public"),
        static_url_path="",
    )
    app.config.update(config)

    proxy_hops = int(app.config.get("TRUSTED_PROXY_COUNT", 0))
    if proxy_hops > 0:
        app.wsgi_app = ProxyFix(
            app.wsgi_app,
            x_for=proxy_hops,
            x_proto=proxy_hops,
            x_host=proxy_hops,
            x_prefix=proxy_hops,
        )

    init_db(
        db_path=app.config["DB_PATH"],
        legacy_json_path=app.config.get("LEGACY_JSON_PATH"),
        default_timezone=app.config["CHURCH_TIMEZONE"],
        seed_sample=not bool(app.config.get("MULTI_TENANT_ONLY")),
    )
    migrate_tenant_databases(app.config["DATA_DIR"], app.config["CHURCH_TIMEZONE"])

    conn = connect(app.config["DB_PATH"])
    try:
        bootstrap_initial_admin(conn, app.config)
    finally:
        conn.close()

    app.wsgi_app = TenantPrefixMiddleware(app.wsgi_app)

    @app.before_request
    def resolve_tenant_context():
        slug = request.environ.get("hallbeacon.tenant_slug")
        if not slug:
            return None
        tenant = get_tenant(get_registry_db(), slug)
        if not tenant:
            return jsonify({"error": "Organization not found"}), 404
        db_path, assets_dir = tenant_paths(app.config["DATA_DIR"], tenant["slug"])
        if not db_path.exists():
            return jsonify({"error": "Organization database not found"}), 404
        g.tenant_slug = tenant["slug"]
        g.tenant_name = tenant["name"]
        g.tenant_db_path = db_path
        g.tenant_assets_dir = assets_dir
        g.tenant_record = tenant
        return None

    @app.before_request
    def guard_multi_tenant_only():
        if not app.config.get("MULTI_TENANT_ONLY"):
            return None
        path = request.path or ""
        if path == "/manifest.webmanifest":
            return send_from_directory(
                app.static_folder,
                "manifest.hallbeacon.webmanifest",
                mimetype="application/manifest+json",
            )
        if path == "/index.html":
            return redirect("/", code=302)
        if g.get("tenant_slug"):
            return None
        if not path.startswith("/api/"):
            return None
        if path in ("/api/health", "/api/pair") or path.startswith("/api/tenants/"):
            return None
        return jsonify(
            {
                "error": "Organization context is required.",
                "hint": "Use /a/<org_slug>, /d/<org_slug>/<room_id>, or /api/t/<org_slug>/...",
            }
        ), 404

    app.teardown_appcontext(close_db)
    app.after_request(apply_security_headers)

    @app.after_request
    def revalidate_script_and_style(response):
        """JS/CSS must revalidate so kiosk reloads pick up a deploy immediately.

        Images, SVGs, and fonts keep send_file's normal caching. ETag stays in
        place so an unchanged script or stylesheet can still return 304.
        """
        path = (request.path or "").lower()
        if path.endswith((".js", ".css")):
            response.headers["Cache-Control"] = "no-cache"
        return response

    app.register_blueprint(auth_bp)
    app.register_blueprint(billing_bp)
    app.register_blueprint(users_bp)
    app.register_blueprint(audit_bp)
    app.register_blueprint(age_groups_bp)
    app.register_blueprint(imports_bp)
    app.register_blueprint(state_bp)
    app.register_blueprint(tenants_bp)
    app.register_blueprint(rooms_bp)
    app.register_blueprint(classes_bp)
    app.register_blueprint(exceptions_bp)
    app.register_blueprint(settings_bp)
    app.register_blueprint(themes_bp)

    # Fail fast if tenant shell branding replacements drift from index.html.
    app.config["TENANT_INDEX_HTML"] = tenant_index_html()
    app.config["LEGACY_INDEX_HTML"] = legacy_index_html()

    @app.route("/")
    def index():
        if app.config.get("MULTI_TENANT_ONLY"):
            resp = send_from_directory(app.static_folder, "hallbeacon.html")
            resp.headers["Cache-Control"] = "no-cache"
            return resp
        resp = Response(app.config["LEGACY_INDEX_HTML"], mimetype="text/html; charset=utf-8")
        resp.headers["Cache-Control"] = "no-cache"
        return resp

    return app
