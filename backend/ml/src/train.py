import json
from datetime import datetime, timezone
from pathlib import Path

import joblib
import pandas as pd
import sklearn
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix, f1_score
from sklearn.pipeline import Pipeline

MODEL_DIR = Path("backend/ml/models")
MODEL_DIR.mkdir(parents=True, exist_ok=True)

TRAIN_PATH = Path("backend/ml/data/train.csv")
VAL_PATH = Path("backend/ml/data/val.csv")
MODEL_VERSION = "v1"

MODEL_PATH = MODEL_DIR / f"intent_model_{MODEL_VERSION}.joblib"
LABEL_MAP_PATH = MODEL_DIR / f"label_map_{MODEL_VERSION}.json"
METRICS_PATH = MODEL_DIR / f"metrics_{MODEL_VERSION}.json"
METADATA_PATH = MODEL_DIR / f"training_metadata_{MODEL_VERSION}.json"
CONFUSION_PATH = MODEL_DIR / f"confusion_matrix_{MODEL_VERSION}.csv"


def main():
    train_df = pd.read_csv(TRAIN_PATH)
    val_df = pd.read_csv(VAL_PATH)

    model = Pipeline(
        [
            ("tfidf", TfidfVectorizer(ngram_range=(1, 2))),
            ("clf", LogisticRegression(max_iter=1000, random_state=42)),
        ]
    )

    model.fit(train_df["text"], train_df["intent"])

    y_true = val_df["intent"]
    preds = model.predict(val_df["text"])
    print("[OK] Validation results:")
    print(classification_report(val_df["intent"], preds))

    labels = sorted(train_df["intent"].unique().tolist())
    accuracy = float(accuracy_score(y_true, preds))
    macro_f1 = float(f1_score(y_true, preds, average="macro", zero_division=0))
    cm = confusion_matrix(y_true, preds, labels=labels)

    print("Validation report:")
    print(classification_report(y_true, preds, zero_division=0))
    print(f"Accuracy: {accuracy:.4f}")
    print(f"Macro F1: {macro_f1:.4f}")

    # Save model and label map
    joblib.dump(model, MODEL_PATH)
    with LABEL_MAP_PATH.open("w", encoding="utf-8") as f:
        json.dump({"intents": labels}, f, indent=2)

    # Save metrics and metadata
    with METRICS_PATH.open("w", encoding="utf-8") as f:
        json.dump(
            {
                "model_version": MODEL_VERSION,
                "accuracy": round(accuracy, 6),
                "macro_f1": round(macro_f1, 6),
                "val_rows": int(len(val_df)),
            },
            f,
            indent=2,
        )

    metadata = {
        "model_version": MODEL_VERSION,
        "sklearn_version": sklearn.__version__,
        "trained_at_utc": datetime.now(timezone.utc).isoformat(),
        "train_rows": int(len(train_df)),
        "val_rows": int(len(val_df)),
        "train_intent_counts": train_df["intent"].value_counts().to_dict(),
        "val_intent_counts": val_df["intent"].value_counts().to_dict(),
        "pipeline": {
            "vectorizer": "TfidfVectorizer(ngram_range=(1, 2))",
            "classifier": "LogisticRegression(max_iter=1000, random_state=42)",
        },
    }
    with METADATA_PATH.open("w", encoding="utf-8") as f:
        json.dump(metadata, f, indent=2)

    cm_df = pd.DataFrame(cm, index=labels, columns=labels)
    cm_df.to_csv(CONFUSION_PATH)

    print("\nSaved artifacts:")
    print(f"- {MODEL_PATH}")
    print(f"- {LABEL_MAP_PATH}")
    print(f"- {METRICS_PATH}")
    print(f"- {METADATA_PATH}")
    print(f"- {CONFUSION_PATH}")

    print("\n[OK] Saved backend/ml/models/intent_model_v1.joblib")
    print("[OK] Saved backend/ml/models/label_map_v1.json")

if __name__ == "__main__":
    main()
