# Changelog

All notable releases of **LBC Classroom Signs** are documented in this file.
Every tagged release includes a link to its corresponding GitHub Release page.

---

## [v1.1.0](https://github.com/aingalsbe/LBCClassroomSigns/releases/tag/v1.1.0) — Room Themes, Overnight Mode, Unoccupied Rooms, Class Dates & Account Recovery
**GitHub Release:** https://github.com/aingalsbe/LBCClassroomSigns/releases/tag/v1.1.0  
**Tag:** `v1.1.0`  
**Date:** 2026-12-10

### Overview
Feature release adding date-bounded **Room Themes** (with multi-graphic uploads and Gemini AI / Pillow theme generation), scheduled **Overnight Screen Mode**, an **Unoccupied Rooms** display state with bulk admin controls, **Class Start/End Dates & Archiving**, **Single-Use Account Recovery Links** (with Resend HTTP API and SMTP delivery), **LBC branding refinements**, and cleaner Admin Panel ergonomics.

### Highlights
- **Class Start & Stop Dates, Continuous Mode & Archiving:**
  - Added `start_date`, `end_date`, and `archived` columns (SQLite schema `v3`) with defaults of **today** (church timezone) for Start Date and **6 months out, snapped on or after to the class's scheduled Day** for End Date, plus a **Continuous** option that removes the end-date restriction.
  - Kiosks and Door Displays automatically hide classes before their Start Date, after their End Date, or when archived; classes past their End Date automatically move to Archived.
  - Added manual **Archive** (defaulting End Date to today if not entered, immediately hiding from active lists and kiosks) and **Restore / Unarchive** workflows, Active/Archived class list tabs, and date-aware overlap detection.
- **Spreadsheet Import, Export & Template Dates:**
  - Added `StartDate`, `EndDate` (including `"Continuous"`), `Continuous`, and `Archived` support to `.xlsx`/`.csv` import preview/commit/rollback, dynamic template download, and live schedule export (with an `Archived Classes` worksheet).
- **Staff Account Management, Single-Use Recovery Links & Resend / SMTP Email:**
  - Eliminated browser autofill and accidental password-manager overwrite prompts on the Add Staff Account form (using non-password text input with a one-click strong passphrase **Gen** button and copyable credentials handoff).
  - Added optional staff email storage (`users.email`), outgoing email delivery via the **Resend HTTP API** (`RESEND_API_KEY`, `EMAIL_FROM`, `EMAIL_FROM_NAME`, `APP_BASE_URL`) with standard **SMTP** fallback (`SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM_EMAIL`), and a live email readiness indicator for Super Admins (`Email: Resend Ready` / `Email: SMTP Ready`).
  - Added **Super-Admin-only** lockout visibility, one-click **Unlock**, and **Single-Use Expiring Recovery Links** (`/?reset=<token>`, 60-minute TTL, SHA-256 hashed in SQLite) that unlock the account, invalidate stale sessions, email the link (with one-click copy fallback), and take the user directly to a dedicated **"Set Your New Password"** screen.
  - Enforced `must_change_password` server-side (`403 PASSWORD_CHANGE_REQUIRED`) and across page reloads, and added immediate session invalidation (`users.session_version`) on password changes, recovery links, and role/status updates.
- **Date-Bounded Room Themes, Multi-Graphic Labeled Uploads & Image-to-Theme Builder:**
  - Added `themes`, `theme_rooms`, and `theme_assets` tables (SQLite schema `v5`–`v6`) supporting temporary room look-and-feel packages (e.g., VBS week, Christmas, Easter, Youth Camp) with Start/Stop dates, multi-room selection or campus-wide **All Rooms**, optional **Custom Badge Text**, and optional Age Group banner override.
  - Added multi-graphic labeled uploads (up to 10 PNG/JPG/WebP graphics per theme with RGBA transparency preservation) across relevant default slots — **Background**, **Event Logo** (with optional **Replace Church Logo** toggle), **Banner Header Art**, **Corner Accent**, and **Custom Graphic** — plus an interactive **Visual Placement Guide** in the Theme Builder showing exactly where each graphic appears on the door screen.
  - Added hardened artwork upload & extraction (`POST /api/themes/upload-image`, `POST /api/themes/extract-package`, EXIF-stripped & optimized to WebP inside persistent `DATA_DIR/theme_assets/`) that automatically generates an editable **Theme Package** from a single graphic or all uploaded graphics combined (colors, WCAG-checked banner contrast, frosted card surface, overlay dimming, extracted swatches, and mood-matched curated fonts) using the **Gemini Interactions API (`gemini-4-hydrogen`)** when `GEMINI_API_KEY` is configured, with seamless local **Pillow** fallback when unconfigured.
  - Bundled 5 curated offline `.woff2` display fonts (`Fredoka`, `Oswald`, `Montserrat`, `Merriweather`, `Caveat`) plus Clean Sans locally in `public/assets/fonts/` (zero external CDNs).
  - Organized **Room Themes** with **Active & Scheduled Themes** at the top, **Theme Builder & Live Preview** in the middle, and **Archived Themes** at the bottom, complete with quick starter presets, automatic archiving after End Date, manual Archive/Restore with Undo, and Clone.
- **Overnight Screen Mode & Admin Override:**
  - Added per-day-of-week **Overnight Screen Schedule** (`Sunday`–`Saturday`, no calendar dates, supporting different schedules per day and automatic midnight wrap-around such as Friday `9:00 PM → 9:00 AM` Saturday) inside **Admin Panel → Settings, Staff & Activity** directly below **Door Display Appearance & Timezone**.
  - During active Overnight blackout hours, every wall-mounted kiosk (`?kiosk=1`) automatically switches to a pure solid black screen (`#000000`) with matching `<meta name="theme-color" content="#000000">` while silently continuing background clock ticks and 15-second ETag sync; the desktop Door Display simulator remains viewable with an **Overnight Blackout** status badge.
  - Added immediate **Admin Override** controls (**Wake All Screens Now**, **Blank All Screens Now**, **Resume Schedule**, with optional 2h / 4h / 8h / Until Cleared duration) backed by `PATCH /api/settings/overnight` and `POST /api/settings/overnight/override` with audit logging.
- **Unoccupied Rooms Display & Bulk Admin Controls:**
  - Upgraded the empty/unoccupied classroom display from generic text (*"No Class Scheduled Right Now"*) to a clean built-in open-door vector graphic + bold **Unoccupied** heading (`Unoccupied` status indicator in the top banner) that adapts seamlessly to Dark, Light, and active Room Themes (VBS, Christmas, Easter, etc.) while keeping the **Up Next** banner visible below.
  - Added `rooms.force_unoccupied` (SQLite schema `v7`, preserved across spreadsheet imports and rollbacks) and `POST /api/rooms/unoccupied` so admins can toggle **individual rooms**, **selected rooms**, or **all rooms** into or out of the Unoccupied state in one click from **Admin Panel → Rooms** (with Undo and audit logging).
- **LBC Branding & Admin Panel Layout Polish:**
  - Replaced the upper-left admin/default header logo with the trimmed negative-white horizontal LBC logo (`LBC-logo-white.png`, removing the white pill background) sized responsively across phone, iPad, and desktop screens, and added it to the lower-left of Door Display and Kiosk (`?kiosk=1`) screens (automatically switching to `LBC-logo.png` on light canvases).
  - Clearly distinguished **Setup · Add New** panels from **Existing** room/class lists on the Rooms and Classes tabs, and defaulted collapsible list panels under **Settings, Staff & Activity** (**Overnight Screen Mode**, **Staff Admin Accounts**, **Recent Activity**) to collapsed with quick Expand/Collapse headers.

### Upgrade Notes
- Automatic, idempotent SQLite schema migration (`v2` → `v7`) runs on startup; existing classes remain active/continuous until dates or archive status are set, existing rooms default to normal scheduled occupancy, and any legacy single-background themes automatically migrate into `theme_assets`.
- Rebuild and restart the container (`docker compose up -d --build`); deployed wall iPads will automatically reload on their next 15-second poll when `buildId` transitions to `v1.1.0`.
- Configure optional **Resend HTTP API** (`RESEND_API_KEY`, `EMAIL_FROM`, `EMAIL_FROM_NAME`, `APP_BASE_URL`) or fallback `SMTP_*` environment variables (see `.env.example`) to enable automatic recovery emails; without email configured, Super Admins can still generate and copy one-time recovery links manually.
- Configure optional `GEMINI_API_KEY` (and optional `GEMINI_THEME_MODEL`, default `gemini-4-hydrogen`) to use Gemini AI for image-to-theme extraction; otherwise extraction runs locally via Pillow with zero external calls.

---

## [v1.0.1](https://github.com/aingalsbe/LBCClassroomSigns/releases/tag/v1.0.1) — Full-Bleed Responsive Kiosk Display
**GitHub Release:** https://github.com/aingalsbe/LBCClassroomSigns/releases/tag/v1.0.1  
**Tag:** `v1.0.1`

### Overview
Patch release upgrading Classroom Door Kiosk Mode (`?kiosk=1`) to an edge-to-edge, hardware-agnostic full-bleed layout with fluid typography that adapts automatically to any tablet or wall display.

### Highlights
- **Edge-to-Edge Full-Bleed Kiosk Layout:** When `?kiosk=1` (or the simulator's **iPad Kiosk Mode**) is active, the door sign fills 100% of the display (`100dvh` × `100%` width) with no outer frame, border, or dead margins.
- **Hardware-Agnostic Fluid Scaling:** Uses `clamp(..., vmin, ...)` typography, flexible vertical distribution, compact-height (`<= 620px`) rules, and portrait-orientation layout tuning so displays scale proportionally across 8" tablets, **iPad (9th Gen) 1080×810**, iPad Pro, Android tablets, and 1080p/4K screens.
- **Safe-Area & Status Bar Blending:** Adds `viewport-fit=cover`, `env(safe-area-inset-*)` padding, and dynamic `<meta name="theme-color">` matching the active Age Group banner color in kiosk mode.
- **Clean Wall Signage:** Automatically hides the floating **Exit Kiosk** button when opened via `?kiosk=1` (preventing visual clutter or overlap on wall-mounted iPads; `Esc` still exits on desktop browsers, and the simulator's **iPad Kiosk Mode** button keeps a centered **Exit Kiosk** control).
- **Zero-Flicker Startup:** Applies kiosk layout immediately on initial load before state hydration so wall iPads never flash the admin navigation bar.

### Upgrade Notes
- No database or `.env` changes required. Rebuild and restart the container; wall iPads will automatically reload on their next 15-second poll when `buildId` transitions to `v1.0.1`.

---

## [v1.0.0](https://github.com/aingalsbe/LBCClassroomSigns/releases/tag/v1.0.0) — Production Release
**GitHub Release:** https://github.com/aingalsbe/LBCClassroomSigns/releases/tag/v1.0.0  
**Tag:** `v1.0.0`

### Overview
First production release of **LBC Classroom Signs**, upgrading the `v0.1-poc` prototype into a resilient, multi-admin, church-ready classroom signage platform with zero runtime CDN dependencies.

### Highlights

#### 1. SQLite WAL Backend & Concurrency
- Replaced flat `schedule.json` writes with an ACID **SQLite (WAL mode)** database supporting concurrent admin edits and simultaneous iPad kiosk polling.
- Automatic, idempotent migration from legacy `schedule.json` on first boot (archived as `schedule.json.migrated.bak`).
- Granular REST APIs with `ETag` / `304 Not Modified` polling, optimistic concurrency conflict detection (`409`), schedule overlap detection, and 8-second Undo on edits.

#### 2. Multi-Admin Security & Audit Logging
- Named multi-admin accounts (`super_admin` and `admin`) with Werkzeug `scrypt` password hashes and CLI recovery tools (`python -m app.cli`).
- Production fail-fast secret checks, `ProxyFix` / Cloudflare real-IP support, SQLite-backed login rate limiting (`429` + `Retry-After`), CSRF token enforcement, and 8-hour sliding secure cookies.
- Full pure-DOM frontend rendering (zero `.innerHTML`), strict Content Security Policy (`script-src 'self'`), and a live per-user **Recent Activity** audit log.

#### 3. Server-Side Excel & CSV Upload Pipeline
- Removed client-side SheetJS CDN in favor of hardened server-side `.xlsx` and `.csv` parsing (`openpyxl`) with 5 MB file caps, ZIP-bomb guards, and magic-byte validation.
- Two-step **Preview -> Commit** workflow with row-numbered error/warning reporting, Replace/Merge modes, and options to preserve live notices, overrides, and admin-created classes.
- One-click **Import History & Rollback** (last 10 snapshots), live `.xlsx` schedule export, and dynamically generated Excel template download.

#### 4. Dynamic Age Groups & Redesigned Admin UX
- Full Age Group management (create, edit, reorder, and safe atomic reassignment on delete) with a WCAG AA (`>= 4.5:1`) color palette, custom hex picker, and live contrast badge.
- Redesigned 4-tab Admin Panel (**Live Schedule & Rooms**, **Age Groups & Colors**, **Tools & Bulk Actions**, **Settings, Staff & Activity**).
- One-click **Clear All Room Notices**, **Swap / Move Classes**, and a live **Dark / Light** Door Display theme toggle.

#### 5. Kiosk Resilience, Branding & Operations
- Self-hosted compiled Tailwind CSS and modular JS (`/assets/styles.css`, `/assets/app.js`) with zero external runtime dependencies.
- LBC church logo added to the main app header (automatically hidden on wall-mounted door kiosks).
- iPad Home Screen PWA manifest, `localStorage` offline fallback, server-synced `America/Chicago` clock, live In-Session progress bar & 30-minute Up Next countdown, and automatic `buildId` reload detection.
- Hardened non-root Docker container with privilege-dropping `/app/data` entrypoint and built-in Docker `HEALTHCHECK` on `/api/health`.

### Upgrade Notes (from `v0.1-poc`)
- Mount `./data:/app/data` in the production Compose file so `lbcsigns.db` persists across rebuilds.
- Configure `APP_ENV=production`, a 64-char `SESSION_SECRET`, `INITIAL_ADMIN_USERNAME`, and a single-quoted `INITIAL_ADMIN_PASSWORD_HASH='scrypt:...'` (generated via `python -m app.cli hash-password`) in `.env`.
- See [docs/setup-and-deployment.md](docs/setup-and-deployment.md) and [docs/release-runbook.md](docs/release-runbook.md) for deployment and backup instructions.

---

## [v0.1-poc](https://github.com/aingalsbe/LBCClassroomSigns/releases/tag/v0.1-poc) — Proof of Concept Baseline
**Tag:** `v0.1-poc`
- Initial working single-file Flask + `schedule.json` + browser SheetJS classroom signage prototype deployed to `https://lbcsigns.hipfog.com`.
