"""Small, dependency-free text helpers shared across normalizers and mappers.

Responsibility: a handful of pure string utilities used in more than one place,
kept here so the logic exists exactly once (DRY). Inputs/outputs are plain
strings or lists of strings. These functions never raise on ``None`` is not their
concern — callers pass strings.
"""

from __future__ import annotations

import re

_WS = re.compile(r"\s+")
# Common separators used inside a single CSV cell holding multiple values.
_MULTI = re.compile(r"\s*[;,/|]\s*")


def collapse_whitespace(value: str) -> str:
    """Trim ends and collapse internal runs of whitespace to a single space."""
    return _WS.sub(" ", value).strip()


def normalize_key(value: str) -> str:
    """Casefold + whitespace-collapse a string for use as a comparison key.

    Used by entity-resolution match keys and skill-alias lookups so that values
    differing only in case/spacing compare equal. Deterministic and lossy by
    design (it is only for keying, never stored as a value).
    """
    return collapse_whitespace(value).casefold()


def split_multi(value: str) -> list[str]:
    """Split a delimited cell (``"a, b; c"``) into trimmed, non-empty parts.

    Returns ``[]`` for empty/whitespace input. Preserves order and does not
    deduplicate — deduplication is a separate, explicit step downstream.
    """
    if value is None:
        return []
    parts = (_MULTI.split(value) if value else [])
    return [p.strip() for p in parts if p and p.strip()]
