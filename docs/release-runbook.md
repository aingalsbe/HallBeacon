# HallBeacon — Release & Deploy Runbook (`v1.x+`)

A simple, repeatable checklist for shipping HallBeacon updates (`v1.2.0` and later) to production on DigitalOcean (`https://hallbeacon.app`, `hallbeacon-prod-1`).

> **Production Baseline (Already Configured on Droplet)**
> - **Droplet:** `hallbeacon-prod-1` (`https://hallbeacon.app` for the app; `https://hallbeaconsigns.com` for the static `site/` pages)
> - **App checkout:** `/root/hallbeacon/src` (git, branch `main`)
> - **Compose file:** Untracked `/root/hallbeacon/compose.yaml` (service/container: `hallbeacon`, `build: ./src`, `PORT=3002`, published only on `127.0.0.1:3002`, `./data:/app/data`). Run `docker compose` from `/root/hallbeacon`.
> - **Database:** SQLite WAL registry at `/root/hallbeacon/data/hallbeacon.db` plus per-tenant databases in `/root/hallbeacon/data/tenants/` (e.g., `tenants/lbc.db`). `.env` pins `DB_PATH=/app/data/hallbeacon.db` and `MULTI_TENANT_ONLY=true`.
> - **Backups:** Daily cron runs `/usr/local/bin/hallbeacon-backup.sh` (registry + every tenant DB, uploaded to Cloudflare R2 `hallbeacon-backups`).
> - **Legacy host:** `https://lbcsigns.hipfog.com` (`hipfog-1`) is intentionally left untouched until HallBeacon multi-tenant is fully signed off; do not deploy there from this runbook.
> - **`.env` tip:** Always wrap values containing `$` (such as `scrypt` password hashes) in single quotes (`'...'`).

---

## Quick Overview: Who Does What

| Phase | Owner | What Happens |
|---|---|---|
| **1. Build & Verify Locally** | **Antigravity** | Builds code on a feature branch, rebuilds Tailwind CSS if needed, bumps `BUILD_ID`, updates `CHANGELOG.md`, runs `pytest` + JS syntax check, and tests locally in Docker. |
| **2. Local Sign-Off** | **You** | Spot-check the change at `http://localhost:8080` and confirm you're ready to release. |
| **3. Merge, Tag & Push** | **Antigravity** | Merges the feature branch into `main`, tags `vX.Y.Z`, and pushes `main` + the tag to GitHub. |
| **4. Deploy on Droplet** | **You** | SSH into `hallbeacon-prod-1`, take a pre-deploy SQLite backup, fast-forward `main`, and `docker compose up -d --build`. |
| **5. Verify & Release Note** | **You** | Check `/api/health`, spot-check the live site, and publish the GitHub Release note. |

---

## Step-by-Step Release Checklist

### Phase 1 — Prepare & Test Locally *(Antigravity)*
1. Work on a feature branch (e.g., `feat/...` — never directly on `main`).
2. Rebuild `public/assets/styles.css` if any Tailwind classes changed.
3. Bump `BUILD_ID` in `app/config.py` to `vX.Y.Z` *(triggers wall iPads to auto-refresh cleanly once deployed)* and add the new release notes + GitHub Release URL (`https://github.com/aingalsbe/HallBeacon/releases/tag/vX.Y.Z`) to `CHANGELOG.md`.
4. Run the full automated test suite (`pytest -v`) and `node --check public/assets/app.js`.
5. Rebuild local Docker (`docker compose up -d --build`) and verify `http://localhost:8080/api/health`.

### Phase 2 — Local Sign-Off *(You)*
1. Open `http://localhost:8080` and verify the new feature/fix looks right.
2. Tell Antigravity: **"Looks good, cut release `vX.Y.Z`."**

### Phase 3 — Merge, Tag & Push to GitHub *(Antigravity)*
1. Merge the feature branch into `main` (`git merge --ff-only`, or via the release PR).
2. Create the annotated tag `vX.Y.Z`.
3. Push `main` and `vX.Y.Z` to GitHub.
4. Provide a copy-paste GitHub Release title & description (and flag any `.env` changes).

---

### Phase 4 — Deploy to DigitalOcean *(You)*
SSH into your droplet and run these blocks in order:

#### 1. Back up the live SQLite database
```bash
cd /root/hallbeacon
mkdir -p ./backups
TS=$(date -u +%Y%m%d-%H%M%S)
for db in ./data/hallbeacon.db ./data/tenants/*.db; do
  sqlite3 "$db" ".timeout 5000" ".backup ./backups/predeploy-$(basename "$db" .db)-$TS.db"
done
ls -la ./backups | grep "predeploy-.*-$TS"
```

#### 2. Pull the new release from GitHub
```bash
cd /root/hallbeacon/src
git fetch origin --tags
git checkout main
git pull --ff-only origin main
git describe --tags --exact-match
```
*(Confirm that last line prints your new tag, e.g. `v1.1.0`.)*

#### 3. Update `.env` *(only if this release adds/changes an env variable)*
```bash
nano .env
```
*(Skip this step for normal code-only releases. Confirm `MULTI_TENANT_ONLY=true` and `DB_PATH=/app/data/hallbeacon.db` are still set in `/root/hallbeacon/.env`.)*

#### 4. Rebuild & restart the container
```bash
cd /root/hallbeacon
docker compose up -d --build
```
*(Wait ~15 seconds for Gunicorn to start.)*

---

### Phase 5 — Verify Production *(You)*

#### 1. Run the health check on the droplet
```bash
docker ps --filter name=hallbeacon
curl -fsS https://hallbeacon.app/api/health
curl -fsSI https://hallbeaconsigns.com/
curl -fsSI https://hallbeaconsigns.com/support
```
Confirm:
- Container is **`Up (healthy)`** and bound only to `127.0.0.1:3002->3002/tcp`.
- `buildId` matches your new **`vX.Y.Z`**, `"journalMode": "wal"`, and `"ok": true`.
- `hallbeaconsigns.com` still serves the static site, and `hallbeacon.app` still serves the app (`/`, `/d/`, `/a/`, `/pair`, `/api/`).

*(If anything looks off, check `docker compose logs --tail=40 hallbeacon`.)*

#### 2. Quick live check (30 seconds)
- Open `https://hallbeacon.app/` (HallBeacon entry page) and spot-check the new feature.
- Check one organization admin page (`https://hallbeacon.app/a/lbc`) and one door display (`https://hallbeacon.app/d/lbc/224`) — wall iPads pick up the new `buildId` automatically within ~15 seconds.
- If the release touches `site/`, open `https://hallbeaconsigns.com/`, `/support`, `/privacy`, and `/terms`. Public contact remains `support@hallbeaconsigns.com`.

#### 3. Publish the GitHub Release *(30 seconds)*
Open `https://github.com/aingalsbe/HallBeacon/releases/new`, select tag **`vX.Y.Z`**, paste the release notes from `CHANGELOG.md`, and click **Publish release**.

---

## Emergency Rollback *(You — Only If Needed)*

### Bad spreadsheet upload only (app is fine)
Sign in at `https://hallbeacon.app/a/lbc` -> **Upload Excel / CSV** -> **Import History & One-Click Rollback** -> **Restore Previous**.

### Roll back app code to the previous tag
```bash
cd /root/hallbeacon/src
git checkout v1.1.0   # replace with the last known-good tag
cd /root/hallbeacon
docker compose up -d --build
```

### Restore the pre-deploy SQLite database *(only if a schema/data issue occurred)*
```bash
cd /root/hallbeacon
docker compose stop hallbeacon
ls -la ./backups
cp ./backups/predeploy-hallbeacon-<TIMESTAMP>.db ./data/hallbeacon.db   # tenant DB: cp ./backups/predeploy-<slug>-<TIMESTAMP>.db ./data/tenants/<slug>.db
rm -f ./data/hallbeacon.db-wal ./data/hallbeacon.db-shm
docker compose start hallbeacon
```

### Reset a locked-out admin password *(anytime)*
```bash
cd /root/hallbeacon
docker compose exec hallbeacon python -m app.cli reset-password --username aingalsbe
```
