import os
from typing import Any, Dict, Optional
from urllib.parse import quote

import requests
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from backend.ml.src.entities import extract_entities
from backend.ml.src.predict import predict_intent

BACKEND_API_BASE = os.getenv("BACKEND_API_BASE", "http://127.0.0.1:8000")
BACKEND_API_TIMEOUT = float(os.getenv("BACKEND_API_TIMEOUT", "8"))

app = FastAPI(title="Curtin Knowledge Hub ML API", version="1.2.0")


class PredictIntentRequest(BaseModel):
    text: str
    session_id: Optional[str] = None


class ChatRequest(BaseModel):
    text: str
    session_id: Optional[str] = None
    user_role: str = "user"
    auth_token: Optional[str] = None


def _headers(auth_token: Optional[str]) -> Dict[str, str]:
    headers: Dict[str, str] = {}
    if auth_token:
        headers["Authorization"] = f"Bearer {auth_token}"
    return headers


def _backend_call(method: str, path: str, auth_token: Optional[str]) -> Dict[str, Any]:
    url = f"{BACKEND_API_BASE}{path}"
    response = requests.request(
        method=method,
        url=url,
        headers=_headers(auth_token),
        timeout=BACKEND_API_TIMEOUT,
    )
    payload: Any
    try:
        payload = response.json()
    except ValueError:
        payload = {"detail": response.text}

    return {
        "ok": response.ok,
        "status_code": response.status_code,
        "path": path,
        "payload": payload,
    }


def _action_for_intent(intent: str, entities: Dict[str, Any]) -> Dict[str, Any]:
    book_title = entities.get("bookTitle")
    loan_id = entities.get("loanId")

    if intent == "check_availability_stock":
        if not book_title:
            return {
                "name": "check_availability",
                "method": "GET",
                "path": "/api/v1/catalog/search/?q={bookTitle}",
                "can_execute": False,
                "missing": ["bookTitle"],
                "admin_only": False,
            }
        return {
            "name": "check_availability",
            "method": "GET",
            "path": f"/api/v1/catalog/search/?q={quote(str(book_title))}",
            "can_execute": True,
            "missing": [],
            "admin_only": False,
        }

    if intent == "book_update_request":
        if not book_title:
            return {
                "name": "latest_edition_lookup",
                "method": "GET",
                "path": "/api/v1/catalog/search/?q={bookTitle}",
                "can_execute": False,
                "missing": ["bookTitle"],
                "admin_only": False,
            }
        return {
            "name": "latest_edition_lookup",
            "method": "GET",
            "path": f"/api/v1/catalog/search/?q={quote(str(book_title))}",
            "can_execute": True,
            "missing": [],
            "admin_only": False,
        }

    if intent == "renewal_request":
        if not loan_id:
            return {
                "name": "renew_loan",
                "method": "POST",
                "path": "/api/loans/loans/{loanId}/renew/",
                "can_execute": False,
                "missing": ["loanId"],
                "admin_only": True,
                "fallback_fetch": {"method": "GET", "path": "/api/loans/me/"},
            }
        return {
            "name": "renew_loan",
            "method": "POST",
            "path": f"/api/loans/loans/{loan_id}/renew/",
            "can_execute": True,
            "missing": [],
            "admin_only": True,
        }

    if intent == "account_status":
        return {
            "name": "account_status",
            "method": "GET",
            "path": "/api/loans/me/",
            "can_execute": True,
            "missing": [],
            "admin_only": False,
            "secondary": {"method": "GET", "path": "/api/fines/status/"},
        }

    if intent == "help_faq":
        return {
            "name": "help_faq",
            "method": "NONE",
            "path": None,
            "can_execute": True,
            "missing": [],
            "admin_only": False,
        }

    return {
        "name": "fallback",
        "method": "NONE",
        "path": None,
        "can_execute": False,
        "missing": ["clarification"],
        "admin_only": False,
    }


def _reply_for_help() -> str:
    return (
        "I can help with checking availability, renewal, account status (loans/fines), and latest edition queries."
    )


@app.post("/api/v1/ml/predict-intent")
def predict_intent_endpoint(payload: PredictIntentRequest):
    try:
        result = predict_intent(payload.text)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    result["entities"] = extract_entities(payload.text)

    if result.get("fallback_used"):
        result["message"] = (
            "I am not fully sure. Please ask about loans, due dates, fines, availability, or latest editions."
        )

    if payload.session_id:
        result["session_id"] = payload.session_id

    return result


@app.post("/api/v1/ml/chat")
def chat_endpoint(payload: ChatRequest):
    try:
        pred = predict_intent(payload.text)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    entities = extract_entities(payload.text)
    action = _action_for_intent(pred["intent"], entities)

    response: Dict[str, Any] = {
        "reply": "",
        "intent": pred["intent"],
        "confidence": pred["confidence"],
        "fallback_used": pred["fallback_used"],
        "entities": entities,
        "needs_followup": False,
        "followup_question": None,
        "data": None,
    }

    if payload.session_id:
        response["session_id"] = payload.session_id

    if pred["fallback_used"]:
        response["reply"] = "Please clarify: availability, renewal, account status, or latest edition."
        response["needs_followup"] = True
        response["followup_question"] = "What exactly do you need help with?"
        response["data"] = {"action": action}
        return response

    if action.get("admin_only") and payload.user_role.lower() != "admin":
        response["reply"] = "This action is restricted to admin users."
        response["needs_followup"] = True
        response["followup_question"] = "Please continue with an admin account."
        response["data"] = {"action": action}
        return response

    if not action.get("can_execute", False):
        missing = action.get("missing", [])
        response["reply"] = "I understood your request, but I need more details."
        response["needs_followup"] = True
        response["followup_question"] = f"Please provide: {', '.join(missing)}"
        response["data"] = {"action": action}
        return response

    if pred["intent"] == "help_faq":
        response["reply"] = _reply_for_help()
        response["data"] = {"action": action}
        return response

    primary = _backend_call(action["method"], action["path"], payload.auth_token)
    result_data: Dict[str, Any] = {"action": action, "primary": primary}

    if action.get("secondary"):
        secondary = action["secondary"]
        result_data["secondary"] = _backend_call(
            secondary["method"], secondary["path"], payload.auth_token
        )

    if primary["ok"]:
        response["reply"] = "Request processed successfully."
    else:
        response["reply"] = "I understood your request, but backend action failed."
        response["needs_followup"] = True
        response["followup_question"] = "Please verify IDs/details and try again."

    response["data"] = result_data
    return response
