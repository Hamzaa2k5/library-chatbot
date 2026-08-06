# API Contract Freeze (Frontend Integration)

Contract version: `v1.6-m4`
Frozen on: `2026-03-21`
Applies to branch baseline: `version/sprint-3`

## Auth
- `POST /api/auth/login/`
  - Request: `{ "username": string, "password": string }`
  - 200: `{ "access": string, "refresh": string }`
  - 401: invalid credentials
- `POST /api/auth/refresh/`
  - Request: `{ "refresh": string }`
  - 200: `{ "access": string }`
  - 401: invalid/expired refresh token
- `POST /api/auth/logout/`
  - Request: `{ "refresh": string }` with valid bearer access token
  - 200: `{ "detail": "Logged out" }`
  - 400: missing/invalid refresh token
  - 401: missing/invalid access token
- `GET /api/me/`
  - 200: `{ id, username, email, first_name, last_name, role }`
  - 401: missing/invalid bearer token
- `GET /api/auth/sso/login-url/`
  - 200: `{ authorize_url, state, expires_in_seconds }`
  - 503: SSO not configured
- `POST /api/auth/sso/callback/`
  - Request: `{ code, state }`
  - 200: `{ access, refresh, user }` (local JWT tokens + mapped local user)
  - 400: invalid state/nonce/provider payload
  - 502: provider exchange/validation failure
  - 503: SSO not configured

## Admin Dashboard Contract
- `GET /api/books/`
  - Query: `q`, `status`
  - 200: `[{ id, title, author, status }]`
- `POST /api/books/`
  - Request: `{ title, author, status? }`
  - 201: `{ id, title, author, status }`
  - 400: missing required fields
- `GET /api/books/{id|B{id}|#B{id}}/`
  - 200: `{ id, title, author, status }`
  - 404: not found/invalid token
- `PATCH/PUT /api/books/{id|B{id}|#B{id}}/`
  - 200: `{ id, title, author, status }`
  - 400: blank/invalid payload
  - 404: not found
- `DELETE /api/books/{id|B{id}|#B{id}}/`
  - 204: deleted
  - 404: not found

- `GET /api/students/{studentNumber}/`
  - 200: `{ studentNumber, fullName, email, status, unpaidFines, ... }`
  - 404: student not found
- `PATCH /api/students/{studentNumber}/`
  - Request: `{ "status": "ACTIVE" | "SUSPENDED" }`
  - 200: updated student payload
  - 400: invalid status
  - 404: student not found
- `POST /api/students/{studentNumber}/fines/`
  - Request: `{ amount, currency?, reason?, comment? }`
  - 201: `{ id, studentNumber, amount, currency, reason, comment, createdAt }`
  - 400: amount invalid
  - 404: student not found
- `POST /api/students/{studentNumber}/notes/`
  - Request: `{ note }`
  - 201: `{ id, studentNumber, note, adminId, createdAt }`
  - 400: note missing
  - 404: student not found

- `POST /api/users/`
  - Request: `{ fullName, email, role?, username?, password? }`
  - 201: `{ id, username, email, fullName, role, isStaff, temporaryPassword? }`
  - 400: validation conflict/invalid role/password/email
- `GET /api/settings/`
  - 200: `{ id, libraryName, overdueDaysLimit, updatedAt, updatedBy }`
- `PATCH /api/settings/`
  - Request: `{ libraryName?, overdueDaysLimit? }`
  - 200: updated settings payload
  - 400: invalid/blank/out-of-range

## Role and Permission Contract
- Admin routes above require authenticated admin/staff token.
- Student dashboard route: `GET /api/v1/dashboard/student/` requires auth.
- Librarian dashboard route: `GET /api/v1/dashboard/librarian/` requires role `LIBRARIAN` or `ADMIN`.
- Admin dashboard route: `GET /api/v1/dashboard/admin/` requires role `ADMIN`.
- Chat endpoint `POST /api/v1/ml/chat/` requires auth and derives role server-side.
- Chat history endpoint `GET /api/v1/ml/sessions/{session_id}/history/` is user-scoped (owner only).

## Chatbot Contract (Milestone 4)
- `POST /api/v1/ml/predict-intent/`
  - Request: `{ "text": string, "session_id"?: uuid }`
  - 200: `{ intent, confidence, fallback_used, model_version, entities, session_id? }`
  - 400: invalid/empty payload
  - 500: model artifact missing/invalid
- `POST /api/v1/ml/chat/`
  - Request: `{ "text": string, "session_id"?: uuid }`
  - 200: `{ session_id, reply, intent, confidence, fallback_used, entities, needs_followup, followup_question, action, action_ok, action_data, tool_call, user_role, llm_used, heuristic_override, matched_title, match_type, match_confidence, next_step, model_intent, model_confidence, model_fallback_used, intent_resolution, entity_linker, confidence_calibrated, confidence_band }`
  - 401: missing/invalid auth token
  - 404: session not found for current user
  - 500: model artifact missing/invalid
- `GET /api/v1/ml/sessions/{session_id}/history/`
  - 200: `{ session_id, last_intent, context, messages[] }`
  - 404: unknown session or session owned by different user

Supported chatbot intents in this version:
- `check_availability_stock`
- `search_catalog`
- `recommendation_request`
- `renewal_request`
- `account_status`
- `book_update_request`
- `help_faq`
- `greeting`
- `book_info_request`
- `fallback`

Hybrid intent routing note:
- If classifier returns `fallback`, deterministic keyword/entity rules may override to a supported intent.
- When this happens, `heuristic_override=true` is returned in chat response.
- Chat response now includes `intent_resolution`:
  - `source` (`rules` or `router`)
  - `reason`
  - `base_intent`
  - `router_intent`
  - `router_bucket`
  - `router_confidence`

Canonical entity linking note:
- Chat response includes `entity_linker` metadata for normalized text/topic/title linking.
- Linked entities are reflected in `entities` and persisted in session context for follow-up turns.

Calibrated confidence note:
- Chat response includes calibrated confidence fields:
  - `confidence_calibrated` (0-1 score)
  - `confidence_band` (`low|medium|high`)
- Calibration combines model confidence, router confidence, and action-grounding outcome.

Tool-first orchestration note:
- All chatbot actions are mapped through function-tool definitions with strict JSON schemas (`strict=true`).
- Tool schemas enforce `additionalProperties=false`.
- Action turns enforce tool-choice policy (`required_action_tool`) and fall back to `clarify_request` when schema validation fails.

Grounded answer contract note:
- `action_data` now includes grounded evidence and confidence markers:
  - `grounded` (bool)
  - `evidence[]` (catalog/account evidence rows used for response grounding)
  - `evidence_count` (int)
  - `confidence_level` (`high|medium|low`)
  - `confidence_score` (float|null)
  - `abstain` (bool)
- On low-confidence or missing evidence paths, chatbot asks a clarifying question instead of fabricating unsupported answers.

## Edge Status Behavior (locked)
- Unauthorized: `401`
- Forbidden by role: `403`
- Not found: `404`
- Validation errors/policy errors: `400`
- Create success: `201`
- Delete success: `204`

## Change Policy
Any breaking field/status change requires:
1. contract version bump
2. frontend update PR
3. coordinated QA sign-off
4. migration freeze check (`python manage.py makemigrations --check --dry-run`) in CI
