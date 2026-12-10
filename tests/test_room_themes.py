from io import BytesIO
import json
from pathlib import Path
import sys
import types

from PIL import Image, ImageDraw
import pytest

from app import create_app
from app.services.age_groups import contrast_ratio
from app.services.schedule import get_church_today
from app.services.themes import VALID_FONT_IDS


def _login(client, username="admin", password="TestPassword123!"):
    res = client.post("/api/login", json={"username": username, "password": password})
    assert res.status_code == 200, res.get_data(as_text=True)
    return {"X-CSRF-Token": res.get_json()["csrfToken"]}


def _make_test_image(colors, size=(640, 360), fmt="PNG") -> bytes:
    img = Image.new("RGB", size, colors[0])
    draw = ImageDraw.Draw(img)
    stripe_w = max(1, size[0] // len(colors))
    for i, col in enumerate(colors):
        draw.rectangle([i * stripe_w, 0, (i + 1) * stripe_w, size[1]], fill=col)
    buf = BytesIO()
    img.save(buf, format=fmt)
    return buf.getvalue()


@pytest.fixture
def app_instance(tmp_path):
    return create_app(
        {
            "TESTING": True,
            "DB_PATH": tmp_path / "themes.db",
            "DATA_DIR": tmp_path,
            "LEGACY_JSON_PATH": tmp_path / "none.json",
            "INITIAL_ADMIN_USERNAME": "admin",
            "INITIAL_ADMIN_PASSWORD": "TestPassword123!",
            "SECRET_KEY": "themes-test-secret-key-at-least-32-bytes!",
        }
    )


def test_self_hosted_curated_fonts_serve_valid_woff2(app_instance):
    c = app_instance.test_client()
    for fname in (
        "fredoka-bold.woff2",
        "oswald-bold.woff2",
        "montserrat-extrabold.woff2",
        "merriweather-bold.woff2",
        "caveat-bold.woff2",
    ):
        res = c.get(f"/assets/fonts/{fname}")
        assert res.status_code == 200
        assert res.data[:4] == b"wOF2"


def test_image_upload_validation_pillow_extraction_and_asset_serving(app_instance):
    c = app_instance.test_client()
    headers = _login(c)

    # Reject non-image / SVG payload
    bad_svg = c.post(
        "/api/themes/upload-image",
        data={"file": (BytesIO(b"<svg><script>alert(1)</script></svg>"), "evil.svg")},
        content_type="multipart/form-data",
        headers=headers,
    )
    assert bad_svg.status_code == 400

    # Reject tiny image (< 64x64)
    tiny_png = _make_test_image([(20, 120, 200)], size=(32, 32))
    bad_tiny = c.post(
        "/api/themes/upload-image",
        data={"file": (BytesIO(tiny_png), "tiny.png")},
        content_type="multipart/form-data",
        headers=headers,
    )
    assert bad_tiny.status_code == 400

    # Upload bright colorful VBS-style PNG -> Pillow extracts valid WCAG theme package + WebP asset
    vbs_png = _make_test_image([(14, 165, 233), (245, 158, 11), (16, 185, 129), (244, 63, 94)], size=(2400, 1350))
    up_res = c.post(
        "/api/themes/upload-image",
        data={"file": (BytesIO(vbs_png), "vbs_banner.png")},
        content_type="multipart/form-data",
        headers=headers,
    )
    assert up_res.status_code == 200
    data = up_res.get_json()
    assert data["ok"] is True
    assert data["bgImageFilename"].endswith(".webp")
    pkg = data["suggestedPackage"]
    assert pkg["extractor"] == "pillow"
    assert pkg["fontHeading"] in VALID_FONT_IDS
    assert pkg["fontBody"] in VALID_FONT_IDS
    assert len(pkg["extractedPalette"]) >= 3
    assert contrast_ratio(pkg["bannerBg"], pkg["bannerText"]) >= 4.5

    # Served WebP asset works publicly (no auth needed for kiosks) and was downscaled <= 1920x1080
    asset_res = c.get(data["bgImageUrl"])
    assert asset_res.status_code == 200
    assert asset_res.mimetype == "image/webp"
    saved_img = Image.open(BytesIO(asset_res.data))
    assert saved_img.width <= 1920 and saved_img.height <= 1080

    # Path traversal blocked
    assert c.get("/api/themes/assets/../../app.py").status_code == 404
    assert c.get("/api/themes/assets/notvalid.png").status_code == 404


def test_gemini_theme_extraction_and_pillow_fallback(tmp_path, monkeypatch):
    captured = {}

    class FakeInteraction:
        def __init__(self, text):
            self.output_text = text

    class FakeInteractions:
        def create(self, **kwargs):
            captured["kwargs"] = kwargs
            return FakeInteraction(
                json.dumps(
                    {
                        "bannerBg": "#15803d",
                        "accentColor": "#facc15",
                        "pageBg": "#052e16",
                        "cardSurface": "dark",
                        "cardBg": "#14532d",
                        "cardOpacity": 0.85,
                        "bgOverlayColor": "#052e16",
                        "bgOverlayOpacity": 0.4,
                        "fontHeading": "playful",
                        "fontBody": "clean",
                        "suggestedName": "True North VBS",
                        "suggestedBadge": "VBS Week",
                    }
                )
            )

    class FakeClient:
        def __init__(self, api_key=None, http_options=None):
            captured["api_key"] = api_key
            self.interactions = FakeInteractions()

    fake_google = types.ModuleType("google")
    fake_genai = types.ModuleType("google.genai")
    fake_genai.Client = FakeClient
    fake_google.genai = fake_genai
    monkeypatch.setitem(sys.modules, "google", fake_google)
    monkeypatch.setitem(sys.modules, "google.genai", fake_genai)

    app = create_app(
        {
            "TESTING": True,
            "DB_PATH": tmp_path / "gemini_themes.db",
            "DATA_DIR": tmp_path,
            "LEGACY_JSON_PATH": tmp_path / "none.json",
            "INITIAL_ADMIN_PASSWORD": "TestPassword123!",
            "SECRET_KEY": "gemini-test-secret-key-at-least-32-bytes!",
            "GEMINI_API_KEY": "test-fake-gemini-key",
            "GEMINI_THEME_MODEL": "gemini-4-hydrogen",
        }
    )
    c = app.test_client()
    headers = _login(c)

    img_bytes = _make_test_image([(22, 163, 74), (250, 204, 21), (15, 23, 42)])
    res = c.post(
        "/api/themes/upload-image",
        data={"file": (BytesIO(img_bytes), "vbs.png")},
        content_type="multipart/form-data",
        headers=headers,
    )
    assert res.status_code == 200
    pkg = res.get_json()["suggestedPackage"]
    assert pkg["extractor"] == "gemini"
    assert pkg["bannerBg"] == "#15803d"
    assert pkg["fontHeading"] == "playful"
    assert pkg["suggestedName"] == "True North VBS"
    assert pkg["suggestedBadge"] == "VBS Week"
    assert captured["api_key"] == "test-fake-gemini-key"
    assert captured["kwargs"]["model"] == "gemini-4-hydrogen"
    assert captured["kwargs"]["store"] is False

    # If Gemini raises an error, it falls back cleanly to Pillow without failing the upload
    class BrokenInteractions:
        def create(self, **kwargs):
            raise RuntimeError("Simulated API outage")

    class BrokenClient:
        def __init__(self, api_key=None, http_options=None):
            self.interactions = BrokenInteractions()

    fake_genai.Client = BrokenClient
    res2 = c.post(
        "/api/themes/upload-image",
        data={"file": (BytesIO(img_bytes), "vbs2.png")},
        content_type="multipart/form-data",
        headers=headers,
    )
    assert res2.status_code == 200
    pkg2 = res2.get_json()["suggestedPackage"]
    assert pkg2["extractor"] == "pillow"
    assert "Simulated API outage" in pkg2.get("geminiFallbackReason", "")


def test_theme_crud_room_assignment_auto_archive_manual_archive_and_cleanup(app_instance):
    c = app_instance.test_client()
    headers = _login(c)
    today = get_church_today()

    # Upload an image to attach to the theme
    img_bytes = _make_test_image([(124, 58, 237), (245, 158, 11)])
    up = c.post(
        "/api/themes/upload-image",
        data={"file": (BytesIO(img_bytes), "easter.png")},
        content_type="multipart/form-data",
        headers=headers,
    ).get_json()
    bg_file = up["bgImageFilename"]
    asset_path = Path(app_instance.config["THEME_ASSETS_DIR"]) / bg_file
    assert asset_path.exists()

    # 1. Create room-specific active theme
    create_res = c.post(
        "/api/themes",
        json={
            "name": "VBS 2027",
            "customBadge": "VBS Week",
            "startDate": "2026-01-01",
            "endDate": "2028-12-31",
            "applyAllRooms": False,
            "roomIds": ["101", "105"],
            "overrideAgeBanner": True,
            "bannerBg": "#0f766e",
            "accentColor": "#f59e0b",
            "pageBg": "#0c2233",
            "cardSurface": "dark",
            "cardBg": "#102a43",
            "cardOpacity": 0.85,
            "fontHeading": "playful",
            "fontBody": "clean",
            "bgImageFilename": bg_file,
            "bgOverlayColor": "#0c2233",
            "bgOverlayOpacity": 0.45,
        },
        headers=headers,
    )
    assert create_res.status_code == 201
    theme = create_res.get_json()["theme"]
    tid = theme["id"]
    assert theme["roomIds"] == ["101", "105"]
    assert theme["isActiveNow"] is True
    assert theme["isArchived"] is False
    assert theme["bgImageUrl"] == f"/api/themes/assets/{bg_file}"

    # Included in public /api/state for kiosks
    state = c.get("/api/state").get_json()
    assert any(t["id"] == tid and t["customBadge"] == "VBS Week" for t in state["themes"])

    # 2. Past endDate auto-archives
    past_res = c.post(
        "/api/themes",
        json={
            "name": "Christmas 2020",
            "startDate": "2020-12-01",
            "endDate": "2020-12-26",
            "applyAllRooms": True,
            "bannerBg": "#991b1b",
            "accentColor": "#d97706",
            "pageBg": "#14261c",
            "fontHeading": "classic",
            "fontBody": "clean",
        },
        headers=headers,
    )
    assert past_res.status_code == 201
    past_theme = past_res.get_json()["theme"]
    assert past_theme["isArchived"] is True

    # 3. Overlapping active theme returns overlap warning
    ov_res = c.post(
        "/api/themes",
        json={
            "name": "Overlap Test",
            "startDate": "2026-06-01",
            "endDate": "2027-06-01",
            "applyAllRooms": False,
            "roomIds": ["105"],
            "bannerBg": "#4338ca",
            "fontHeading": "modern",
            "fontBody": "clean",
        },
        headers=headers,
    )
    assert ov_res.status_code == 201
    assert len(ov_res.get_json()["overlaps"]) == 1

    # 4. Manual archive defaults endDate to today and immediately hides from active themes
    arch = c.post(f"/api/themes/{tid}/archive", json={}, headers=headers)
    assert arch.status_code == 200
    arch_t = arch.get_json()["theme"]
    assert arch_t["archived"] is True
    assert arch_t["isArchived"] is True
    assert arch_t["endDate"] == today

    active_ids = {t["id"] for t in c.get("/api/themes?status=active").get_json()["themes"]}
    archived_ids = {t["id"] for t in c.get("/api/themes?status=archived").get_json()["themes"]}
    assert tid not in active_ids
    assert tid in archived_ids
    assert past_theme["id"] in archived_ids

    # 5. Unarchive / restore with new dates
    restored = c.post(
        f"/api/themes/{tid}/unarchive",
        json={"startDate": today, "endDate": "2028-12-31"},
        headers=headers,
    )
    assert restored.status_code == 200
    assert restored.get_json()["theme"]["isArchived"] is False
    assert restored.get_json()["theme"]["isActiveNow"] is True

    # 6. Deleting theme cleans up its unreferenced WebP image file
    del_res = c.delete(f"/api/themes/{tid}", headers=headers)
    assert del_res.status_code == 200
    assert not asset_path.exists()


def _make_transparent_logo_png(size=(400, 160)) -> bytes:
    img = Image.new("RGBA", size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle([20, 20, size[0] - 20, size[1] - 20], radius=24, fill=(245, 158, 11, 255))
    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_multi_graphic_labeled_assets_extract_package_and_cleanup(app_instance):
    c = app_instance.test_client()
    headers = _login(c)

    # 1. Upload multiple graphics with distinct slots & custom labels
    bg_bytes = _make_test_image([(15, 118, 110), (12, 34, 51)], size=(1600, 900))
    logo_bytes = _make_transparent_logo_png(size=(1200, 480))
    banner_bytes = _make_test_image([(245, 158, 11), (180, 83, 9)], size=(1200, 300))
    corner_bytes = _make_transparent_logo_png(size=(48, 48))  # >= 32px allowed for corner/logo!

    up_bg = c.post(
        "/api/themes/upload-image",
        data={"file": (BytesIO(bg_bytes), "jungle_bg.png"), "slot": "background", "label": "Jungle Background"},
        content_type="multipart/form-data",
        headers=headers,
    )
    assert up_bg.status_code == 200
    bg_asset = up_bg.get_json()["asset"]
    assert bg_asset["slot"] == "background"
    assert bg_asset["label"] == "Jungle Background"

    up_logo = c.post(
        "/api/themes/upload-image",
        data={"file": (BytesIO(logo_bytes), "vbs_logo.png"), "slot": "logo", "label": "True North Logo", "extract": "0"},
        content_type="multipart/form-data",
        headers=headers,
    )
    assert up_logo.status_code == 200
    up_logo_data = up_logo.get_json()
    assert up_logo_data["suggestedPackage"] is None
    logo_asset = up_logo_data["asset"]
    assert logo_asset["slot"] == "logo"
    assert logo_asset["label"] == "True North Logo"

    # Logo should preserve alpha channel and be downscaled <= 800px
    served_logo = c.get(logo_asset["url"])
    assert served_logo.status_code == 200
    logo_data = served_logo.data
    served_logo.close()
    logo_img = Image.open(BytesIO(logo_data))
    assert logo_img.width <= 800 and logo_img.height <= 800
    assert logo_img.mode in ("RGBA", "LA")

    up_banner = c.post(
        "/api/themes/upload-image",
        data={"file": (BytesIO(banner_bytes), "header.png"), "slot": "banner", "label": "Header Ribbon", "extract": "0"},
        content_type="multipart/form-data",
        headers=headers,
    )
    assert up_banner.status_code == 200
    banner_asset = up_banner.get_json()["asset"]

    up_corner = c.post(
        "/api/themes/upload-image",
        data={"file": (BytesIO(corner_bytes), "compass.png"), "slot": "corner", "label": "Compass Stamp", "extract": "0"},
        content_type="multipart/form-data",
        headers=headers,
    )
    assert up_corner.status_code == 200
    corner_asset = up_corner.get_json()["asset"]

    # 2. Combined multi-image extraction endpoint
    ext_res = c.post(
        "/api/themes/extract-package",
        json={"filenames": [bg_asset["filename"], logo_asset["filename"], banner_asset["filename"]]},
        headers=headers,
    )
    assert ext_res.status_code == 200
    ext_pkg = ext_res.get_json()["suggestedPackage"]
    assert ext_pkg["extractor"] == "pillow"
    assert contrast_ratio(ext_pkg["bannerBg"], ext_pkg["bannerText"]) >= 4.5

    # 3. Create theme with all 4 labeled assets + replaceChurchLogo
    create_res = c.post(
        "/api/themes",
        json={
            "name": "VBS Multi-Asset Theme",
            "customBadge": "VBS 2027",
            "startDate": "2026-01-01",
            "endDate": "2028-12-31",
            "applyAllRooms": True,
            "replaceChurchLogo": True,
            "bannerBg": "#0f766e",
            "accentColor": "#f59e0b",
            "pageBg": "#0c2233",
            "fontHeading": "playful",
            "fontBody": "clean",
            "assets": [
                {"slot": "background", "label": "Jungle Background", "filename": bg_asset["filename"], "sortOrder": 0},
                {"slot": "logo", "label": "True North Logo", "filename": logo_asset["filename"], "sortOrder": 1},
                {"slot": "banner", "label": "Header Ribbon", "filename": banner_asset["filename"], "sortOrder": 2},
                {"slot": "corner", "label": "Compass Stamp", "filename": corner_asset["filename"], "sortOrder": 3},
            ],
        },
        headers=headers,
    )
    assert create_res.status_code == 201
    t = create_res.get_json()["theme"]
    tid = t["id"]
    assert t["replaceChurchLogo"] is True
    assert t["bgImageUrl"] == bg_asset["url"]
    assert t["logoImageUrl"] == logo_asset["url"]
    assert t["bannerImageUrl"] == banner_asset["url"]
    assert t["cornerImageUrl"] == corner_asset["url"]
    assert len(t["assets"]) == 4

    # Public /api/state exposes assets and graphicSlots
    state = c.get("/api/state").get_json()
    assert len(state["graphicSlots"]) >= 5
    state_theme = next(item for item in state["themes"] if item["id"] == tid)
    assert state_theme["logoImageUrl"] == logo_asset["url"]
    assert state_theme["replaceChurchLogo"] is True

    # 4. PATCH removes corner asset -> unreferenced corner WebP cleaned up, others kept
    assets_dir = Path(app_instance.config["THEME_ASSETS_DIR"])
    patch_res = c.patch(
        f"/api/themes/{tid}",
        json={
            "version": t["version"],
            "replaceChurchLogo": False,
            "assets": [
                {"slot": "background", "label": "Renamed BG", "filename": bg_asset["filename"], "sortOrder": 0},
                {"slot": "logo", "label": "True North Logo", "filename": logo_asset["filename"], "sortOrder": 1},
            ],
        },
        headers=headers,
    )
    assert patch_res.status_code == 200
    t2 = patch_res.get_json()["theme"]
    assert t2["replaceChurchLogo"] is False
    assert len(t2["assets"]) == 2
    assert t2["assets"][0]["label"] == "Renamed BG"
    assert t2["bannerImageUrl"] is None
    assert t2["cornerImageUrl"] is None
    assert not (assets_dir / corner_asset["filename"]).exists()
    assert not (assets_dir / banner_asset["filename"]).exists()
    assert (assets_dir / bg_asset["filename"]).exists()
    assert (assets_dir / logo_asset["filename"]).exists()

    # 5. Deleting theme removes remaining assets
    del_res = c.delete(f"/api/themes/{tid}", headers=headers)
    assert del_res.status_code == 200
    assert not (assets_dir / bg_asset["filename"]).exists()
    assert not (assets_dir / logo_asset["filename"]).exists()
