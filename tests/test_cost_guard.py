import os
import unittest
import tempfile

from pathlib import Path
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor

from core.cost_guard import (
    PersistentCostGuard,
    BudgetExceeded
)

from integrations.nebius import (
    NebiusAdapter,
    MODELS
)


class CostGuardTests(unittest.TestCase):

    def setUp(self):

        self.temp = tempfile.TemporaryDirectory()

        self.database = (
            Path(self.temp.name) / "budget.sqlite3"
        )

    def tearDown(self):

        self.temp.cleanup()

    def guard(self, **kwargs):

        return PersistentCostGuard(
            self.database, **kwargs
        )

    def test_01_database_creation(self):

        self.guard()

        self.assertTrue(self.database.exists())

    def test_02_reservation(self):

        guard = self.guard()

        rid = guard.reserve("model", 100, 50)

        self.assertGreater(rid, 0)
        self.assertEqual(
            guard.summary()["total_calls"], 1
        )

    def test_03_persistence(self):

        first = self.guard()

        first.reserve("model", 100, 50)

        second = self.guard()

        self.assertEqual(
            second.summary()["total_calls"], 1
        )

    def test_04_daily_call_limit(self):

        guard = self.guard(daily_calls=1)

        guard.reserve("model", 10, 10)

        with self.assertRaises(BudgetExceeded):

            guard.reserve("model", 10, 10)

    def test_05_total_call_limit(self):

        guard = self.guard(total_calls=1)

        guard.reserve("model", 10, 10)

        with self.assertRaises(BudgetExceeded):

            guard.reserve("model", 10, 10)

    def test_06_daily_token_limit(self):

        guard = self.guard(daily_tokens=100)

        with self.assertRaises(BudgetExceeded):

            guard.reserve("model", 100, 50)

    def test_07_total_token_limit(self):

        guard = self.guard(total_tokens=100)

        with self.assertRaises(BudgetExceeded):

            guard.reserve("model", 100, 50)

    def test_08_success(self):

        guard = self.guard()

        rid = guard.reserve("model", 100, 50)

        guard.finish(rid, True, 120)

        summary = guard.summary()

        self.assertEqual(
            summary["statuses"]["SUCCESS"], 1
        )

        self.assertEqual(
            summary["reported_actual_tokens"], 120
        )

    def test_09_failed_request_retained(self):

        guard = self.guard()

        rid = guard.reserve("model", 100, 50)

        guard.finish(rid, False)

        summary = guard.summary()

        self.assertEqual(
            summary["statuses"]["FAILED"], 1
        )

        self.assertEqual(
            summary["total_calls"], 1
        )

    def test_10_invalid_tokens(self):

        guard = self.guard()

        with self.assertRaises(ValueError):

            guard.reserve("model", -10, 100)

    def test_11_double_finish_blocked(self):

        guard = self.guard()

        rid = guard.reserve("model", 10, 10)

        guard.finish(rid, True, 15)

        with self.assertRaises(ValueError):

            guard.finish(rid, True, 15)

    def test_12_concurrent_limit(self):

        guard = self.guard(daily_calls=5)

        def reserve_once(_):

            try:
                guard.reserve("model", 10, 10)
                return True

            except BudgetExceeded:
                return False

        with ThreadPoolExecutor(
            max_workers=8
        ) as executor:

            results = list(
                executor.map(reserve_once, range(20))
            )

        self.assertEqual(sum(results), 5)

        self.assertEqual(
            guard.summary()["daily_calls"], 5
        )

    def test_13_no_secret_storage(self):

        guard = self.guard()

        with patch.dict(
            os.environ,
            {"NEBIUS_API_KEY": "TEST_SECRET_123"}
        ):

            guard.reserve("model", 100, 50)

        raw = self.database.read_bytes()

        self.assertNotIn(
            b"TEST_SECRET_123", raw
        )

    def test_14_actual_usage_above_reservation(self):

        guard = self.guard(daily_tokens=100)

        rid = guard.reserve("model", 20, 20)

        guard.finish(rid, True, 120)

        self.assertEqual(
            guard.summary()["total_reserved_tokens"],
            120
        )

        with self.assertRaises(BudgetExceeded):

            guard.reserve("model", 1, 1)

    def test_15_adapter_offline_lock(self):

        guard = self.guard()

        adapter = NebiusAdapter(cost_guard=guard)

        with self.assertRaisesRegex(
            RuntimeError, "LIVE NEBIUS DISABLED"
        ):

            adapter.complete(
                MODELS["fast"], "Hello"
            )

        self.assertEqual(
            guard.summary()["total_calls"], 0
        )

    def test_16_live_requires_guard(self):

        with self.assertRaisesRegex(
            ValueError, "PERSISTENT COST GUARD REQUIRED"
        ):

            NebiusAdapter(live=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)