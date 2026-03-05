from fastapi.testclient import TestClient

from backend.ml.src.api import app

client = TestClient(app)


def test_booking_query_maps_to_booking_intent(monkeypatch):
    monkeypatch.setattr(
        "backend.ml.src.api.predict_intent",
        lambda _text: {
            "intent": "booking_request",
            "confidence": 0.95,
            "fallback_used": False,
            "model_version": "intent_model_v1",
        },
    )

    response = client.post(
        "/api/v1/ml/predict-intent",
        json={"text": "I want to book a study room"},
    )

    assert response.status_code == 200
    assert response.json()["intent"] == "booking_request"


def test_renewal_query_maps_to_renewal_intent(monkeypatch):
    monkeypatch.setattr(
        "backend.ml.src.api.predict_intent",
        lambda _text: {
            "intent": "renewal_request",
            "confidence": 0.93,
            "fallback_used": False,
            "model_version": "intent_model_v1",
        },
    )

    response = client.post(
        "/api/v1/ml/predict-intent",
        json={"text": "Can you renew my borrowed book?"},
    )

    assert response.status_code == 200
    assert response.json()["intent"] == "renewal_request"


def test_availability_query_maps_to_availability_intent(monkeypatch):
    monkeypatch.setattr(
        "backend.ml.src.api.predict_intent",
        lambda _text: {
            "intent": "check_availability_stock",
            "confidence": 0.91,
            "fallback_used": False,
            "model_version": "intent_model_v1",
        },
    )

    response = client.post(
        "/api/v1/ml/predict-intent",
        json={"text": "Is Atomic Habits available right now?"},
    )

    assert response.status_code == 200
    assert response.json()["intent"] == "check_availability_stock"


def test_book_update_query_maps_to_book_update_intent(monkeypatch):
    monkeypatch.setattr(
        "backend.ml.src.api.predict_intent",
        lambda _text: {
            "intent": "book_update_request",
            "confidence": 0.89,
            "fallback_used": False,
            "model_version": "intent_model_v1",
        },
    )

    response = client.post(
        "/api/v1/ml/predict-intent",
        json={"text": "Do you have the latest edition?"},
    )

    assert response.status_code == 200
    assert response.json()["intent"] == "book_update_request"


def test_fallback_response_contains_message(monkeypatch):
    monkeypatch.setattr(
        "backend.ml.src.api.predict_intent",
        lambda _text: {
            "intent": "fallback",
            "confidence": 0.31,
            "fallback_used": True,
            "model_version": "intent_model_v1",
        },
    )

    response = client.post(
        "/api/v1/ml/predict-intent",
        json={"text": "asdfgh"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["intent"] == "fallback"
    assert body["fallback_used"] is True
    assert "message" in body


def test_empty_input_returns_400():
    response = client.post(
        "/api/v1/ml/predict-intent",
        json={"text": "   "},
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Input text cannot be empty."
