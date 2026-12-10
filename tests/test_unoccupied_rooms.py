from io import BytesIO

import pytest

from app import create_app


def _login(client, username="admin", password="TestPassword123!"):
    res = client.post("/api/login", json={"username": username, "password": password})
    assert res.status_code == 200, res.get_data(as_text=True)
    return {"X-CSRF-Token": res.get_json()["csrfToken"]}


@pytest.fixture
def app_instance(tmp_path):
    return create_app(
        {
            "TESTING": True,
            "DB_PATH": tmp_path / "unoccupied.db",
            "DATA_DIR": tmp_path,
            "LEGACY_JSON_PATH": tmp_path / "none.json",
            "INITIAL_ADMIN_USERNAME": "admin",
            "INITIAL_ADMIN_PASSWORD": "TestPassword123!",
            "SECRET_KEY": "unoccupied-test-secret-key-at-least-32-bytes!",
        }
    )


def test_single_room_and_bulk_unoccupied_toggles_and_audit(app_instance):
    c = app_instance.test_client()

    # Unauthenticated bulk write blocked
    assert c.post("/api/rooms/unoccupied", json={"unoccupied": True, "all": True}).status_code == 401

    headers = _login(c)

    # Initial rooms have forceUnoccupied = False
    state0 = c.get("/api/state").get_json()
    assert len(state0["rooms"]) >= 2
    assert all(r["forceUnoccupied"] is False for r in state0["rooms"])

    first_room = state0["rooms"][0]
    second_room = state0["rooms"][1]

    # 1. Single-room toggle via PATCH /api/rooms/<id>
    patch_res = c.patch(
        f"/api/rooms/{first_room['id']}",
        json={"forceUnoccupied": True, "version": first_room["version"]},
        headers=headers,
    )
    assert patch_res.status_code == 200
    assert patch_res.get_json()["room"]["forceUnoccupied"] is True

    # Reflected immediately in /api/state
    state1 = c.get("/api/state").get_json()
    assert state1["roomsMap"][first_room["id"]]["forceUnoccupied"] is True
    assert state1["roomsMap"][second_room["id"]]["forceUnoccupied"] is False

    # 2. Validation rejects missing target or missing boolean
    assert c.post("/api/rooms/unoccupied", json={"all": True}, headers=headers).status_code == 400
    assert c.post("/api/rooms/unoccupied", json={"unoccupied": True}, headers=headers).status_code == 400
    assert c.post("/api/rooms/unoccupied", json={"unoccupied": True, "roomIds": []}, headers=headers).status_code == 400

    # 3. Bulk selected rooms toggle
    sel_res = c.post(
        "/api/rooms/unoccupied",
        json={"unoccupied": True, "roomIds": [second_room["id"]]},
        headers=headers,
    )
    assert sel_res.status_code == 200
    sel_data = sel_res.get_json()
    assert sel_data["updatedCount"] == 1
    assert sel_data["unoccupied"] is True

    state2 = c.get("/api/state").get_json()
    assert state2["roomsMap"][first_room["id"]]["forceUnoccupied"] is True
    assert state2["roomsMap"][second_room["id"]]["forceUnoccupied"] is True

    # 4. Bulk ALL rooms Unoccupied
    all_res = c.post(
        "/api/rooms/unoccupied",
        json={"unoccupied": True, "all": True},
        headers=headers,
    )
    assert all_res.status_code == 200
    assert all_res.get_json()["updatedCount"] == len(state0["rooms"])
    state3 = c.get("/api/state").get_json()
    assert all(r["forceUnoccupied"] is True for r in state3["rooms"])

    # 5. Bulk ALL rooms Resume
    resume_res = c.post(
        "/api/rooms/unoccupied",
        json={"unoccupied": False, "all": True},
        headers=headers,
    )
    assert resume_res.status_code == 200
    state4 = c.get("/api/state").get_json()
    assert all(r["forceUnoccupied"] is False for r in state4["rooms"])

    # Audit log recorded bulk changes
    audit = c.get("/api/audit?limit=10", headers=headers).get_json()["entries"]
    assert any(entry["action"] == "rooms_unoccupied_updated" for entry in audit)


def test_unoccupied_flag_preserved_across_import_and_rollback(app_instance):
    c = app_instance.test_client()
    headers = _login(c)

    # Mark room 101 Unoccupied
    r101 = c.get("/api/state").get_json()["roomsMap"]["101"]
    res = c.patch(
        "/api/rooms/101",
        json={"forceUnoccupied": True, "version": r101["version"]},
        headers=headers,
    )
    assert res.status_code == 200

    # Import CSV with preserveRoomOverrides=True -> 101 stays forceUnoccupied=True
    csv_bytes = (
        "Room,RoomName,AgeGroup,Day,StartTime,EndTime,ClassTitle,Leader\n"
        "101,Room 101,Adults,Sunday,09:30,10:30,Foundations,Pastor Dan\n"
    ).encode("utf-8")
    prev = c.post(
        "/api/import/preview",
        data={"file": (BytesIO(csv_bytes), "schedule.csv")},
        content_type="multipart/form-data",
        headers=headers,
    )
    assert prev.status_code == 200
    token = prev.get_json()["previewToken"]

    commit = c.post(
        "/api/import/commit",
        json={
            "previewToken": token,
            "mode": "replace",
            "preserveRoomOverrides": True,
            "preserveRoomNotices": True,
            "preserveAdminClasses": True,
        },
        headers=headers,
    )
    assert commit.status_code == 200
    snap_id = commit.get_json()["snapshotId"]
    assert commit.get_json()["state"]["roomsMap"]["101"]["forceUnoccupied"] is True

    # Resume 101, then rollback to snapshot -> 101 restores forceUnoccupied=True
    c.post("/api/rooms/unoccupied", json={"unoccupied": False, "all": True}, headers=headers)
    assert c.get("/api/state").get_json()["roomsMap"]["101"]["forceUnoccupied"] is False

    rb = c.post(f"/api/import/rollback/{snap_id}", headers=headers)
    assert rb.status_code == 200
    assert rb.get_json()["state"]["roomsMap"]["101"]["forceUnoccupied"] is True
