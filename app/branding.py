import hashlib
from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parent.parent
INDEX_PATH = ROOT_DIR / "public" / "index.html"

# Longer needles first so partial church strings are not left behind.
TENANT_HTML_REPLACEMENTS = (
    (
        '<html lang="en">',
        '<html lang="en" data-brand="hallbeacon">',
    ),
    (
        '<meta name="apple-mobile-web-app-title" content="LBC Signs" />',
        '<meta name="apple-mobile-web-app-title" content="HallBeacon" />',
    ),
    (
        "<title>Classroom Door Display</title>",
        "<title>HallBeacon</title>",
    ),
    (
        '<link rel="manifest" href="/manifest.webmanifest" />',
        '<link rel="manifest" href="/manifest.hallbeacon.webmanifest" />',
    ),
    (
        '<link rel="apple-touch-icon" href="/assets/LBC-logo.png" />',
        '<link rel="apple-touch-icon" href="/assets/hallbeacon-touch.png" />',
    ),
    (
        'title="Lenexa Baptist Church — Classroom Door Display"',
        'title="HallBeacon"',
    ),
    (
        'src="/assets/LBC-logo-white.png"',
        'src="/assets/hallbeacon-mark-on-dark.svg"',
    ),
    (
        'alt="Lenexa Baptist Church"',
        'alt="HallBeacon"',
    ),
    (
        'alt="LBC"',
        'alt="HallBeacon"',
    ),
    (
        "Replace LBC church logo with Event Logo when an Event Logo graphic is uploaded",
        "Replace organization logo with Event Logo when an Event Logo graphic is uploaded",
    ),
    (
        "Show LBC Church Logo (app header &amp; door displays)",
        "Show Organization Logo on door displays",
    ),
    (
        ">Church Timezone<",
        ">Timezone<",
    ),
    (
        "America/Chicago (Central — Lenexa, KS)",
        "America/Chicago (Central)",
    ),
)


def neutralize_tenant_html(html: str) -> str:
    """Swap hardcoded single-tenant LBC chrome for HallBeacon defaults.

    The on-disk index.html stays LBC-branded so lbcsigns.hipfog.com is unchanged.
    Tenant and multi-tenant pages receive this neutralized copy.
    """
    updated = html
    for old, new in TENANT_HTML_REPLACEMENTS:
        if old not in updated:
            raise ValueError(f"Tenant branding replacement target missing from index.html: {old}")
        updated = updated.replace(old, new)
    return updated


def _file_token(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:12]


def apply_frontend_cache_bust(html: str) -> str:
    """Append a content hash so iPad kiosks cannot keep a stale app.js/styles.css.

    A proxy that ignores Cache-Control and stores /assets/app.js for hours still
    misses after a deploy, because the HTML URL changes with the file bytes.
    """
    replacements = (
        ('src="/assets/app.js"', "app.js"),
        ('href="/assets/styles.css"', "styles.css"),
    )
    updated = html
    for needle, filename in replacements:
        if needle not in updated:
            raise ValueError(f"Cache-bust target missing from index.html: {needle}")
        token = _file_token(ROOT_DIR / "public" / "assets" / filename)
        updated = updated.replace(needle, f'{needle[:-1]}?v={token}"', 1)
    return updated


def legacy_index_html() -> str:
    return apply_frontend_cache_bust(INDEX_PATH.read_text(encoding="utf-8"))


def tenant_index_html() -> str:
    raw = INDEX_PATH.read_text(encoding="utf-8")
    html = neutralize_tenant_html(raw)
    leaked = []
    for needle in (
        "LBC-logo",
        "LBC Signs",
        "Lenexa",
        "Show LBC",
        "LBC church",
    ):
        if needle in html:
            leaked.append(needle)
    if leaked:
        raise ValueError("Tenant shell still contains single-tenant branding: " + ", ".join(leaked))
    return apply_frontend_cache_bust(html)
