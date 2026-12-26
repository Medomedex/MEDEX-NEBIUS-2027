import unittest
import tempfile

from pathlib import Path
from unittest.mock import Mock

from integrations.nebius import MODELS

from core.performance_monitor import (
    ModelPerformanceMonitor,
    MonitoredAdapter
)

from core.super_brain import OmegaSuperBrain


class PerformanceTests(unittest.TestCase):

    def setUp(self):

        self.temp = tempfile.TemporaryDirectory()

        self.database = (
            Path(self.temp.name) /
            "performance.sqlite3"
        )

        self.monitor = ModelPerformanceMonitor(
            self.database
        )

        self.model = MODELS["fast"]

        self.adapter = Mock()

        self.adapter.complete.return_value = {
            "answer": "Offline answer",
            "model": self.model,
            "provider": "MOCK_OFFLINE",
            "usage": {
                "prompt_tokens": 10,
                "completion_tokens": 20,
                "total_tokens": 30
            }
        }

    def tearDown(self):

        self.temp.cleanup()

    def test_01_database_creation(self):

        self.assertTrue(self.database.exists())

    def test_02_empty_summary(self):

        self.assertEqual(
            self.monitor.summary(), []
        )

    def test_03_success_record(self):

        self.monitor.record(
            self.model, True, 100
        )

        result = self.monitor.summary()[0]

        self.assertEqual(result["successful"], 1)
        self.assertEqual(
            result["success_rate_percent"], 100
        )

    def test_04_failure_record(self):

        self.monitor.record(
            self.model, False, 50,
            error_type="RuntimeError"
        )

        result = self.monitor.summary()[0]

        self.assertEqual(result["failed"], 1)

    def test_05_latency_calculation(self):

        self.monitor.record(
            self.model, True, 100
        )

        self.monitor.record(
            self.model, True, 300
        )

        result = self.monitor.summary()[0]

        self.assertEqual(
            result["average_latency_ms"], 200
        )

        self.assertEqual(
            result["minimum_latency_ms"], 100
        )

        self.assertEqual(
            result["maximum_latency_ms"], 300
        )

    def test_06_success_rate(self):

        for value in (True, True, True, False):

            self.monitor.record(
                self.model, value, 100
            )

        self.assertEqual(
            self.monitor.summary()[0][
                "success_rate_percent"
            ],
            75
        )

    def test_07_token_accounting(self):

        self.monitor.record(
            self.model, True, 100,
            usage={"total_tokens": 120}
        )

        self.assertEqual(
            self.monitor.summary()[0][
                "reported_total_tokens"
            ],
            120
        )

    def test_08_unknown_usage(self):

        self.monitor.record(
            self.model, True, 100
        )

        result = self.monitor.summary()[0]

        self.assertIsNone(
            result["reported_total_tokens"]
        )

        self.assertEqual(
            result["requests_with_usage"], 0
        )

    def test_09_persistence(self):

        self.monitor.record(
            self.model, True, 100
        )

        reopened = ModelPerformanceMonitor(
            self.database
        )

        self.assertEqual(
            reopened.summary()[0]["requests"], 1
        )

    def test_10_invalid_latency(self):

        for value in (
            -1, float("nan"), float("inf"), True
        ):

            with self.subTest(value=value):

                with self.assertRaises(ValueError):

                    self.monitor.record(
                        self.model, True, value
                    )

    def test_11_invalid_model(self):

        with self.assertRaises(ValueError):

            self.monitor.record(
                "unknown", True, 10
            )

    def test_12_secret_not_stored(self):

        self.monitor.record(
            self.model, False, 10,
            error_type="SECRET_API_KEY_12345"
        )

        self.assertNotIn(
            b"SECRET_API_KEY_12345",
            self.database.read_bytes()
        )

    def test_13_monitored_adapter_success(self):

        wrapper = MonitoredAdapter(
            self.adapter, self.monitor
        )

        result = wrapper.complete(
            self.model, "PRIVATE_PROMPT_98765"
        )

        self.assertTrue(
            result["telemetry_saved"]
        )

        self.assertEqual(
            self.monitor.summary()[0]["requests"], 1
        )

        self.assertNotIn(
            b"PRIVATE_PROMPT_98765",
            self.database.read_bytes()
        )

    def test_14_monitored_adapter_failure(self):

        self.adapter.complete.side_effect = (
            RuntimeError("PRIVATE_ERROR")
        )

        wrapper = MonitoredAdapter(
            self.adapter, self.monitor
        )

        with self.assertRaises(RuntimeError):

            wrapper.complete(
                self.model, "Hello"
            )

        self.assertEqual(
            self.monitor.summary()[0]["failed"], 1
        )

    def test_15_model_separation(self):

        for model in MODELS.values():

            self.monitor.record(
                model, True, 100
            )

        self.assertEqual(
            len(self.monitor.summary()), 2
        )

    def test_16_effective_throughput(self):

        self.monitor.record(
            self.model, True, 1000,
            usage={
                "completion_tokens": 50,
                "total_tokens": 100
            }
        )

        self.assertEqual(
            self.monitor.summary()[0][
                "effective_output_tokens_per_second"
            ],
            50
        )

    def test_17_brain_integration(self):

        brain = OmegaSuperBrain(
            self.adapter,
            performance_monitor=self.monitor
        )

        result = brain.ask("Hello")

        self.assertTrue(
            result["telemetry_saved"]
        )

        self.assertEqual(
            self.monitor.summary()[0]["requests"],
            1
        )

    def test_18_fallback_measurement(self):

        self.adapter.complete.side_effect = [
            RuntimeError("Nebius HTTP 503"),
            {
                "answer": "Fallback answer",
                "model": MODELS["reasoning"]
            }
        ]

        brain = OmegaSuperBrain(
            self.adapter,
            performance_monitor=self.monitor
        )

        result = brain.ask("Hello")

        self.assertTrue(result["fallback_used"])

        summary = self.monitor.summary()

        self.assertEqual(
            sum(x["requests"] for x in summary), 2
        )

        self.assertEqual(
            sum(x["failed"] for x in summary), 1
        )

    def test_19_telemetry_failure_no_retry(self):

        monitor = Mock()

        monitor.record.side_effect = (
            OSError("Database unavailable")
        )

        wrapper = MonitoredAdapter(
            self.adapter, monitor
        )

        result = wrapper.complete(
            self.model, "Hello"
        )

        self.assertFalse(
            result["telemetry_saved"]
        )

        self.adapter.complete.assert_called_once()

    def test_20_council_measurement(self):

        brain = OmegaSuperBrain(
            self.adapter,
            performance_monitor=self.monitor
        )

        brain.ask(
            "Calculate engineering stress",
            council_enabled=True
        )

        self.assertEqual(
            sum(
                row["requests"]
                for row in self.monitor.summary()
            ),
            3
        )


if __name__ == "__main__":

    unittest.main(verbosity=2)