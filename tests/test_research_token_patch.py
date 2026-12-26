import json
import unittest

from unittest.mock import Mock, patch

from core.super_brain import OmegaSuperBrain
from core.final_research import research_and_reason


class StopAfterRouting(Exception):
    pass


class ResearchTokenPatchTests(unittest.TestCase):

    def setUp(self):
        self.brain = OmegaSuperBrain(Mock(), None, None)

    def test_01_default_ask_preserved(self):

        question = "Hello"

        with patch.object(
            self.brain.fallback,
            "complete",
            side_effect=StopAfterRouting
        ) as complete:

            with self.assertRaises(StopAfterRouting):
                self.brain.ask(question)

            complete.assert_called_once_with(
                model=self.brain.router.route(question)["model"],
                prompt=question
            )

    def test_02_research_token_and_route(self):

        question = "What is solar energy?"
        prompt = "Research context " * 100

        with patch.object(
            self.brain.fallback,
            "complete",
            side_effect=StopAfterRouting
        ) as complete:

            with self.assertRaises(StopAfterRouting):

                self.brain.ask(
                    prompt,
                    council_enabled=False,
                    max_tokens=512,
                    routing_question=question
                )

            complete.assert_called_once_with(
                model=self.brain.router.route(question)["model"],
                prompt=prompt,
                max_tokens=512
            )

    def test_03_invalid_token_limits(self):

        with patch.object(
            self.brain.fallback, "complete"
        ) as complete:

            for invalid in (0, 513, -1, True, "512"):

                with self.subTest(value=invalid):

                    with self.assertRaises(ValueError):
                        self.brain.ask(
                            "Hello",
                            max_tokens=invalid
                        )

            complete.assert_not_called()

    def test_04_research_chain_configuration(self):

        question = "What is solar energy?"

        report = {
            "fact_verified": False,
            "context": {
                "automatic_tool_execution": False,
                "source_content_trusted": False,
                "fact_verified": False
            },
            "sources": [{
                "source_id": 1,
                "title": "Synthetic test",
                "url": "https://example.com/",
                "content": "Solar energy is renewable.",
                "trusted": False
            }]
        }

        response = {
            "answer": json.dumps({
                "claims": [{
                    "claim": "Solar energy is renewable.",
                    "source_id": 1,
                    "quote": "Solar energy is renewable."
                }]
            }),
            "model": "mock"
        }

        with patch.object(
            self.brain,
            "research_with_evidence",
            return_value=report
        ), patch.object(
            self.brain,
            "ask",
            return_value=response
        ) as ask:

            result = research_and_reason(
                self.brain, Mock(), question
            )

        self.assertEqual(
            ask.call_args.kwargs["max_tokens"], 512
        )

        self.assertEqual(
            ask.call_args.kwargs["routing_question"],
            question
        )

        self.assertFalse(
            ask.call_args.kwargs["council_enabled"]
        )

        self.assertIn(
            "Return at most 1 relevant claim",
            ask.call_args.args[0]
        )

        self.assertTrue(result["quote_check_passed"])
        self.assertFalse(result["fact_verified"])
