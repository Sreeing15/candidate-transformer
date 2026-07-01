"""The internal canonical model.

:class:`Candidate` is the single source of truth the rest of the system reasons
about. Two design rules govern it:

1. **Config-independence.** Nothing here knows about output/projection
   configuration. Only the Projection Layer reads config. This keeps the model
   reusable for any output shape and any consumer.

2. **Clean values + side-tables.** Field values are plain, validated, typed —
   no per-field ``{value, confidence, provenance}`` wrapper. Enrichment lives in
   three side-tables keyed by field path: ``provenance``, ``field_confidence``,
   and the scalar ``overall_confidence``. This keeps serialization simple, lets
   provenance/confidence be toggled at projection time, and matches the field
   list in the brief. The intermediate :class:`~src.models.records.CanonicalRecord`
   carries provenance *into* merge; this model carries it *out* as side-tables.

The model is treated as immutable by convention: enrichment is applied via
``model_copy(update=...)`` (which returns a new instance), so engines remain pure
readers and the pipeline holds no shared mutable state.
"""

from __future__ import annotations

import re

from pydantic import BaseModel, EmailStr, field_validator

from src.models.provenance import Provenance

# E.164: '+' followed by up to 15 digits, first digit non-zero.
_E164 = re.compile(r"^\+[1-9]\d{1,14}$")


class Location(BaseModel):
    """Normalized location. ``country_iso2`` is ISO-3166 Alpha-2 or ``None``."""

    raw: str | None = None
    city: str | None = None
    country_iso2: str | None = None


class Experience(BaseModel):
    """One work-history entry. Dates are ``YYYY-MM`` or ``YYYY`` (partial) or ``None``."""

    company: str | None = None
    title: str | None = None
    start: str | None = None
    end: str | None = None
    current: bool = False


class Education(BaseModel):
    """One education entry. Date conventions match :class:`Experience`."""

    institution: str | None = None
    degree: str | None = None
    field_of_study: str | None = None
    start: str | None = None
    end: str | None = None


class Candidate(BaseModel):
    """Canonical, source-agnostic representation of one candidate.

    Multi-valued fields (``emails``, ``phones``, ``skills``, ``links``) are
    deduplicated and deterministically ordered by upstream layers; this model
    stores them as-is. ``EmailStr`` guarantees no invalid email can be present.
    Phone strings are validated against E.164 so malformed numbers cannot leak in.
    """

    candidate_id: str
    full_name: str | None = None
    emails: list[EmailStr] = []
    phones: list[str] = []
    location: Location | None = None
    links: list[str] = []
    headline: str | None = None
    years_experience: float | None = None
    skills: list[str] = []
    experience: list[Experience] = []
    education: list[Education] = []

    # --- Enrichment side-tables (filled post-merge; independent of projection) ---
    provenance: dict[str, list[Provenance]] = {}
    field_confidence: dict[str, float] = {}
    overall_confidence: float | None = None

    @field_validator("phones")
    @classmethod
    def _phones_are_e164(cls, phones: list[str]) -> list[str]:
        """Reject any phone not in E.164 form. Normalization runs upstream; this
        is a guardrail so an invalid number can never reach output."""
        bad = [p for p in phones if not _E164.match(p)]
        if bad:
            raise ValueError(f"non-E.164 phone(s): {bad}")
        return phones
