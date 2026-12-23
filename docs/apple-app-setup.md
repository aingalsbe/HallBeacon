# HallBeacon Apple (iPadOS) App — Setup & Deployment Guide

This guide walks through building, signing, and distributing **HallBeacon** (`com.hipfog.hallbeacon`) via **GitHub Actions** (no Mac required), testing via **TestFlight**, submitting for **Apple App Store Review**, and managing wall-mounted iPads with **Apple Business Manager (ABM) + MDM**.

The public marketing, support, privacy, and terms site lives in [`site/`](../site/) for `https://hallbeaconsigns.com` (`/`, `/support`, `/privacy`, `/terms`). Public support is `support@hallbeaconsigns.com`. On `hallbeacon-prod-1`, Nginx serves that static site by hostname while `hallbeacon.app` continues to serve the HallBeacon app.

---

## 1. Apple Developer & App Store Connect Setup

1. **Enroll in the Apple Developer Program** (\$99/year).
   - You can start with an **Individual** account for speed and transfer the app to a **HipFog LLC** Organization account later in App Store Connect (HallBeacon uses only standard entitlements, so app transfers are supported cleanly).
2. **Register the Bundle ID:**
   - Go to **Certificates, Identifiers & Profiles -> Identifiers -> +**.
   - Choose **App IDs -> App**.
   - Description: `HallBeacon`
   - Bundle ID (Explicit): `com.hipfog.hallbeacon`
3. **Create the App Record in App Store Connect:**
   - Go to **App Store Connect -> Apps -> + -> New App**.
   - Platforms: **iOS** (iPad-only binary; `TARGETED_DEVICE_FAMILY` is `2`)
   - Name: `HallBeacon`
   - Bundle ID: `com.hipfog.hallbeacon`
   - SKU: `hallbeacon-ios`
4. **Create an App Store Connect API Key (`.p8`):**
   - Go to **Users and Access -> Integrations -> App Store Connect API -> +**.
   - Name: `GitHub Actions CI`, Access: **App Manager** (or **Admin**).
   - Download the `.p8` file (you can only download it once) and note the **Key ID** and **Issuer ID**.

### Finalized App Store Connect configuration

| Field | Value |
| :--- | :--- |
| Distribution | **Public** App Store (required so Apple Business Manager can acquire a free app) |
| Price | **Free** |
| Devices | **iPad only** (`TARGETED_DEVICE_FAMILY: "2"`). Do not upload iPhone screenshots. |
| Bundle ID | `com.hipfog.hallbeacon` |
| SKU | `hallbeacon-ios` |
| Primary category | Education or Business |
| Copyright | HipFog LLC |
| Marketing URL | `https://hallbeaconsigns.com` |
| Support URL | `https://hallbeaconsigns.com/support` |
| Privacy Policy URL | `https://hallbeaconsigns.com/privacy` |
| Terms / EULA | `https://hallbeaconsigns.com/terms` (or Apple’s standard EULA, with the same terms URL in the description) |
| Support email | `support@hallbeaconsigns.com` |
| Privacy nutrition label | **Data Not Collected**. `PrivacyInfo.xcprivacy` declares UserDefaults only (`CA92.1`) and no tracking. |
| Export compliance | `ITSAppUsesNonExemptEncryption` is `false` (HTTPS only). |
| Age rating | No unrestricted web browsing and no user-generated content in the iPad app itself. The door sign shows schedule text hosted by the organization. |
| Screenshots | iPad setup screen (including the Privacy Policy link), demo door sign, and PIN unlock. Use the built-in demo. Do not show another organization's private schedule unless you have permission. |

The Setup screen includes a Privacy Policy link to `https://hallbeaconsigns.com/privacy` (App Store Review Guideline 5.1.1(i)).

Public pages list HipFog LLC and `support@hallbeaconsigns.com` only. Do not add a personal name, street address, or phone number to the marketing site.

---

## 2. Configure GitHub Repository Secrets

In your GitHub repository under **Settings -> Secrets and variables -> Actions**, add these secrets. The TestFlight workflow in [`.github/workflows/ios-testflight.yml`](../.github/workflows/ios-testflight.yml) reads all six:

| Secret | Value |
| :--- | :--- |
| `APPLE_TEAM_ID` | Your 10-character Apple Developer Team ID (found in Apple Developer -> Membership details) |
| `ASC_KEY_ID` | The Key ID of your App Store Connect `.p8` key |
| `ASC_ISSUER_ID` | The Issuer ID shown on the App Store Connect API page |
| `ASC_KEY_BASE64` | Base64-encoded contents of your `.p8` file |
| `IOS_DEV_CERT_BASE64` | Base64-encoded Apple Development certificate (`.p12`) used to sign the archive |
| `IOS_DEV_CERT_PASSWORD` | Password for that `.p12` certificate |

To base64-encode a file on Windows PowerShell:
```powershell
[Convert]::ToBase64String([IO.File]::ReadAllBytes("AuthKey_XXXXXX.p8")) | Set-Clipboard
[Convert]::ToBase64String([IO.File]::ReadAllBytes("AppleDevelopment.p12")) | Set-Clipboard
```

---

## 3. Build & Upload to TestFlight via GitHub Actions

HallBeacon uses two GitHub Actions workflows. Simulator checks stay separate from signed TestFlight uploads.

1. **Simulator compile check** — [`.github/workflows/ios-build.yml`](../.github/workflows/ios-build.yml) (`HallBeacon iOS Build`)
   - Runs automatically on pushes to `main` and on pull requests that change `apple/HallBeacon/**` or that workflow file.
   - Requires **no** Apple secrets.
2. **TestFlight upload** — [`.github/workflows/ios-testflight.yml`](../.github/workflows/ios-testflight.yml) (`HallBeacon TestFlight Upload`)
   - Runs when an `ios-v*` tag is pushed, or from **Actions -> HallBeacon TestFlight Upload -> Run workflow**.
   - The workflow generates `HallBeacon.xcodeproj` via **XcodeGen**, archives a signed `.ipa`, and uploads it to **TestFlight**.
   - The latest verified TestFlight build is the annotated tag `ios-v1.0.0-b8` (iPad-only target and Setup Privacy Policy link).

To upload a new TestFlight build from `main`:

```bash
git checkout main
git pull --ff-only origin main
git tag -a ios-v1.0.0-b9 -m "Short description of this iPad build"
git push origin ios-v1.0.0-b9
```

Use the next unused `ios-v*` suffix after `ios-v1.0.0-b8`. Prefer an annotated tag (`git tag -a`) so the tag message records what changed. After the **HallBeacon TestFlight Upload** run succeeds, install the new build from Apple's TestFlight app.

Signed TestFlight uploads use this `ios-v*` tag workflow. **HallBeacon iOS Build** is the unsigned simulator compile check only.

---

## 4. Testing on an iPad (Without MDM)

1. Install Apple's **TestFlight** app on a test iPad and accept your internal tester invite.
2. Open **HallBeacon**. The server field defaults to `https://hallbeacon.app`.
   - **Pair:** enter the 6-digit code from the organization admin (`POST /api/pair`) and tap **Pair Display**.
   - **Scan QR** of any of:
     - `https://hallbeacon.app/d/<org_slug>/<room_id>`
     - `https://hallbeacon.app/pair?code=123456`
     - a bare 6-digit code
     - JSON: `{"serverURL":"https://hallbeacon.app","orgSlug":"lbc","roomId":"WC 101"}`
   - **Legacy single-tenant only:** set Server URL to `https://lbcsigns.hipfog.com`, leave Organization slug blank, and tap **Load Rooms**. A legacy QR looks like `https://lbcsigns.hipfog.com/?room=WC%20101&kiosk=1`.
   - **Try Demo** for a self-contained preview that does not need a server (this is the path to give Apple App Review).
3. Select a room, set a **Local Admin PIN**, and tap **Lock Room & Start Display**.
4. To unlock App Management, **hold the bottom-left corner for 2 seconds** (or tap that corner 5 times) and enter the Admin PIN.
5. For OS-level lock during testing, enable **Settings -> Accessibility -> Guided Access** and triple-click the Side/Home button.

---

## 5. Apple Business Manager (ABM) & MDM Fleet Deployment

Once published as a **Public Free App** on the App Store:
1. In **Apple Business Manager -> Apps and Books**, search for **HallBeacon** and acquire free licenses for your organization.
2. Assign the app to supervised iPads via your MDM (Apple Business Essentials, Mosyle, Jamf, Kandji, etc.).
3. Upload or enter Managed App Configuration using [`apple/HallBeacon/MDM/AppConfigSpec.xml`](../apple/HallBeacon/MDM/AppConfigSpec.xml). The app reads these keys from `com.apple.configuration.managed`:
   - `serverURL`: `https://hallbeacon.app` (use `https://lbcsigns.hipfog.com` only for a legacy single-tenant iPad)
   - `orgSlug`: organization slug, such as `lbc` (leave blank only for legacy single-tenant)
   - `roomId`: exact room id, such as `WC 101`
   - `locked`: `true` to boot straight into the door display when `roomId` is set
   - `allowLocalUnlock`: `true` (or `false` for MDM-only control)
   - `adminPin`: optional MDM-managed PIN
   - `useASAM`: `true` if you allowlist `com.hipfog.hallbeacon` for Autonomous Single App Mode
4. Do **not** put a pairing code in MDM. Codes expire in about 15 minutes. MDM should set `serverURL`, `orgSlug`, and `roomId`. Manual pairing still works on iPads whose organization and room are not managed.
5. Enable **Single App Mode** (or **ASAM**) in your MDM profile so iPads stay locked inside HallBeacon across power cycles and iPadOS updates.

### LBC ABM / MDM deployment

Lenexa Baptist Church (`lbc`) wall iPads:

1. Confirm HallBeacon is a **Public Free** App Store app, then acquire licenses in the LBC Apple Business Manager location.
2. Enroll the classroom iPads as **supervised** devices and assign HallBeacon from ABM through the LBC MDM.
3. Push Managed App Configuration per iPad:
   - `serverURL` = `https://hallbeacon.app`
   - `orgSlug` = `lbc`
   - `roomId` = the exact LBC room id (`WC 101`, `224`, `230`, `232-234`, and so on)
   - `locked` = `true`
   - `allowLocalUnlock` = `true` if hallway staff may unlock with the PIN; otherwise `false`
   - `adminPin` = optional shared or per-device PIN
   - `useASAM` = `true` after `com.hipfog.hallbeacon` is on the MDM ASAM allowlist
4. Enable Single App Mode (or ASAM) so each iPad returns to HallBeacon after reboot.
5. Keep the iPads on wall power, Auto-Lock off, and the church Wi-Fi SSID. Do not store pairing codes in the MDM profile.
6. Spot-check one door (`https://hallbeacon.app/d/lbc/<room_id>`) after the first MDM push, then roll the same payload to the remaining rooms with only `roomId` changing.

---

## 6. Apple App Review notes

Paste this into App Store Connect **Notes for Review**. The demo needs no login and no church account.

```
HallBeacon is a native iPadOS classroom door-sign kiosk for organization-owned iPads (Apple Business Manager). It is not a website wrapper.

Guideline 4.2 — native capabilities:
- SwiftUI setup, room picker, and full-screen kiosk lock
- QR pairing with the device camera (used only when Scan QR is tapped)
- 6-digit pairing codes
- Local admin PIN stored in the iOS Keychain
- Hidden bottom-left corner unlock (hold 2 seconds or tap 5 times)
- Screen keep-awake while the door display is locked
- MDM Managed App Configuration via com.apple.configuration.managed
  (serverURL, orgSlug, roomId, locked, allowLocalUnlock, adminPin, useASAM)
- Optional Autonomous Single App Mode
- Built-in Try Demo with sample rooms and no network account
- Privacy Policy link on the Setup screen: https://hallbeaconsigns.com/privacy

Review without an account:
1. Open the app.
2. Tap Try Demo.
3. Select Room 101.
4. Optionally set a 4-digit PIN, then tap Lock Room & Start Display.
5. The sample door sign fills the screen. Hold the bottom-left corner for 2 seconds (or tap it 5 times) and enter the PIN to return to setup.

Optional live pairing on https://hallbeacon.app (MULTI_TENANT_ONLY=true):
- Organization slug: demo
- Pairing code: <6-digit code> for organization demo, room <room id>. It expires quickly; we can refresh it if needed.
- Or open https://hallbeacon.app/pair and enter that code.
- A paired iPad loads https://hallbeacon.app/d/demo/<room id>.

The camera is used only when the reviewer taps Scan QR.

Sign-in: none required for the demo.
Demo account: none. Try Demo is self-contained. If Review wants a live organization, use the demo org above.

Support: https://hallbeaconsigns.com/support
Privacy: https://hallbeaconsigns.com/privacy
Contact: support@hallbeaconsigns.com
```

App Store Connect metadata to double-check before submit:

- Name: `HallBeacon`. Bundle ID: `com.hipfog.hallbeacon`. SKU: `hallbeacon-ios`. Primary category: Education or Business.
- Price: Free. Distribution: Public App Store (required for Apple Business Manager custom/public acquisition of a free app).
- Devices: iPad only.
- Marketing URL: `https://hallbeaconsigns.com`. Support URL: `https://hallbeaconsigns.com/support`. Privacy Policy URL: `https://hallbeaconsigns.com/privacy`.
- Age rating: no unrestricted web, no user-generated content in the iPad app itself. The door sign shows schedule text hosted by the organization.
- Privacy nutrition label: data not collected. `PrivacyInfo.xcprivacy` declares UserDefaults only (`CA92.1`) and no tracking.
- Export compliance: `ITSAppUsesNonExemptEncryption` is false (HTTPS only).
- Screenshots: iPad only — setup screen, demo door sign, and the PIN unlock.
- Review contact: `support@hallbeaconsigns.com`, plus any private App Store Connect review phone Apple requires on the non-public contact form.
- Copyright: HipFog LLC.

---

## 7. Static site on `hallbeacon-prod-1` (hostname split)

`hallbeaconsigns.com` is a static site from `site/`. `hallbeacon.app` continues to proxy to the Flask app on `127.0.0.1:3002`. Keep the existing `hallbeacon.app` server block unchanged so `/`, `/d/`, `/a/`, `/pair`, and `/api/` stay on the app host.

Apply this hostname split on `hallbeacon-prod-1` when deploying the static site. Leave the existing `hallbeacon.app` proxy unchanged.

```nginx
# hallbeaconsigns.com — static marketing / support / privacy / terms
server {
    listen 80;
    listen [::]:80;
    server_name hallbeaconsigns.com www.hallbeaconsigns.com;
    return 301 https://hallbeaconsigns.com$request_uri;
}

server {
    listen 443 ssl http2;
    listen [::]:443 ssl http2;
    server_name www.hallbeaconsigns.com;
    # ssl_certificate     /etc/letsencrypt/live/hallbeaconsigns.com/fullchain.pem;
    # ssl_certificate_key /etc/letsencrypt/live/hallbeaconsigns.com/privkey.pem;
    return 301 https://hallbeaconsigns.com$request_uri;
}

server {
    listen 443 ssl http2;
    listen [::]:443 ssl http2;
    server_name hallbeaconsigns.com;

    # ssl_certificate     /etc/letsencrypt/live/hallbeaconsigns.com/fullchain.pem;
    # ssl_certificate_key /etc/letsencrypt/live/hallbeaconsigns.com/privkey.pem;

    root /root/hallbeacon/src/site;
    index index.html;

    location / {
        try_files $uri $uri.html $uri/ =404;
    }

    location /assets/ {
        try_files $uri =404;
        expires 7d;
        add_header Cache-Control "public";
    }
}

# hallbeacon.app remains a separate server_name that proxies to http://127.0.0.1:3002
# and continues to serve /, /d/, /a/, /pair, and /api/.
```

After Nginx is reloaded, `https://hallbeaconsigns.com/support` should resolve `site/support.html` through `try_files $uri $uri.html`.
