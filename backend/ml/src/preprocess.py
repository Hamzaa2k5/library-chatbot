import re
import pandas as pd
from sklearn.model_selection import train_test_split

DATASET_PATH = "backend/ml/data/dataset_template.csv"

def clean_text(text: str) -> str:
    text = str(text).lower().strip()
    text = re.sub(r"\s+", " ", text)
    # keep letters/numbers/basic punctuation
    text = re.sub(r"[^a-z0-9\s\?\!']", "", text)
    return text

def main():
    df = pd.read_csv(DATASET_PATH)

    if "text" not in df.columns or "intent" not in df.columns:
        raise ValueError("CSV must have columns: text,intent")

    # drop empty rows
    df = df.dropna(subset=["text", "intent"])
    df["text"] = df["text"].apply(clean_text)

    # IMPORTANT: each intent needs at least 2 rows for stratify
    counts = df["intent"].value_counts()
    if (counts < 2).any():
        bad = counts[counts < 2]
        raise ValueError(f"Each intent needs >=2 samples. Fix these:\n{bad}")

    train_df, val_df = train_test_split(
        df,
        test_size=0.2,
        random_state=42,
        stratify=df["intent"]
    )

    train_df.to_csv("backend/ml/data/train.csv", index=False)
    val_df.to_csv("backend/ml/data/val.csv", index=False)

    print("[OK] Saved backend/ml/data/train.csv and backend/ml/data/val.csv")
    print("Train rows:", len(train_df), "| Val rows:", len(val_df))
    print("\nIntent counts (train):")
    print(train_df["intent"].value_counts())

if __name__ == "__main__":
    main()

