# Production Deployment Guide

This project is Django + DRF with JWT auth.

## 1) Prepare Environment

Use Python 3.12+.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install -r ml/requirements.txt
```

Copy env template:

```bash
cp .env.example .env
```

Set required production values in `.env`:

- `DJANGO_DEBUG=False`
- `DJANGO_SECRET_KEY=<strong-random-secret>`
- `DJANGO_ALLOWED_HOSTS=<api-domain>`
- `DJANGO_CORS_ALLOWED_ORIGINS=<frontend-domain>`
- `DJANGO_CSRF_TRUSTED_ORIGINS=<trusted-https-origins>`
- `DATABASE_URL=postgresql://...`
- `DJANGO_REQUIRE_POSTGRES=True`

Optional SSO values when enabling OIDC login:

- `SSO_CLIENT_ID=<provider-client-id>`
- `SSO_CLIENT_SECRET=<provider-client-secret>`
- `SSO_ISSUER_URL=https://<provider-issuer>`
- `SSO_REDIRECT_URI=https://<app-domain>/auth/sso/callback`
- `SSO_SCOPES=openid profile email`

Chatbot/ML runtime values:

- `ML_MODEL_PATH=/app/ml_artifacts/intent_model_v1.joblib`
- `ML_MODEL_VERSION=intent_model_v1`
- `DJANGO_CACHE_URL=redis://redis:6379/1`
- `CHATBOT_CONTEXT_CACHE_TTL_SECONDS=604800`
- `DRF_THROTTLE_ML_PREDICT=60/minute`
- `DRF_THROTTLE_ML_CHAT=45/minute`

Optional LLM response layer:

- `CHATBOT_LLM_ENABLED=False`
- `CHATBOT_LLM_MODEL=gpt-5-mini`
- `CHATBOT_LLM_TIMEOUT_SECONDS=8`
- `CHATBOT_LLM_MAX_OUTPUT_TOKENS=220`
- `OPENAI_API_KEY=<set when CHATBOT_LLM_ENABLED=True>`
- `OPENAI_BASE_URL=https://api.openai.com`

Validate deployment env before rollout:

```bash
python scripts/validate_prod_env.py --env-file ../deploy/.env.prod
```

## 2) Run Security Validation

```bash
python manage.py check --deploy
```

## 3) Database and Static Assets

```bash
python manage.py migrate
python manage.py collectstatic --noinput
```

## 4) Run App Server

Use gunicorn behind a reverse proxy (Nginx/Traefik/Caddy):

```bash
gunicorn config.wsgi:application --bind 0.0.0.0:8000 --workers 3 --timeout 60
```

## 5) Reverse Proxy Expectations

- Terminate TLS at the proxy.
- Forward `X-Forwarded-Proto: https`.
- Route frontend domain to frontend host.
- Route API domain to Django gunicorn host.

## 6) Docker VM Deployment (Included Stack)

This repo includes:

- `deploy/docker-compose.prod.yml`
- `deploy/caddy/Caddyfile`
- `deploy/.env.prod.example`

Quick start on a Linux VM with Docker:

```bash
cp deploy/.env.prod.example deploy/.env.prod
# edit deploy/.env.prod with real domain, ACME email, secrets
docker compose --env-file deploy/.env.prod -f deploy/docker-compose.prod.yml up -d --build
```

Production drill (Windows PowerShell):

```powershell
powershell -ExecutionPolicy Bypass -File deploy/scripts/prod_stack_drill.ps1 -EnvFile deploy/.env.prod
```

## 7) Post-Deploy Smoke

Verify:

- `/api/health/`
- `/api/docs/`
- login + refresh tokens
- SSO login URL + callback flow (`/api/auth/sso/login-url/`, `/api/auth/sso/callback/`)
- logout + token revocation (`/api/auth/logout/`)
- admin dashboard APIs (`/api/books`, `/api/students`, `/api/users`, `/api/settings`)
- chatbot APIs (`/api/v1/ml/predict-intent/`, `/api/v1/ml/chat/`)
- chatbot UAT script (`python scripts/uat_chatbot_api.py`)

## 8) Background Jobs

Run periodic hold jobs:

```bash
python scripts/run_background_jobs.py
```

This loop executes:
- `manage.py expire_holds`
- `manage.py dispatch_hold_notifications`

## 9) Backup and Restore

Backup:

```bash
python scripts/db_backup.py --output-dir backups
```

Restore:

```bash
python scripts/db_restore.py --file backups/lexi_backup_YYYYMMDD_HHMMSS.dump --clean
```

## Notes

- Current settings are env-driven and secure by default when `DJANGO_DEBUG=False`.
- For production, keep CORS allow-all disabled.
