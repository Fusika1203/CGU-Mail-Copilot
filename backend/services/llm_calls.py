"""CGU AIR calls that wait out CGU AIR's rate limits.

CGU AIR (Mercury API) allows 2 requests at a time and 30 a minute per key. Over the
limit it answers HTTP 429 with a Chinese message such as "同時進行的請求已達上限（2 個）"
or "每分鐘請求數已達上限（30 次），請 46 秒後再試". The OpenAI client retries twice
within about a second, which is too short for either limit, so a fetch that ran next
to Ask AI used to lose its poster: the vision call failed and the summary was saved
without it.
"""
from __future__ import annotations

import re
import time
from typing import Any, Callable

# "請 46 秒後再試" = "try again in 46 seconds"
_RETRY_SECONDS_RE = re.compile(r"(\d+)\s*秒後")


def rate_limit_delay(error: BaseException, attempt: int) -> float | None:
    """Seconds to wait before retrying after ``error``, or None when it is not a rate limit."""
    if getattr(error, "status_code", None) != 429:
        return None
    match = _RETRY_SECONDS_RE.search(str(error))
    if match:
        return int(match.group(1)) + 1.0
    # "2 requests at a time": another call usually finishes within seconds.
    return min(30.0, 3.0 * 2**attempt)


def _wait_out_rate_limits(create: Callable, max_wait: float, sleep: Callable[[float], None], kwargs: dict):
    waited = 0.0
    attempt = 0
    while True:
        try:
            return create(**kwargs)
        except Exception as error:
            delay = rate_limit_delay(error, attempt)
            if delay is None or waited + delay > max_wait:
                raise
            sleep(delay)
            waited += delay
            attempt += 1


def create_chat_completion(
    client: Any,
    *,
    max_wait: float = 120.0,
    sleep: Callable[[float], None] = time.sleep,
    **kwargs: Any,
):
    """``client.chat.completions.create(**kwargs)``, retried on HTTP 429 for up to ``max_wait`` seconds."""
    return _wait_out_rate_limits(client.chat.completions.create, max_wait, sleep, kwargs)


def create_embeddings(
    client: Any,
    *,
    max_wait: float = 120.0,
    sleep: Callable[[float], None] = time.sleep,
    **kwargs: Any,
):
    """``client.embeddings.create(**kwargs)``, retried the same way."""
    return _wait_out_rate_limits(client.embeddings.create, max_wait, sleep, kwargs)


def is_transient_api_error(error: BaseException) -> bool:
    """A rate limit, timeout or network failure: trying again later may work."""
    if getattr(error, "status_code", None) == 429:
        return True
    try:
        from openai import APIConnectionError, RateLimitError  # APITimeoutError is an APIConnectionError
    except ImportError:  # pragma: no cover
        return False
    return isinstance(error, (APIConnectionError, RateLimitError))
