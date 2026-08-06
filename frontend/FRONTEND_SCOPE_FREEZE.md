# Frontend Scope Freeze (Milestone 3)

Date: 2026-03-03
Branch: `feature/arham-m3-shrey-integration`

## Goal
Ship a stable, fully integrated frontend for core user and admin flows without introducing new product scope.

## Frozen In-Scope Pages
- `frontend/initial-web-page/index.html`
- `frontend/initial-web-page/login.html`
- `frontend/initial-web-page/signup.html`
- `frontend/initial-web-page/admin-login.html`
- `frontend/initial-web-page/admin-dashboard.html`
- `frontend/initial-web-page/collections.html`
- `frontend/initial-web-page/events.html`
- `frontend/initial-web-page/user-dashboard.html`

## Frozen In-Scope Integrations
- JWT-based auth mode from `config.js` (`authMode: "api"`).
- Shared auth/session handling from `script.js` (login, admin login, token refresh, logout).
- Admin dashboard wired to backend APIs:
  - books CRUD
  - student lookup/actions
  - add user
  - system settings
  - stats and recent activity refresh
- Home + collections search/feeds wired to catalog APIs.

## Out of Scope for This Milestone
- New backend endpoints beyond existing API list.
- Major UI redesign/rebrand.
- New analytics/event tracking systems.
- New role flows outside student/librarian/admin baseline.

## Stability Rules
- No breaking route/file renames for frozen pages.
- Keep `config.js` + `script.js` as shared auth contract.
- Any extra work must be backward-compatible and documented.
