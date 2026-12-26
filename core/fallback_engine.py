from integrations.nebius import MODELS


class IntelligentFallback:

    RETRYABLE_ERRORS = frozenset({
        "Nebius HTTP 502",
        "Nebius HTTP 503",
        "Nebius HTTP 504",
    })

    def __init__(self, adapter):

        self.adapter = adapter

        self.alternatives = {
            MODELS["reasoning"]: MODELS["fast"],
            MODELS["fast"]: MODELS["reasoning"]
        }

    def complete(
        self,
        model,
        prompt,
        max_tokens=256
    ):

        if model not in self.alternatives:
            raise ValueError("MODEL NOT ALLOWED")

        if type(max_tokens) is not int:
            raise ValueError("INVALID TOKEN LIMIT")

        if not 1 <= max_tokens <= 512:
            raise ValueError("INVALID TOKEN LIMIT")

        attempted_models = [model]

        try:

            result = self.adapter.complete(
                model=model,
                prompt=prompt,
                max_tokens=max_tokens
            )

            return {
                **result,
                "requested_model": model,
                "fallback_used": False,
                "attempted_models": attempted_models,
                "fallback_reason": None
            }

        except RuntimeError as error:

            reason = str(error)

            if reason not in self.RETRYABLE_ERRORS:
                raise

        alternative = self.alternatives[model]

        attempted_models.append(alternative)

        result = self.adapter.complete(
            model=alternative,
            prompt=prompt,
            max_tokens=max_tokens
        )

        return {
            **result,
            "requested_model": model,
            "fallback_used": True,
            "attempted_models": attempted_models,
            "fallback_reason": reason
        }