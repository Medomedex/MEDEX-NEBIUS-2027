import unittest

from core.research_request_policy import (
    compact_research_mode,
    apply_research_policy
)

GLM = "zai-org/GLM-5.4"

DEEPSEEK = (
    "deepseek-ai/DeepSeek-V4.1-Flash-1017-fast"
)


class UniversalReasoningTests(unittest.TestCase):

    def test_01_deepseek_compact_mode(self):

        payload = {"max_tokens": 512}

        with compact_research_mode():

            apply_research_policy(
                payload, DEEPSEEK
            )

        self.assertEqual(
            payload["reasoning_effort"], "none"
        )

        self.assertEqual(
            payload["max_tokens"], 512
        )

    def test_02_glm_compact_mode(self):

        payload = {"max_tokens": 512}

        with compact_research_mode():

            apply_research_policy(payload, GLM)

        self.assertEqual(
            payload["reasoning_effort"], "none"
        )

    def test_03_default_reasoning_preserved(self):

        for model in (GLM, DEEPSEEK):

            payload = {"max_tokens": 256}

            apply_research_policy(payload, model)

            self.assertNotIn(
                "reasoning_effort", payload
            )

    def test_04_unknown_model_unchanged(self):

        payload = {"max_tokens": 512}

        with compact_research_mode():

            apply_research_policy(
                payload, "unknown-model"
            )

        self.assertNotIn(
            "reasoning_effort", payload
        )

    def test_05_context_restored_after_error(self):

        with self.assertRaises(RuntimeError):

            with compact_research_mode():

                raise RuntimeError("TEST")

        payload = {}

        apply_research_policy(payload, DEEPSEEK)

        self.assertNotIn(
            "reasoning_effort", payload
        )

    def test_06_nested_context_restored(self):

        with compact_research_mode():

            with compact_research_mode():
                pass

            payload = {}

            apply_research_policy(
                payload, DEEPSEEK
            )

            self.assertEqual(
                payload["reasoning_effort"], "none"
            )

        payload = {}

        apply_research_policy(payload, DEEPSEEK)

        self.assertNotIn(
            "reasoning_effort", payload
        )
