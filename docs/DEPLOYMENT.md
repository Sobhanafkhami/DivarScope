# Production Deployment Guide (Ubuntu Cloud Server + Local Flet Studio)

## 1. Security Architecture

- **PostgreSQL 16+** runs inside a private Docker bridge network (`docker-compose.prod.yml`) with **ZERO host-published ports**. It is never reachable from the public internet.
- **FastAPI Backend** binds to `127.0.0.1:8000` on the Ubuntu server and is fronted by a TLS-terminating reverse proxy (Caddy or Nginx).
- **API Key Protection**: Set a strong random `API_KEY` in `.env` so every `/api/v1/*` request requires `X-API-Key`.
- **Independent Flet Desktop Studio**: Runs locally on Windows/macOS/Linux and communicates exclusively with your HTTPS FastAPI endpoint.

---

## 2. Ubuntu 24.04 VPS Deployment Steps

```bash
# 1. Clone repository on Ubuntu server
git clone https://github.com/Sobhanafkhami/DivarScope.git
cd DivarScope

# 2. Create production environment file
cp .env.example .env
nano .env
```

Configure these mandatory values in `.env`:

```env
APP_ENV=production
LOG_JSON=true
POSTGRES_PASSWORD=<strong-random-password>
API_KEY=<strong-random-64-char-secret>
CORS_ORIGINS=["https://crawler.yourdomain.com"]
SCHEDULER_ENABLED_ON_STARTUP=true
```

```bash
# 3. Build and start containers (runs Alembic migrations & seeds sources automatically)
docker compose -f docker-compose.prod.yml up -d --build

# 4. Verify container health
docker compose -f docker-compose.prod.yml ps
curl -s http://127.0.0.1:8000/health | jq
```

---

## 3. Reverse Proxy Example (Caddy — Automatic HTTPS)

```caddyfile
crawler.yourdomain.com {
    reverse_proxy 127.0.0.1:8000
}
```

---

## 4. Connecting the Local Flet Desktop Studio

On your local workstation:

```bash
python -m venv .venv
.venv\Scripts\activate  # Windows (or source .venv/bin/activate on Linux/macOS)
pip install -r requirements-frontend.txt
python scripts/run_frontend.py
```

1. Open the **Settings** screen in the left sidebar.
2. Enter your backend URL (`https://crawler.yourdomain.com`) and your `X-API-Key`.
3. Click **Save Settings** and **Test Connection** — settings persist automatically to `~/.divarscope/.env`.

---

## 5. Backups & Maintenance

```bash
# Logical PostgreSQL backup from internal container
docker exec divarscope_pg16_prod pg_dump -U divarscope divarscope_universal > backup_$(date +%F).sql

# View structured JSON logs
docker logs -f divarscope_api_prod
```
