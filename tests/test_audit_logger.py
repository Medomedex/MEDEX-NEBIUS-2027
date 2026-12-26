import sqlite3
import tempfile
import unittest

from contextlib import closing
from pathlib import Path
from unittest.mock import Mock
from concurrent.futures import ThreadPoolExecutor

from core.audit_logger import (
    AuditLogger,
    AuditedAdapter,
    AuditIntegrityError
)

from core.super_brain import OmegaSuperBrain
from core.cost_guard import BudgetExceeded
from integrations.nebius import MODELS


class AuditTests(unittest.TestCase):

    def setUp(self):

        self.temp = tempfile.TemporaryDirectory()

        self.database = (
            Path(self.temp.name) / "audit.sqlite3"
        )

        self.logger = AuditLogger(self.database)

        self.model = MODELS["fast"]

        self.adapter = Mock()

        self.adapter.complete.return_value = {
            "answer": "Offline answer",
            "model": self.model
        }

    def tearDown(self):

        self.temp.cleanup()

    def record(self):

        return self.logger.record(
            "AI_REQUEST",
            "STARTED",
            model=self.model
        )

    def test_01_database_creation(self):

        self.assertTrue(self.database.exists())

    def test_02_empty_integrity(self):

        result = self.logger.verify_integrity()

        self.assertTrue(result["integrity"])
        self.assertEqual(result["records"], 0)

    def test_03_event_record(self):

        self.assertEqual(self.record(), 1)

    def test_04_sequence(self):

        self.assertEqual(self.record(), 1)
        self.assertEqual(self.record(), 2)

    def test_05_hash_chain(self):

        for _ in range(10):
            self.record()

        result = self.logger.verify_integrity()

        self.assertTrue(result["integrity"])
        self.assertEqual(result["records"], 10)

    def test_06_persistence(self):

        self.record()

        reopened = AuditLogger(self.database)

        self.assertEqual(
            reopened.verify_integrity()["records"],
            1
        )

    def test_07_modified_record_detected(self):

        self.record()

        with closing(sqlite3.connect(
            self.database
        )) as conn:

            with conn:

                conn.execute("""
                    UPDATE audit_events
                    SET status = 'SUCCESS'
                    WHERE id = 1
                """)

        with self.assertRaises(
            AuditIntegrityError
        ):

            self.logger.verify_integrity()

    def test_08_deleted_middle_record(self):

        for _ in range(3):
            self.record()

        with closing(sqlite3.connect(
            self.database
        )) as conn:

            with conn:

                conn.execute("""
                    DELETE FROM audit_events
                    WHERE id = 2
                """)

        with self.assertRaises(
            AuditIntegrityError
        ):

            self.logger.verify_integrity()

    def test_09_invalid_event(self):

        with self.assertRaises(ValueError):

            self.logger.record(
                "UNKNOWN", "SUCCESS"
            )

    def test_10_invalid_status(self):

        with self.assertRaises(ValueError):

            self.logger.record(
                "AI_REQUEST", "UNKNOWN"
            )

    def test_11_invalid_model(self):

        with self.assertRaises(ValueError):

            self.logger.record(
                "AI_REQUEST",
                "STARTED",
                model="unknown"
            )

    def test_12_invalid_duration(self):

        with self.assertRaises(ValueError):

            self.logger.record(
                "AI_RESPONSE",
                "SUCCESS",
                duration_ms=-1
            )

    def test_13_secret_error_not_stored(self):

        self.logger.record(
            "AI_FAILURE",
            "FAILED",
            error_type="SECRET_API_KEY_12345"
        )

        self.assertNotIn(
            b"SECRET_API_KEY_12345",
            self.database.read_bytes()
        )

    def test_14_concurrent_events(self):

        with ThreadPoolExecutor(
            max_workers=8
        ) as executor:

            ids = list(
                executor.map(
                    lambda _: self.record(),
                    range(30)
                )
            )

        self.assertEqual(
            sorted(ids),
            list(range(1, 31))
        )

        self.assertEqual(
            self.logger.verify_integrity()["records"],
            30
        )

    def test_15_audited_adapter_success(self):

        adapter = AuditedAdapter(
            self.adapter, self.logger
        )

        result = adapter.complete(
            self.model,
            "PRIVATE_PROMPT_12345"
        )

        self.assertTrue(result["audit_saved"])

        self.assertEqual(
            self.logger.verify_integrity()["records"],
            2
        )

        self.assertNotIn(
            b"PRIVATE_PROMPT_12345",
            self.database.read_bytes()
        )

    def test_16_budget_block(self):

        self.adapter.complete.side_effect = (
            BudgetExceeded("DAILY CALL LIMIT")
        )

        adapter = AuditedAdapter(
            self.adapter, self.logger
        )

        with self.assertRaises(BudgetExceeded):

            adapter.complete(self.model, "Hello")

        events = self.logger.summary()

        self.assertTrue(any(
            row["event"] == "SECURITY_BLOCK"
            for row in events
        ))

    def test_17_failed_initial_audit_blocks_call(self):

        logger = Mock()

        logger.record.side_effect = (
            OSError("Audit unavailable")
        )

        adapter = AuditedAdapter(
            self.adapter, logger
        )

        with self.assertRaises(OSError):

            adapter.complete(self.model, "Hello")

        self.adapter.complete.assert_not_called()

    def test_18_final_audit_failure_no_retry(self):

        logger = Mock()

        logger.record.side_effect = [
            1,
            OSError("Audit unavailable")
        ]

        adapter = AuditedAdapter(
            self.adapter, logger
        )

        result = adapter.complete(
            self.model, "Hello"
        )

        self.assertFalse(result["audit_saved"])

        self.adapter.complete.assert_called_once()

    def test_19_brain_integration(self):

        brain = OmegaSuperBrain(
            self.adapter,
            audit_logger=self.logger
        )

        result = brain.ask("Hello")

        self.assertTrue(result["audit_saved"])

        self.assertEqual(
            self.logger.verify_integrity()["records"],
            2
        )

    def test_20_engineering_audit(self):

        brain = OmegaSuperBrain(
            self.adapter,
            audit_logger=self.logger
        )

        result = brain.verify_engineering(
            "force",
            {"mass": 10, "acceleration": 5},
            50,
            "N"
        )

        self.assertTrue(result["numeric_verified"])

        self.assertTrue(any(
            row["event"] == "ENGINEERING_CHECK"
            for row in self.logger.summary()
        ))

        self.adapter.complete.assert_not_called()

    def test_21_fallback_audit(self):

        self.adapter.complete.side_effect = [
            RuntimeError("Nebius HTTP 503"),
            {
                "answer": "Fallback answer",
                "model": MODELS["reasoning"]
            }
        ]

        brain = OmegaSuperBrain(
            self.adapter,
            audit_logger=self.logger
        )

        result = brain.ask("Hello")

        self.assertTrue(result["fallback_used"])

        self.assertTrue(any(
            row["event"] == "FALLBACK_USED"
            for row in self.logger.summary()
        ))

        self.assertEqual(
            self.logger.verify_integrity()["records"],
            5
        )

    def test_22_council_audit(self):

        brain = OmegaSuperBrain(
            self.adapter,
            audit_logger=self.logger
        )

        brain.ask(
            "Calculate engineering stress",
            council_enabled=True
        )

        self.assertEqual(
            self.logger.verify_integrity()["records"],
            6
        )


if __name__ == "__main__":

    unittest.main(verbosity=2)