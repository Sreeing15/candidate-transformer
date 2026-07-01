"""Country normalization to ISO-3166 Alpha-2.

Responsibility: map a free-text country to its ISO Alpha-2 code (``USA`` ->
``US``), or ``None`` when it cannot be resolved.
Inputs: one raw country string.
Outputs: a :class:`NormalizationOutcome` with the Alpha-2 code or ``None``.
Why it exists: sources use many spellings ("USA", "United States", "U.S.").
    A single canonical code keeps location data uniform and comparable.

``pycountry`` handles the common cases (Alpha-2/3, official/common names). A small
injectable alias map covers informal codes it rejects (e.g. "UK" -> "GB"). Anything
unresolved returns ``None`` rather than a guess, per the "null over guess" rule.
"""

from __future__ import annotations

import pycountry

from src.interfaces.normalizer import BaseNormalizer
from src.models.enums import NormalizationMethod
from src.models.records import NormalizationOutcome
from src.utils.text import normalize_key

_FAIL = NormalizationOutcome(value=None, method=NormalizationMethod.COUNTRY_ISO, ok=False)

# Informal names/codes pycountry does not resolve out of the box.
_DEFAULT_ALIASES = {
    "uk": "GB",
    "u.k.": "GB",
    "u.s.": "US",
    "u.s.a.": "US",
    "deutschland": "DE",
}


class CountryNormalizer(BaseNormalizer):
    """Normalizes country names/codes to ISO-3166 Alpha-2."""

    field_type = "country"

    def __init__(self, aliases: dict[str, str] | None = None) -> None:
        """Args:
        aliases: Optional override of the informal-name map (keys are matched
            case-insensitively).
        """
        src = aliases if aliases is not None else _DEFAULT_ALIASES
        self._aliases = {normalize_key(k): v for k, v in src.items()}

    def normalize(self, value: str) -> NormalizationOutcome:
        """Return the Alpha-2 code, or an ``ok=False`` null outcome if unknown."""
        if not value or not value.strip():
            return _FAIL.model_copy(update={"note": "empty"})
        key = normalize_key(value)
        if key in self._aliases:
            return NormalizationOutcome(
                value=self._aliases[key], method=NormalizationMethod.COUNTRY_ISO,
            )
        try:
            country = pycountry.countries.lookup(value.strip())
        except LookupError:
            return _FAIL.model_copy(update={"note": f"unknown country '{value}'"})
        return NormalizationOutcome(
            value=country.alpha_2, method=NormalizationMethod.COUNTRY_ISO,
        )
