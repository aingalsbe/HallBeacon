# HallBeacon Apple (iPadOS) App — Setup & Deployment Guide

This guide walks through building, signing, and distributing **HallBeacon** (`com.hipfog.hallbeacon`) via **GitHub Actions** (no Mac required), testing via **TestFlight**, and managing wall-mounted iPads with **Apple Business Manager (ABM) + MDM**.

---

## 1. Apple Developer & App Store Connect Setup

1. **Enroll in the Apple Developer Program** (\$99/year).
   - You can start with an **Individual** account for speed and transfer the app to a **Hip Fog LLC** Organization account later in App Store Connect (HallBeacon uses only standard entitlements, so app transfers are supported cleanly).
2. **Register the Bundle ID:**
   - Go to **Certificates, Identifiers & Profiles -> Identifiers -> +**.
   - Choose **App IDs -> App**.
   - Description: `HallBeacon`
   - Bundle ID (Explicit): `com.hipfog.hallbeacon`
3. **Create the App Record in App Store Connect:**
   - Go to **App Store Connect -> Apps -> + -> New App**.
   - Platforms: **iOS** (covers iPhone & iPadOS)
   - Name: `HallBeacon`
   - Bundle ID: `com.hipfog.hallbeacon`
   - SKU: `hallbeacon-ios`
4. **Create an App Store Connect API Key (`.p8`):**
   - Go to **Users and Access -> Integrations -> App Store Connect API -> +**.
   - Name: `GitHub Actions CI`, Access: **App Manager** (or **Admin**).
   - Download the `.p8` file (you can only download it once) and note the **Key ID** and **Issuer ID**.

---

## 2. Configure GitHub Repository Secrets

In your GitHub repository under **Settings -> Secrets and variables -> Actions**, add these four secrets:

| Secret | Value |
| :--- | :--- |
| `APPLE_TEAM_ID` | Your 10-character Apple Developer Team ID (found in Apple Developer -> Membership details) |
| `ASC_KEY_ID` | The Key ID of your App Store Connect `.p8` key |
| `ASC_ISSUER_ID` | The Issuer ID shown on the App Store Connect API page |
| `ASC_KEY_BASE64` | Base64-encoded contents of your `.p8` file |

To base64-encode your `.p8` file on Windows PowerShell:
```powershell
[Convert]::ToBase64String([IO.File]::ReadAllBytes("AuthKey_XXXXXX.p8")) | Set-Clipboard
```

---

## 3. Build & Upload to TestFlight via GitHub Actions

1. Push `feat/hallbeacon-apple-app` to GitHub.
   - The **Simulator Compile Check** (`build-check`) runs automatically on pushes touching `apple/HallBeacon/**` and requires **no secrets**.
2. When your secrets are configured, go to **Actions -> HallBeacon iOS Build -> Run workflow**:
   - Set **`upload_to_testflight`** to **`true`**.
   - The workflow generates `HallBeacon.xcodeproj` via **XcodeGen**, archives a signed `.ipa`, and uploads it directly to **TestFlight**.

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

---

## 6. Apple App Review notes

Paste this into App Store Connect **Notes for Review**. The demo needs no login and no church account.

```
HallBeacon is a classroom door-sign kiosk for organization-owned iPads (Apple Business Manager).

Review without an account:
1. Open the app.
2. Tap Try Demo.
3. Select Room 101.
4. Optionally set a 4-digit PIN, then tap Lock Room & Start Display.
5. The sample door sign fills the screen. Hold the bottom-left corner for 2 seconds (or tap it 5 times) and enter the PIN to return to setup.

Optional live pairing on https://hallbeacon.app (MULTI_TENANT_ONLY=true):
- Pairing code: <6-digit code> for organization <slug>, room <room id>. It expires quickly; we can refresh it if needed.
- Or open https://hallbeacon.app/pair and enter that code.
- A paired iPad loads https://hallbeacon.app/d/<slug>/<room id>.

The app is not only a website. It adds QR pairing, a local admin PIN, MDM Managed App Configuration (com.apple.configuration.managed), and optional Autonomous Single App Mode. The camera is used only when the reviewer taps Scan QR.

Sign-in: none required for the demo.
Demo account: none.
```

App Store Connect metadata to double-check before submit:

- Name: `HallBeacon`. Bundle ID: `com.hipfog.hallbeacon`. SKU: `hallbeacon-ios`. Primary category: Education or Business.
- Price: Free. Distribution: Public App Store (required for Apple Business Manager custom/public acquisition of a free app).
- Age rating: no unrestricted web, no user-generated content in the iPad app itself. The door sign shows schedule text hosted by the organization.
- Privacy nutrition label: data not collected. `PrivacyInfo.xcprivacy` declares UserDefaults only (`CA92.1`) and no tracking.
- Export compliance: `ITSAppUsesNonExemptEncryption` is false (HTTPS only).
- Screenshots: iPad setup screen, demo door sign, and the PIN unlock. Do not show another organization's private schedule unless you have permission. The built-in demo is the safe screenshot.
- Review contact: a phone/email that can issue a fresh pairing code the same day if Review chooses the live path.
- Copyright and support URL: a HallBeacon page such as `https://hallbeacon.app`, not the legacy single-tenant host.
