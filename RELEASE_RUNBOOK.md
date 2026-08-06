# Release Runbook

## 1) Pre-release checks
- `git status` clean
- `pip install -r backend/requirements.txt -r backend/ml/requirements.txt`
- `python backend/scripts/release_gate.py` (migration freeze + regression + smoke)
- `python backend/scripts/validate_prod_env.py --env-file deploy/.env.prod`
- `pytest -q e2e` (with backend + frontend servers running)
- Verify `API_CONTRACT_FREEZE.md` unchanged for this release unless intentionally version-bumped
- Verify chatbot live UAT:
  - `python backend/scripts/uat_chatbot_api.py` (with backend running)

## 2) Data and migration validation
- Clean DB path:
  1. `python backend/manage.py migrate`
  2. `python backend/scripts/seed_full_demo_data.py`
  3. Smoke + e2e tests
- Existing DB path:
  1. backup database
  2. `python backend/manage.py migrate`
  3. run smoke tests and role checks

## 2.2) Backup and restore drill (required before final release)
- `python backend/scripts/db_backup.py --output-dir backups`
- verify backup artifact exists
- in staging, execute:
  - `python backend/scripts/db_restore.py --file <backup_file> --clean`
- run smoke tests after restore
- dockerized full-stack drill (PowerShell):
  - `powershell -ExecutionPolicy Bypass -File deploy/scripts/prod_stack_drill.ps1 -EnvFile deploy/.env.prod`

## 2.1) Demo bootstrap (Milestone 3)
- Seed command: `python backend/scripts/seed_full_demo_data.py`
- Default temporary portal login (admin role):
  - email: `21749892@student.curtin.edu.au`
  - password: `Apply@2024`
- Override for alternate demo credentials:
  - PowerShell: `$env:DEMO_PORTAL_EMAIL='...'; $env:DEMO_PORTAL_PASSWORD='...'; python backend/scripts/seed_full_demo_data.py`

## 3) Staging deploy
- Deploy backend + frontend to staging domain
- Validate health/docs:
  - `/api/health/`
  - `/api/docs/`
- Start background jobs worker:
  - `python backend/scripts/run_background_jobs.py`
- Run UAT checklist (`UAT_CHECKLIST.md`)

## 4) Production deploy
- Confirm env secrets, hosts, CORS, TLS, DB backup, and monitoring alerts configured
- Confirm `DJANGO_REQUIRE_POSTGRES=True` and `DATABASE_URL` points to PostgreSQL
- Confirm SSO env is complete when SSO is enabled:
  - `SSO_CLIENT_ID`
  - `SSO_CLIENT_SECRET`
  - `SSO_ISSUER_URL`
  - `SSO_REDIRECT_URI`
- Confirm chatbot ML env is complete:
  - `ML_MODEL_PATH`
  - `ML_MODEL_VERSION`
  - `DJANGO_CACHE_URL`
  - `CHATBOT_CONTEXT_CACHE_TTL_SECONDS`
  - `DRF_THROTTLE_ML_PREDICT`
  - `DRF_THROTTLE_ML_CHAT`
- Confirm optional LLM env is complete when enabled:
  - `CHATBOT_LLM_ENABLED`
  - `CHATBOT_LLM_MODEL`
  - `CHATBOT_LLM_TIMEOUT_SECONDS`
  - `CHATBOT_LLM_MAX_OUTPUT_TOKENS`
  - `OPENAI_API_KEY`
  - `OPENAI_BASE_URL`
- Deploy with `deploy/docker-compose.prod.yml` (or equivalent infra)
- Run production smoke checks:
  - auth login/refresh
  - auth SSO login-url + callback
  - admin dashboard core actions
  - student dashboard retrieval

## 5) Rollback plan
- Keep previous release image/tag available
- If release fails:
  1. switch traffic back to previous tag
  2. verify `/api/health/`
  3. run minimal smoke tests
  4. log incident and patch forward

## 6) Ownership/signoff
- Backend signoff owner
- Frontend signoff owner
- QA signoff owner
- Release manager final approval

## 7) Frontend Regression Gate (Non-ML)
- Rebuild static stack after frontend changes:
  - `docker compose -f deploy/docker-compose.prod.yml --env-file deploy/.env.prod up -d --build`
- Hard refresh browser to avoid stale JS/CSS:
  - Windows/Linux: `Ctrl + F5`
  - macOS: `Cmd + Shift + R`
- Verify student navigation consistency on:
  - `user-dashboard.html`
  - `events.html`
  - `news.html`
  - `collections.html`
  - `student-settings.html`
- Verify search UX:
  - Events top search icon + Enter + clear
  - News top search + filter search + clear + no-results state
- Verify saved-items sync:
  - Save from News + Collections
  - Confirm entries appear in `student-settings.html#saved`
  - Remove in Settings and confirm removed on source pages after refresh
