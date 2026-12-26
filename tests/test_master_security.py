import json
import os
import sqlite3
import tempfile
import unittest
import urllib.error

from contextlib import closing
from pathlib import Path
from unittest.mock import patch, MagicMock, Mock

from integrations.nebius import (
    NebiusAdapter,
    NoRedirect,
    MODELS
)

from core.cost_guard import (
    PersistentCostGuard,
    BudgetExceeded
)

from core.response_validator import (
    ResponseValidationError
)

from core.performance_monitor import (
    ModelPerformanceMonitor
)

from core.audit_logger import (
    AuditLogger,
    AuditIntegrityError
)

from core.super_brain import OmegaSuperBrain


class MasterSecurityTests(unittest.TestCase):

    def setUp(self):

        self.temp = tempfile.TemporaryDirectory()

        self.addCleanup(self.temp.cleanup)

        self.root = Path(self.temp.name)

        self.guard = PersistentCostGuard(
            self.root / "budget.sqlite3"
        )

        self.monitor = ModelPerformanceMonitor(
            self.root / "performance.sqlite3"
        )

        self.logger = AuditLogger(
            self.root / "audit.sqlite3"
        )

        self.adapter = NebiusAdapter(
            live=True,
            max_calls=10,
            cost_guard=self.guard
        )

        self.brain = OmegaSuperBrain(
            self.adapter,
            performance_monitor=self.monitor,
            audit_logger=self.logger
        )

        self.env = patch.dict(
            os.environ,
            {
                "NEBIUS_API_KEY": "MOCK_SECRET_987654",
                "MEDEX_NEBIUS_LIVE": "1"
            },
            clear=True
        )

        self.env.start()
        self.addCleanup(self.env.stop)

        self.http = patch.object(
            self.adapter.opener,
            "open"
        )

        self.mock_http = self.http.start()

        self.addCleanup(self.http.stop)

        self.fast = MODELS["fast"]
        self.reasoning = MODELS["reasoning"]

    def response(
        self,
        model,
        answer="Offline verified structure",
        finish="stop"
    ):

        data = {
            "model": model,
            "choices": [{
                "finish_reason": finish,
                "message": {
                    "role": "assistant",
                    "content": answer
                }
            }],
            "usage": {
                "prompt_tokens": 10,
                "completion_tokens": 20,
                "total_tokens": 30
            }
        }

        response = MagicMock()

        response.__enter__.return_value = response

        response.read.return_value = json.dumps(
            data
        ).encode("utf-8")

        return response

    def http_error(self, code):

        return urllib.error.HTTPError(
            "https://example.invalid",
            code,
            "Mock HTTP error",
            None,
            None
        )

    def test_01_full_single_model_pipeline(self):

        self.mock_http.return_value = (
            self.response(self.fast)
        )

        result = self.brain.ask("Hello")

        self.assertTrue(
            result["response_validated"]
        )

        self.assertTrue(
            result["telemetry_saved"]
        )

        self.assertTrue(
            result["audit_saved"]
        )

        self.assertFalse(
            result["fact_verified"]
        )

        self.assertEqual(
            result["confidence"]["status"],
            "UNVERIFIED"
        )

        self.assertEqual(
            self.guard.summary()["total_calls"],
            1
        )

        self.assertEqual(
            self.logger.verify_integrity()["records"],
            2
        )

        self.mock_http.assert_called_once()

    def test_02_live_approval_required(self):

        os.environ["MEDEX_NEBIUS_LIVE"] = "0"

        with self.assertRaisesRegex(
            RuntimeError,
            "LIVE APPROVAL REQUIRED"
        ):

            self.brain.ask("Hello")

        self.mock_http.assert_not_called()

        self.assertEqual(
            self.guard.summary()["total_calls"],
            0
        )

        self.assertTrue(any(
            row["event"] == "SECURITY_BLOCK"
            for row in self.logger.summary()
        ))

    def test_03_missing_key_blocks_network(self):

        os.environ.pop("NEBIUS_API_KEY")

        with self.assertRaisesRegex(
            RuntimeError,
            "API KEY MISSING"
        ):

            self.brain.ask("Hello")

        self.mock_http.assert_not_called()

        self.assertEqual(
            self.guard.summary()["total_calls"],
            0
        )

    def test_04_budget_blocks_network(self):

        self.guard.daily_calls = 1

        self.guard.reserve(
            self.fast, 100, 100
        )

        with self.assertRaises(BudgetExceeded):

            self.brain.ask("Hello")

        self.mock_http.assert_not_called()

        self.assertEqual(
            self.guard.summary()["total_calls"],
            1
        )

    def test_05_invalid_model_identity(self):

        self.mock_http.return_value = (
            self.response(self.reasoning)
        )

        with self.assertRaises(
            ResponseValidationError
        ):

            self.brain.ask("Hello")

        self.assertEqual(
            self.mock_http.call_count, 1
        )

        summary = self.guard.summary()

        self.assertEqual(
            summary["statuses"]["FAILED"], 1
        )

        self.assertEqual(
            summary["reported_actual_tokens"], 30
        )

    def test_06_truncated_response(self):

        self.mock_http.return_value = (
            self.response(
                self.fast,
                finish="length"
            )
        )

        with self.assertRaises(
            ResponseValidationError
        ):

            self.brain.ask("Hello")

        self.assertEqual(
            self.mock_http.call_count, 1
        )

        self.assertEqual(
            self.guard.summary()["statuses"]["FAILED"],
            1
        )

    def test_07_rate_limit_no_fallback(self):

        self.mock_http.side_effect = (
            self.http_error(429)
        )

        with self.assertRaisesRegex(
            RuntimeError,
            "Nebius HTTP 429"
        ):

            self.brain.ask("Hello")

        self.assertEqual(
            self.mock_http.call_count, 1
        )

        self.assertEqual(
            self.guard.summary()["total_calls"],
            1
        )

    def test_08_full_fallback_pipeline(self):

        self.mock_http.side_effect = [
            self.http_error(503),
            self.response(self.reasoning)
        ]

        result = self.brain.ask("Hello")

        self.assertTrue(
            result["fallback_used"]
        )

        self.assertEqual(
            result["model"],
            self.reasoning
        )

        self.assertEqual(
            result["requested_model"],
            self.fast
        )

        self.assertEqual(
            self.mock_http.call_count, 2
        )

        budget = self.guard.summary()

        self.assertEqual(
            budget["total_calls"], 2
        )

        self.assertEqual(
            budget["statuses"]["FAILED"], 1
        )

        self.assertEqual(
            budget["statuses"]["SUCCESS"], 1
        )

        self.assertEqual(
            self.logger.verify_integrity()["records"],
            5
        )

        self.assertEqual(
            sum(
                row["requests"]
                for row in self.monitor.summary()
            ),
            2
        )

    def test_09_full_council_pipeline(self):

        self.mock_http.side_effect = [
            self.response(
                self.reasoning,
                "Initial draft"
            ),
            self.response(
                self.fast,
                "Critical review"
            ),
            self.response(
                self.reasoning,
                "Corrected answer"
            )
        ]

        result = self.brain.ask(
            "Calculate engineering stress",
            council_enabled=True
        )

        self.assertEqual(
            result["answer"],
            "Corrected answer"
        )

        self.assertEqual(
            result["confidence"]["status"],
            "MODEL_REVIEWED"
        )

        self.assertFalse(
            result["fact_verified"]
        )

        self.assertEqual(
            self.mock_http.call_count, 3
        )

        self.assertEqual(
            self.guard.summary()["total_calls"],
            3
        )

        self.assertEqual(
            self.logger.verify_integrity()["records"],
            6
        )

        self.assertEqual(
            sum(
                row["requests"]
                for row in self.monitor.summary()
            ),
            3
        )

    def test_10_private_data_not_persisted(self):

        self.mock_http.return_value = (
            self.response(
                self.fast,
                "PRIVATE_ANSWER_987654"
            )
        )

        self.brain.ask(
            "PRIVATE_PROMPT_987654"
        )

        forbidden = (
            b"MOCK_SECRET_987654",
            b"PRIVATE_PROMPT_987654",
            b"PRIVATE_ANSWER_987654"
        )

        for database in self.root.glob("*.sqlite3*"):

            raw = database.read_bytes()

            for secret in forbidden:

                self.assertNotIn(secret, raw)

    def test_11_engineering_without_external_ai(self):

        valid = self.brain.verify_engineering(
            "electrical_power",
            {"voltage": 230, "current": 16},
            3680,
            "W"
        )

        invalid = self.brain.verify_engineering(
            "electrical_power",
            {"voltage": 230, "current": 16},
            5000,
            "W"
        )

        self.assertTrue(
            valid["numeric_verified"]
        )

        self.assertFalse(
            invalid["numeric_verified"]
        )

        self.assertFalse(
            valid["fact_verified"]
        )

        self.mock_http.assert_not_called()

        self.assertEqual(
            self.guard.summary()["total_calls"],
            0
        )

        self.assertEqual(
            self.logger.verify_integrity()["records"],
            2
        )

    def test_12_redirect_blocked(self):

        handler = NoRedirect()

        self.assertIsNone(
            handler.redirect_request(
                None,
                None,
                302,
                "Redirect",
                {},
                "https://example.invalid"
            )
        )


if __name__ == "__main__":

    unittest.main(verbosity=2)