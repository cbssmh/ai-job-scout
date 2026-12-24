"""Split a pasted posting into sentences that stay exact substrings of it."""

import re

_BREAK = re.compile(r"\n+|(?<=[.!?])\s+")


def sentences(text: str) -> list[str]:
    return [part.strip(" \t\r•*·-–") for part in _BREAK.split(text) if part.strip(" \t\r•*·-–")]
