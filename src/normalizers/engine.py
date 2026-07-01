"""Normalization Engine — orchestrates the stateless normalizers.

Responsibility: walk a :class:`CanonicalRecord` and apply the right normalizer to
each field, producing a new record whose values are clean and whose
:class:`FieldValue` ``method`` records how each was normalized.
Inputs: one mapped (verbatim) :class:`CanonicalRecord`; a :class:`NormalizerRegistry`.
Outputs: one normalized :class:`CanonicalRecord` (same source metadata).
Why it exists: it keeps the individual normalizers stateless, reusable, and
    independently testable — they know nothing about records or field routing.
    The engine owns the *routing* (field -> field type -> normalizer) and the
    cross-cutting rules (drop nulls, dedupe multi-valued scalars), so that policy
    lives in exactly one place.

Rules enforced here:
* select the normalizer for a field by its canonical-field type;
* fields with no registered normalizer pass through, whitespace-trimmed, as VERBATIM;
* a normalizer that returns ``ok=False`` causes the value to be dropped (null over
  guess) — it never substitutes a guess;
* structured fields (experience/education) have their ``start``/``end`` subfields
  date-normalized in place — a small, explicit special case, simpler than a full
  recursive field-type schema (documented trade-off);
* multi-valued scalar fields are de-duplicated after normalization.
"""

from __future__ import annotations

import logging

from src.models.enums import NormalizationMethod
from src.models.records import CanonicalRecord, FieldValue
from src.normalizers.registry import NormalizerRegistry
from src.utils.text import collapse_whitespace

logger = logging.getLogger(__name__)

# Canonical field -> logical field type understood by the registry.
_FIELD_TYPE: dict[str, str] = {
    "emails": "email",
    "phones": "phone",
    "skills": "skill",
    "location.country_iso2": "country",
}
# Structured fields whose date subfields are normalized in place.
_STRUCTURED_DATE_FIELDS = {"experience", "education"}
# Multi-valued scalar fields that should be de-duplicated post-normalization.
_DEDUPE_FIELDS = {"emails", "phones", "skills", "links"}


class NormalizationEngine:
    """Applies registered normalizers across a canonical record."""

    def __init__(self, registry: NormalizerRegistry) -> None:
        self._registry = registry

    def normalize(self, record: CanonicalRecord) -> CanonicalRecord:
        """Return a normalized copy of ``record`` (values cleaned, methods stamped)."""
        out: dict[str, list[FieldValue]] = {}
        for field, values in record.fields.items():
            normalized = self._normalize_field(field, values)
            if field in _DEDUPE_FIELDS:
                normalized = self._dedupe(normalized)
            if normalized:
                out[field] = normalized
        return record.model_copy(update={"fields": out})

    # -- per-field handling ----------------------------------------------------

    def _normalize_field(self, field: str, values: list[FieldValue]) -> list[FieldValue]:
        if field in _STRUCTURED_DATE_FIELDS:
            return [self._normalize_struct(fv) for fv in values]

        field_type = _FIELD_TYPE.get(field)
        normalizer = self._registry.get(field_type) if field_type else None
        if normalizer is None:
            # No rule for this field type: trim and pass through as VERBATIM.
            return [self._verbatim(fv) for fv in values]

        result: list[FieldValue] = []
        for fv in values:
            outcome = normalizer.normalize(str(fv.value))
            if not outcome.ok:
                logger.debug("dropped %s value %r: %s", field, fv.value, outcome.note)
                continue  # null over guess
            result.append(fv.model_copy(update={
                "value": outcome.value, "method": outcome.method}))
        return result

    @staticmethod
    def _verbatim(fv: FieldValue) -> FieldValue:
        value = collapse_whitespace(fv.value) if isinstance(fv.value, str) else fv.value
        return fv.model_copy(update={"value": value, "method": NormalizationMethod.VERBATIM})

    def _normalize_struct(self, fv: FieldValue) -> FieldValue:
        """Normalize the date subfields of one experience/education entry."""
        entry = dict(fv.value) if isinstance(fv.value, dict) else {}
        date_norm = self._registry.get("date")
        if date_norm is not None:
            for key in ("start", "end"):
                if entry.get(key):
                    outcome = date_norm.normalize(str(entry[key]))
                    entry[key] = outcome.value if outcome.ok else None
        return fv.model_copy(update={"value": entry, "method": NormalizationMethod.VERBATIM})

    @staticmethod
    def _dedupe(values: list[FieldValue]) -> list[FieldValue]:
        """Order-preserving de-dup of scalar values by case-folded value."""
        seen: set[str] = set()
        out: list[FieldValue] = []
        for fv in values:
            key = str(fv.value).casefold()
            if key not in seen:
                seen.add(key)
                out.append(fv)
        return out
