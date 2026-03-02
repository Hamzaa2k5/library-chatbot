# Frontend Completion Checklist (Milestone 3)

Date: 2026-03-03

## Auth and Session
- [x] `config.js` uses backend JWT mode (`authMode: "api"`).
- [x] User login submission is wired to backend auth.
- [x] Admin login submission is wired to backend auth + admin access verification.
- [x] Shared token refresh + logout behavior is active.

## Admin Frontend Integration
- [x] Admin dashboard uses authenticated API calls for books CRUD.
- [x] Student lookup/actions wired (`GET/PATCH student`, `POST fines`, `POST notes`).
- [x] Add user modal wired to `POST /api/users/`.
- [x] System settings modal wired to `GET/PATCH /api/settings/`.
- [x] Stats + activity refresh from backend APIs.

## User/Public Frontend Integration
- [x] Home catalog search wired.
- [x] New arrivals feed wired.
- [x] Trending feed wired.
- [x] Collections page created and wired to catalog search + feed endpoints.
- [x] Events page integrated into route/navigation.
- [x] User dashboard page added to integrated route set.

## Cleanup
- [x] Removed unresolved merge conflict markers from legacy template files.
- [x] Legacy template entry files now redirect to integrated pages.
- [x] Updated home page copy/links to remove "next/TODO" messaging.

## Remaining Before Production Launch
- [ ] Final cross-browser manual QA pass (desktop + mobile).
- [ ] End-to-end click-through for all primary routes with backend running.
- [ ] Deploy to staging/production host and verify CORS/domain configuration.
