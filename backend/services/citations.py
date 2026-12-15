"""One reminder when the model forgets its citations (Ask AI and Digest, OPS-3).

This does not loosen the citation check: the routers still reject whatever comes back
without a valid [Email #ID]. It only saves the student from pressing "retry" by hand.
"""
from __future__ import annotations

import logging
import re
from typing import Callable

logger = logging.getLogger("cgu.citations")

CITATION_RE = re.compile(r"\[Email\s+#(\d+)\]", re.IGNORECASE)


def cited_ids(text: str) -> set[int]:
    return {int(value) for value in CITATION_RE.findall(text)}


def citations_ok(text: str, allowed: set[int]) -> bool:
    cited = cited_ids(text)
    return bool(cited) and cited <= allowed


def complete_with_citations(call: Callable[[list[dict]], str], prompt: str, allowed: set[int]) -> str:
    """The model's reply to ``prompt``; asked once more if its citations are missing or wrong.

    ``call`` sends the messages and returns the reply text. An empty reply is returned as it
    is: that is a token budget problem, and the same request would fail again.
    """
    messages = [{"role": "user", "content": prompt}]
    reply = call(messages) or ""
    if not reply.strip() or citations_ok(reply, allowed):
        return reply
    logger.info("citation_retry cited_ids=%s allowed_count=%d", sorted(cited_ids(reply)), len(allowed))
    ids = ", ".join(f"#{value}" for value in sorted(allowed))
    second = call([
        *messages,
        {"role": "assistant", "content": reply},
        {"role": "user", "content": (
            "Your reply has missing or invalid citations. Write the whole reply again in the same language "
            "and structure, with [Email #ID] right after every claim taken from an email. "
            f"The only valid IDs are: {ids}. Do not add new information. Return only the corrected reply."
        )},
    ]) or ""
    return second if second.strip() else reply
