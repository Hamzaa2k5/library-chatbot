import unittest

from backend.ml.src.predict import load_model, predict_intent


class PredictIntentRuntimeTests(unittest.TestCase):
    def test_show_me_clean_code_returns_non_fallback_intent(self):
        load_model.cache_clear()

        result = predict_intent("show me Clean Code")

        self.assertNotEqual(result["intent"], "fallback")
        self.assertFalse(result["fallback_used"])
        self.assertGreater(result["confidence"], 0.0)


if __name__ == "__main__":
    unittest.main()
