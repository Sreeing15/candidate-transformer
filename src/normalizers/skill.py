"""Skill canonicalization via an alias dictionary.

Responsibility: map a skill string to its canonical name using a data-driven
alias dictionary (``JS`` / ``Java Script`` -> ``JavaScript``). Unknown skills pass
through trimmed and unchanged rather than being dropped or guessed at.
Inputs: one raw skill string; the alias dictionary is injected at construction.
Outputs: a :class:`NormalizationOutcome` with the canonical (or trimmed-original)
    skill name. ``method`` distinguishes a dictionary hit from a pass-through.
Why it exists: the same skill appears under many spellings across sources; merge
    can only dedupe a union of skills if they share a canonical form first.

The dictionary is loaded from ``aliases/skills.json`` (data, not code) so adding
aliases never requires touching this class.
"""

from __future__ import annotations

import json
from pathlib import Path

from src.interfaces.normalizer import BaseNormalizer
from src.models.enums import NormalizationMethod
from src.models.records import NormalizationOutcome
from src.utils.text import collapse_whitespace, normalize_key

_DEFAULT_ALIASES = Path(__file__).resolve().parent / "aliases" / "skills.json"


class SkillNormalizer(BaseNormalizer):
    """Canonicalizes skill names against an injectable alias dictionary."""

    field_type = "skill"

    def __init__(self, alias_path: Path | None = None) -> None:
        """Build the reverse lookup ``{normalized_alias: canonical}`` once.

        Args:
            alias_path: Path to the alias JSON (``{canonical: [aliases...]}``).
                Defaults to the bundled ``aliases/skills.json``.
        """
        path = alias_path or _DEFAULT_ALIASES
        raw: dict[str, list[str]] = json.loads(path.read_text(encoding="utf-8"))
        self._lookup: dict[str, str] = {}
        for canonical, aliases in raw.items():
            self._lookup[normalize_key(canonical)] = canonical
            for alias in aliases:
                self._lookup[normalize_key(alias)] = canonical

    def normalize(self, value: str) -> NormalizationOutcome:
        """Return the canonical skill, or the trimmed original if unknown."""
        if not value or not value.strip():
            return NormalizationOutcome(
                value=None, method=NormalizationMethod.SKILL_CANONICAL,
                ok=False, note="empty",
            )
        cleaned = collapse_whitespace(value)
        canonical = self._lookup.get(normalize_key(cleaned))
        if canonical is not None:
            return NormalizationOutcome(
                value=canonical, method=NormalizationMethod.SKILL_CANONICAL,
            )
        # Unknown skill: keep as-is (trimmed). VERBATIM signals "no rule applied".
        return NormalizationOutcome(value=cleaned, method=NormalizationMethod.VERBATIM)
