"""Phone normalization to E.164.

Responsibility: turn a free-text phone string into canonical E.164
(``+<country><number>``) or ``None`` if it is not a valid number.
Inputs: one raw phone string.
Outputs: a :class:`NormalizationOutcome` carrying the E.164 string (or ``None``)
    and the method used.
Why it exists: phone formats vary wildly across sources (``(415) 555-0101``,
    ``415.555.0102``, ``+44 20 ...``). A single deterministic normalizer means
    every layer downstream compares phones in one canonical form, which is what
    lets entity resolution and merge treat differently-formatted numbers as equal.

Design note (interview-friendly trade-off): numbers lacking an explicit country
code are parsed under a *configurable* ``default_region``. This is explicit
configuration reflecting a known primary recruiting region, not a per-number
guess; numbers that remain invalid under that region normalize to ``None`` rather
than being coerced.
"""

from __future__ import annotations

import phonenumbers

from src.interfaces.normalizer import BaseNormalizer
from src.models.enums import NormalizationMethod
from src.models.records import NormalizationOutcome

_FAIL = NormalizationOutcome(value=None, method=NormalizationMethod.PHONE_E164, ok=False)


class PhoneNormalizer(BaseNormalizer):
    """Normalizes phone strings to E.164 using Google's libphonenumber."""

    field_type = "phone"

    def __init__(self, default_region: str | None = "US") -> None:
        """Args:
        default_region: ISO region used to parse numbers that omit a country
            code (e.g. ``"US"``). Pass ``None`` to require an explicit ``+`` prefix.
        """
        self._default_region = default_region

    def normalize(self, value: str) -> NormalizationOutcome:
        """Return E.164 for a valid number, else an ``ok=False`` null outcome."""
        if not value or not value.strip():
            return _FAIL.model_copy(update={"note": "empty"})
        try:
            parsed = phonenumbers.parse(value, self._default_region)
        except phonenumbers.NumberParseException as exc:
            return _FAIL.model_copy(update={"note": f"unparseable: {exc.error_type}"})
        if not phonenumbers.is_valid_number(parsed):
            return _FAIL.model_copy(update={"note": "invalid number"})
        e164 = phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164)
        return NormalizationOutcome(value=e164, method=NormalizationMethod.PHONE_E164)
