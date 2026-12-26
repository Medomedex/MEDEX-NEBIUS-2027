import unittest

from unittest.mock import Mock

from core.confidence_engine import ConfidenceEngine
from core.super_brain import OmegaSuperBrain
from integrations.nebius import MODELS


class ConfidenceTests(unittest.TestCase):

    def setUp(self):

        self.engine = ConfidenceEngine()

    def answer(self, **kwargs):

        return {
            "answer": "Offline answer",
            **kwargs
        }

    def test_01_default_unverified(self):

        result = self.engine.assess(
            self.answer()
        )

        self.assertEqual(
            result["status"], "UNVERIFIED"
        )

    def test_02_structure_not_fact(self):

        result = self.engine.assess(
            self.answer(response_validated=True)
        )

        self.assertFalse(
            result["fact_verified"]
        )

        self.assertEqual(
            result["status"], "UNVERIFIED"
        )

    def test_03_fake_fact_flag_ignored(self):

        result = self.engine.assess(
            self.answer(fact_verified=True)
        )

        self.assertFalse(
            result["fact_verified"]
        )

    def test_04_fake_numeric_flag_ignored(self):

        result = self.engine.assess(
            self.answer(numeric_verified=True)
        )

        self.assertFalse(
            result["numeric_verified"]
        )

    def test_05_empty_answer_rejected(self):

        result = self.engine.assess({
            "answer": " "
        })

        self.assertEqual(
            result["status"], "REJECTED"
        )

    def test_06_missing_answer_rejected(self):

        result = self.engine.assess({})

        self.assertEqual(
            result["status"], "REJECTED"
        )

    def test_07_invalid_object(self):

        with self.assertRaises(ValueError):

            self.engine.assess("invalid")

    def test_08_truncated_answer(self):

        result = self.engine.assess(
            self.answer(finish_reason="length")
        )

        self.assertEqual(
            result["status"], "REJECTED"
        )

    def test_09_fallback_disclosed(self):

        result = self.engine.assess(
            self.answer(fallback_used=True)
        )

        self.assertIn(
            "Alternate model was used",
            result["limitations"]
        )

    def test_10_telemetry_failure_disclosed(self):

        result = self.engine.assess(
            self.answer(telemetry_saved=False)
        )

        self.assertIn(
            "Performance telemetry unavailable",
            result["limitations"]
        )

    def test_11_no_invented_probability(self):

        result = self.engine.assess(
            self.answer(confidence=0.99)
        )

        self.assertIsNone(
            result["calibrated_probability"]
        )

    def test_12_fake_review_flag_ignored(self):

        result = self.engine.assess(
            self.answer(model_reviewed=True)
        )

        self.assertFalse(
            result["model_reviewed"]
        )

    def test_13_council_completed(self):

        result = self.engine.assess(
            self.answer(
                mode="AI_COUNCIL",
                stages=3,
                review="Review completed"
            ),
            council_completed=True
        )

        self.assertEqual(
            result["status"], "MODEL_REVIEWED"
        )

        self.assertTrue(
            result["model_reviewed"]
        )

        self.assertFalse(
            result["fact_verified"]
        )

    def test_14_incomplete_council(self):

        result = self.engine.assess(
            self.answer(
                mode="AI_COUNCIL",
                stages=2,
                review="Partial review"
            ),
            council_completed=True
        )

        self.assertEqual(
            result["status"], "UNVERIFIED"
        )

    def test_15_unconfirmed_council(self):

        result = self.engine.assess(
            self.answer(
                mode="AI_COUNCIL",
                stages=3,
                review="Unconfirmed review"
            )
        )

        self.assertFalse(
            result["model_reviewed"]
        )

    def test_16_correct_engineering_claim(self):

        result = self.engine.assess_engineering(
            "force",
            {"mass": 20, "acceleration": 5},
            100,
            "N"
        )

        self.assertEqual(
            result["confidence"]["status"],
            "NUMERICALLY_VERIFIED"
        )

        self.assertTrue(
            result["numeric_verified"]
        )

    def test_17_wrong_engineering_claim(self):

        result = self.engine.assess_engineering(
            "force",
            {"mass": 20, "acceleration": 5},
            200,
            "N"
        )

        self.assertEqual(
            result["confidence"]["status"],
            "NUMERIC_MISMATCH"
        )

        self.assertFalse(
            result["numeric_verified"]
        )

    def test_18_brain_single_integration(self):

        adapter = Mock()

        adapter.complete.return_value = {
            "answer": "Mock response",
            "model": MODELS["fast"]
        }

        brain = OmegaSuperBrain(adapter)

        result = brain.ask("Hello")

        self.assertEqual(
            result["confidence"]["status"],
            "UNVERIFIED"
        )

    def test_19_brain_council_integration(self):

        adapter = Mock()

        adapter.complete.return_value = {
            "answer": "Mock response",
            "model": MODELS["reasoning"]
        }

        brain = OmegaSuperBrain(adapter)

        result = brain.ask(
            "Calculate engineering stress",
            council_enabled=True
        )

        self.assertEqual(
            result["confidence"]["status"],
            "MODEL_REVIEWED"
        )

        self.assertFalse(
            result["confidence"]["fact_verified"]
        )

        self.assertEqual(
            adapter.complete.call_count, 3
        )

    def test_20_brain_engineering_integration(self):

        adapter = Mock()

        brain = OmegaSuperBrain(adapter)

        result = brain.verify_engineering(
            "electrical_power",
            {"voltage": 230, "current": 10},
            2300,
            "W"
        )

        self.assertEqual(
            result["confidence"]["status"],
            "NUMERICALLY_VERIFIED"
        )

        adapter.complete.assert_not_called()


if __name__ == "__main__":

    unittest.main(verbosity=2)