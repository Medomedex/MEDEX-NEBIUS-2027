import json
import os
import tempfile
import unittest

from pathlib import Path
from unittest.mock import patch, MagicMock

from core.response_validator import (
    ResponseValidator,
    ResponseValidationError
)

from core.cost_guard import PersistentCostGuard
from integrations.nebius import NebiusAdapter, MODELS


class ValidatorTests(unittest.TestCase):

    def setUp(self):

        self.validator = ResponseValidator()
        self.model = MODELS["fast"]

    def valid(self):

        return {
            "model": self.model,
            "choices": [
                {
                    "finish_reason": "stop",
                    "message": {
                        "role": "assistant",
                        "content": "Valid AI answer"
                    }
                }
            ],
            "usage": {
                "prompt_tokens": 10,
                "completion_tokens": 20,
                "total_tokens": 30
            }
        }

    def reject(self, data):

        with self.assertRaises(
            ResponseValidationError
        ):
            self.validator.validate(
                data, self.model
            )

    def test_01_valid_response(self):

        result = self.validator.validate(
            self.valid(), self.model
        )

        self.assertTrue(
            result["response_validated"]
        )

        self.assertFalse(
            result["fact_verified"]
        )

    def test_02_invalid_json(self):

        with self.assertRaises(
            ResponseValidationError
        ):
            self.validator.parse(b"invalid json")

    def test_03_empty_response(self):

        with self.assertRaises(
            ResponseValidationError
        ):
            self.validator.parse(b"")

    def test_04_oversized_response(self):

        with self.assertRaises(
            ResponseValidationError
        ):
            self.validator.parse(
                b"x" * 1048577
            )

    def test_05_invalid_root(self):

        with self.assertRaises(
            ResponseValidationError
        ):
            self.validator.parse(b"[]")

    def test_06_provider_error(self):

        with self.assertRaises(
            ResponseValidationError
        ):
            self.validator.parse(
                b'{"error":{"message":"failed"}}'
            )

    def test_07_model_mismatch(self):

        data = self.valid()
        data["model"] = "unexpected-model"

        self.reject(data)

    def test_08_missing_choices(self):

        data = self.valid()
        del data["choices"]

        self.reject(data)

    def test_09_empty_answer(self):

        data = self.valid()

        data["choices"][0]["message"][
            "content"
        ] = " "

        self.reject(data)

    def test_10_truncated_response(self):

        data = self.valid()

        data["choices"][0][
            "finish_reason"
        ] = "length"

        self.reject(data)

    def test_11_unexpected_tool_call(self):

        data = self.valid()

        data["choices"][0]["message"][
            "tool_calls"
        ] = [{"id": "test"}]

        self.reject(data)

    def test_12_negative_usage(self):

        data = self.valid()

        data["usage"]["total_tokens"] = -1

        self.reject(data)

    def test_13_usage_mismatch(self):

        data = self.valid()

        data["usage"]["total_tokens"] = 999

        self.reject(data)

    def test_14_boolean_usage(self):

        data = self.valid()

        data["usage"]["total_tokens"] = True

        self.reject(data)

    def test_15_wrong_role(self):

        data = self.valid()

        data["choices"][0]["message"][
            "role"
        ] = "system"

        self.reject(data)

    def test_16_duplicate_json_key(self):

        with self.assertRaises(
            ResponseValidationError
        ):
            self.validator.parse(
                b'{"model":"a","model":"b"}'
            )

    def test_17_invalid_constant(self):

        with self.assertRaises(
            ResponseValidationError
        ):
            self.validator.parse(
                b'{"usage":NaN}'
            )

    def test_18_missing_usage_allowed(self):

        data = self.valid()

        del data["usage"]

        result = self.validator.validate(
            data, self.model
        )

        self.assertEqual(
            result["usage"], {}
        )

    def test_19_invalid_utf8(self):

        with self.assertRaises(
            ResponseValidationError
        ):
            self.validator.parse(b"\xff")

    def test_20_oversized_answer(self):

        data = self.valid()

        data["choices"][0]["message"][
            "content"
        ] = "a" * 20001

        self.reject(data)

    def test_21_mock_adapter_success(self):

        with tempfile.TemporaryDirectory() as tmp:

            guard = PersistentCostGuard(
                Path(tmp) / "budget.sqlite3"
            )

            adapter = NebiusAdapter(
                live=True,
                cost_guard=guard
            )

            response = MagicMock()

            response.__enter__.return_value = response

            response.read.return_value = json.dumps(
                self.valid()
            ).encode("utf-8")

            with patch.dict(
                os.environ,
                {
                    "NEBIUS_API_KEY": "TEST_ONLY",
                    "MEDEX_NEBIUS_LIVE": "1"
                },
                clear=True
            ):

                with patch.object(
                    adapter.opener,
                    "open",
                    return_value=response
                ) as mocked:

                    result = adapter.complete(
                        self.model, "Hello"
                    )

                    mocked.assert_called_once()

            self.assertTrue(
                result["response_validated"]
            )

            self.assertFalse(
                result["fact_verified"]
            )

            summary = guard.summary()

            self.assertEqual(
                summary["statuses"]["SUCCESS"],
                1
            )

            self.assertEqual(
                summary["reported_actual_tokens"],
                30
            )

    def test_22_mock_adapter_invalid_response(self):

        with tempfile.TemporaryDirectory() as tmp:

            guard = PersistentCostGuard(
                Path(tmp) / "budget.sqlite3"
            )

            adapter = NebiusAdapter(
                live=True,
                cost_guard=guard
            )

            response = MagicMock()

            response.__enter__.return_value = response

            data = self.valid()

            data["choices"][0][
                "finish_reason"
            ] = "length"

            response.read.return_value = json.dumps(
                data
            ).encode("utf-8")

            with patch.dict(
                os.environ,
                {
                    "NEBIUS_API_KEY": "TEST_ONLY",
                    "MEDEX_NEBIUS_LIVE": "1"
                },
                clear=True
            ):

                with patch.object(
                    adapter.opener,
                    "open",
                    return_value=response
                ):

                    with self.assertRaises(
                        ResponseValidationError
                    ):

                        adapter.complete(
                            self.model,
                            "Hello"
                        )

            summary = guard.summary()

            self.assertEqual(
                summary["statuses"]["FAILED"],
                1
            )

            self.assertEqual(
                summary["reported_actual_tokens"],
                30
            )


if __name__ == "__main__":

    unittest.main(verbosity=2)