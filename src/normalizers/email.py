"""Email normalization.

Responsibility: validate an email and return a canonical lowercase, trimmed form,
or ``None`` if it is not a syntactically valid address.
Inputs: one raw email string.
Outputs: a :class:`NormalizationOutcome` with the normalized email (or ``None``).
Why it exists: sources differ in casing and whitespace (``Ada.Lovelace@Example.com``
    vs ``ada.lovelace@example.com``). Normalizing to a single lowercase form lets
    merge dedupe them to one value and lets entity resolution key on email reliably.

We lowercase the entire address (including the local part). RFC 5321 technically
treats the local part as case-sensitive, but in practice mailbox providers are
case-insensitive, and our goal is deduplication; lowercasing is the deterministic,
useful choice and is documented as such. Deliverability/DNS checks are disabled to
keep normalization offline and deterministic.
"""

from __future__ import annotations

from email_validator import EmailNotValidError, validate_email

from src.interfaces.normalizer import BaseNormalizer
from src.models.enums import NormalizationMethod
from src.models.records import NormalizationOutcome

_FAIL = NormalizationOutcome(value=None, method=NormalizationMethod.EMAIL_NORMALIZED, ok=False)


class EmailNormalizer(BaseNormalizer):
    """Validates and canonicalizes email addresses to trimmed lowercase."""

    field_type = "email"

    def normalize(self, value: str) -> NormalizationOutcome:
        """Return canonical lowercase email, or an ``ok=False`` null outcome."""
        if not value or not value.strip():
            return _FAIL.model_copy(update={"note": "empty"})
        try:
            result = validate_email(value.strip(), check_deliverability=False)
        except EmailNotValidError as exc:
            return _FAIL.model_copy(update={"note": str(exc)})
        return NormalizationOutcome(
            value=result.normalized.lower(),
            method=NormalizationMethod.EMAIL_NORMALIZED,
        )
