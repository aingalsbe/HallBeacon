import base64
import colorsys
from io import BytesIO
import json
import logging
from pathlib import Path
import re
import sqlite3
import uuid

from PIL import Image, ImageOps, UnidentifiedImageError

from app.db import api_url
from app.services.age_groups import (
    contrast_ratio,
    normalize_hex,
    pick_accessible_text_color,
    relative_luminance,
)
from app.services.schedule import date_ranges_overlap


logger = logging.getLogger(__name__)

MAX_THEME_IMAGE_BYTES = 8 * 1024 * 1024  # 8 MB
MAX_IMAGE_PIXELS = 40_000_000  # Decompression-bomb guard
MAX_RENDER_WIDTH = 1920
MAX_RENDER_HEIGHT = 1080
MAX_SMALL_ASSET_DIM = 800
MAX_ASSETS_PER_THEME = 10
ALLOWED_IMAGE_FORMATS = {"JPEG", "PNG", "WEBP"}
ASSET_FILENAME_RE = re.compile(r"^[a-f0-9]{32}\.webp$")

GRAPHIC_SLOTS = [
    {
        "id": "background",
        "label": "Background",
        "description": "Full-bleed artwork behind the class cards (with overlay dimming).",
    },
    {
        "id": "logo",
        "label": "Event Logo",
        "description": "Lower-left footer alongside or replacing the church logo (keeps PNG transparency).",
    },
    {
        "id": "banner",
        "label": "Banner Header Art",
        "description": "Subtle tinted artwork inside the top room header behind the title & clock.",
    },
    {
        "id": "corner",
        "label": "Corner Accent",
        "description": "Subtle decorative accent anchored in the lower-right corner of the display.",
    },
    {
        "id": "custom",
        "label": "Custom Graphic",
        "description": "Saved in the theme gallery with your own label for color extraction or later use.",
    },
]
GRAPHIC_SLOTS_MAP = {s["id"]: s for s in GRAPHIC_SLOTS}
VALID_GRAPHIC_SLOTS = tuple(GRAPHIC_SLOTS_MAP.keys())

FONT_PRESETS = [
    {
        "id": "clean",
        "label": "Clean Sans (Default)",
        "stack": '-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif',
        "category": "clean",
    },
    {
        "id": "playful",
        "label": "Playful / VBS Rounded (Fredoka)",
        "stack": '"LBC Fredoka", "Arial Rounded MT Bold", "Segoe UI", sans-serif',
        "category": "vbs",
    },
    {
        "id": "bold",
        "label": "Bold Impact (Oswald)",
        "stack": '"LBC Oswald", "Arial Narrow", Impact, sans-serif',
        "category": "youth",
    },
    {
        "id": "modern",
        "label": "Modern Geometric (Montserrat)",
        "stack": '"LBC Montserrat", "Segoe UI", Roboto, sans-serif',
        "category": "modern",
    },
    {
        "id": "classic",
        "label": "Classic Serif (Merriweather)",
        "stack": '"LBC Merriweather", Georgia, "Times New Roman", serif',
        "category": "holiday",
    },
    {
        "id": "handcrafted",
        "label": "Handcrafted Display (Caveat)",
        "stack": '"LBC Caveat", "Brush Script MT", cursive',
        "category": "creative",
    },
]
FONT_PRESETS_MAP = {f["id"]: f for f in FONT_PRESETS}
VALID_FONT_IDS = tuple(FONT_PRESETS_MAP.keys())

STARTER_THEME_PRESETS = [
    {
        "id": "vbs",
        "label": "VBS Adventure",
        "name": "VBS Week",
        "customBadge": "VBS Week",
        "bannerBg": "#0f766e",
        "bannerText": "#ffffff",
        "accentColor": "#f59e0b",
        "pageBg": "#0c2233",
        "cardSurface": "dark",
        "cardBg": "#102a43",
        "cardOpacity": 0.86,
        "cardText": "#ffffff",
        "cardMutedText": "#cbd5e1",
        "fontHeading": "playful",
        "fontBody": "clean",
        "bgOverlayColor": "#0c2233",
        "bgOverlayOpacity": 0.45,
    },
    {
        "id": "christmas",
        "label": "Christmas Classic",
        "name": "Christmas Season",
        "customBadge": "",
        "bannerBg": "#991b1b",
        "bannerText": "#ffffff",
        "accentColor": "#d97706",
        "pageBg": "#14261c",
        "cardSurface": "dark",
        "cardBg": "#1b3326",
        "cardOpacity": 0.88,
        "cardText": "#fffbeb",
        "cardMutedText": "#d6d3d1",
        "fontHeading": "classic",
        "fontBody": "clean",
        "bgOverlayColor": "#101f17",
        "bgOverlayOpacity": 0.5,
    },
    {
        "id": "easter",
        "label": "Easter Sunrise",
        "name": "Easter Weekend",
        "customBadge": "",
        "bannerBg": "#6d28d9",
        "bannerText": "#ffffff",
        "accentColor": "#d97706",
        "pageBg": "#faf6f0",
        "cardSurface": "light",
        "cardBg": "#ffffff",
        "cardOpacity": 0.92,
        "cardText": "#1c1f24",
        "cardMutedText": "#5b6270",
        "fontHeading": "classic",
        "fontBody": "clean",
        "bgOverlayColor": "#faf6f0",
        "bgOverlayOpacity": 0.4,
    },
    {
        "id": "youth",
        "label": "Youth Night / Camp",
        "name": "Youth Camp Week",
        "customBadge": "Camp Week",
        "bannerBg": "#be185d",
        "bannerText": "#ffffff",
        "accentColor": "#38bdf8",
        "pageBg": "#090d1a",
        "cardSurface": "dark",
        "cardBg": "#161d33",
        "cardOpacity": 0.86,
        "cardText": "#ffffff",
        "cardMutedText": "#cbd5e1",
        "fontHeading": "bold",
        "fontBody": "modern",
        "bgOverlayColor": "#090d1a",
        "bgOverlayOpacity": 0.45,
    },
]

THEME_GEMINI_SCHEMA = {
    "type": "object",
    "properties": {
        "bannerBg": {"type": "string", "description": "Primary rich banner hex color (#rrggbb) inspired by the image."},
        "accentColor": {"type": "string", "description": "Complementary vibrant accent hex color (#rrggbb) for progress bars and highlights."},
        "pageBg": {"type": "string", "description": "Fallback canvas hex color (#rrggbb) matching the image background tone."},
        "cardSurface": {"type": "string", "enum": ["dark", "light"], "description": "Whether frosted content cards should be dark or light for best contrast."},
        "cardBg": {"type": "string", "description": "Card background hex color (#rrggbb) harmonized with the image."},
        "cardOpacity": {"type": "number", "description": "Card opacity between 0.72 and 0.94."},
        "bgOverlayColor": {"type": "string", "description": "Scrim overlay hex color (#rrggbb) behind cards."},
        "bgOverlayOpacity": {"type": "number", "description": "Scrim overlay opacity between 0.25 and 0.75 for hallway readability."},
        "fontHeading": {
            "type": "string",
            "enum": list(VALID_FONT_IDS),
            "description": "Best curated heading font preset matching the artwork mood.",
        },
        "fontBody": {
            "type": "string",
            "enum": list(VALID_FONT_IDS),
            "description": "Best curated body font preset (prefer clean or modern for legibility).",
        },
        "suggestedName": {"type": "string", "description": "Optional short event theme name (max 40 chars) if clear from the artwork, else empty string."},
        "suggestedBadge": {"type": "string", "description": "Optional short badge text (max 24 chars, e.g. 'VBS Week') if obvious, else empty string."},
    },
    "required": [
        "bannerBg",
        "accentColor",
        "pageBg",
        "cardSurface",
        "cardBg",
        "cardOpacity",
        "bgOverlayColor",
        "bgOverlayOpacity",
        "fontHeading",
        "fontBody",
    ],
}


class ThemeImageError(ValueError):
    """Raised when an uploaded background image fails validation or processing."""


def _rgb_to_hex(r: int, g: int, b: int) -> str:
    return f"#{max(0, min(255, int(r))):02x}{max(0, min(255, int(g))):02x}{max(0, min(255, int(b))):02x}"


def _hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    h = hex_color.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def _color_distance(c1: tuple[int, int, int], c2: tuple[int, int, int]) -> float:
    return ((c1[0] - c2[0]) ** 2 + (c1[1] - c2[1]) ** 2 + (c1[2] - c2[2]) ** 2) ** 0.5


def _darken_hex(hex_color: str, factor: float = 0.45) -> str:
    r, g, b = _hex_to_rgb(hex_color)
    return _rgb_to_hex(int(r * factor), int(g * factor), int(b * factor))


def _clamp_float(val, low: float, high: float, default: float) -> float:
    try:
        num = float(val)
    except (TypeError, ValueError):
        return default
    return round(max(low, min(high, num)), 2)


def card_text_colors_for_surface(card_surface: str, card_bg: str) -> tuple[str, str]:
    surface = "light" if str(card_surface).strip().lower() == "light" else "dark"
    if surface == "light":
        if contrast_ratio(card_bg, "#1c1f24") >= 4.5:
            return "#1c1f24", "#5b6270"
    if contrast_ratio(card_bg, "#ffffff") >= 4.5:
        return "#ffffff", "#cbd5e1"
    return "#1c1f24", "#5b6270"


def process_and_save_theme_image(
    raw_bytes: bytes,
    assets_dir: Path,
    slot: str = "background",
) -> tuple[str, bytes, Image.Image]:
    if not raw_bytes:
        raise ThemeImageError("Uploaded image file is empty.")
    if len(raw_bytes) > MAX_THEME_IMAGE_BYTES:
        raise ThemeImageError("Background image exceeds the 8 MB size limit.")

    prev_max = Image.MAX_IMAGE_PIXELS
    Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS
    try:
        img = Image.open(BytesIO(raw_bytes))
        fmt = (img.format or "").upper()
        if fmt not in ALLOWED_IMAGE_FORMATS:
            raise ThemeImageError("Unsupported image format. Please upload a PNG, JPG, or WebP image.")
        img.load()
        img = ImageOps.exif_transpose(img)
    except ThemeImageError:
        raise
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError) as exc:
        raise ThemeImageError(f"Could not read uploaded image: {exc}") from exc
    finally:
        Image.MAX_IMAGE_PIXELS = prev_max

    min_dim = 32 if slot in ("logo", "corner") else 64
    if img.width < min_dim or img.height < min_dim:
        raise ThemeImageError(f"Image is too small (minimum {min_dim}×{min_dim} pixels).")

    if img.mode not in ("RGB", "RGBA"):
        img = img.convert("RGBA" if "A" in img.getbands() else "RGB")

    # Downsize huge uploads while preserving aspect ratio (smaller cap for logos/corner accents)
    slot_norm = str(slot or "background").strip().lower()
    if slot_norm in ("logo", "corner"):
        max_w, max_h = MAX_SMALL_ASSET_DIM, MAX_SMALL_ASSET_DIM
    else:
        max_w, max_h = MAX_RENDER_WIDTH, MAX_RENDER_HEIGHT

    if img.width > max_w or img.height > max_h:
        img.thumbnail((max_w, max_h), Image.Resampling.LANCZOS)

    out_buf = BytesIO()
    img.save(out_buf, format="WEBP", quality=86, method=4)
    webp_bytes = out_buf.getvalue()

    assets_dir = Path(assets_dir)
    assets_dir.mkdir(parents=True, exist_ok=True)
    filename = f"{uuid.uuid4().hex}.webp"
    (assets_dir / filename).write_bytes(webp_bytes)

    return filename, webp_bytes, img


def extract_theme_package_pillow(pil_image: Image.Image) -> dict:
    sample = pil_image.convert("RGB")
    sample.thumbnail((160, 160), Image.Resampling.BILINEAR)

    quantized = sample.quantize(colors=8, method=Image.Quantize.MEDIANCUT)
    palette_raw = quantized.getpalette() or []
    color_counts = quantized.getcolors() or []
    total_pixels = sum(cnt for cnt, _ in color_counts) or 1

    candidates = []
    for count, idx in sorted(color_counts, key=lambda pair: pair[0], reverse=True):
        base = idx * 3
        if base + 2 >= len(palette_raw):
            continue
        r, g, b = palette_raw[base], palette_raw[base + 1], palette_raw[base + 2]
        h, s, v = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
        hex_c = _rgb_to_hex(r, g, b)
        lum = relative_luminance(hex_c)
        candidates.append(
            {
                "rgb": (r, g, b),
                "hex": hex_c,
                "weight": count / total_pixels,
                "hue": h,
                "sat": s,
                "val": v,
                "lum": lum,
            }
        )

    # Deduplicate visually close swatches (top 6)
    swatches = []
    for cand in candidates:
        if all(_color_distance(cand["rgb"], prev["rgb"]) >= 36 for prev in swatches):
            swatches.append(cand)
        if len(swatches) >= 6:
            break
    if not swatches:
        swatches = [
            {"rgb": (67, 56, 202), "hex": "#4338ca", "weight": 1.0, "hue": 0.67, "sat": 0.72, "val": 0.79, "lum": 0.08}
        ]

    avg_lum = sum(c["lum"] * c["weight"] for c in candidates) if candidates else 0.15
    avg_sat = sum(c["sat"] * c["weight"] for c in candidates) if candidates else 0.4
    max_sat = max((c["sat"] for c in swatches), default=0.4)
    vibrant_count = sum(1 for c in swatches if c["sat"] >= 0.45 and 0.2 <= c["val"] <= 0.95)

    # Pick Banner BG: rich saturated color with strong readability
    banner_choice = max(
        swatches,
        key=lambda c: (c["sat"] * 1.4) + (c["weight"] * 0.6) - (0.5 if c["lum"] > 0.72 else 0.0),
    )
    banner_bg = banner_choice["hex"]
    # If banner is ultra-pale, deepen slightly so header feels anchored
    if banner_choice["lum"] > 0.75:
        banner_bg = _darken_hex(banner_bg, 0.55)
    banner_text = pick_accessible_text_color(banner_bg)

    # Pick Accent Color: distinct vibrant color from banner
    accent_candidates = [c for c in swatches if _color_distance(c["rgb"], _hex_to_rgb(banner_bg)) >= 55]
    if accent_candidates:
        accent_choice = max(accent_candidates, key=lambda c: c["sat"] * 1.6 + (0.2 if 0.15 <= c["lum"] <= 0.75 else 0.0))
        accent_color = accent_choice["hex"]
    else:
        accent_color = banner_bg

    # Surface polarity & readable card/overlay defaults
    is_bright_image = avg_lum > 0.42
    if is_bright_image:
        card_surface = "light"
        card_bg = "#ffffff"
        card_opacity = 0.88
        card_text = "#1c1f24"
        card_muted_text = "#5b6270"
        page_bg = "#faf8f4"
        bg_overlay_color = "#faf8f4"
        bg_overlay_opacity = 0.35
    else:
        card_surface = "dark"
        deep_base = min(swatches, key=lambda c: c["lum"])["hex"]
        page_bg = _darken_hex(deep_base, 0.42) if relative_luminance(deep_base) > 0.05 else deep_base
        card_bg = _darken_hex(banner_bg, 0.32) if relative_luminance(banner_bg) > 0.08 else "#1e293b"
        card_opacity = 0.82
        card_text = "#ffffff"
        card_muted_text = "#cbd5e1"
        bg_overlay_color = page_bg
        bg_overlay_opacity = 0.42

    # Mood-matched curated font suggestion
    if vibrant_count >= 2 and avg_sat >= 0.42 and avg_lum >= 0.22:
        font_heading, font_body = "playful", "clean"
    elif max_sat >= 0.55 and avg_lum < 0.2:
        font_heading, font_body = "bold", "modern"
    elif avg_sat < 0.38 or (any(c["hue"] < 0.12 or c["hue"] > 0.9 for c in swatches) and avg_lum < 0.35):
        font_heading, font_body = "classic", "clean"
    else:
        font_heading, font_body = "modern", "clean"

    return {
        "bannerBg": banner_bg,
        "bannerText": banner_text,
        "accentColor": accent_color,
        "pageBg": page_bg,
        "cardSurface": card_surface,
        "cardBg": card_bg,
        "cardOpacity": card_opacity,
        "cardText": card_text,
        "cardMutedText": card_muted_text,
        "fontHeading": font_heading,
        "fontBody": font_body,
        "bgOverlayColor": bg_overlay_color,
        "bgOverlayOpacity": bg_overlay_opacity,
        "extractedPalette": [c["hex"] for c in swatches],
        "suggestedName": "",
        "suggestedBadge": "",
        "extractor": "pillow",
    }


def extract_theme_package_gemini(
    webp_bytes: bytes | list[bytes],
    pillow_fallback: dict,
    api_key: str,
    model_name: str = "gemini-4-hydrogen",
) -> dict:
    if not api_key:
        return pillow_fallback

    try:
        from google import genai
    except ImportError:
        logger.warning("google-genai SDK not installed; falling back to Pillow theme extraction.")
        return {**pillow_fallback, "geminiFallbackReason": "google-genai SDK not installed"}

    images_list = [webp_bytes] if isinstance(webp_bytes, (bytes, bytearray)) else list(webp_bytes)[:3]
    image_inputs = [
        {"type": "image", "mime_type": "image/webp", "data": base64.b64encode(b).decode("ascii")}
        for b in images_list
        if b
    ]
    if not image_inputs:
        return pillow_fallback

    palette_hint = ", ".join(pillow_fallback.get("extractedPalette") or [])
    prompt = (
        "You are designing a readable classroom door digital-signage theme for a church (viewed on wall-mounted iPads "
        "from 10–15 feet away in a hallway) based on the uploaded event artwork.\n"
        f"Dominant extracted colors from the artwork: {palette_hint}.\n"
        "Return a cohesive JSON theme package that matches the artwork's mood while keeping all text highly legible:\n"
        "- Choose bannerBg (rich anchor color), accentColor (vibrant progress/highlight color), pageBg, cardSurface ('dark' or 'light'), "
        "cardBg, cardOpacity (0.74–0.92), bgOverlayColor, and bgOverlayOpacity (0.25–0.70).\n"
        "- Choose fontHeading and fontBody ONLY from these preset IDs: "
        "'playful' (VBS/kids rounded), 'bold' (youth/camp impact), 'modern' (clean geometric), "
        "'classic' (Christmas/Easter/traditional serif), 'handcrafted' (creative display), 'clean' (system sans).\n"
        "- Prefer 'clean' or 'modern' for fontBody so class titles and times stay crisp.\n"
        "- If the artwork clearly represents a named event (e.g. VBS, Christmas, Easter), optionally include short suggestedName and suggestedBadge; otherwise empty strings."
    )

    try:
        client = genai.Client(api_key=api_key, http_options={"timeout": 20_000})
        interaction = client.interactions.create(
            model=model_name or "gemini-4-hydrogen",
            store=False,
            input=[*image_inputs, {"type": "text", "text": prompt}],
            response_format={
                "type": "text",
                "mime_type": "application/json",
                "schema": THEME_GEMINI_SCHEMA,
            },
        )
        raw_text = (getattr(interaction, "output_text", None) or "").strip()
        if not raw_text:
            raise ValueError("Empty response from Gemini API.")
        parsed = json.loads(raw_text)
        if not isinstance(parsed, dict):
            raise ValueError("Gemini returned non-object JSON.")
    except Exception as exc:
        logger.warning("Gemini theme extraction failed, falling back to Pillow: %s", exc)
        return {**pillow_fallback, "geminiFallbackReason": str(exc)}

    banner_bg = normalize_hex(parsed.get("bannerBg")) or pillow_fallback["bannerBg"]
    banner_text = pick_accessible_text_color(banner_bg)
    accent_color = normalize_hex(parsed.get("accentColor")) or pillow_fallback["accentColor"]
    page_bg = normalize_hex(parsed.get("pageBg")) or pillow_fallback["pageBg"]
    card_surface = "light" if str(parsed.get("cardSurface") or "").strip().lower() == "light" else "dark"
    default_card_bg = "#ffffff" if card_surface == "light" else "#1e293b"
    card_bg = normalize_hex(parsed.get("cardBg")) or default_card_bg
    card_text, card_muted = card_text_colors_for_surface(card_surface, card_bg)
    bg_overlay_color = normalize_hex(parsed.get("bgOverlayColor")) or page_bg
    font_heading = str(parsed.get("fontHeading") or "").strip().lower()
    if font_heading not in FONT_PRESETS_MAP:
        font_heading = pillow_fallback["fontHeading"]
    font_body = str(parsed.get("fontBody") or "").strip().lower()
    if font_body not in FONT_PRESETS_MAP:
        font_body = "clean"

    suggested_name = str(parsed.get("suggestedName") or "").strip()[:60]
    suggested_badge = str(parsed.get("suggestedBadge") or "").strip()[:32]

    return {
        "bannerBg": banner_bg,
        "bannerText": banner_text,
        "accentColor": accent_color,
        "pageBg": page_bg,
        "cardSurface": card_surface,
        "cardBg": card_bg,
        "cardOpacity": _clamp_float(parsed.get("cardOpacity"), 0.55, 1.0, pillow_fallback["cardOpacity"]),
        "cardText": card_text,
        "cardMutedText": card_muted,
        "fontHeading": font_heading,
        "fontBody": font_body,
        "bgOverlayColor": bg_overlay_color,
        "bgOverlayOpacity": _clamp_float(parsed.get("bgOverlayOpacity"), 0.0, 0.85, pillow_fallback["bgOverlayOpacity"]),
        "extractedPalette": pillow_fallback.get("extractedPalette") or [],
        "suggestedName": suggested_name,
        "suggestedBadge": suggested_badge,
        "extractor": "gemini",
    }


def extract_theme_package_from_files(
    filenames: list[str],
    assets_dir: Path,
    api_key: str = "",
    model_name: str = "gemini-4-hydrogen",
) -> dict:
    assets_dir = Path(assets_dir)
    loaded_bytes: list[bytes] = []
    pil_thumbs: list[Image.Image] = []
    for fname in filenames[:3]:
        if not fname or not ASSET_FILENAME_RE.match(fname):
            raise ThemeImageError(f"Invalid asset filename: {fname!r}")
        fpath = assets_dir / fname
        if not fpath.exists():
            raise ThemeImageError(f"Asset file not found: {fname!r}")
        raw = fpath.read_bytes()
        loaded_bytes.append(raw)
        im = Image.open(BytesIO(raw)).convert("RGB")
        im.thumbnail((160, 160), Image.Resampling.BILINEAR)
        pil_thumbs.append(im)

    if not pil_thumbs:
        raise ThemeImageError("At least one valid graphic is required to build a theme package.")

    if len(pil_thumbs) == 1:
        composite = pil_thumbs[0]
    else:
        total_w = sum(im.width for im in pil_thumbs)
        max_h = max(im.height for im in pil_thumbs)
        composite = Image.new("RGB", (total_w, max_h), (15, 23, 42))
        x = 0
        for im in pil_thumbs:
            composite.paste(im, (x, 0))
            x += im.width

    pillow_pkg = extract_theme_package_pillow(composite)
    if api_key:
        return extract_theme_package_gemini(
            webp_bytes=loaded_bytes,
            pillow_fallback=pillow_pkg,
            api_key=api_key,
            model_name=model_name,
        )
    return pillow_pkg


def is_theme_archived(archived_flag, end_date: str | None, today_str: str | None = None) -> bool:
    if archived_flag:
        return True
    if end_date and today_str and today_str > end_date:
        return True
    return False


def serialize_theme_asset(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "slot": row["slot"],
        "label": row["label"],
        "filename": row["filename"],
        "url": api_url(f"/api/themes/assets/{row['filename']}"),
        "sortOrder": row["sort_order"],
    }


def serialize_theme(
    row: sqlite3.Row,
    room_ids: list[str],
    assets: list[dict] | None = None,
    today_str: str | None = None,
) -> dict:
    try:
        palette = json.loads(row["extracted_palette_json"] or "[]")
        if not isinstance(palette, list):
            palette = []
    except json.JSONDecodeError:
        palette = []

    archived_flag = bool(row["archived"])
    end_date = row["end_date"]
    start_date = row["start_date"]
    effective_archived = is_theme_archived(archived_flag, end_date, today_str)
    is_active_now = (
        not effective_archived
        and bool(today_str)
        and (not start_date or today_str >= start_date)
        and (not end_date or today_str <= end_date)
    )
    is_upcoming = not effective_archived and bool(today_str) and bool(start_date) and today_str < start_date

    asset_list = list(assets or [])
    bg_asset = next((a for a in asset_list if a["slot"] == "background"), None)
    logo_asset = next((a for a in asset_list if a["slot"] == "logo"), None)
    banner_asset = next((a for a in asset_list if a["slot"] == "banner"), None)
    corner_asset = next((a for a in asset_list if a["slot"] == "corner"), None)

    bg_filename = (bg_asset["filename"] if bg_asset else None) or row["bg_image_filename"] or None
    fh = FONT_PRESETS_MAP.get(row["font_heading"], FONT_PRESETS_MAP["clean"])
    fb = FONT_PRESETS_MAP.get(row["font_body"], FONT_PRESETS_MAP["clean"])
    keys = row.keys()
    replace_church_logo = bool(row["replace_church_logo"]) if "replace_church_logo" in keys else False

    return {
        "id": row["id"],
        "name": row["name"],
        "customBadge": row["custom_badge"] or "",
        "startDate": start_date,
        "endDate": end_date,
        "archived": archived_flag,
        "isArchived": effective_archived,
        "isActiveNow": is_active_now,
        "isUpcoming": is_upcoming,
        "applyAllRooms": bool(row["apply_all_rooms"]),
        "roomIds": list(room_ids),
        "overrideAgeBanner": bool(row["override_age_banner"]),
        "replaceChurchLogo": replace_church_logo,
        "bannerBg": row["banner_bg"],
        "bannerText": row["banner_text"],
        "accentColor": row["accent_color"],
        "pageBg": row["page_bg"],
        "cardSurface": row["card_surface"],
        "cardBg": row["card_bg"],
        "cardOpacity": float(row["card_opacity"]),
        "cardText": row["card_text"],
        "cardMutedText": row["card_muted_text"],
        "fontHeading": fh["id"],
        "fontHeadingStack": fh["stack"],
        "fontBody": fb["id"],
        "fontBodyStack": fb["stack"],
        "bgImageFilename": bg_filename,
        "bgImageUrl": api_url(f"/api/themes/assets/{bg_filename}") if bg_filename else None,
        "logoImageUrl": logo_asset["url"] if logo_asset else None,
        "bannerImageUrl": banner_asset["url"] if banner_asset else None,
        "cornerImageUrl": corner_asset["url"] if corner_asset else None,
        "assets": asset_list,
        "bgOverlayColor": row["bg_overlay_color"],
        "bgOverlayOpacity": float(row["bg_overlay_opacity"]),
        "extractedPalette": palette,
        "version": row["version"],
        "updatedAt": row["updated_at"],
    }


def list_themes_with_rooms(
    conn: sqlite3.Connection,
    today_str: str,
    status: str = "all",
) -> list[dict]:
    rows = conn.execute("SELECT * FROM themes ORDER BY archived ASC, start_date DESC, id DESC").fetchall()
    tr_rows = conn.execute("SELECT theme_id, room_id FROM theme_rooms ORDER BY room_id ASC").fetchall()
    rooms_by_theme: dict[int, list[str]] = {}
    for tr in tr_rows:
        rooms_by_theme.setdefault(tr["theme_id"], []).append(tr["room_id"])

    ta_rows = conn.execute("SELECT * FROM theme_assets ORDER BY sort_order ASC, id ASC").fetchall()
    assets_by_theme: dict[int, list[dict]] = {}
    for ta in ta_rows:
        assets_by_theme.setdefault(ta["theme_id"], []).append(serialize_theme_asset(ta))

    items = [
        serialize_theme(r, rooms_by_theme.get(r["id"], []), assets=assets_by_theme.get(r["id"], []), today_str=today_str)
        for r in rows
    ]
    status_norm = (status or "all").strip().lower()
    if status_norm == "active":
        return [t for t in items if not t["isArchived"]]
    if status_norm == "archived":
        return [t for t in items if t["isArchived"]]
    return items


def find_overlapping_themes(
    conn: sqlite3.Connection,
    start_date: str,
    end_date: str,
    apply_all_rooms: bool,
    room_ids: list[str],
    today_str: str,
    exclude_theme_id: int | None = None,
) -> list[dict]:
    existing = list_themes_with_rooms(conn, today_str=today_str, status="active")
    room_set = set(room_ids)
    overlaps = []
    for t in existing:
        if exclude_theme_id is not None and t["id"] == exclude_theme_id:
            continue
        if not date_ranges_overlap(start_date, end_date, t["startDate"], t["endDate"]):
            continue
        if apply_all_rooms or t["applyAllRooms"]:
            shared = ["All Rooms"]
        else:
            shared = sorted(room_set & set(t["roomIds"]))
            if not shared:
                continue
        overlaps.append(
            {
                "id": t["id"],
                "name": t["name"],
                "startDate": t["startDate"],
                "endDate": t["endDate"],
                "sharedRooms": shared,
            }
        )
    return overlaps


def cleanup_unused_theme_image(conn: sqlite3.Connection, assets_dir: Path, filename: str | None) -> bool:
    if not filename or not ASSET_FILENAME_RE.match(filename):
        return False
    ref_themes = conn.execute(
        "SELECT COUNT(*) FROM themes WHERE bg_image_filename = ?",
        (filename,),
    ).fetchone()[0]
    ref_assets = conn.execute(
        "SELECT COUNT(*) FROM theme_assets WHERE filename = ?",
        (filename,),
    ).fetchone()[0]
    if (ref_themes + ref_assets) > 0:
        return False
    target = Path(assets_dir) / filename
    try:
        if target.exists():
            target.unlink()
            return True
    except OSError:
        pass
    return False
