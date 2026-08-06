import re
from pathlib import Path

import pandas as pd
from sklearn.model_selection import train_test_split

BASE_DIR = Path(__file__).resolve().parents[1]
DATASET_PATH = BASE_DIR / "data" / "dataset_template.csv"
TRAIN_PATH = BASE_DIR / "data" / "train.csv"
VAL_PATH = BASE_DIR / "data" / "val.csv"


def clean_text(text: str) -> str:
    text = str(text).lower().strip()
    text = re.sub(r"\s+", " ", text)
    # keep letters/numbers/basic punctuation
    text = re.sub(r"[^a-z0-9\s\?\!']", "", text)
    return text


def validate_columns(df: pd.DataFrame) -> None:
    required = {"text", "intent"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"CSV missing columns: {sorted(missing)}")


def main():
    df = pd.read_csv(DATASET_PATH)
    validate_columns(df)

    # Standardize and de-noise before stratified split.
    df = df.dropna(subset=["text", "intent"]).copy()
    df["intent"] = df["intent"].astype(str).str.strip().str.lower()
    df["text"] = df["text"].apply(clean_text)
    df = df[df["text"].str.len() > 0]
    df = df.drop_duplicates(subset=["text", "intent"])

    # IMPORTANT: each intent needs at least 2 rows for stratify
    counts = df["intent"].value_counts()
    if (counts < 2).any():
        bad = counts[counts < 2]
        raise ValueError(f"Each intent needs >=2 samples. Fix these:\n{bad}")

    train_df, val_df = train_test_split(
        df,
        test_size=0.2,
        random_state=42,
        stratify=df["intent"],
    )

    train_df.to_csv(TRAIN_PATH, index=False)
    val_df.to_csv(VAL_PATH, index=False)

    print("[OK] Saved backend/ml/data/train.csv and backend/ml/data/val.csv")
    print("Train rows:", len(train_df), "| Val rows:", len(val_df))
    print("\nIntent counts (train):")
    print(train_df["intent"].value_counts())


if __name__ == "__main__":
    main()

