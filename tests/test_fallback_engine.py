import unittest

from unittest.mock import Mock

from integrations.nebius import (
    NebiusAdapter,
    MODELS
)

from core.fallback_engine import IntelligentFallback
from core.super_brain import OmegaSuperBrain
from core.cost_guard import BudgetExceeded
from core.response_validator import ResponseValidationError


class FallbackTests(unittest.TestCase):

    def setUp(self):

        self.fast = MODELS["fast"]
        self.reasoning = MODELS["reasoning"]

        self.adapter = Mock()

        self.engine = IntelligentFallback(
            self.adapter
        )

    def response(self, model):

        return {
            "answer": "Offline test answer",
            "model": model,
            "provider": "MOCK_OFFLINE"
        }

    def test_01_primary_success(self):

        self.adapter.complete.return_value = (
            self.response(self.fast)
        )

        result = self.engine.complete(
            self.fast, "Hello"
        )

        self.assertFalse(result["fallback_used"])
        self.assertEqual(result["model"], self.fast)
        self.assertEqual(self.adapter.complete.call_count, 1)

    def test_02_fallback_on_503(self):

        self.adapter.complete.side_effect = [
            RuntimeError("Nebius HTTP 503"),
            self.response(self.fast)
        ]

        result = self.engine.complete(
            self.reasoning, "Calculate stress"
        )

        self.assertTrue(result["fallback_used"])
        self.assertEqual(result["model"], self.fast)
        self.assertEqual(
            result["requested_model"],
            self.reasoning
        )
        self.assertEqual(self.adapter.complete.call_count, 2)

    def test_03_fallback_on_502(self):

        self.adapter.complete.side_effect = [
            RuntimeError("Nebius HTTP 502"),
            self.response(self.reasoning)
        ]

        result = self.engine.complete(
            self.fast, "Hello"
        )

        self.assertTrue(result["fallback_used"])
        self.assertEqual(
            result["model"],
            self.reasoning
        )

    def test_04_fallback_on_504(self):

        self.adapter.complete.side_effect = [
            RuntimeError("Nebius HTTP 504"),
            self.response(self.fast)
        ]

        result = self.engine.complete(
            self.reasoning, "Calculate"
        )

        self.assertTrue(result["fallback_used"])

    def test_05_authentication_no_fallback(self):

        for code in (401, 403):

            with self.subTest(code=code):

                self.adapter.reset_mock()

                self.adapter.complete.side_effect = (
                    RuntimeError(f"Nebius HTTP {code}")
                )

                with self.assertRaises(RuntimeError):

                    self.engine.complete(
                        self.fast, "Hello"
                    )

                self.assertEqual(
                    self.adapter.complete.call_count, 1
                )

    def test_06_rate_limit_no_fallback(self):

        self.adapter.complete.side_effect = (
            RuntimeError("Nebius HTTP 429")
        )

        with self.assertRaises(RuntimeError):

            self.engine.complete(
                self.fast, "Hello"
            )

        self.assertEqual(self.adapter.complete.call_count, 1)

    def test_07_budget_no_fallback(self):

        self.adapter.complete.side_effect = (
            BudgetExceeded("DAILY CALL LIMIT REACHED")
        )

        with self.assertRaises(BudgetExceeded):

            self.engine.complete(
                self.fast, "Hello"
            )

        self.assertEqual(self.adapter.complete.call_count, 1)

    def test_08_invalid_response_no_fallback(self):

        self.adapter.complete.side_effect = (
            ResponseValidationError("MODEL IDENTITY MISMATCH")
        )

        with self.assertRaises(ResponseValidationError):

            self.engine.complete(
                self.fast, "Hello"
            )

        self.assertEqual(self.adapter.complete.call_count, 1)

    def test_09_maximum_two_attempts(self):

        self.adapter.complete.side_effect = [
            RuntimeError("Nebius HTTP 503"),
            RuntimeError("Nebius HTTP 503")
        ]

        with self.assertRaises(RuntimeError):

            self.engine.complete(
                self.fast, "Hello"
            )

        self.assertEqual(self.adapter.complete.call_count, 2)

    def test_10_unknown_model_rejected(self):

        with self.assertRaises(ValueError):

            self.engine.complete(
                "unknown-model", "Hello"
            )

        self.adapter.complete.assert_not_called()

    def test_11_live_lock_preserved(self):

        adapter = NebiusAdapter()

        engine = IntelligentFallback(adapter)

        with self.assertRaisesRegex(
            RuntimeError,
            "LIVE NEBIUS DISABLED"
        ):

            engine.complete(
                self.fast, "Hello"
            )

        self.assertEqual(adapter.calls, 0)

    def test_12_super_brain_integration(self):

        self.adapter.complete.side_effect = [
            RuntimeError("Nebius HTTP 503"),
            self.response(self.reasoning)
        ]

        brain = OmegaSuperBrain(self.adapter)

        result = brain.ask("Hello")

        self.assertTrue(result["fallback_used"])
        self.assertEqual(result["mode"], "SINGLE_MODEL")

        self.assertEqual(
            result["model"],
            self.reasoning
        )

        self.assertEqual(
            result["routing"]["model"],
            self.fast
        )

        self.assertFalse(result["fact_verified"])


if __name__ == "__main__":

    unittest.main(verbosity=2)