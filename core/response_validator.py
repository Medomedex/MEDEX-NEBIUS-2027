import json


class ResponseValidationError(RuntimeError):
    pass


def fail(message):

    raise ResponseValidationError(message)


def unique_object(pairs):

    result = {}

    for key, value in pairs:

        if key in result:
            fail("DUPLICATE JSON KEY")

        result[key] = value

    return result


def reject_constant(value):

    fail("INVALID JSON CONSTANT")


class ResponseValidator:

    MAX_BYTES = 1048576
    MAX_ANSWER = 20000
    MAX_USAGE = 10000000

    def parse(self, raw):

        if not isinstance(raw, bytes):
            fail("RESPONSE MUST BE BYTES")

        if not raw:
            fail("EMPTY RESPONSE")

        if len(raw) > self.MAX_BYTES:
            fail("RESPONSE TOO LARGE")

        try:

            data = json.loads(
                raw.decode("utf-8"),
                object_pairs_hook=unique_object,
                parse_constant=reject_constant
            )

        except (
            UnicodeError,
            ValueError,
            RecursionError
        ):

            fail("INVALID JSON RESPONSE")

        if not isinstance(data, dict):
            fail("INVALID ROOT OBJECT")

        if "error" in data:
            fail("PROVIDER RETURNED ERROR")

        return data

    def validate_usage(self, usage):

        if usage is None:
            return {}

        if not isinstance(usage, dict):
            fail("INVALID USAGE OBJECT")

        validated = {}

        for field in (
            "prompt_tokens",
            "completion_tokens",
            "total_tokens"
        ):

            if field not in usage:
                continue

            value = usage[field]

            if (
                type(value) is not int or
                value < 0 or
                value > self.MAX_USAGE
            ):
                fail("INVALID TOKEN USAGE")

            validated[field] = value

        required = {
            "prompt_tokens",
            "completion_tokens",
            "total_tokens"
        }

        if required.issubset(validated):

            expected = (
                validated["prompt_tokens"] +
                validated["completion_tokens"]
            )

            if validated["total_tokens"] != expected:
                fail("TOKEN USAGE MISMATCH")

        return validated

    def validate(self, data, requested_model):

        if not isinstance(data, dict):
            fail("INVALID RESPONSE OBJECT")

        model = data.get("model")

        if (
            not isinstance(model, str) or
            model != requested_model
        ):
            fail("MODEL IDENTITY MISMATCH")

        choices = data.get("choices")

        if (
            not isinstance(choices, list) or
            len(choices) != 1
        ):
            fail("INVALID CHOICES")

        choice = choices[0]

        if not isinstance(choice, dict):
            fail("INVALID CHOICE")

        finish_reason = choice.get("finish_reason")

        if finish_reason == "length":
            fail("RESPONSE TRUNCATED")

        if finish_reason != "stop":
            fail("UNEXPECTED FINISH REASON")

        message = choice.get("message")

        if not isinstance(message, dict):
            fail("INVALID MESSAGE OBJECT")

        if message.get("role") != "assistant":
            fail("INVALID MESSAGE ROLE")

        if message.get("tool_calls"):
            fail("UNEXPECTED TOOL CALL")

        if message.get("function_call"):
            fail("UNEXPECTED FUNCTION CALL")

        answer = message.get("content")

        if (
            not isinstance(answer, str) or
            not answer.strip()
        ):
            fail("EMPTY MODEL ANSWER")

        if len(answer) > self.MAX_ANSWER:
            fail("ANSWER TOO LONG")

        if "\x00" in answer:
            fail("INVALID CONTROL CHARACTER")

        usage = self.validate_usage(
            data.get("usage")
        )

        return {
            "answer": answer.strip(),
            "model": model,
            "finish_reason": finish_reason,
            "usage": usage,
            "response_validated": True,
            "fact_verified": False
        }