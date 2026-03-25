import os
import logging
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict

import joblib
import sklearn

from .preprocess import clean_text

logger = logging.getLogger(__name__)

DEFAULT_MODEL_PATH = Path(__file__).resolve().parents[1] / "models" / "intent_model_v1.joblib"
DEFAULT_METADATA_PATH = Path(__file__).resolve().parents[1] / "models" / "training_metadata_v1.json"
MODEL_VERSION = os.getenv("ML_MODEL_VERSION", "intent_model_v1")
LOW_CONFIDENCE_THRESHOLD = float(os.getenv("ML_INTENT_THRESHOLD", "0.3"))
FALLBACK_INTENT = "fallback"


def _resolve_model_path(model_path: Path | None = None) -> Path:
    if model_path is not None:
        return model_path
    override = os.getenv("ML_MODEL_PATH", "").strip()
    if override:
        return Path(override)
    return DEFAULT_MODEL_PATH


def _load_training_metadata() -> Dict[str, Any]:
    if not DEFAULT_METADATA_PATH.exists():
        return {}
    try:
        import json

        return json.loads(DEFAULT_METADATA_PATH.read_text(encoding="utf-8"))
    except Exception:  # pragma: no cover - defensive metadata read
        logger.warning("Unable to read ML training metadata from %s", DEFAULT_METADATA_PATH)
        return {}


@lru_cache(maxsize=1)
def load_model(model_path: Path | None = None):
    resolved_model_path = _resolve_model_path(model_path)
    if not resolved_model_path.exists():
        raise FileNotFoundError(f"Model not found: {resolved_model_path}")
    metadata = _load_training_metadata()
    trained_with = str(metadata.get("sklearn_version") or "").strip()
    if trained_with and trained_with != sklearn.__version__:
        logger.warning(
            "ML model sklearn version mismatch: artifact=%s runtime=%s",
            trained_with,
            sklearn.__version__,
        )
    return joblib.load(resolved_model_path)


def predict_intent(text: str, threshold: float = LOW_CONFIDENCE_THRESHOLD) -> Dict[str, Any]:
    raw_text = str(text or "").strip()
    if not raw_text:
        raise ValueError("Input text cannot be empty.")
    normalized_text = clean_text(raw_text)

    model = load_model()
    try:
        predicted_intent = model.predict([normalized_text])[0]

        confidence = 1.0
        if hasattr(model, "predict_proba"):
            probs = model.predict_proba([normalized_text])[0]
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
