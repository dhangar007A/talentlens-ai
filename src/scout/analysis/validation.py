"""Guard against invented numbers: every number the LLM writes must exist in the evidence."""

import re

_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")


def _normalise(token: str) -> str:
    token = token.replace(",", "")
    if "." in token:
        token = token.rstrip("0").rstrip(".")
    return token


def numbers_in(text: str) -> set[str]:
    return {_normalise(m.group()) for m in _NUMBER.finditer(text)}


def allowed_numbers(*texts: str) -> set[str]:
    allowed: set[str] = set()
    for text in texts:
        allowed |= numbers_in(text)
    return allowed


def unsupported_numbers(text: str, allowed: set[str]) -> set[str]:
    """Numbers in `text` that do not appear anywhere in the evidence."""
    return numbers_in(text) - allowed
