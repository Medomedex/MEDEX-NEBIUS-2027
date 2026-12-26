import unittest
import copy

from unittest.mock import Mock, patch

from core.super_brain import OmegaSuperBrain
from core.research_engine import ResearchEngine
from core.research_evidence import verify_research
from integrations.tavily import TavilyAdapter


class SuperBrainResearchTests(unittest.TestCase):

    def setUp(self):

        self.model_adapter = Mock()

        self.brain = OmegaSuperBrain(
            self.model_adapter,
            None,
            None
        )

        self.model_adapter.reset_mock()

        self.tavily = TavilyAdapter(
            live=False,
            cost_guard=None
        )

        self.engine = ResearchEngine(
            self.tavily
        )

    def sources(self):

        return [
            {
                "title": "Solar Research",
                "url": "https://example.com/a",
                "content": (
                    "Solar energy is renewable. "
                    "Research report A."
                ),
                "score": 0.9
            },
            {
                "title": "Energy Research",
                "url": "https://example.org/b",
                "content": (
                    "Solar energy is renewable. "
                    "Research report B."
                ),
                "score": 0.8
            }
        ]

    def raw(self):

        return {
            "provider": "tavily",
            "sources": self.sources(),
            "source_count": 2,
            "fact_verified": False,
            "research_status": "SUCCESS"
        }

    def report(self):

        return verify_research(
            "solar energy",
            self.raw(),
            claim="Solar energy is renewable"
        )

    def execute(self):

        with patch.object(
            self.engine,
            "research",
            return_value=self.raw()
        ):

            return self.brain.research_with_evidence(
                "solar energy",
                self.engine,
                max_results=5,
                claim="Solar energy is renewable"
            )

    def test_01_research_method_installed(self):

        self.assertTrue(
            callable(self.brain.research_with_evidence)
        )

    def test_02_original_brain_methods_preserved(self):

        self.assertTrue(callable(self.brain.ask))

        self.assertTrue(
            callable(self.brain.verify_engineering)
        )

    def test_03_research_delegation(self):

        with patch.object(
            self.engine,
            "research_verified",
            return_value=self.report()
        ) as method:

            self.brain.research_with_evidence(
                "solar energy",
                self.engine,
                max_results=3,
                claim="Solar energy is renewable"
            )

            method.assert_called_once_with(
                "solar energy",
                max_results=3,
                claim="Solar energy is renewable"
            )

    def test_04_end_to_end_evidence(self):

        response = {
            "provider": "tavily",
            "search_depth": "basic",
            "sources": self.sources(),
            "source_count": 2,
            "reservation_id": None,
            "fact_verified": False
        }

        with patch.object(
            TavilyAdapter,
            "search",
            return_value=response
        ) as mocked_search:

            report = self.brain.research_with_evidence(
                "solar energy",
                self.engine,
                max_results=5,
                claim="Solar energy is renewable"
            )

            self.assertEqual(
                mocked_search.call_count, 1
            )

        self.assertEqual(
            report["mode"], "RESEARCH"
        )

        self.assertEqual(
            report["source_count"], 2
        )

        self.assertEqual(
            report["evidence"]["matching_domains"], 2
        )

    def test_05_citations_preserved(self):

        report = self.execute()

        self.assertEqual(
            len(report["citations"]), 2
        )

        for source, citation in zip(
            report["sources"],
            report["citations"]
        ):

            self.assertEqual(
                source["source_id"],
                citation["source_id"]
            )

    def test_06_no_false_fact_verification(self):

        report = self.execute()

        self.assertFalse(
            report["fact_verified"]
        )

        self.assertFalse(
            report["evidence"]["verified"]
        )

        self.assertFalse(
            report["ai_reasoning_performed"]
        )

        self.assertFalse(
            report["ai_answer_generated"]
        )

    def test_07_no_automatic_model_execution(self):

        with patch.object(
            self.brain,
            "ask",
            side_effect=AssertionError(
                "UNEXPECTED AI EXECUTION"
            )
        ) as ask:

            report = self.execute()

            ask.assert_not_called()

        self.assertEqual(
            self.model_adapter.mock_calls, []
        )

        self.assertFalse(
            report["context"]["automatic_tool_execution"]
        )

    def test_08_invalid_engine_rejected(self):

        with self.assertRaises(TypeError):

            self.brain.research_with_evidence(
                "solar energy",
                None
            )

    def test_09_invalid_question_rejected(self):

        with self.assertRaises(ValueError):

            self.brain.research_with_evidence(
                "   ",
                self.engine
            )

    def test_10_unsafe_context_rejected(self):

        variants = [
            ("context", "automatic_tool_execution"),
            ("context", "source_content_trusted"),
            ("context", "fact_verified"),
            ("evidence", "verified")
        ]

        for section, key in variants:

            with self.subTest(section=section, key=key):

                report = self.report()
                report[section][key] = True

                with patch.object(
                    self.engine,
                    "research_verified",
                    return_value=report
                ):

                    with self.assertRaises(RuntimeError):

                        self.brain.research_with_evidence(
                            "solar energy",
                            self.engine
                        )

    def test_11_upstream_report_preserved(self):

        report = self.report()
        snapshot = copy.deepcopy(report)

        with patch.object(
            self.engine,
            "research_verified",
            return_value=report
        ):

            self.brain.research_with_evidence(
                "solar energy",
                self.engine
            )

        self.assertEqual(report, snapshot)

    def test_12_upstream_failure_preserved(self):

        with patch.object(
            self.engine,
            "research_verified",
            side_effect=RuntimeError(
                "PROVIDER ACCESS BLOCKED"
            )
        ):

            with self.assertRaisesRegex(
                RuntimeError,
                "PROVIDER ACCESS BLOCKED"
            ):

                self.brain.research_with_evidence(
                    "solar energy",
                    self.engine
                )


if __name__ == "__main__":
    unittest.main()
