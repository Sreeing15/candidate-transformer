"""Inter-layer data contracts (the objects that flow *between* pipeline stages).

These are deliberately separate from the final canonical model
(:mod:`src.models.canonical`). The records here are *value-tagged*: each field
value carries its source and normalization method so provenance and confidence
can be reconstructed later without re-reading the original sources. The final
:class:`~src.models.canonical.Candidate` is *clean* (plain typed values plus
side-tables); these intermediates are the working representation that makes that
cleanliness possible.

Flow of these types::

    SourceDescriptor --extractor--> ExtractionResult(RawRecord[])
    RawRecord --mapper--> CanonicalRecord(FieldValue[])  (source names -> canonical paths)
    FieldValue --normalizer--> FieldValue (value cleaned, method stamped)
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict

from src.models.enums import NormalizationMethod, SourceType


class SourceDescriptor(BaseModel):
    """Identifies one concrete input to be extracted.

    Produced by source detection and handed to an extractor. ``location`` is a
    filesystem path today but is typed loosely so a future source could carry a
    URL or an opaque handle without changing the contract.
    """

    model_config = ConfigDict(frozen=True)

    source_type: SourceType
    location: str


class ExtractionWarning(BaseModel):
    """A non-fatal problem encountered while extracting.

    Extractors never raise on bad input; they record a warning and continue.
    The pipeline surfaces these through the per-run context, not via exceptions.
    """

    source_type: SourceType
    source_id: str | None
    message: str


class RawRecord(BaseModel):
    """One candidate's worth of *untranslated* data from a single source.

    Keys are source-native field names (CSV headers, resume section labels).
    Values are whatever the extractor pulled out — a string, or a list of
    strings for inherently multi-valued fields (emails, phones). Translation to
    canonical field names is the Canonical Mapper's job, not the extractor's.
    """

    source_type: SourceType
    source_id: str
    raw: dict[str, Any]


class ExtractionResult(BaseModel):
    """Everything an extractor returns: clean records plus any warnings.

    Returning warnings alongside data (instead of logging-and-discarding) keeps
    extractors pure and lets the caller decide how to report them.
    """

    records: list[RawRecord]
    warnings: list[ExtractionWarning] = []


class FieldValue(BaseModel):
    """A single canonical value annotated with where it came from and how it was made.

    This is the unit that carries provenance through normalization and merge. It
    is frozen because a value's origin is a historical fact that must not change.
    """

    model_config = ConfigDict(frozen=True)

    value: Any
    source_type: SourceType
    source_id: str
    method: NormalizationMethod = NormalizationMethod.VERBATIM
    input_confidence: float | None = None


class CanonicalRecord(BaseModel):
    """One source record after mapping/normalization, in canonical vocabulary.

    ``fields`` maps a canonical field path to a *list* of values, even for
    single-valued fields, so the merge engine sees a uniform shape and multi-
    valued fields (emails, phones, skills) need no special handling at this layer.
    """

    source_type: SourceType
    source_id: str
    record_id: str
    fields: dict[str, list[FieldValue]]


class NormalizationOutcome(BaseModel):
    """Result of running one normalizer on one raw value.

    A normalizer returns ``ok=False`` with ``value=None`` when it cannot produce
    a confident result, honoring the "return null rather than guess" rule. The
    ``note`` explains a rejection for logging/debugging.
    """

    model_config = ConfigDict(frozen=True)

    value: Any | None
    method: NormalizationMethod
    ok: bool = True
    note: str | None = None
