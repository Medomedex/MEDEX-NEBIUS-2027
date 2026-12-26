from contextvars import ContextVar
from contextlib import contextmanager

COMPACT_MODELS = frozenset({
    "zai-org/GLM-5.4",
    "deepseek-ai/DeepSeek-V4.1-Flash-1017-fast"
})

_research_mode = ContextVar(
    "medex_research_request",
    default=False
)


@contextmanager
def compact_research_mode():

    token = _research_mode.set(True)

    try:
        yield
    finally:
        _research_mode.reset(token)


def apply_research_policy(payload, model):

    if (
        _research_mode.get()
        and model in COMPACT_MODELS
    ):

        payload["reasoning_effort"] = "none"

    return payload
