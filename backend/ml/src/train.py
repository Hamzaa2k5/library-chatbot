import json
from pathlib import Path
import pandas as pd
import joblib

from sklearn.pipeline import Pipeline
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import classification_report

MODEL_DIR = Path("backend/ml/models")
MODEL_DIR.mkdir(parents=True, exist_ok=True)

def main():
    train_df = pd.read_csv("backend/ml/data/train.csv")
    val_df = pd.read_csv("backend/ml/data/val.csv")

    model = Pipeline([
        ("tfidf", TfidfVectorizer(ngram_range=(1, 2))),
        ("clf", LogisticRegression(max_iter=1000))
    ])

    model.fit(train_df["text"], train_df["intent"])

    preds = model.predict(val_df["text"])
    print("[OK] Validation results:")
    print(classification_report(val_df["intent"], preds))

    # Save model
    joblib.dump(model, MODEL_DIR / "intent_model_v1.joblib")

    # Save label map
    intents = sorted(train_df["intent"].unique().tolist())
    with open(MODEL_DIR / "label_map_v1.json", "w", encoding="utf-8") as f:
        json.dump({"intents": intents}, f, indent=2)

    print("\n[OK] Saved backend/ml/models/intent_model_v1.joblib")
    print("[OK] Saved backend/ml/models/label_map_v1.json")

if __name__ == "__main__":
    main()
