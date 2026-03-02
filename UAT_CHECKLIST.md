# Manual UAT Checklist

Date baseline: 2026-03-03

## Roles
- [ ] Admin login works
- [ ] Librarian login works
- [ ] Student login works

## Public/User Pages
- [ ] Home page loads feeds (`new-arrivals`, `trending`)
- [ ] Home search returns catalog results
- [ ] Collections search/filter works
- [ ] Events page loads and navigation works

## Student/Librarian Dashboard
- [ ] User dashboard redirects unauthenticated users to login
- [ ] Student sees loans/holds/fines from `/api/v1/dashboard/student/`
- [ ] Librarian sees counts from `/api/v1/dashboard/librarian/`
- [ ] Admin is redirected away from user dashboard to admin dashboard

## Admin Dashboard
- [ ] Admin-only guard blocks non-admin users
- [ ] Books list load
- [ ] Book create
- [ ] Book update
- [ ] Book delete
- [ ] Student search
- [ ] Add fine
- [ ] Add note
- [ ] Status update
- [ ] Add user quick action
- [ ] System settings load/save
- [ ] Recent activity refreshes

## Circulation/Fines Policy
- [ ] Borrow succeeds for eligible student
- [ ] Return works (including idempotent return behavior)
- [ ] Borrow blocked when fines/blocks policy triggers expected `403`

## Exit Criteria
- [ ] No blocker defects
- [ ] No high-severity regressions
- [ ] Team sign-off recorded
