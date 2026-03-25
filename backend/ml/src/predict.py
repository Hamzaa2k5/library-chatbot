import os
import logging
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict

import joblib

logger = logging.getLogger(__name__)

DEFAULT_MODEL_PATH = Path(__file__).resolve().parents[1] / "models" / "intent_model_v1.joblib"
MODEL_VERSION = os.getenv("ML_MODEL_VERSION", "intent_model_v1")
LOW_CONFIDENCE_THRESHOLD = 0.6
FALLBACK_INTENT = "fallback"


def _resolve_model_path(model_path: Path | None = None) -> Path:
    if model_path is not None:
        return model_path
    override = os.getenv("ML_MODEL_PATH", "").strip()
    if override:
        return Path(override)
    return DEFAULT_MODEL_PATH


@lru_cache(maxsize=1)
def load_model(model_path: Path | None = None):
    resolved_model_path = _resolve_model_path(model_path)
    if not resolved_model_path.exists():
        raise FileNotFoundError(f"Model not found: {resolved_model_path}")
    return joblib.load(resolved_model_path)


def predict_intent(text: str, threshold: float = LOW_CONFIDENCE_THRESHOLD) -> Dict[str, Any]:
    clean_text = str(text or "").strip()
    if not clean_text:
        raise ValueError("Input text cannot be empty.")

    model = load_model()
    try:
        predicted_intent = model.predict([clean_text])[0]

        confidence = 1.0
        if hasattr(model, "predict_proba"):
            probs = model.predict_proba([clean_text])[0]
            confidence = float(max(probs))
    except Exception as exc:  # pragma: no cover - defensive runtime guard
        logger.exception("Intent prediction failed; falling back to deterministic routing: %s", exc)
        return {
            "intent": FALLBACK_INTENT,
            "confidence": 0.0,
            "fallback_used": True,
            "model_version": MODEL_VERSION,
        }

    fallback_used = confidence < threshold
    response_intent = FALLBACK_INTENT if fallback_used else str(predicted_intent)

    return {
        "intent": response_intent,
        "confidence": round(confidence, 3),
        "fallback_used": fallback_used,
        "model_version": MODEL_VERSION,
    }


def main():
    print("Type a message (type 'exit' to quit)")

    while True:
        text = input("> ").strip()
        if text.lower() == "exit":
            break

        try:
            result = predict_intent(text)
        except (ValueError, FileNotFoundError) as exc:
            print({"error": str(exc)})
            continue

        print(result)


if __name__ == "__main__":
    main()
