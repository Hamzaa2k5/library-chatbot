# Testing Procedure

This project uses layered testing to validate correctness and integration. Use the steps below before merging to `dev`.

## 1) Unit Tests (fast)
Run Django unit tests:

```bash
cd backend
python manage.py test
```

Expected: all tests pass.

## 2) Integration Smoke Test (live server)
This verifies the main API paths: auth, catalog, circulation, dashboards, schema/docs.

```bash
cd backend
python manage.py migrate
python manage.py runserver 127.0.0.1:8000
```

In a second terminal:

```bash
python backend/test_api_smoke.py
```

Expected: `Smoke test OK` with all status codes as 200/201/400/403/409 where expected.

## 3) Manual API Spot Checks (optional)
- Health: `GET /api/health/`
- Docs: `GET /api/docs/`
- Search: `GET /api/v1/catalog/search/?q=test`
- New arrivals: `GET /api/v1/catalog/feeds/new-arrivals/`
- Trending: `GET /api/v1/catalog/feeds/trending/`

## 4) Frontend Integration (home page)
Set `frontend/initial-web-page/config.js`:

```js
window.APP_CONFIG = {
  apiBase: "http://127.0.0.1:8000",
  authMode: "api",
  storage: {
    accessToken: "accessToken",
    refreshToken: "refreshToken",
    currentUser: "currentUser"
  }
};
```

Open `frontend/initial-web-page/index.html` and check:
- Search returns results
- New Arrivals and Trending render cards

## Notes
- If a migration was added (e.g., circulation renewal_count), run `python manage.py migrate` before smoke tests.
