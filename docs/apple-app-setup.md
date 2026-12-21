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
2. Open **HallBeacon**:
   - Enter `https://lbcsigns.hipfog.com` in **Server URL** (leave Organization Slug blank for single-tenant servers) and tap **Load Rooms**.
   - Or tap **Scan QR** and scan a QR code containing either:
     - A direct kiosk URL: `https://lbcsigns.hipfog.com/?room=WC%20101&kiosk=1`
     - Or JSON: `{"serverURL":"https://lbcsigns.hipfog.com","roomId":"WC 101"}`
   - Or tap **Try Demo** for a self-contained preview (also used for Apple App Review).
3. Select a room, set a **Local Admin PIN**, and tap **Lock Room & Start Display**.
4. To unlock App Management on the wall iPad, **press and hold the bottom-left corner for 3 seconds** and enter the Admin PIN.
5. For OS-level lock during testing, enable **Settings -> Accessibility -> Guided Access** and triple-click the Side/Home button.

---

## 5. Apple Business Manager (ABM) & MDM Fleet Deployment

Once published as a **Public Free App** on the App Store:
1. In **Apple Business Manager -> Apps and Books**, search for **HallBeacon** and acquire free licenses for your organization.
2. Assign the app to supervised iPads via your MDM (Apple Business Essentials, Mosyle, Jamf, Kandji, etc.).
3. Upload or enter Managed App Configuration using [`apple/HallBeacon/MDM/AppConfigSpec.xml`](../apple/HallBeacon/MDM/AppConfigSpec.xml):
   - `serverURL`: `https://lbcsigns.hipfog.com` (or `https://hallbeacon.app` once Phase B is live)
   - `orgSlug`: *(blank for single-tenant; tenant slug for Phase B)*
   - `roomId`: e.g. `WC 101`
   - `locked`: `true`
   - `allowLocalUnlock`: `true` (or `false` for MDM-only control)
   - `adminPin`: optional MDM-managed PIN
   - `useASAM`: `true` if you allowlist `com.hipfog.hallbeacon` for Autonomous Single App Mode
4. Enable **Single App Mode** (or **ASAM**) in your MDM profile so iPads stay locked inside HallBeacon across power cycles and iPadOS updates.
