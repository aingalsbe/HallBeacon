from datetime import datetime, timedelta
import json
from pathlib import Path

from flask import Blueprint, current_app, jsonify, request, send_from_directory

from app.db import bump_state_version, get_db, utc_now_iso, write_transaction
from app.routes.auth import require_admin
from app.services.age_groups import normalize_hex, pick_accessible_text_color
from app.services.audit import log_audit
from app.services.schedule import get_church_today, normalize_date
from app.services.themes import (
    ASSET_FILENAME_RE,
    FONT_PRESETS,
    FONT_PRESETS_MAP,
    GRAPHIC_SLOTS,
    GRAPHIC_SLOTS_MAP,
    MAX_ASSETS_PER_THEME,
    STARTER_THEME_PRESETS,
    ThemeImageError,
    card_text_colors_for_surface,
    cleanup_unused_theme_image,
    extract_theme_package_from_files,
    extract_theme_package_gemini,
    extract_theme_package_pillow,
    find_overlapping_themes,
    list_themes_with_rooms,
    process_and_save_theme_image,
    serialize_theme,
    serialize_theme_asset,
)


themes_bp = Blueprint("themes", __name__)


def _default_theme_end_date(start_date_str: str) -> str:
    d = datetime.strptime(start_date_str, "%Y-%m-%d").date()
    return (d + timedelta(days=6)).strftime("%Y-%m-%d")


def _clamp_opacity(raw, low: float, high: float, default: float) -> float:
    try:
        val = float(raw)
    except (TypeError, ValueError):
        return default
    return round(max(low, min(high, val)), 2)


def _validate_room_ids(db, raw_room_ids) -> tuple[list[str], str | None]:
    if raw_room_ids is None:
        return [], None
    if not isinstance(raw_room_ids, list):
        return [], "roomIds must be a list of room IDs."
    cleaned = []
    seen = set()
    for item in raw_room_ids:
        rid = str(item or "").strip()
        if rid and rid not in seen:
            seen.add(rid)
            cleaned.append(rid)
    if cleaned:
        placeholders = ",".join("?" for _ in cleaned)
        existing = {
            r["id"]
            for r in db.execute(f"SELECT id FROM rooms WHERE id IN ({placeholders})", cleaned).fetchall()
        }
        missing = [rid for rid in cleaned if rid not in existing]
        if missing:
            return [], f"Unknown room ID(s): {', '.join(missing)}"
    return cleaned, None


def _load_theme_assets(db, theme_id: int) -> list[dict]:
    rows = db.execute(
        "SELECT * FROM theme_assets WHERE theme_id = ? ORDER BY sort_order ASC, id ASC",
        (theme_id,),
    ).fetchall()
    return [serialize_theme_asset(r) for r in rows]


def _validate_theme_assets(raw_assets, assets_dir: Path) -> tuple[list[dict], str | None]:
    if not isinstance(raw_assets, list):
        return [], "assets must be a list."
    if len(raw_assets) > MAX_ASSETS_PER_THEME:
        return [], f"A theme can have at most {MAX_ASSETS_PER_THEME} uploaded graphics."
    cleaned = []
    for idx, item in enumerate(raw_assets):
        if not isinstance(item, dict):
            return [], "Each asset entry must be an object."
        fname = str(item.get("filename") or "").strip()
        if not ASSET_FILENAME_RE.match(fname):
            return [], f"Invalid asset filename: {fname!r}"
        if not (assets_dir / fname).exists():
            return [], f"Uploaded graphic '{fname}' was not found on the server. Please upload it again."
        slot = str(item.get("slot") or "background").strip().lower()
        if slot not in GRAPHIC_SLOTS_MAP:
            return [], f"Invalid graphic slot: {slot!r}"
        default_label = GRAPHIC_SLOTS_MAP[slot]["label"]
        label = str(item.get("label") or default_label).strip()[:48] or default_label
        cleaned.append({"slot": slot, "label": label, "filename": fname, "sort_order": idx})
    return cleaned, None


def _parse_theme_fields(db, body: dict, today_str: str, existing=None) -> tuple[dict | None, str | None]:
    def pick(key, existing_col, default_val):
        if key in body:
            return body[key]
        if existing is not None:
            return existing[existing_col]
        return default_val

    name = str(pick("name", "name", "") or "").strip()[:80]
    if not name:
        return None, "Theme name is required."

    custom_badge = str(pick("customBadge", "custom_badge", "") or "").strip()[:36]

    raw_start = pick("startDate", "start_date", today_str)
    start_date = normalize_date(raw_start) if raw_start else today_str
    if raw_start and not start_date:
        return None, f"Invalid startDate (expected YYYY-MM-DD): {raw_start!r}"

    raw_end = pick("endDate", "end_date", _default_theme_end_date(start_date))
    end_date = normalize_date(raw_end) if raw_end else _default_theme_end_date(start_date)
    if raw_end and not end_date:
        return None, f"Invalid endDate (expected YYYY-MM-DD): {raw_end!r}"

    archived = 1 if bool(pick("archived", "archived", False)) else 0
    if not archived and end_date < start_date:
        return None, "End date cannot be earlier than start date."

    apply_all_rooms = 1 if bool(pick("applyAllRooms", "apply_all_rooms", False)) else 0
    if "roomIds" in body:
        room_ids, room_err = _validate_room_ids(db, body.get("roomIds"))
        if room_err:
            return None, room_err
    elif existing is not None:
        room_ids = [
            r["room_id"]
            for r in db.execute("SELECT room_id FROM theme_rooms WHERE theme_id = ? ORDER BY room_id ASC", (existing["id"],)).fetchall()
        ]
    else:
        room_ids = []

    if not apply_all_rooms and not room_ids:
        return None, "Select at least one room or enable 'Apply to All Rooms'."

    override_age_banner = 1 if bool(pick("overrideAgeBanner", "override_age_banner", True)) else 0
    replace_church_logo = 1 if bool(pick("replaceChurchLogo", "replace_church_logo", False)) else 0

    banner_bg = normalize_hex(pick("bannerBg", "banner_bg", "#4338ca"))
    if not banner_bg:
        return None, "bannerBg must be a valid #RRGGBB hex color."

    if "bannerText" in body and body["bannerText"]:
        banner_text = normalize_hex(body["bannerText"])
        if not banner_text:
            return None, "bannerText must be a valid #RRGGBB hex color."
    elif "bannerBg" in body or existing is None:
        banner_text = pick_accessible_text_color(banner_bg)
    else:
        banner_text = existing["banner_text"]

    accent_color = normalize_hex(pick("accentColor", "accent_color", banner_bg))
    if not accent_color:
        return None, "accentColor must be a valid #RRGGBB hex color."

    page_bg = normalize_hex(pick("pageBg", "page_bg", "#0f172a"))
    if not page_bg:
        return None, "pageBg must be a valid #RRGGBB hex color."

    card_surface = str(pick("cardSurface", "card_surface", "dark") or "dark").strip().lower()
    if card_surface not in ("dark", "light"):
        return None, "cardSurface must be 'dark' or 'light'."

    default_card_bg = "#ffffff" if card_surface == "light" else "#1e293b"
    card_bg = normalize_hex(pick("cardBg", "card_bg", default_card_bg))
    if not card_bg:
        return None, "cardBg must be a valid #RRGGBB hex color."

    card_opacity = _clamp_opacity(pick("cardOpacity", "card_opacity", 0.84), 0.45, 1.0, 0.84)

    default_card_text, default_card_muted = card_text_colors_for_surface(card_surface, card_bg)
    if "cardText" in body and body["cardText"]:
        card_text = normalize_hex(body["cardText"]) or default_card_text
    elif "cardSurface" in body or "cardBg" in body or existing is None:
        card_text = default_card_text
    else:
        card_text = existing["card_text"]

    if "cardMutedText" in body and body["cardMutedText"]:
        card_muted_text = normalize_hex(body["cardMutedText"]) or default_card_muted
    elif "cardSurface" in body or "cardBg" in body or existing is None:
        card_muted_text = default_card_muted
    else:
        card_muted_text = existing["card_muted_text"]

    font_heading = str(pick("fontHeading", "font_heading", "modern") or "modern").strip().lower()
    if font_heading not in FONT_PRESETS_MAP:
        return None, f"Invalid fontHeading preset: {font_heading!r}"

    font_body = str(pick("fontBody", "font_body", "clean") or "clean").strip().lower()
    if font_body not in FONT_PRESETS_MAP:
        return None, f"Invalid fontBody preset: {font_body!r}"

    assets_dir = Path(current_app.config["THEME_ASSETS_DIR"])
    if "assets" in body:
        assets_list, asset_err = _validate_theme_assets(body.get("assets") or [], assets_dir)
        if asset_err:
            return None, asset_err
        bg_asset = next((a for a in assets_list if a["slot"] == "background"), None)
        bg_image_filename = bg_asset["filename"] if bg_asset else None
    else:
        raw_bg_file = pick("bgImageFilename", "bg_image_filename", None)
        if raw_bg_file is None or str(raw_bg_file).strip() == "":
            bg_image_filename = None
        else:
            bg_image_filename = str(raw_bg_file).strip()
            if not ASSET_FILENAME_RE.match(bg_image_filename):
                return None, "Invalid background image filename."
            if not (assets_dir / bg_image_filename).exists():
                return None, "Uploaded background image was not found on the server. Please upload it again."
        if existing is not None:
            existing_assets = _load_theme_assets(db, existing["id"])
            if "bgImageFilename" in body:
                assets_list = [
                    {"slot": a["slot"], "label": a["label"], "filename": a["filename"], "sort_order": idx}
                    for idx, a in enumerate(existing_assets)
                    if a["slot"] != "background"
                ]
                if bg_image_filename:
                    assets_list.insert(0, {"slot": "background", "label": "Background", "filename": bg_image_filename, "sort_order": 0})
            else:
                assets_list = [
                    {"slot": a["slot"], "label": a["label"], "filename": a["filename"], "sort_order": idx}
                    for idx, a in enumerate(existing_assets)
                ]
        else:
            assets_list = (
                [{"slot": "background", "label": "Background", "filename": bg_image_filename, "sort_order": 0}]
                if bg_image_filename
                else []
            )

    bg_overlay_color = normalize_hex(pick("bgOverlayColor", "bg_overlay_color", page_bg))
    if not bg_overlay_color:
        return None, "bgOverlayColor must be a valid #RRGGBB hex color."
    bg_overlay_opacity = _clamp_opacity(pick("bgOverlayOpacity", "bg_overlay_opacity", 0.45), 0.0, 0.85, 0.45)

    if "extractedPalette" in body and isinstance(body["extractedPalette"], list):
        palette = [c for c in (normalize_hex(x) for x in body["extractedPalette"]) if c][:8]
    elif existing is not None:
        try:
            palette = json.loads(existing["extracted_palette_json"] or "[]")
        except json.JSONDecodeError:
            palette = []
    else:
        palette = []

    return {
        "name": name,
        "custom_badge": custom_badge,
        "start_date": start_date,
        "end_date": end_date,
        "archived": archived,
        "apply_all_rooms": apply_all_rooms,
        "room_ids": room_ids,
        "override_age_banner": override_age_banner,
        "replace_church_logo": replace_church_logo,
        "assets": assets_list,
        "banner_bg": banner_bg,
        "banner_text": banner_text,
        "accent_color": accent_color,
        "page_bg": page_bg,
        "card_surface": card_surface,
        "card_bg": card_bg,
        "card_opacity": card_opacity,
        "card_text": card_text,
        "card_muted_text": card_muted_text,
        "font_heading": font_heading,
        "font_body": font_body,
        "bg_image_filename": bg_image_filename,
        "bg_overlay_color": bg_overlay_color,
        "bg_overlay_opacity": bg_overlay_opacity,
        "extracted_palette_json": json.dumps(palette),
    }, None


@themes_bp.route("/api/themes", methods=["GET"])
def list_themes():
    db = get_db()
    status = request.args.get("status", "all")
    today_str = get_church_today(db, default_tz=current_app.config["CHURCH_TIMEZONE"])
    themes = list_themes_with_rooms(db, today_str=today_str, status=status)
    return jsonify(
        {
            "themes": themes,
            "fontPresets": FONT_PRESETS,
            "graphicSlots": GRAPHIC_SLOTS,
            "starterPresets": STARTER_THEME_PRESETS,
            "geminiConfigured": bool(current_app.config.get("GEMINI_API_KEY")),
        }
    )


@themes_bp.route("/api/themes/assets/<filename>", methods=["GET"])
def serve_theme_asset(filename: str):
    if not ASSET_FILENAME_RE.match(filename or ""):
        return jsonify({"error": "Not found"}), 404
    assets_dir = Path(current_app.config["THEME_ASSETS_DIR"])
    resp = send_from_directory(str(assets_dir), filename, mimetype="image/webp")
    resp.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    return resp


@themes_bp.route("/api/themes/upload-image", methods=["POST"])
@require_admin
def upload_theme_image():
    if "file" not in request.files:
        return jsonify({"error": "No image uploaded (expected multipart form field 'file')."}), 400
    uploaded = request.files["file"]
    raw_bytes = uploaded.read()
    slot = str(request.form.get("slot") or "background").strip().lower()
    if slot not in GRAPHIC_SLOTS_MAP:
        slot = "background"
    default_label = GRAPHIC_SLOTS_MAP[slot]["label"]
    label = str(request.form.get("label") or default_label).strip()[:48] or default_label
    run_extract = str(request.form.get("extract") or "1").strip().lower() not in ("0", "false", "no")

    assets_dir = Path(current_app.config["THEME_ASSETS_DIR"])
    try:
        filename, webp_bytes, pil_img = process_and_save_theme_image(raw_bytes, assets_dir, slot=slot)
    except ThemeImageError as exc:
        return jsonify({"error": str(exc)}), 400

    gemini_key = str(current_app.config.get("GEMINI_API_KEY") or "").strip()
    gemini_model = str(current_app.config.get("GEMINI_THEME_MODEL") or "gemini-4-hydrogen").strip()
    suggested = None
    if run_extract:
        pillow_pkg = extract_theme_package_pillow(pil_img)
        if gemini_key:
            suggested = extract_theme_package_gemini(
                webp_bytes=webp_bytes,
                pillow_fallback=pillow_pkg,
                api_key=gemini_key,
                model_name=gemini_model,
            )
        else:
            suggested = pillow_pkg

    return jsonify(
        {
            "ok": True,
            "bgImageFilename": filename,
            "bgImageUrl": f"/api/themes/assets/{filename}",
            "asset": {
                "slot": slot,
                "label": label,
                "filename": filename,
                "url": f"/api/themes/assets/{filename}",
            },
            "suggestedPackage": suggested,
            "geminiConfigured": bool(gemini_key),
        }
    )


@themes_bp.route("/api/themes/extract-package", methods=["POST"])
@require_admin
def extract_theme_package():
    body = request.get_json(silent=True) or {}
    if not isinstance(body, dict):
        return jsonify({"error": "Invalid JSON body"}), 400
    filenames = body.get("filenames")
    if not isinstance(filenames, list) or not filenames:
        return jsonify({"error": "Provide at least one uploaded graphic filename."}), 400

    assets_dir = Path(current_app.config["THEME_ASSETS_DIR"])
    gemini_key = str(current_app.config.get("GEMINI_API_KEY") or "").strip()
    gemini_model = str(current_app.config.get("GEMINI_THEME_MODEL") or "gemini-4-hydrogen").strip()
    try:
        suggested = extract_theme_package_from_files(
            filenames=[str(f or "").strip() for f in filenames],
            assets_dir=assets_dir,
            api_key=gemini_key,
            model_name=gemini_model,
        )
    except ThemeImageError as exc:
        return jsonify({"error": str(exc)}), 400

    return jsonify(
        {
            "ok": True,
            "suggestedPackage": suggested,
            "geminiConfigured": bool(gemini_key),
        }
    )


@themes_bp.route("/api/themes", methods=["POST"])
@require_admin
def create_theme():
    body = request.get_json(silent=True) or {}
    if not isinstance(body, dict):
        return jsonify({"error": "Invalid JSON body"}), 400

    db = get_db()
    today_str = get_church_today(db, default_tz=current_app.config["CHURCH_TIMEZONE"])
    fields, err = _parse_theme_fields(db, body, today_str=today_str)
    if err:
        return jsonify({"error": err}), 400

    now = utc_now_iso()
    with write_transaction(db):
        overlaps = find_overlapping_themes(
            db,
            start_date=fields["start_date"],
            end_date=fields["end_date"],
            apply_all_rooms=bool(fields["apply_all_rooms"]),
            room_ids=fields["room_ids"],
            today_str=today_str,
        )
        cur = db.execute(
            """
            INSERT INTO themes (
                name, custom_badge, start_date, end_date, archived, apply_all_rooms, override_age_banner,
                replace_church_logo, banner_bg, banner_text, accent_color, page_bg,
                card_surface, card_bg, card_opacity, card_text, card_muted_text,
                font_heading, font_body, bg_image_filename, bg_overlay_color, bg_overlay_opacity,
                extracted_palette_json, version, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)
            """,
            (
                fields["name"],
                fields["custom_badge"],
                fields["start_date"],
                fields["end_date"],
                fields["archived"],
                fields["apply_all_rooms"],
                fields["override_age_banner"],
                fields["replace_church_logo"],
                fields["banner_bg"],
                fields["banner_text"],
                fields["accent_color"],
                fields["page_bg"],
                fields["card_surface"],
                fields["card_bg"],
                fields["card_opacity"],
                fields["card_text"],
                fields["card_muted_text"],
                fields["font_heading"],
                fields["font_body"],
                fields["bg_image_filename"],
                fields["bg_overlay_color"],
                fields["bg_overlay_opacity"],
                fields["extracted_palette_json"],
                now,
            ),
        )
        theme_id = cur.lastrowid
        for rid in fields["room_ids"]:
            db.execute("INSERT OR IGNORE INTO theme_rooms (theme_id, room_id) VALUES (?, ?)", (theme_id, rid))
        for idx, asset in enumerate(fields["assets"]):
            db.execute(
                """
                INSERT INTO theme_assets (theme_id, slot, label, filename, sort_order, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (theme_id, asset["slot"], asset["label"], asset["filename"], idx, now),
            )
        state_version = bump_state_version(db)
        log_audit(
            db,
            action="theme_created",
            target_type="theme",
            target_id=str(theme_id),
            details={
                "name": fields["name"],
                "startDate": fields["start_date"],
                "endDate": fields["end_date"],
                "applyAllRooms": bool(fields["apply_all_rooms"]),
                "roomCount": len(fields["room_ids"]),
                "assetCount": len(fields["assets"]),
            },
        )
        row = db.execute("SELECT * FROM themes WHERE id = ?", (theme_id,)).fetchone()
        saved_assets = _load_theme_assets(db, theme_id)

    return (
        jsonify(
            {
                "ok": True,
                "theme": serialize_theme(row, fields["room_ids"], assets=saved_assets, today_str=today_str),
                "overlaps": overlaps,
                "stateVersion": state_version,
            }
        ),
        201,
    )


@themes_bp.route("/api/themes/<int:theme_id>", methods=["PATCH"])
@require_admin
def update_theme(theme_id: int):
    body = request.get_json(silent=True) or {}
    if not isinstance(body, dict):
        return jsonify({"error": "Invalid JSON body"}), 400

    db = get_db()
    today_str = get_church_today(db, default_tz=current_app.config["CHURCH_TIMEZONE"])
    assets_dir = Path(current_app.config["THEME_ASSETS_DIR"])
    old_bg = None

    with write_transaction(db):
        existing = db.execute("SELECT * FROM themes WHERE id = ?", (theme_id,)).fetchone()
        if not existing:
            return jsonify({"error": f"Theme #{theme_id} not found"}), 404

        expected_version = body.get("version")
        if expected_version is not None and int(expected_version) != existing["version"]:
            existing_rooms = [
                r["room_id"]
                for r in db.execute("SELECT room_id FROM theme_rooms WHERE theme_id = ? ORDER BY room_id ASC", (theme_id,)).fetchall()
            ]
            return (
                jsonify(
                    {
                        "error": "Theme was modified by another session. Refreshing latest data.",
                        "code": "VERSION_CONFLICT",
                        "current": serialize_theme(existing, existing_rooms, today_str=today_str),
                    }
                ),
                409,
            )

        fields, err = _parse_theme_fields(db, body, today_str=today_str, existing=existing)
        if err:
            return jsonify({"error": err}), 400

        old_files = {a["filename"] for a in _load_theme_assets(db, theme_id)}
        if existing["bg_image_filename"]:
            old_files.add(existing["bg_image_filename"])
        overlaps = find_overlapping_themes(
            db,
            start_date=fields["start_date"],
            end_date=fields["end_date"],
            apply_all_rooms=bool(fields["apply_all_rooms"]),
            room_ids=fields["room_ids"],
            today_str=today_str,
            exclude_theme_id=theme_id,
        )

        now = utc_now_iso()
        db.execute(
            """
            UPDATE themes
            SET name = ?, custom_badge = ?, start_date = ?, end_date = ?, archived = ?,
                apply_all_rooms = ?, override_age_banner = ?, replace_church_logo = ?,
                banner_bg = ?, banner_text = ?, accent_color = ?, page_bg = ?,
                card_surface = ?, card_bg = ?, card_opacity = ?, card_text = ?, card_muted_text = ?,
                font_heading = ?, font_body = ?, bg_image_filename = ?,
                bg_overlay_color = ?, bg_overlay_opacity = ?, extracted_palette_json = ?,
                version = version + 1, updated_at = ?
            WHERE id = ?
            """,
            (
                fields["name"],
                fields["custom_badge"],
                fields["start_date"],
                fields["end_date"],
                fields["archived"],
                fields["apply_all_rooms"],
                fields["override_age_banner"],
                fields["replace_church_logo"],
                fields["banner_bg"],
                fields["banner_text"],
                fields["accent_color"],
                fields["page_bg"],
                fields["card_surface"],
                fields["card_bg"],
                fields["card_opacity"],
                fields["card_text"],
                fields["card_muted_text"],
                fields["font_heading"],
                fields["font_body"],
                fields["bg_image_filename"],
                fields["bg_overlay_color"],
                fields["bg_overlay_opacity"],
                fields["extracted_palette_json"],
                now,
                theme_id,
            ),
        )
        db.execute("DELETE FROM theme_rooms WHERE theme_id = ?", (theme_id,))
        for rid in fields["room_ids"]:
            db.execute("INSERT OR IGNORE INTO theme_rooms (theme_id, room_id) VALUES (?, ?)", (theme_id, rid))
        db.execute("DELETE FROM theme_assets WHERE theme_id = ?", (theme_id,))
        for idx, asset in enumerate(fields["assets"]):
            db.execute(
                """
                INSERT INTO theme_assets (theme_id, slot, label, filename, sort_order, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (theme_id, asset["slot"], asset["label"], asset["filename"], idx, now),
            )

        state_version = bump_state_version(db)
        log_audit(
            db,
            action="theme_updated",
            target_type="theme",
            target_id=str(theme_id),
            details={"name": fields["name"], "startDate": fields["start_date"], "endDate": fields["end_date"], "assetCount": len(fields["assets"])},
        )
        updated = db.execute("SELECT * FROM themes WHERE id = ?", (theme_id,)).fetchone()
        saved_assets = _load_theme_assets(db, theme_id)
        kept_files = {a["filename"] for a in saved_assets}
        if fields["bg_image_filename"]:
            kept_files.add(fields["bg_image_filename"])
        for orphan in old_files - kept_files:
            cleanup_unused_theme_image(db, assets_dir, orphan)

    return jsonify(
        {
            "ok": True,
            "theme": serialize_theme(updated, fields["room_ids"], assets=saved_assets, today_str=today_str),
            "overlaps": overlaps,
            "stateVersion": state_version,
        }
    )


@themes_bp.route("/api/themes/<int:theme_id>/archive", methods=["POST"])
@require_admin
def archive_theme(theme_id: int):
    body = request.get_json(silent=True) or {}
    if not isinstance(body, dict):
        return jsonify({"error": "Invalid JSON body"}), 400

    db = get_db()
    today_str = get_church_today(db, default_tz=current_app.config["CHURCH_TIMEZONE"])
    raw_end = body.get("endDate")
    if raw_end is None or str(raw_end).strip() == "":
        end_date = today_str
    else:
        end_date = normalize_date(raw_end)
        if not end_date:
            return jsonify({"error": f"Invalid endDate (expected YYYY-MM-DD): {raw_end!r}"}), 400

    now = utc_now_iso()
    with write_transaction(db):
        existing = db.execute("SELECT * FROM themes WHERE id = ?", (theme_id,)).fetchone()
        if not existing:
            return jsonify({"error": f"Theme #{theme_id} not found"}), 404

        db.execute(
            "UPDATE themes SET archived = 1, end_date = ?, version = version + 1, updated_at = ? WHERE id = ?",
            (end_date, now, theme_id),
        )
        state_version = bump_state_version(db)
        log_audit(
            db,
            action="theme_archived",
            target_type="theme",
            target_id=str(theme_id),
            details={"name": existing["name"], "endDate": end_date},
        )
        updated = db.execute("SELECT * FROM themes WHERE id = ?", (theme_id,)).fetchone()
        room_ids = [
            r["room_id"]
            for r in db.execute("SELECT room_id FROM theme_rooms WHERE theme_id = ? ORDER BY room_id ASC", (theme_id,)).fetchall()
        ]
        saved_assets = _load_theme_assets(db, theme_id)

    return jsonify(
        {
            "ok": True,
            "theme": serialize_theme(updated, room_ids, assets=saved_assets, today_str=today_str),
            "stateVersion": state_version,
        }
    )


@themes_bp.route("/api/themes/<int:theme_id>/unarchive", methods=["POST"])
@require_admin
def unarchive_theme(theme_id: int):
    body = request.get_json(silent=True) or {}
    if not isinstance(body, dict):
        return jsonify({"error": "Invalid JSON body"}), 400

    db = get_db()
    today_str = get_church_today(db, default_tz=current_app.config["CHURCH_TIMEZONE"])
    now = utc_now_iso()
    with write_transaction(db):
        existing = db.execute("SELECT * FROM themes WHERE id = ?", (theme_id,)).fetchone()
        if not existing:
            return jsonify({"error": f"Theme #{theme_id} not found"}), 404

        raw_start = body.get("startDate")
        if raw_start is not None and str(raw_start).strip() != "":
            start_date = normalize_date(raw_start)
            if not start_date:
                return jsonify({"error": f"Invalid startDate (expected YYYY-MM-DD): {raw_start!r}"}), 400
        else:
            start_date = today_str if existing["end_date"] < today_str else existing["start_date"]

        raw_end = body.get("endDate")
        if raw_end is not None and str(raw_end).strip() != "":
            end_date = normalize_date(raw_end)
            if not end_date:
                return jsonify({"error": f"Invalid endDate (expected YYYY-MM-DD): {raw_end!r}"}), 400
        elif existing["end_date"] < today_str:
            end_date = _default_theme_end_date(start_date)
        else:
            end_date = existing["end_date"]

        if end_date < start_date:
            return jsonify({"error": "End date cannot be earlier than start date."}), 400

        db.execute(
            "UPDATE themes SET archived = 0, start_date = ?, end_date = ?, version = version + 1, updated_at = ? WHERE id = ?",
            (start_date, end_date, now, theme_id),
        )
        state_version = bump_state_version(db)
        log_audit(
            db,
            action="theme_unarchived",
            target_type="theme",
            target_id=str(theme_id),
            details={"name": existing["name"], "startDate": start_date, "endDate": end_date},
        )
        updated = db.execute("SELECT * FROM themes WHERE id = ?", (theme_id,)).fetchone()
        room_ids = [
            r["room_id"]
            for r in db.execute("SELECT room_id FROM theme_rooms WHERE theme_id = ? ORDER BY room_id ASC", (theme_id,)).fetchall()
        ]
        saved_assets = _load_theme_assets(db, theme_id)

    return jsonify(
        {
            "ok": True,
            "theme": serialize_theme(updated, room_ids, assets=saved_assets, today_str=today_str),
            "stateVersion": state_version,
        }
    )


@themes_bp.route("/api/themes/<int:theme_id>", methods=["DELETE"])
@require_admin
def delete_theme(theme_id: int):
    db = get_db()
    assets_dir = Path(current_app.config["THEME_ASSETS_DIR"])
    with write_transaction(db):
        existing = db.execute("SELECT id, name, bg_image_filename FROM themes WHERE id = ?", (theme_id,)).fetchone()
        if not existing:
            return jsonify({"error": f"Theme #{theme_id} not found"}), 404
        files_to_check = {a["filename"] for a in _load_theme_assets(db, theme_id)}
        if existing["bg_image_filename"]:
            files_to_check.add(existing["bg_image_filename"])
        db.execute("DELETE FROM themes WHERE id = ?", (theme_id,))
        for fname in files_to_check:
            cleanup_unused_theme_image(db, assets_dir, fname)
        state_version = bump_state_version(db)
        log_audit(
            db,
            action="theme_deleted",
            target_type="theme",
            target_id=str(theme_id),
            details={"name": existing["name"]},
        )

    return jsonify({"ok": True, "deletedThemeId": theme_id, "stateVersion": state_version})
