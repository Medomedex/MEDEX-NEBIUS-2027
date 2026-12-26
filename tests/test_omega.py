import os
import unittest
import tempfile
from pathlib import Path
from core.cost_guard import PersistentCostGuard

from unittest.mock import patch

from integrations.nebius import (
    NebiusAdapter,
    MODELS
)
from core.model_router import IntelligentRouter
from core.super_brain import OmegaSuperBrain


class MockAdapter:

    def __init__(self):
        self.calls = []

    def complete(self, model, prompt, max_tokens=256):

        self.calls.append({
            "model": model,
            "max_tokens": max_tokens
        })

        answers = [
            "The answer is 42.",
            "Mock critique: check arithmetic.",
            "Mock revised answer: 42."
        ]

        answer = answers[
            min(len(self.calls) - 1, 2)
        ]

        return {
            "answer": answer,
            "model": model,
            "provider": "MOCK_OFFLINE"
        }


class OmegaTests(unittest.TestCase):

    def test_01_fast_routing(self):

        route = IntelligentRouter().route("Hello")

        self.assertEqual(
            route["category"], "fast"
        )

    def test_02_engineering_routing(self):

        route = IntelligentRouter().route(
            "Calculate engineering stress"
        )

        self.assertEqual(
            route["category"], "reasoning"
        )

    def test_03_bosnian_routing(self):

        route = IntelligentRouter().route(
            "Izra\u010dunaj integral"
        )

        self.assertEqual(
            route["category"], "reasoning"
        )

    def test_04_empty_question(self):

        with self.assertRaises(ValueError):
            IntelligentRouter().route("")

    def test_05_live_disabled(self):

        adapter = NebiusAdapter()

        with self.assertRaisesRegex(
            RuntimeError, "LIVE NEBIUS DISABLED"
        ):
            adapter.complete(
                MODELS["fast"], "Hello"
            )

    def test_06_model_allowlist(self):

        adapter = NebiusAdapter()

        with self.assertRaises(ValueError):
            adapter.complete(
                "unknown-model", "Hello"
            )

    def test_07_token_limit(self):

        adapter = NebiusAdapter()

        with self.assertRaises(ValueError):
            adapter.complete(
                MODELS["fast"],
                "Hello",
                max_tokens=9999
            )

    def test_08_single_model(self):

        adapter = MockAdapter()
        brain = OmegaSuperBrain(adapter)

        result = brain.ask("Hello")

        self.assertEqual(
            result["mode"], "SINGLE_MODEL"
        )

        self.assertEqual(len(adapter.calls), 1)

    def test_09_council(self):

        adapter = MockAdapter()
        brain = OmegaSuperBrain(adapter)

        result = brain.ask(
            "Calculate this equation",
            council_enabled=True
        )

        self.assertEqual(
            result["mode"], "AI_COUNCIL"
        )

        self.assertEqual(len(adapter.calls), 3)
        self.assertFalse(result["fact_verified"])

    def test_10_correction(self):

        adapter = MockAdapter()
        brain = OmegaSuperBrain(adapter)

        result = brain.ask(
            "Solve engineering mathematics",
            council_enabled=True
        )

        self.assertEqual(
            result["answer"],
            "Mock revised answer: 42."
        )

    def test_11_explicit_live_approval(self):

        with patch.dict(os.environ, {}, clear=True):

            temp = tempfile.TemporaryDirectory()
            self.addCleanup(temp.cleanup)

            guard = PersistentCostGuard(
                Path(temp.name) / "budget.sqlite3"
            )

            adapter = NebiusAdapter(
                live=True, cost_guard=guard
            )

            with self.assertRaisesRegex(
                RuntimeError,
                "LIVE APPROVAL REQUIRED"
            ):
                adapter.complete(
                    MODELS["fast"], "Hello"
                )

    def test_12_missing_key(self):

        with patch.dict(
            os.environ,
            {"MEDEX_NEBIUS_LIVE": "1"},
            clear=True
        ):

            temp = tempfile.TemporaryDirectory()
            self.addCleanup(temp.cleanup)

            guard = PersistentCostGuard(
                Path(temp.name) / "budget.sqlite3"
            )

            adapter = NebiusAdapter(
                live=True, cost_guard=guard
            )

            with self.assertRaisesRegex(
                RuntimeError,
                "API KEY MISSING"
            ):
                adapter.complete(
                    MODELS["fast"], "Hello"
                )

    def test_13_council_disabled_by_default(self):

        adapter = MockAdapter()
        brain = OmegaSuperBrain(adapter)

        result = brain.ask(
            "Calculate engineering stress"
        )

        self.assertEqual(
            result["mode"], "SINGLE_MODEL"
        )

        self.assertEqual(len(adapter.calls), 1)

    def test_14_input_limit(self):

        adapter = NebiusAdapter()

        with self.assertRaises(ValueError):
            adapter.complete(
                MODELS["fast"], "a" * 17000
            )

    def test_15_invalid_budget(self):

        with self.assertRaises(ValueError):
            NebiusAdapter(max_calls=100)


if __name__ == "__main__":
    unittest.main(verbosity=2)