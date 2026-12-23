# HallBeacon

A production-ready, Dockerized, multi-tenant digital signage web app by HipFog. The **Lenexa Baptist Church** organization (`lbc`) turns weekly `.xlsx` / `.csv` schedules into live, color-coded classroom door signs for 30+ wall-mounted iPads. The same codebase serves additional organizations when multi-tenant mode is on.

- **HallBeacon (multi-tenant):** `https://hallbeacon.app` with `MULTI_TENANT_ONLY=true` — `/` is the HallBeacon entry page, displays live at `/d/<org_slug>/<room_id>`, and admin lives at `/a/<org_slug>`
- **Marketing & support site:** `https://hallbeaconsigns.com` is the static HallBeacon site in [`site/`](site/) — `/`, `/support`, `/privacy`, and `/terms`. Public contact is `support@hallbeaconsigns.com`.
- **Legacy single-tenant (LBC):** `https://lbcsigns.hipfog.com` with `MULTI_TENANT_ONLY=false` (the default)
- **iPad Kiosk URL Pattern (legacy):** `https://lbcsigns.hipfog.com/?room=<ROOM_ID>&kiosk=1` (e.g. `/?room=WC%20101&kiosk=1`)
- **iPad app:** HallBeacon (`apple/`) is **iPad-only** (`TARGETED_DEVICE_FAMILY: "2"`), defaults to `https://hallbeacon.app`, and pairs with a 6-digit code, a `/d/<org_slug>/<room_id>` link, or manual setup. The Setup screen links to the Privacy Policy at `https://hallbeaconsigns.com/privacy`. Simulator compile checks run from [`.github/workflows/ios-build.yml`](.github/workflows/ios-build.yml). Signed TestFlight uploads run from annotated `ios-v*` tags via [`.github/workflows/ios-testflight.yml`](.github/workflows/ios-testflight.yml). The latest verified TestFlight build is `ios-v1.0.0-b8`. See [Apple app setup](docs/apple-app-setup.md).
- **Project Documentation:**
  - [Changelog](CHANGELOG.md)
  - [Requirements](docs/requirements.md)
  - [Project Plan & Rollout Checklist](docs/project-plan.md)
  - [Setup & Deployment Guide (WSL, GitHub, DigitalOcean, Nginx, Backups)](docs/setup-and-deployment.md)
  - [Apple iPad App Setup](docs/apple-app-setup.md)

## Key Capabilities (v1.2.0)
- **Resilient Full-Bleed iPad Door Display (`/`):**
  - Public read-only view supporting **Dark (default)** and **Light (`#FAF8F4` warm off-white)** themes toggleable in Admin; `?kiosk=1` renders an edge-to-edge full-bleed responsive layout (`100dvh` × `100%` width with fluid `vmin` scaling and `viewport-fit=cover` safe areas, including 4:3 iPads) with no Exit Kiosk overlay.
  - **Logos:** on tenant routes the top-left header (non-kiosk) always shows the **HallBeacon** logo beside the organization name, while the bottom-left door display logo always shows the **organization's own logo** (e.g., LBC for `lbc`), falling back to HallBeacon when an organization has no logo.
  - Per-class age-group color resolution (multi-age rooms like `WC 101`, `224`, `230`, `232-234` automatically switch banner colors throughout Sunday morning) with optional manual room overrides.
  - Live progress bar (`"XX min left"` / `"Ending soon"`), 30-minute `"Up Next · Starts in X min"` countdown, server-synced `America/Chicago` clock, `ETag` (`304 Not Modified`) polling every 15s, **`localStorage` offline fallback** during Wi-Fi drops, and 100% self-hosted CSS/JS assets (zero external runtime CDNs).
- **Hardened Server-Side `.xlsx` & `.csv` Uploader (`🔒 Admin`):**
  - Server-side `openpyxl` + stdlib `csv` intake with 5 MB size cap, ZIP-bomb & magic-byte checks, strict row-numbered error/warning validation, and a **two-step Preview & Diff -> Confirm Publish** workflow.
  - Supports **Replace** vs. **Merge** modes, preserving live Door Notices, Room Color Overrides, and Admin-edited classes by default, plus **one-click Rollback** (automatic pre-import snapshots of last 10 publishes) and formula-injection-safe `.xlsx` export & live template download.
- **4-Tab Admin Control Panel (`🔒 Admin`):**
  - **Rooms:** Create/rename/delete rooms (even with 0 classes), live Door Notices, Clear All Door Notices, Room Color Overrides, and direct iPad kiosk links.
  - **Classes:** Create/edit/cancel/delete classes, assign rooms or leave unassigned, and atomic **Move / Swap Room** with overlap checking and 8-second Undo.
  - **Age Groups & Colors:** Full DB-backed CRUD with curated WCAG AA swatches + custom `#RRGGBB` hex color picker, live WCAG contrast checker & mini door-sign preview, drag/button ordering, Excel import aliases, and safe atomic reassignment on delete.
  - **Settings, Staff & Activity:** Named multi-admin accounts (`super_admin` / `admin`) with Werkzeug `scrypt` password hashes, immediate session revocation, SQLite-backed rate limiting, CSRF protection, strict `script-src 'self'` CSP, and full per-user Audit Log.
- **Multi-Tenant SaaS (`v1.2.0`):** Organization routes `/a/<slug>` and `/d/<slug>/<room_id>` backed by a tenant registry (`hallbeacon.db`) and **per-tenant SQLite databases** (`data/tenants/<slug>.db`), short-lived 6-digit display pairing codes (`/pair`), and a HallBeacon CLI for tenant management. With `MULTI_TENANT_ONLY=true`, unscoped legacy APIs return 404 instead of reading the registry database.
- **SQLite WAL Persistence:** New installs use `hallbeacon.db` (an existing legacy `lbcsigns.db` is reused when `DB_PATH` is unset). Replaces JSON file writes with multi-worker-safe ACID transactions (`journal_mode=WAL`, `busy_timeout=5000`, `BEGIN IMMEDIATE`) and automatic first-boot migration from `data/schedule.json`.
- **Public site & App Store prep:** [`site/`](site/) is a self-contained static website for `hallbeaconsigns.com` (marketing, support, privacy, and terms). On `hallbeacon-prod-1`, Nginx splits hostnames so `hallbeaconsigns.com` serves `site/` while `hallbeacon.app` continues to proxy the HallBeacon app, including `/d/`, `/a/`, `/pair`, and `/api/`. Daily SQLite backups on that droplet upload to Cloudflare R2. Production tenants are `lbc` and `demo`. The iPad app is prepared for public free App Store distribution as an iPad-only binary, with support at `support@hallbeaconsigns.com`. TestFlight build 8 (`ios-v1.0.0-b8`) is verified; App Store review and Apple Business Manager deployment are next.

## Local Quickstart (Docker)
```bash
# 1. Create your .env file from the template (never commit .env)
cp .env.example .env
# Edit .env to set SESSION_SECRET and INITIAL_ADMIN_PASSWORD (or INITIAL_ADMIN_PASSWORD_HASH)

# 2. Start the container (runs as non-root appuser with /api/health check)
docker compose up -d --build
```
Open `http://localhost:8080` (sign in with username `admin` and your configured password) and verify `http://localhost:8080/api/health`.

Leave `MULTI_TENANT_ONLY` unset or `false` for this single-tenant checkout. Set `MULTI_TENANT_ONLY=true` only on the HallBeacon deployment (`https://hallbeacon.app`), where `/` is the entry page and organization routes are `/a/<slug>` and `/d/<slug>/<room_id>`. Turning the flag on does not delete an existing `lbcsigns.db`; it stops `/` and unscoped APIs from reading it.

## Running Automated Tests
```bash
pip install -r requirements-dev.txt
pytest -v
```
