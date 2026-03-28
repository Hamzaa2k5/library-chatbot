from backend.ml.src import predict


class DummyModel:
    def __init__(self, predicted_intent: str, probabilities):
        self.predicted_intent = predicted_intent
        self.probabilities = probabilities

    def predict(self, _):
        return [self.predicted_intent]

    def predict_proba(self, _):
        return [self.probabilities]


class BrokenModel:
    def predict(self, _):
        return ["recommendation_request"]

    def predict_proba(self, _):
        raise AttributeError("broken model object")


def test_low_confidence_forces_fallback(monkeypatch):
    monkeypatch.setattr(
        predict,
        "load_model",
        lambda: DummyModel("booking_request", [0.40, 0.35, 0.25]),
    )

    result = predict.predict_intent("book me a room", threshold=0.6)

    assert result["intent"] == "fallback"
    assert result["fallback_used"] is True
    assert result["model_version"] == "intent_model_v1"


def test_high_confidence_keeps_predicted_intent(monkeypatch):
    monkeypatch.setattr(
        predict,
        "load_model",
        lambda: DummyModel("renewal_request", [0.04, 0.92, 0.04]),
    )

    result = predict.predict_intent("please renew my book", threshold=0.6)

    assert result["intent"] == "renewal_request"
    assert result["fallback_used"] is False
    assert result["confidence"] == 0.92


def test_empty_input_raises_value_error():
    try:
        predict.predict_intent("   ")
    except ValueError as exc:
        assert str(exc) == "Input text cannot be empty."
    else:
        raise AssertionError("Expected ValueError for empty input")


def test_model_runtime_error_gracefully_falls_back(monkeypatch):
    monkeypatch.setattr(predict, "load_model", lambda: BrokenModel())

    result = predict.predict_intent("recommend me books on cybersecurity", threshold=0.6)

    assert result["intent"] == "fallback"
    assert result["fallback_used"] is True
    assert 0.0 < result["confidence"] < 0.6


def test_real_model_title_lookup_is_not_fallback():
    predict.load_model.cache_clear()

    result = predict.predict_intent("show me Clean Code")

    assert result["intent"] != "fallback"
    assert result["fallback_used"] is False
    assert result["confidence"] > 0.0
