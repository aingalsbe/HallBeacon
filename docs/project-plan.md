# HallBeacon — Project Plan & Feature Roadmap

- **Current Production Release:** [`v1.2.0`](https://github.com/aingalsbe/HallBeacon/releases/tag/v1.2.0) — HallBeacon multi-tenant SaaS at `https://hallbeacon.app` (`MULTI_TENANT_ONLY=true`) on `hallbeacon-prod-1`.
- **Public site:** `https://hallbeaconsigns.com` is the static `site/` website (`/`, `/support`, `/privacy`, `/terms`). Nginx on `hallbeacon-prod-1` splits hostnames so this site does not replace `hallbeacon.app`. Public support is `support@hallbeaconsigns.com`.
- **Backups:** Daily SQLite backups on `hallbeacon-prod-1` upload to Cloudflare R2 (`hallbeacon-backups`).
- **Tenants:** Production organizations are `lbc` (Lenexa Baptist Church) and `demo` (App Review / pairing checks).
- **iPad app:** TestFlight build 8, annotated tag `ios-v1.0.0-b8`, is verified. The binary is iPad-only and links to `https://hallbeaconsigns.com/privacy` from Setup. Signed uploads use [`.github/workflows/ios-testflight.yml`](../.github/workflows/ios-testflight.yml). See [apple-app-setup.md](apple-app-setup.md).
- **Release History:** See [CHANGELOG.md](../CHANGELOG.md)
- **Archived `v1.0` Plan:** See [docs/archive/v1.0-production-readiness-plan.md](archive/v1.0-production-readiness-plan.md)
- **Deployment Checklist:** See [docs/release-runbook.md](release-runbook.md)

---

## 1. Current HallBeacon State

| Area | Status |
| :--- | :--- |
| Multi-tenant app | Live at `https://hallbeacon.app` on `hallbeacon-prod-1` |
| Marketing / support / privacy / terms | Static site `https://hallbeaconsigns.com` from `site/`, served by Nginx on `hallbeacon-prod-1` |
| Offsite backups | Cloudflare R2 bucket `hallbeacon-backups` |
| Organizations | `lbc` and `demo` |
| iPad TestFlight | `ios-v1.0.0-b8` verified |
| Legacy LBC host | `https://lbcsigns.hipfog.com` on `hipfog-1` stays on its previous single-tenant release until HallBeacon multi-tenant is fully signed off |

---

## 2. Next Steps

These items are the current operational sequence for App Store, ABM, the HipFog LLC Apple Developer migration, and the deferred legacy host.

1. **App Store submission:** Submit the verified iPad-only HallBeacon build for public free App Store review using the metadata and review notes in [apple-app-setup.md](apple-app-setup.md).
2. **Apple Business Manager / MDM:** After the app is a Public Free App Store listing, acquire HallBeacon in Apple Business Manager and deploy it to supervised LBC wall iPads with Managed App Configuration (`serverURL`, `orgSlug`, `roomId`, lock, and optional ASAM).
3. **HipFog LLC Apple Developer migration (early January 2027):** Transfer the app from the current Individual Apple Developer account to the HipFog LLC Organization account. HallBeacon uses only standard entitlements, so App Store Connect app transfer is supported.
4. **Deferred legacy migration:** Keep `https://lbcsigns.hipfog.com` on `hipfog-1` unchanged until HallBeacon multi-tenant is signed off. Then migrate remaining LBC iPads to `https://hallbeacon.app/d/lbc/<room_id>` (or the HallBeacon iPad app) and retire the legacy host.

---

## 3. Classroom Rollout Checklist (30+ iPads)
1. **Create Staff Accounts & Review Age Groups:** Sign in as `super_admin`, create individual staff `admin` accounts under **Settings, Staff & Activity**, and verify Age Group colors & import aliases under **Age Groups & Colors**.
2. **Upload & Verify Master Schedule:** In **Upload Excel / CSV**, upload the `.xlsx`/`.csv` schedule, inspect the Preview & Diff report (0 errors), and click **Publish Schedule**. Spot-check multi-age rooms (`WC 101`, `224`, `230`, `232-234`) in the Door Display simulator.
3. **Configure Each iPad:**
   - Join the church Wi-Fi (auto-join enabled, portal-free SSID).
   - Open `https://hallbeacon.app/d/<org_slug>/<room_id>?kiosk=1` in Safari (e.g., `https://hallbeacon.app/d/lbc/224?kiosk=1`), or use the HallBeacon iPad app (see [apple-app-setup.md](apple-app-setup.md)). The iPad app is iPad-only and includes a Setup Privacy Policy link to `https://hallbeaconsigns.com/privacy`. Legacy single-tenant iPads use `https://lbcsigns.hipfog.com/?room=<ID>&kiosk=1`.
   - Tap **Share -> Add to Home Screen** (opens full-screen via `manifest.webmanifest`).
   - Set **Settings -> Display & Brightness -> Auto-Lock: Never** (fixed brightness ~60–70%, wall power connected).
   - Enable **Settings -> Accessibility -> Guided Access** with a passcode to lock the iPad onto the door sign.

---

## 4. Shipped Releases

- **`v1.1.0`:** Room themes, overnight mode, unoccupied rooms, class dates, and account recovery. See [CHANGELOG.md](../CHANGELOG.md).
- **`v1.2.0`:** HallBeacon multi-tenant SaaS and rebrand, live at `https://hallbeacon.app`.

---

## 5. Post-`v1.2` Feature Roadmap

### Date-Specific Exceptions & Holiday Schedules (`feat/date-specific-exceptions`) — *future*
- Activate the pre-provisioned `classes.date` (`YYYY-MM-DD`) column with deterministic precedence: **Dated Admin Override > Uploaded Date Row > Recurring Weekly Template**.
- Support optional `Date` column and one-date cancellations/moves in `.xlsx`/`.csv` uploads, preview diff, exporter, and template.
- Admin **Special Dates & Holidays** panel (including one-click campus-wide holiday/snow-day cancellations) and **auto-expiring Room Notices** (`note_expires_at`).

### `v1.3.0` — 30+ iPad Fleet Ops, Burn-In Screensaver & Broadcast Alerts (`feat/kiosk-fleet-ops`)
- **Anti-Burn-In Idle Screensaver:** When no active or remaining classes are scheduled for the day (and no active notice/broadcast), display the organization logo above **"No Classes Scheduled"** smoothly drifting along a continuous randomized path around a dark screen to prevent OLED/LCD burn-in; wakes immediately when a class, notice, or broadcast activates.
- **Live Kiosk Fleet Health Dashboard:** Piggyback lightweight room check-ins on existing 15s polls to flag Online / Stale / Offline iPads and `buildId` versions before Sunday services.
- **Campus-Wide Broadcast / Alert Banner:** High-visibility Info/Warning/Emergency banner across all door iPads (and `/tv` screens) within 15s.
- **Time-Travel Schedule Simulator:** Preview any future date & time in Admin before Sunday morning.
- **Printable Room QR Setup Sheet** & **Service Worker True-Offline Boot** for full Wi-Fi outage resilience.

### `v1.4.0` — Hallway TV Overview (`/tv`) & Visitor Directory (`feat/hallway-tv-and-directory`)
- **1920x1080 Hallway TV Dashboard (`/tv`):** 4-column landscape overview grouped by Age Group with live progress bars, automatic 12-second pagination, organization door logo, Dark/Light theme, per-TV URL filters (`/tv?groups=...`, `/tv?rooms=...`), and shared anti-burn-in idle screensaver when no classes remain.
- **Mobile Visitor Directory (`/directory`):** QR-code-friendly "Find My Class" search by class title, teacher/leader, room, or age group.

### `v2.0+` — Future Backlog
- Planning Center Online (PCO) / ChMS read-only sync.
- Optional idle-room announcement slides.
