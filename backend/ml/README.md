# Curtin Knowledge Hub - AI Chatbot (ML Module)

## Scope
This module trains and serves an intent classifier for library chatbot queries and now includes basic entity extraction + chat orchestration.

## Intents
- `renewal_request`
- `account_status`
- `check_availability_stock`
- `book_update_request`
- `help_faq`
- `fallback`
- plus dataset support intents like `search_catalog`, `greeting`, `recommendation_request`

## Pipeline Commands
Run from repository root:

```bash
.venv\Scripts\python.exe backend/ml/src/preprocess.py
.venv\Scripts\python.exe backend/ml/src/train.py
```

## Artifact Flow
Training outputs in `backend/ml/models/`:
- `intent_model_v1.joblib`
- `label_map_v1.json`
- `metrics_v1.json`
- `training_metadata_v1.json`
- `confusion_matrix_v1.csv`

## Entity Extraction
`backend/ml/src/entities.py` extracts:
- `studentNumber`
- `loanId`
- `bookId`
- `bookTitle`
- `fineId`
- `amount`

Missing fields return `None`.

## API Contracts

### 1) Intent + entities only
- `POST /api/v1/ml/predict-intent`

Request:
```json
{
  "text": "Is Atomic Habits available?",
  "session_id": "optional-session-id"
}
```

Response:
```json
{
  "intent": "check_availability_stock",
  "confidence": 0.91,
  "fallback_used": false,
  "model_version": "intent_model_v1",
  "entities": {
    "studentNumber": null,
    "loanId": null,
    "bookId": null,
    "bookTitle": "Atomic Habits",
    "fineId": null,
    "amount": null
  }
}
```

### 2) Full chat orchestration
- `POST /api/v1/ml/chat`

Request:
```json
{
  "text": "Renew loan id 12",
  "session_id": "optional-session-id",
  "user_role": "admin",
  "auth_token": "optional-jwt"
}
```

Response contract:
```json
{
  "reply": "Request processed successfully.",
  "intent": "renewal_request",
  "confidence": 0.88,
  "fallback_used": false,
  "entities": {
    "studentNumber": null,
    "loanId": 12,
    "bookId": null,
    "bookTitle": null,
    "fineId": null,
    "amount": null
  },
  "needs_followup": false,
  "followup_question": null,
  "data": {
    "action": {
      "name": "renew_loan",
      "method": "POST",
      "path": "/api/loans/loans/12/renew/",
      "can_execute": true
    },
    "primary": {
      "ok": true,
      "status_code": 200,
      "path": "/api/loans/loans/12/renew/",
      "payload": {}
    }
  }
}
```

## Intent to Action Mapping
- `check_availability_stock` -> `GET /api/v1/catalog/search/?q=<bookTitle>`
- `renewal_request` -> `POST /api/loans/loans/{loanId}/renew/`
- `account_status` -> `GET /api/loans/me/` + `GET /api/fines/status/`
- `book_update_request` -> `GET /api/v1/catalog/search/?q=<bookTitle>`
- `help_faq` -> static guidance reply
- `fallback` -> clarification prompt

## Validation and Auth Rules
- Empty input returns HTTP `400`.
- Missing required entities sets `needs_followup=true` with `followup_question`.
- Protected actions (currently renewal) enforce `user_role=admin`.

## Run Service
```bash
uvicorn backend.ml.src.api:app --reload --port 8000
```

## Limitations
- Entity extraction is regex-based and should be improved with richer patterns/NER over time.
- Backend orchestration assumes reachable backend API base (`BACKEND_API_BASE`, default `http://127.0.0.1:8000`).
