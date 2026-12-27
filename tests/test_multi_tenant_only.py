from app import create_app
from app.branding import tenant_index_html
from app.config import load_config
from app.db import connect
from app.tenants import create_tenant


def _app(tmp_path, *, multi_tenant_only):
    return create_app(
        {
            "TESTING": True,
            "DATA_DIR": tmp_path,
            "DB_PATH": tmp_path / "registry.db",
            "LEGACY_JSON_PATH": tmp_path / "none.json",
            "THEME_ASSETS_DIR": tmp_path / "theme_assets",
            "INITIAL_ADMIN_PASSWORD": "TestPassword123!",
            "SECRET_KEY": "multi-tenant-only-test-secret-32-chars!",
            "APP_BASE_URL": "https://hallbeacon.app",
            "MULTI_TENANT_ONLY": multi_tenant_only,
        }
    )


def _seed_orgs(app, tmp_path):
    reg = connect(app.config["DB_PATH"])
    try:
        create_tenant(reg, tmp_path, slug="lbc", name="Lenexa Baptist Church", app_config=app.config, allow_reserved=True)
        create_tenant(reg, tmp_path, slug="grace", name="Grace Fellowship", app_config=app.config)
    finally:
        reg.close()


def test_multi_tenant_only_flag_parsing(monkeypatch):
    monkeypatch.delenv("MULTI_TENANT_ONLY", raising=False)
    assert load_config()["MULTI_TENANT_ONLY"] is False
    for raw in ("1", "true", "YES", "on"):
        monkeypatch.setenv("MULTI_TENANT_ONLY", raw)
        assert load_config()["MULTI_TENANT_ONLY"] is True
    monkeypatch.setenv("MULTI_TENANT_ONLY", "false")
    assert load_config()["MULTI_TENANT_ONLY"] is False
    assert load_config({"MULTI_TENANT_ONLY": "yes"})["MULTI_TENANT_ONLY"] is True
    assert load_config({"MULTI_TENANT_ONLY": False})["MULTI_TENANT_ONLY"] is False


def test_legacy_mode_keeps_single_tenant_root_and_lbc_shell(tmp_path):
    app = _app(tmp_path, multi_tenant_only=False)
    client = app.test_client()

    home = client.get("/")
    assert home.status_code == 200
    html = home.get_data(as_text=True)
    assert 'src="/assets/LBC-logo-white.png"' in html
    assert "Lenexa Baptist Church" in html
    assert "Show LBC Church Logo" in html
    assert "Central — Lenexa, KS" in html
    assert "hallbeacon.html" not in html

    state = client.get("/api/state")
    assert state.status_code == 200
    body = state.get_json()
    assert "101" in body["roomsMap"]
    assert "102" in body["roomsMap"]
    assert "105" in body["roomsMap"]
    assert "204" in body["roomsMap"]

    assert client.get("/api/rooms").status_code == 200
    assert client.get("/api/health").status_code == 200
    direct = client.get("/index.html")
    assert direct.status_code == 200
    assert "LBC-logo-white.png" in direct.get_data(as_text=True)


def test_multi_tenant_only_hides_seed_and_serves_hallbeacon_entry(tmp_path):
    app = _app(tmp_path, multi_tenant_only=True)
    reg = connect(app.config["DB_PATH"])
    try:
        room_count = reg.execute("SELECT COUNT(*) FROM rooms").fetchone()[0]
    finally:
        reg.close()
    assert room_count == 0

    client = app.test_client()
    home = client.get("/")
    assert home.status_code == 200
    page = home.get_data(as_text=True)
    assert "HallBeacon" in page
    assert 'href="/pair"' in page
    assert 'id="orgForm"' in page
    assert "LBC" not in page
    assert "Lenexa" not in page
    assert "Room 101" not in page
    assert "Pastor Mark" not in page

    for path in ("/api/state", "/api/rooms", "/api/login", "/api/settings", "/api/classes"):
        blocked = client.get(path) if path != "/api/login" else client.post(path, json={"username": "admin", "password": "x"})
        assert blocked.status_code == 404, path
        payload = blocked.get_json()
        assert payload["error"]
        assert "101" not in blocked.get_data(as_text=True)
        assert "Lenexa" not in blocked.get_data(as_text=True)

    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.get_json()["ok"] is True

    manifest = client.get("/manifest.webmanifest")
    assert manifest.status_code == 200
    assert manifest.get_json()["name"] == "HallBeacon"
    assert "LBC" not in manifest.get_data(as_text=True)

    hopped = client.get("/index.html", follow_redirects=False)
    assert hopped.status_code == 302
    assert hopped.headers["Location"].endswith("/")

    pair_page = client.get("/pair")
    assert pair_page.status_code == 200
    pair_html = pair_page.get_data(as_text=True)
    assert 'id="pairForm"' in pair_html
    assert "HallBeacon" in pair_html
    assert "LBC" not in pair_html
    assert "Lenexa" not in pair_html


def test_tenant_routes_and_neutral_branding_in_both_modes(tmp_path):
    for flag in (False, True):
        org_root = tmp_path / f"mode-{int(flag)}"
        app = _app(org_root, multi_tenant_only=flag)
        _seed_orgs(app, org_root)
        client = app.test_client()

        display = client.get("/d/grace/101")
        assert display.status_code == 200
        html = display.get_data(as_text=True)
        assert 'data-brand="hallbeacon"' in html
        assert 'src="/assets/hallbeacon-mark-on-dark.svg"' in html
        assert "Show Organization Logo" in html
        assert "America/Chicago (Central)" in html
        assert "Central — Lenexa" not in html
        assert "LBC-logo" not in html
        assert "Lenexa" not in html
        assert "LBC Signs" not in html
        assert 'id="headerOrgName"' in html
        assert "/assets/app.js?v=" in html
        assert "/assets/styles.css?v=" in html
        assert "Show Organization Logo on door displays" in html
        assert display.headers["Cache-Control"] == "no-cache"

        admin = client.get("/a/lbc")
        assert admin.status_code == 200
        admin_html = admin.get_data(as_text=True)
        assert "hallbeacon-mark-on-dark.svg" in admin_html
        assert "LBC-logo" not in admin_html
        assert "Lenexa" not in admin_html

        missing = client.get("/d/unknown/101")
        assert missing.status_code == 404
        assert "HallBeacon" in missing.get_data(as_text=True)
        assert "Organization" in missing.get_data(as_text=True)

        state = client.get("/api/t/grace/state")
        assert state.status_code == 200
        assert state.get_json()["roomsMap"]

        meta = client.get("/api/tenants/grace")
        assert meta.status_code == 200
        assert meta.get_json()["name"] == "Grace Fellowship"

        login = client.post("/api/t/lbc/login", json={"username": "admin", "password": "TestPassword123!"})
        assert login.status_code == 200
        csrf = login.get_json()["csrfToken"]

        room_id = next(iter(client.get("/api/t/lbc/state").get_json()["roomsMap"]))
        created = client.post(
            "/api/t/lbc/pairing-codes",
            json={"roomId": room_id},
            headers={"X-CSRF-Token": csrf},
        )
        assert created.status_code == 201
        code = created.get_json()["code"]
        paired = client.post("/api/pair", json={"code": code})
        assert paired.status_code == 200
        body = paired.get_json()
        assert body["orgSlug"] == "lbc"
        assert body["roomId"] == room_id
        assert body["displayUrl"] == f"/d/lbc/{room_id}"
        assert "Lenexa" not in body["displayUrl"]

        if flag:
            assert client.get("/api/state").status_code == 404
        else:
            assert "101" in client.get("/api/state").get_json()["roomsMap"]

        users = client.get("/api/t/lbc/users")
        assert users.status_code == 200
        user_id = users.get_json()["users"][0]["id"]
        reset = client.post(
            f"/api/t/lbc/users/{user_id}/reset-link",
            json={"sendEmail": False},
            headers={"X-CSRF-Token": csrf},
        )
        assert reset.status_code == 200
        assert reset.get_json()["resetUrl"].startswith("https://hallbeacon.app/a/lbc?reset=")


def test_static_index_stays_lbc_branded_for_legacy_deploys():
    html = tenant_index_html()
    assert "HallBeacon" in html
    assert "LBC-logo" not in html
    assert "Lenexa" not in html
    from pathlib import Path

    raw = Path("public/index.html").read_text(encoding="utf-8")
    assert 'src="/assets/LBC-logo-white.png"' in raw
    assert "Lenexa Baptist Church" in raw
    assert "Show LBC Church Logo" in raw

    js = Path("public/assets/app.js").read_text(encoding="utf-8")
    assert "NEUTRAL_BRANDING" in js
    assert "hallbeacon-mark-on-dark.svg" in js
    assert "hallbeacon-mark-on-light.svg" in js
    assert "loadTenantBrand" in js
    assert "/assets/LBC-logo-white.png" in js
    assert "function headerLogoSrc(" in js
    assert "function doorLogoSrc(" in js
    assert "headerLogo.setAttribute('src', headerLogoSrc(false))" in js
    assert "miniLogo.setAttribute('src', doorLogoSrc(isLightCanvas))" in js
    assert "ORG_LOGOS" in js

    env_ex = Path(".env.example").read_text(encoding="utf-8")
    assert "MULTI_TENANT_ONLY=false" in env_ex
    assert "hallbeacon.app" in env_ex

    touch = Path("public/assets/hallbeacon-touch.png").read_bytes()
    assert touch[:8] == b"\x89PNG\r\n\x1a\n"
    assert Path("public/assets/hallbeacon-mark-on-dark.svg").read_text(encoding="utf-8").startswith("<svg")
    assert "HallBeacon" in Path("public/hallbeacon.html").read_text(encoding="utf-8")
    assert "lbcsigns.hipfog.com" not in Path("apple/HallBeacon/Sources/RoomSetupView.swift").read_text(encoding="utf-8")
    assert "https://hallbeacon.app" in Path("apple/HallBeacon/Sources/AppConfigStore.swift").read_text(encoding="utf-8")
    assert "resolvePairingCode" in Path("apple/HallBeacon/Sources/StateClient.swift").read_text(encoding="utf-8")


def test_expired_pair_code_stays_clean(tmp_path):
    app = _app(tmp_path, multi_tenant_only=True)
    client = app.test_client()
    bad = client.post("/api/pair", json={"code": "000000"})
    assert bad.status_code == 404
    assert "invalid" in bad.get_json()["error"].lower() or "expired" in bad.get_json()["error"].lower()
    assert "101" not in bad.get_data(as_text=True)
