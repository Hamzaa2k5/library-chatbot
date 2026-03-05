from fastapi.testclient import TestClient

from backend.ml.src.api import app

client = TestClient(app)


def test_chat_availability_needs_book_title(monkeypatch):
    monkeypatch.setattr(
        "backend.ml.src.api.predict_intent",
        lambda _t: {
            "intent": "check_availability_stock",
            "confidence": 0.92,
            "fallback_used": False,
            "model_version": "intent_model_v1",
        },
    )
    monkeypatch.setattr(
        "backend.ml.src.api.extract_entities",
        lambda _t: {
            "studentNumber": None,
            "loanId": None,
            "bookId": None,
            "bookTitle": None,
            "fineId": None,
            "amount": None,
        },
    )

    r = client.post("/api/v1/ml/chat", json={"text": "is it available"})
    body = r.json()

    assert r.status_code == 200
    assert body["intent"] == "check_availability_stock"
    assert body["needs_followup"] is True
    assert "bookTitle" in body["followup_question"]


def test_chat_renewal_requires_admin(monkeypatch):
    monkeypatch.setattr(
        "backend.ml.src.api.predict_intent",
        lambda _t: {
            "intent": "renewal_request",
            "confidence": 0.88,
            "fallback_used": False,
            "model_version": "intent_model_v1",
        },
    )
    monkeypatch.setattr(
        "backend.ml.src.api.extract_entities",
        lambda _t: {
            "studentNumber": "s1234567",
            "loanId": 12,
            "bookId": None,
            "bookTitle": None,
            "fineId": None,
            "amount": None,
        },
    )

    r = client.post("/api/v1/ml/chat", json={"text": "renew loan 12", "user_role": "user"})
    body = r.json()

    assert r.status_code == 200
    assert body["needs_followup"] is True
    assert "admin" in body["reply"].lower()


def test_chat_help_faq(monkeypatch):
    monkeypatch.setattr(
        "backend.ml.src.api.predict_intent",
        lambda _t: {
            "intent": "help_faq",
            "confidence": 0.95,
            "fallback_used": False,
            "model_version": "intent_model_v1",
        },
    )

    r = client.post("/api/v1/ml/chat", json={"text": "how can you help"})
    body = r.json()

    assert r.status_code == 200
    assert body["needs_followup"] is False
    assert "availability" in body["reply"].lower()


def test_chat_fallback(monkeypatch):
    monkeypatch.setattr(
        "backend.ml.src.api.predict_intent",
        lambda _t: {
            "intent": "fallback",
            "confidence": 0.35,
            "fallback_used": True,
            "model_version": "intent_model_v1",
        },
    )

    r = client.post("/api/v1/ml/chat", json={"text": "asdfgh"})
    body = r.json()

    assert r.status_code == 200
    assert body["fallback_used"] is True
    assert body["needs_followup"] is True


def test_chat_account_status_calls_backend(monkeypatch):
    monkeypatch.setattr(
        "backend.ml.src.api.predict_intent",
        lambda _t: {
            "intent": "account_status",
            "confidence": 0.9,
            "fallback_used": False,
            "model_version": "intent_model_v1",
        },
    )

    def fake_backend_call(method, path, auth_token):
        return {"ok": True, "status_code": 200, "path": path, "payload": {"ok": True}}

    monkeypatch.setattr("backend.ml.src.api._backend_call", fake_backend_call)

    r = client.post("/api/v1/ml/chat", json={"text": "show my loans and fines", "user_role": "admin"})
    body = r.json()

    assert r.status_code == 200
    assert body["needs_followup"] is False
    assert body["data"]["primary"]["ok"] is True
