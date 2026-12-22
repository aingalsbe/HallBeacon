# HallBeacon — Setup & Deployment Guide (v1.2.0)

## 1. Architecture Summary
- **Frontend:** Self-hosted HTML + compiled Tailwind CSS (`/assets/styles.css`) + modular vanilla JS (`/assets/app.js`) + `manifest.webmanifest` + HallBeacon brand assets and organization logos (e.g., `/assets/LBC-logo.png` for `lbc`) (zero runtime external CDNs).
- **Backend:** Python 3.12 + Flask + Gunicorn (`server:app`, non-root `appuser`, Docker `HEALTHCHECK` on `/api/health`).
- **Persistence:** SQLite in WAL mode mounted to `./data` on the host (auto-migrates legacy `schedule.json` on first boot and saves `schedule.json.migrated.bak`). New installs use `/app/data/hallbeacon.db`; when `DB_PATH` is unset, an existing legacy `/app/data/lbcsigns.db` is reused so it is never shadowed. In multi-tenant mode the registry is `hallbeacon.db` and each organization has its own `/app/data/tenants/<slug>.db`.
- **Multi-Tenant Mode:** `MULTI_TENANT_ONLY=true` (HallBeacon, `https://hallbeacon.app`) serves the HallBeacon entry page at `/`, with admin at `/a/<slug>` and door displays at `/d/<slug>/<room_id>`. `MULTI_TENANT_ONLY=false` (default) keeps the legacy single-tenant behavior.
- **Reverse Proxy:** Nginx + Cloudflare SSL terminating HTTPS for `hallbeacon.app`, proxying to the app bound on `127.0.0.1:3002`. The same droplet also serves the static HallBeacon site for `hallbeaconsigns.com` from `site/` (`/`, `/support`, `/privacy`, `/terms`) via a hostname split, without changing `hallbeacon.app` routes. The legacy single-tenant host `lbcsigns.hipfog.com` runs separately behind an Nginx container on `hipfog-network`.
- **Public contact:** `support@hallbeaconsigns.com`. The iPad app is iPad-only (`TARGETED_DEVICE_FAMILY: "2"`) and links to `https://hallbeaconsigns.com/privacy` from Setup.

## 2. Local Development (Windows / WSL 2 / Docker Desktop)
1. Copy `.env.example` to `.env` (never commit `.env`):
   ```bash
   cp .env.example .env
   ```
   Set `SESSION_SECRET` (e.g., `openssl rand -hex 32`) and `INITIAL_ADMIN_PASSWORD` (for local dev).
2. Run locally with Docker:
   ```bash
   docker compose up -d --build
   ```
   Open `http://localhost:8080` and verify `http://localhost:8080/api/health` returns `"journalMode": "wal"`.
3. Rebuild self-hosted Tailwind CSS after modifying utility classes:
   ```bash
   npx tailwindcss@3.4.17 -i src/tailwind.css -o public/assets/styles.css --minify
   ```
4. Run automated tests:
   ```bash
   pip install -r requirements-dev.txt
   pytest -v
   ```

## 3. Admin CLI Utilities
Run inside the container (or local `.venv`) for initial hashing or emergency recovery:
```bash
# Generate a Werkzeug scrypt password hash for .env (INITIAL_ADMIN_PASSWORD_HASH)
docker compose exec hallbeacon python -m app.cli hash-password

# Create a new super_admin or admin account directly in SQLite
docker compose exec hallbeacon python -m app.cli create-admin --username justin --display-name "Justin Pedigo" --role admin

# Reset a locked-out user's password and clear rate-limit lockouts
docker compose exec hallbeacon python -m app.cli reset-password --username admin
```

## 4. HallBeacon Production Deployment (`hallbeacon.app`, `hallbeacon-prod-1`)
Production layout on the `hallbeacon-prod-1` droplet:
- **App checkout:** `/root/hallbeacon/src` (git, remote `https://github.com/aingalsbe/HallBeacon.git`, branch `main`).
- **Compose file:** untracked `/root/hallbeacon/compose.yaml` — service/container `hallbeacon`, `build: ./src`, `env_file: .env`, `PORT=3002`, published only on `127.0.0.1:3002`, volume `./data:/app/data`. Run `docker compose` from `/root/hallbeacon`.
- **Data:** `/root/hallbeacon/data/hallbeacon.db` (tenant registry) and `/root/hallbeacon/data/tenants/<slug>.db` (e.g., `tenants/lbc.db`).
- **`.env`:** `/root/hallbeacon/.env` with `APP_ENV=production`, `MULTI_TENANT_ONLY=true`, and `DB_PATH=/app/data/hallbeacon.db` (never commit `.env`).
- **Reverse proxy:** Nginx on the droplet terminates HTTPS for `hallbeacon.app` / `www.hallbeacon.app` and proxies to `http://127.0.0.1:3002`. A separate `server_name` for `hallbeaconsigns.com` serves the static files in `/root/hallbeacon/src/site` with `try_files $uri $uri.html $uri/ =404;`. Keep the `hallbeacon.app` block unchanged so `/`, `/d/`, `/a/`, `/pair`, and `/api/` stay on the app.
- **Marketing site:** `site/index.html`, `site/support.html`, `site/privacy.html`, and `site/terms.html` publish HallBeacon product, setup, privacy, and terms pages. Public support is `support@hallbeaconsigns.com`.
- **Backups:** daily cron `0 9 * * * /usr/local/bin/hallbeacon-backup.sh` writes consistent SQLite backups of `hallbeacon.db` and every `tenants/*.db` to `/root/hallbeacon/backups` and uploads them offsite.

### Nginx hostname split (`hallbeaconsigns.com` + `hallbeacon.app`)
`hallbeacon.app` continues to proxy to the Flask app. `hallbeaconsigns.com` is static only:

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
    return 301 https://hallbeaconsigns.com$request_uri;
}

server {
    listen 443 ssl http2;
    listen [::]:443 ssl http2;
    server_name hallbeaconsigns.com;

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

Use the droplet’s existing TLS certificate paths for `hallbeaconsigns.com`. After Nginx is reloaded, `https://hallbeaconsigns.com/support` should resolve `site/support.html`.

Deploy an approved release:
```bash
cd /root/hallbeacon/src
git fetch origin --tags
git checkout main
git pull --ff-only origin main
cd /root/hallbeacon
docker compose up -d --build
docker ps --filter name=hallbeacon
curl -fsS https://hallbeacon.app/api/health
curl -fsSI https://hallbeaconsigns.com/support
```

Admin CLI on this host (service `hallbeacon`):
```bash
cd /root/hallbeacon
docker compose exec hallbeacon python -m app.cli reset-password --username admin
```

## 5. Legacy Single-Tenant Deployment (`lbcsigns.hipfog.com`)
> The legacy LBC single-tenant host is intentionally left on its previous release until HallBeacon multi-tenant is fully signed off. The details below describe that legacy host only.

### `compose.yml`
```yaml
services:
  lbcsigns:
    build: .
    container_name: lbcsigns
    restart: unless-stopped
    env_file:
      - .env
    environment:
      PORT: "3002"
      APP_ENV: "production"
    expose:
      - "3002"
    volumes:
      - ./data:/app/data
    networks:
      - hipfog-network

networks:
  hipfog-network:
    external: true
```

### `.env` on the Droplet
```bash
APP_ENV=production
PORT=3002
SESSION_SECRET=<64-char-random-hex-from-openssl-rand-hex-32>
INITIAL_ADMIN_USERNAME=aaron
INITIAL_ADMIN_DISPLAY_NAME="Aaron Ingalsbe"
INITIAL_ADMIN_PASSWORD_HASH=<scrypt-hash-from-app-cli-hash-password>
COOKIE_SECURE=true
SESSION_LIFETIME_HOURS=8
TRUSTED_PROXY_COUNT=1
TRUST_CLOUDFLARE=true
CHURCH_TIMEZONE=America/Chicago
GUNICORN_WORKERS=2

# Optional: Outgoing SMTP for single-use staff password recovery links
APP_BASE_URL=https://lbcsigns.hipfog.com
SMTP_HOST=smtp.example.org
SMTP_PORT=587
SMTP_USERNAME=signs@example.org
SMTP_PASSWORD=<app-password-or-smtp-key>
SMTP_FROM_EMAIL=signs@example.org
SMTP_FROM_NAME="HallBeacon"
SMTP_USE_TLS=true
SMTP_USE_SSL=false
PASSWORD_RESET_TTL_MINUTES=60

# Optional: Gemini AI for image-to-theme extraction (falls back to local Pillow if omitted)
GEMINI_API_KEY=
GEMINI_THEME_MODEL=gemini-4-hydrogen
```

> **Volume permissions note:** Because the container runs as non-root `appuser` (UID `1000`), ensure `./data` on the host is writable by UID `1000` (`chown -R 1000:1000 ./data`) before starting the updated container.

### Nginx (`default.conf` server block)
- Listens on `80` (redirects to `443`) and `443 ssl` for `lbcsigns.hipfog.com`.
- Passes `X-Forwarded-For`, `X-Forwarded-Proto`, and `Host` headers to `http://lbcsigns:3002` over `hipfog-network`.
- Cloudflare DNS: Proxied **A** record for `lbcsigns` -> Droplet IP, SSL/TLS set to **Full (strict)**.

### Deploying Updates on the Droplet
```bash
# 1. Take a quick consistent SQLite backup before deploying
mkdir -p ./backups
docker compose exec -T lbcsigns python -c "import sqlite3; src=sqlite3.connect('/app/data/lbcsigns.db'); dst=sqlite3.connect('/app/data/backup-predeploy.db'); src.backup(dst); dst.close(); src.close()"

# 2. Pull & rebuild
git pull
docker compose up -d --build

# 3. Verify health check
docker inspect --format='{{.State.Health.Status}}' lbcsigns
```

### Nightly SQLite Backup Cron (Droplet Host)
Add a daily cron job (`crontab -e`) keeping 14 days of consistent SQLite online backups (safe while WAL is active):
```cron
0 3 * * * docker exec lbcsigns python -c "import sqlite3, datetime; d=datetime.date.today().isoformat(); s=sqlite3.connect('/app/data/lbcsigns.db'); b=sqlite3.connect(f'/app/data/backups/lbcsigns-{d}.db'); s.backup(b); b.close(); s.close()" && find /root/HallBeacon/data/backups -name 'lbcsigns-*.db' -mtime +14 -delete
```
