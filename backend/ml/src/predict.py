import joblib

MODEL_PATH = "backend/ml/models/intent_model_v1.joblib"

def main():
    model = joblib.load(MODEL_PATH)
    print("Type a message (type 'exit' to quit)")

    while True:
        text = input("> ").strip()
        if text.lower() == "exit":
            break

        pred = model.predict([text])[0]
        probs = model.predict_proba([text])[0]
        confidence = float(max(probs))

        print({"intent": pred, "confidence": round(confidence, 3)})

if __name__ == "__main__":
    main()
