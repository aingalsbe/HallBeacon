from app import create_app
from app.db import connect, write_transaction
from app.tenants import create_tenant


def _make_app(tmp_path):
    return create_app(
        {
            "TESTING": True,
            "DATA_DIR": tmp_path,
            "DB_PATH": tmp_path / "registry.db",
            "LEGACY_JSON_PATH": tmp_path / "none.json",
            "THEME_ASSETS_DIR": tmp_path / "theme_assets",
            "INITIAL_ADMIN_PASSWORD": "TestPassword123!",
            "SECRET_KEY": "multi-tenant-test-secret-key-32-chars!!",
        }
    )


def test_multi_tenant_isolation_routing_and_pairing(tmp_path):
    app = _make_app(tmp_path)
    reg_conn = connect(app.config["DB_PATH"])
    try:
        create_tenant(reg_conn, tmp_path, slug="lbc", name="Lenexa Baptist Church", app_config=app.config, allow_reserved=True)
        create_tenant(reg_conn, tmp_path, slug="grace", name="Grace Fellowship", app_config=app.config)
    finally:
        reg_conn.close()

    c = app.test_client()

    # 1. Unknown tenant returns 404
    assert c.get("/d/unknown/101").status_code == 404
    assert c.get("/api/t/unknown/state").status_code == 404
    assert c.get("/api/tenants/unknown").status_code == 404

    # 2. Public HTML and metadata routes for valid tenants
    assert c.get("/d/lbc/101").status_code == 200
    assert c.get("/a/lbc/admin").status_code == 200
    meta = c.get("/api/tenants/lbc")
    assert meta.status_code == 200
    assert meta.get_json()["name"] == "Lenexa Baptist Church"

    # 3. Login to lbc and create a unique room; verify grace does not see it and session cannot access grace
    login_res = c.post("/api/t/lbc/login", json={"username": "admin", "password": "TestPassword123!"})
    assert login_res.status_code == 200
    csrf = login_res.get_json()["csrfToken"]

    room_res = c.post(
        "/api/t/lbc/rooms",
        headers={"X-CSRF-Token": csrf},
        json={"id": "WC 101", "name": "Worship Center 101", "defaultAgeGroupId": "adults"},
    )
    assert room_res.status_code == 201

    lbc_state = c.get("/api/t/lbc/state").get_json()
    grace_state = c.get("/api/t/grace/state").get_json()
    assert "WC 101" in lbc_state["roomsMap"]
    assert "WC 101" not in grace_state["roomsMap"]

    # Session logged into lbc must be rejected on grace
    cross_res = c.post(
        "/api/t/grace/rooms",
        headers={"X-CSRF-Token": csrf},
        json={"id": "G1", "name": "Grace 1", "defaultAgeGroupId": "adults"},
    )
    assert cross_res.status_code == 401

    # 4. Pairing code creation & resolution
    pair_gen = c.post(
        "/api/t/lbc/pairing-codes",
        headers={"X-CSRF-Token": csrf},
        json={"roomId": "WC 101"},
    )
    assert pair_gen.status_code == 201
    code = pair_gen.get_json()["code"]
    assert len(code) == 6 and code.isdigit()

    pair_res = c.post("/api/pair", json={"code": code})
    assert pair_res.status_code == 200
    pair_data = pair_res.get_json()
    assert pair_data["orgSlug"] == "lbc"
    assert pair_data["roomId"] == "WC 101"
    assert pair_data["displayUrl"] == "/d/lbc/WC 101"


def test_import_existing_db_into_tenant(tmp_path):
    # Create a standalone single-tenant DB with a custom room
    legacy_app = create_app(
        {
            "TESTING": True,
            "DATA_DIR": tmp_path / "legacy",
            "DB_PATH": tmp_path / "legacy" / "lbcsigns.db",
            "LEGACY_JSON_PATH": tmp_path / "legacy" / "none.json",
            "THEME_ASSETS_DIR": tmp_path / "legacy" / "theme_assets",
            "INITIAL_ADMIN_PASSWORD": "TestPassword123!",
            "SECRET_KEY": "legacy-test-secret-key-at-least-32-chars!!",
        }
    )
    legacy_conn = connect(legacy_app.config["DB_PATH"])
    try:
        with write_transaction(legacy_conn):
            legacy_conn.execute(
                """
                INSERT INTO rooms (id, name, note, default_age_group_id, version, updated_at)
                VALUES ('LBC-CHAPEL', 'LBC Chapel', 'Imported', 'adults', 1, '2026-12-01T00:00:00Z')
                """
            )
    finally:
        legacy_conn.close()

    saas_app = _make_app(tmp_path / "saas")
    reg_conn = connect(saas_app.config["DB_PATH"])
    try:
        create_tenant(
            reg_conn,
            tmp_path / "saas",
            slug="lbc",
            name="Lenexa Baptist Church",
            source_db_path=legacy_app.config["DB_PATH"],
            allow_reserved=True,
        )
    finally:
        reg_conn.close()

    c = saas_app.test_client()
    state = c.get("/api/t/lbc/state").get_json()
    assert "LBC-CHAPEL" in state["roomsMap"]
