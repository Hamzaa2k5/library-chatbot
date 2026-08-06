#!/usr/bin/env python
"""
Test script for ML intent classifier (Week 6 verification)
"""
import os
import sys
import joblib
import pandas as pd

DATASET_PATH = "backend/ml/data/dataset_template.csv"
TRAIN_PATH = "backend/ml/data/train.csv"
VAL_PATH = "backend/ml/data/val.csv"
MODEL_PATH = "backend/ml/models/intent_model_v1.joblib"

TEST_CASES = [
    ("Hello", "greeting"),
    ("How do I renew a book?", "help_faq"),
    ("Find Introduction to Algorithms", "search_catalog"),
    ("Renew my borrowed book", "renewal_request"),
    ("What books have I borrowed?", "account_status"),
    ("Is Introduction to Algorithms available?", "check_availability_stock"),
    ("Do you have the latest edition of this book?", "book_update_request"),
    ("Recommend books on machine learning", "recommendation_request"),
]

def fail(msg: str):
    print(f"[FAIL] {msg}")
    sys.exit(1)

def ok(msg: str):
    print(f"[OK] {msg}")

def main():
    # --- Setup checks (like your teammate) ---
    if not os.path.exists(DATASET_PATH):
        fail("dataset_template.csv not found")
    df = pd.read_csv(DATASET_PATH)
    if "text" not in df.columns or "intent" not in df.columns:
        fail("dataset_template.csv must contain columns: text,intent")
    if len(df) < 100:
        fail(f"dataset_template.csv must have >= 100 rows (found {len(df)})")
    ok(f"Dataset loaded successfully (rows={len(df)})")

    # train/val are created by preprocess.py (optional check, but good)
    if os.path.exists(TRAIN_PATH) and os.path.exists(VAL_PATH):
        ok("train.csv and val.csv found (preprocess completed)")
    else:
        ok("train.csv/val.csv not found (run preprocess.py if needed)")

    # model check
    if not os.path.exists(MODEL_PATH):
        fail("Model file missing: intent_model_v1.joblib (run train.py)")
    model = joblib.load(MODEL_PATH)
    ok("Model loaded successfully")

    # --- Prediction verification ---
    passed = 0
    failed = 0

    print("\nML INTENT TEST SUITE - FINAL VERIFICATION\n")

    for i, (text, expected) in enumerate(TEST_CASES, start=1):
        pred = model.predict([text])[0]
        if pred == expected:
            ok(f"[{i}/{len(TEST_CASES)}] '{text}' -> {pred}")
            passed += 1
        else:
            print(f"[FAIL] [{i}/{len(TEST_CASES)}] '{text}' -> {pred} (expected {expected})")
            failed += 1

    print("\nTEST RESULTS")
    print(f"Tests Passed: {passed}/{len(TEST_CASES)}")
    print(f"Tests Failed: {failed}/{len(TEST_CASES)}")

    if failed == 0:
        print("\n[OK] ALL TESTS PASSED!\n")
        sys.exit(0)
    else:
        print("\n[FAIL] Some intent tests failed.\n")
        sys.exit(1)

if __name__ == "__main__":
    main()
