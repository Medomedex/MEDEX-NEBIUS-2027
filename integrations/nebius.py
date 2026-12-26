import json
import os
import urllib.request
import urllib.error
import threading
import time
from core.cost_guard import PersistentCostGuard
from core.response_validator import ResponseValidator

BASE_URL = (
    "https://api.tokenfactory.eu-south1."
    "nebius.com/v1/chat/completions"
)

MODELS = {
    "reasoning": "zai-org/GLM-5.4",
    "fast": "deepseek-ai/DeepSeek-V4.1-Flash-1017-fast",
}

ALLOWED_MODELS = frozenset(MODELS.values())


class NoRedirect(urllib.request.HTTPRedirectHandler):

    def redirect_request(self, *args, **kwargs):
        return None


class NebiusAdapter:

    def __init__(self, live=False, max_calls=3, cost_guard=None):

        if not 1 <= max_calls <= 10:
            raise ValueError("Invalid request limit")

        if live and not isinstance(
            cost_guard, PersistentCostGuard
        ):
            raise ValueError(
                "PERSISTENT COST GUARD REQUIRED"
            )

        self.cost_guard = cost_guard
        self.live = live
        self.max_calls = max_calls
        self.calls = 0
        self.lock = threading.Lock()
        self.opener = urllib.request.build_opener(
            NoRedirect()
        )

    def complete(self, model, prompt, max_tokens=256):

        if model not in ALLOWED_MODELS:
            raise ValueError("Model not allowed")

        if not isinstance(prompt, str):
            raise ValueError("Invalid prompt")

        if not prompt.strip() or len(prompt) > 16000:
            raise ValueError("Invalid prompt length")

        if not 1 <= max_tokens <= 512:
            raise ValueError("Output token limit exceeded")

        if not self.live:
            raise RuntimeError("LIVE NEBIUS DISABLED")

        if os.getenv("MEDEX_NEBIUS_LIVE") != "1":
            raise RuntimeError("LIVE APPROVAL REQUIRED")

        key = os.getenv("NEBIUS_API_KEY")

        if not key:
            raise RuntimeError("API KEY MISSING")

        with self.lock:
            if self.calls >= self.max_calls:
                raise RuntimeError("REQUEST BUDGET EXHAUSTED")

            self.calls += 1

        payload = {
            "model": model,
            "messages": [
                {"role": "user", "content": prompt}
            ],
            "max_tokens": max_tokens,
            "temperature": 0.1
        }

        from core.research_request_policy import apply_research_policy
        apply_research_policy(payload, model)

        request = urllib.request.Request(
            BASE_URL,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": "Bearer " + key,
                "Content-Type": "application/json"
            },
            method="POST"
        )

        reserved_input = (
            len(prompt.encode("utf-8")) + 256
        )

        reservation = self.cost_guard.reserve(
            model,
            reserved_input,
            max_tokens
        )

        success = False
        actual = None
        start = time.monotonic()

        try:

            try:

                with self.opener.open(
                    request, timeout=90
                ) as response:

                    raw = response.read(1048577)

            except urllib.error.HTTPError as error:

                raise RuntimeError(
                    f"Nebius HTTP {error.code}"
                ) from None

            except urllib.error.URLError:

                raise RuntimeError(
                    "Nebius connection failed"
                ) from None

            if len(raw) > 1048576:
                raise RuntimeError("Response too large")

            validator = ResponseValidator()

            data = validator.parse(raw)

            usage = validator.validate_usage(
                data.get("usage")
            )

            actual = usage.get("total_tokens")

            validated = validator.validate(
                data, model
            )

            result = {
                **validated,
                "provider": "Nebius Token Factory",
                "latency_seconds": round(
                    time.monotonic() - start, 3
                ),
                "reservation_id": reservation
            }

            success = True

            return result

        finally:

            self.cost_guard.finish(
                reservation,
                success,
                actual
            )
