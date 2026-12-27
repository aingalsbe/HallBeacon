# Changelog

All notable releases of **HallBeacon** are documented in this file.
Every tagged release includes a link to its corresponding GitHub Release page.

---

## [Unreleased] — Phase 1 security hardening, owner/billing RBAC, and tenant plan room caps

### Overview
Prepares HallBeacon for App Store review and later commercial billing without integrating Stripe yet. This change hardens tenant sessions and container data permissions, write-protects the public `demo` organization, reserves system slugs, migrates `super_admin` accounts to `owner`, adds an optional Billing Contact, and stores plan/room-cap fields on the tenant registry. Room-cap checks run on every room-mutation path. A 30-day grace evaluator is in place for Phase 2. This entry is unreleased: it is not a tagged `vX.Y.Z` release, and `BUILD_ID` is unchanged.

### Highlights
- **Password-reset tenant session:** Completing a recovery link now stores `tenant_slug` on the session so `/api/t/<org>/...` requests stay signed in.
- **Least-privilege data permissions:** `docker_entrypoint.py` owns `/app/data` as `appuser` with directory mode `0750` and file mode `0640`. Host-side root SQLite backups can still read those files.
- **Demo write protection:** `/d/demo/<room>`, `/a/demo`, and `/api/t/demo/state` stay available. Persistent admin mutations on `billing_status = 'demo'` return `403` with `The public demo organization is read-only.`, including password change and recovery-link completion so the shared App Review login cannot be rotated. CLI and direct database setup still work.
- **Reserved slugs:** New tenant creation rejects `demo`, `lbc`, `billing`, `stripe`, `signup`, `login`, `logout`, `pricing`, `support`, `www`, `app`, `status`, `webhook`, `webhooks`, `account`, `accounts`, `org`, and `orgs`. Existing `demo` and `lbc` tenants still resolve on `/a/`, `/d/`, and `/api/t/` routes.
- **Owner and Billing Contact roles:** Existing `super_admin` users migrate to `owner`. Owners manage users and billing and can designate a Billing Contact. Admins manage rooms, schedules, notices, and devices. `GET /api/t/<org>/billing` is limited to owners and billing contacts.
- **Registry plan schema:** Idempotent `tenants` columns cover `plan_tier`, `max_rooms`, `billing_status`, `billing_method`, `po_number`, `billing_email`, trial/grace/period timestamps, and Stripe customer/subscription IDs. `lbc` migrates to `comped`; `demo` migrates to `demo`. The CLI can view and update plan, cap, status, method, and PO number.
- **Room caps and downgrade gate:** Non-null `max_rooms` is enforced on room create, Excel replace/merge import, snapshot rollback, schedule replace, and CLI `--import-db`. Over-cap operations return `ROOM_LIMIT_EXCEEDED` without partial writes. `can_change_plan` requires an org to trim rooms before a downgrade.
- **Grace-period foundation:** Days 1–14 warn and keep writes/displays live; days 15–30 make admin read-only while displays stay live; day 30+ suspends displays. `comped`, `demo`, and ACH processing tenants are exempt.

### Upgrade Notes
- Deploying this change migrates `hallbeacon.db` and every `data/tenants/*.db` file automatically. Existing rooms, classes, themes, and accounts are preserved. `super_admin` rows become `owner`.

---

## [Unreleased] — Date-specific schedule exceptions and auto-expiring room notices

### Overview
Adds two first-class admin features that leave the recurring weekly schedule untouched: date-specific closures and special-room schedules, plus temporary door notices that hide themselves after a chosen expiration. Existing tenant databases migrate in place on boot. This entry is unreleased: it is not a tagged `vX.Y.Z` release, and `BUILD_ID` is unchanged.

### Highlights
- **Date-specific schedule exceptions:** Admins can mark the organization or one room Closed / Cancelled for a local `YYYY-MM-DD` date, or replace one room’s classes that day with a special schedule. Weekly rows are never edited and return automatically the next local calendar day.
- **Resolution precedence:** A room-specific exception wins for that room; otherwise an organization-wide closure applies; otherwise the weekly schedule is unchanged. A room can still host a special event on a campus-wide closed day.
- **Auto-expiring room notices:** High-contrast door-sign banners can target every room or one room, with End of today, End of tomorrow, or a custom local date/time. Expired notices disappear on the kiosk without a page reload.
- **Admin, display, and tenancy:** `/a/<org>` gains a Special Dates & Notices panel. `/api/state` includes exceptions and notices so the existing 15-second poll picks up creates, edits, deletes, and expirations. Admin writes keep the existing login, CSRF, and per-tenant SQLite isolation. Schema version 9 migrations are idempotent for registry and tenant databases.
- **Cleanup and validation:** Deleting an age group reassigns special-schedule slots or returns `409 REASSIGN_REQUIRED`. Excel replace import and snapshot rollback prune room closures and notices for rooms that no longer exist. Notice “End of today” expires at 23:59:59 local time, past `expiresAt` values are rejected, and over-long labels or messages return a 400 instead of being truncated.

### Upgrade Notes
- Deploying this change migrates `hallbeacon.db` and every `data/tenants/*.db` file automatically. Existing rooms, classes, themes, and accounts are preserved.

---

## [Unreleased] — hallbeaconsigns.com site, iPad App Store prep, and docs cleanup

### Overview
Prepares HallBeacon for public free App Store distribution as an **iPad-only** app and adds the static marketing, support, privacy, and terms website for `https://hallbeaconsigns.com`. `hallbeacon.app` continues to serve the multi-tenant app. TestFlight build 8 (`ios-v1.0.0-b8`) is verified. This entry is unreleased: it is not a tagged `vX.Y.Z` release, and `BUILD_ID` is unchanged.

### Marketing site (`hallbeaconsigns.com`)
- **Static site in `site/`:** Self-contained pages for `/`, `/support`, `/privacy`, and `/terms`, published as HipFog LLC with email-only contact `support@hallbeaconsigns.com`. Clean URLs match Nginx `try_files $uri $uri.html $uri/ =404;`.
- **Homepage refresh:** Real Demo-org iPad door-sign captures, a live demo CTA, a 3-step How it works flow, and a Get Started onboarding section. `/support`, `/privacy`, `/terms`, and the App Store Coming Soon status stay in place.
- **Hostname split on `hallbeacon-prod-1`:** Documented Nginx configuration serves `site/` for `hallbeaconsigns.com` while `hallbeacon.app` keeps proxying the Flask app, including `/d/`, `/a/`, `/pair`, and `/api/`. Daily SQLite backups on that droplet upload to Cloudflare R2.

### iPad App Store prep
- **iPad-only App Store binary:** `apple/HallBeacon/project.yml` sets `TARGETED_DEVICE_FAMILY: "2"` so the app targets iPad only and does not require iPhone screenshots.
- **Setup Privacy Policy link:** The HallBeacon Setup screen links to `https://hallbeaconsigns.com/privacy` (App Store Review Guideline 5.1.1(i)). Existing native features remain: `ITSAppUsesNonExemptEncryption: false`, `PrivacyInfo.xcprivacy` (Data Not Collected), camera use for QR pairing, Keychain admin PIN, hidden corner unlock, screen keep-awake, MDM `com.apple.configuration.managed`, and Try Demo.
- **TestFlight:** Signed uploads run from annotated `ios-v*` tags through `.github/workflows/ios-testflight.yml`. Build 8 (`ios-v1.0.0-b8`) is verified on iPad.
- **App Store documentation:** `docs/apple-app-setup.md` records public free distribution, iPad-only screenshots, Marketing/Support/Privacy/Terms URLs, Guideline 4.2 review notes, Try Demo plus the `demo` organization, LBC ABM/MDM deployment steps, and the current `ios-v*` TestFlight tag workflow.

### Documentation and CI cleanup
- Removed stale feature-branch triggers (`feat/hallbeacon-apple-app`, `feat/multi-tenant-saas`) from `.github/workflows/ios-build.yml`. Simulator compile checks still run on `main` and on pull requests that touch the iPad app.
- Updated `docs/project-plan.md` for the current HallBeacon hosts, `lbc` and `demo` tenants, TestFlight build 8, App Store / ABM next steps, the early January 2027 HipFog LLC Apple Developer migration, and the deferred legacy `lbcsigns.hipfog.com` migration on `hipfog-1`.

### Upgrade Notes
- After this change is deployed, add the `hallbeaconsigns.com` Nginx server block on `hallbeacon-prod-1` without altering the existing `hallbeacon.app` proxy.
- App Store Connect metadata should use Marketing `https://hallbeaconsigns.com`, Support `https://hallbeaconsigns.com/support`, Privacy `https://hallbeaconsigns.com/privacy`, and contact `support@hallbeaconsigns.com`.
- Upload later iPad builds by pushing the next annotated `ios-v*` tag so `.github/workflows/ios-testflight.yml` can archive and submit the build.

---

## [v1.2.0](https://github.com/aingalsbe/HallBeacon/releases/tag/v1.2.0) — HallBeacon Multi-Tenant SaaS & Rebrand
**GitHub Release:** https://github.com/aingalsbe/HallBeacon/releases/tag/v1.2.0  
**Tag:** `v1.2.0`  
**Date:** 2026-12-21

### Overview
Major release that turns the single-tenant LBC Classroom Signs app into **HallBeacon**, a multi-tenant SaaS door-sign platform served at `https://hallbeacon.app`. It adds slug-based tenant routing with per-tenant SQLite databases, a HallBeacon root landing page, and display pairing codes; renames the project, database default, fonts, mailer, Docker service, and docs from LBC Classroom Signs to HallBeacon; separates the HallBeacon header mark from each organization's door-display logo; fits door displays to 4:3 iPads with cache-busted assets; and updates the HallBeacon iPadOS app branding, privacy manifest, and Apple Business Manager / App Review documentation. The legacy single-tenant mode used by `https://lbcsigns.hipfog.com` is preserved (`MULTI_TENANT_ONLY=false`, the default).

### Highlights
- **Multi-Tenant SaaS Architecture:**
  - Added tenant routes `/a/<slug>` (organization admin), `/a/<slug>/admin`, and `/d/<slug>/<room>` (door display), backed by a tenant registry and **per-tenant SQLite databases** (`DATA_DIR/tenants/<slug>.db`) so each organization's rooms, classes, themes, and accounts are isolated.
  - Added `/api/tenants/<slug>` and tenant-scoped `/api/t/<slug>/...` APIs, plus an organization-not-found page for unknown slugs.
  - Added short-lived **display pairing codes**: `/pair`, `POST /api/pair`, and `POST /api/pairing-codes` for the iPad app.
  - Added a **HallBeacon CLI** for tenant management (create organizations, issue pairing codes).
  - Added `MULTI_TENANT_ONLY` (default `false`). When `true` (as on `hallbeacon.app`), `/` serves the HallBeacon entry page (`hallbeacon.html`) and unscoped legacy APIs (`/api/state`, `/api/rooms`, ...) return **404** instead of reading the seed database; `/api/health`, `/pair`, `/api/pair`, `/a/<slug>`, `/d/<slug>/<room>`, and tenant APIs keep working. When `false`, the legacy single-tenant root and unscoped APIs behave exactly as in `v1.1.0`.
- **Project Rename: LBC Classroom Signs → HallBeacon:**
  - GitHub repository renamed to `aingalsbe/HallBeacon`; README, `AGENTS.md`, docs, and changelog links updated (including droplet paths).
  - New installs default to `hallbeacon.db`. When `DB_PATH` is unset, an existing `hallbeacon.db` wins; otherwise an existing `lbcsigns.db` is selected **before** SQLite can create a file, so a new empty `hallbeacon.db` can never shadow the legacy database. Per-tenant DBs are unchanged.
  - Self-hosted **HB** font stacks replace the previous product font defaults (no external CDNs).
  - Default mail sender names (`EMAIL_FROM_NAME`, `SMTP_FROM_NAME`) and example `APP_BASE_URL` now use HallBeacon / `https://hallbeacon.app`.
  - Docker Compose service and container renamed `classroom-display` → `hallbeacon`, with `MULTI_TENANT_ONLY` passed through.
- **Header / Door Logo Separation:**
  - On tenant routes, the top-left header (`#headerLogo`, non-kiosk) always shows the **HallBeacon** mark beside the organization name.
  - The bottom-left door display logo (`#displayLogo`) always shows the **tenant organization's logo** (e.g., LBC for `lbc`), falling back to **HallBeacon** when a tenant has no logo. Theme previews follow the same door-display rule.
- **4:3 iPad Kiosk Fit & Asset Cache-Busting:**
  - Door displays lock to `100dvh` with tighter compact-height spacing so the bottom-left logo stays fully on screen on 4:3 iPads.
  - HTML shells are served `no-cache`, and `app.js` / `styles.css` are referenced with content-hash `?v=` URLs so kiosk reloads pick up new builds instead of a cached copy.
- **HallBeacon iPadOS App & Apple Documentation:**
  - App defaults to `https://hallbeacon.app` and supports tenant pairing by 6-digit code, QR (`/d/<org_slug>/<room_id>`, `/pair?code=...`, bare code, or JSON), and MDM `orgSlug` + `roomId`; legacy single-tenant servers remain supported.
  - Updated HallBeacon AppIcon (lighthouse, Option 1) and HipFog-branded SVG/PNG wordmarks, and added `PrivacyInfo.xcprivacy` (UserDefaults `CA92.1`, no tracking).
  - Refreshed `README.md`, `docs/requirements.md`, `docs/project-plan.md`, `docs/setup-and-deployment.md`, and `docs/release-runbook.md` for HallBeacon `v1.2.0`: HallBeacon product name, `https://hallbeacon.app` multi-tenant URLs, `hallbeacon.db`, the HallBeacon header / tenant door-logo split, and the `hallbeacon-prod-1` production layout, while keeping explicit legacy `lbcsigns.hipfog.com` compatibility notes.
  - Updated the MDM `AppConfigSpec.xml` descriptions and `docs/apple-app-setup.md` with HallBeacon pairing, Apple Business Manager / MDM configuration guidance (do not put expiring pairing codes in MDM), and paste-ready Apple App Review notes. iOS build workflow now also runs on `feat/multi-tenant-saas`.

### Upgrade Notes
- `MULTI_TENANT_ONLY` defaults to `false`, so existing single-tenant deployments (e.g., `lbcsigns.hipfog.com`) keep their current behavior without changes.
- Multi-tenant hosts should set `MULTI_TENANT_ONLY=true` and pin `DB_PATH` explicitly (e.g., `/app/data/hallbeacon.db`) in `.env`.
- Because the Compose service/container name changed to `hallbeacon`, any reverse proxy or scripts that reference `classroom-display` must be updated, and old local containers recreated with `docker compose up -d --build`.
- `BUILD_ID` is bumped to `v1.2.0`; deployed wall iPads reload on their next poll when `buildId` changes.

---

## [v1.1.0](https://github.com/aingalsbe/HallBeacon/releases/tag/v1.1.0) — Room Themes, Overnight Mode, Unoccupied Rooms, Class Dates & Account Recovery
**GitHub Release:** https://github.com/aingalsbe/HallBeacon/releases/tag/v1.1.0  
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

## [v1.0.1](https://github.com/aingalsbe/HallBeacon/releases/tag/v1.0.1) — Full-Bleed Responsive Kiosk Display
**GitHub Release:** https://github.com/aingalsbe/HallBeacon/releases/tag/v1.0.1  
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

## [v1.0.0](https://github.com/aingalsbe/HallBeacon/releases/tag/v1.0.0) — Production Release
**GitHub Release:** https://github.com/aingalsbe/HallBeacon/releases/tag/v1.0.0  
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

## [v0.1-poc](https://github.com/aingalsbe/HallBeacon/releases/tag/v0.1-poc) — Proof of Concept Baseline
**Tag:** `v0.1-poc`
- Initial working single-file Flask + `schedule.json` + browser SheetJS classroom signage prototype deployed to `https://lbcsigns.hipfog.com`.
