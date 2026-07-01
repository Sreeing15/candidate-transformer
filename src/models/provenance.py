"""Provenance value object.

A :class:`Provenance` entry answers, for a single canonical field, the question
"where did this value come from and how was it produced?". The Provenance Engine
builds these from the merge :class:`~src.models.resolution.ResolutionTrace`; the
canonical model stores them in a side-table keyed by field path. Provenance is a
frozen value object: it has no identity beyond its contents and must never be
mutated after creation.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict

from src.models.enums import ExtractionMethod, MergeReason, NormalizationMethod, SourceType


class Provenance(BaseModel):
    """Lineage for one value of one field.

    Attributes:
        field: Canonical field path the entry describes (e.g. ``"emails"``).
        source_type: Which source contributed the value.
        source_id: Stable identifier of the source record (row index, filename).
        extraction_method: How the value was originally pulled from its source.
        normalization_method: How the value was normalized before merge.
        merge_policy: Name of the merge policy that selected/unioned the value.
        merge_reason: Why the value was chosen (agreement, conflict resolution, ...).
        confidence: The field's confidence at provenance-build time, when the
            Confidence Engine has run; ``None`` otherwise.

    Every field above is derived purely from the merge
    :class:`~src.models.resolution.ResolutionTrace` (plus a static source ->
    extraction-method map). Frozen: provenance is an immutable historical record.
    """

    model_config = ConfigDict(frozen=True)

    field: str
    source_type: SourceType
    source_id: str
    extraction_method: ExtractionMethod
    normalization_method: NormalizationMethod
    merge_policy: str
    merge_reason: MergeReason
    confidence: float | None = None
