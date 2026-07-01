"""Configuration schemas (validated with Pydantic).

Configuration is *data*, and it is validated as strictly as pipeline output. The
top-level :class:`PipelineConfig` is the only thing the composition root needs to
build and run the pipeline. ``ProjectionConfig`` is the only config the Projection
Layer ever sees — the canonical model stays config-blind.

The field syntax mirrors the brief::

    {
      "fields": [
        {"path": "full_name", "type": "string"},
        {"path": "primary_email", "from": "emails[0]"}
      ],
      "include_confidence": true,
      "include_provenance": true,
      "on_missing": "null"
    }
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from src.models.enums import SourceType

FieldType = Literal["string", "integer", "number", "boolean", "array", "object"]
MissingPolicy = Literal["null", "omit", "error"]


class FieldSpec(BaseModel):
    """One projected output field.

    Attributes:
        path: Output location (supports dotted nesting, e.g. ``contact.email``).
            Doubles as the output key. This is the renaming mechanism: the source
            value at ``from_`` is written to ``path``.
        type: Expected output type; enforced by the dynamic schema validator.
        from_: Canonical source expression (e.g. ``emails[0]``, ``location.city``).
            Defaults to ``path`` when omitted. Declared as ``from`` in JSON.
        normalize: Optional name of a projection-time normalizer to apply.
        required: If true, a missing value is an error regardless of ``on_missing``.
    """

    model_config = ConfigDict(populate_by_name=True)

    path: str
    type: FieldType = "string"
    from_: str | None = Field(default=None, alias="from")
    normalize: str | None = None
    required: bool = False


class ProjectionConfig(BaseModel):
    """Everything the Projection Layer needs; the only config it may read."""

    fields: list[FieldSpec]
    include_confidence: bool = False
    include_provenance: bool = False
    on_missing: MissingPolicy = "null"


class SourceReliabilityConfig(BaseModel):
    """Static per-source reliability weights consumed by merge/confidence.

    Responsibility: hold the trust ordering of sources as configurable data.
    Inputs: a ``{SourceType: weight}`` map (weights in ``[0, 1]``).
    Outputs: looked up by the Merge Engine (precedence tiebreak) and the
        Confidence Engine (per-field base score).
    Why it exists: reliability is a *policy*, not a constant. Keeping it in
        config makes the trust ordering explicit, reviewable in one place, and
        tunable per deployment without touching code.

    Default values and rationale:

    * ``RECRUITER_CSV = 0.9`` — a recruiter-curated structured export. Fields are
      already in named columns, so extraction is near-lossless; the main residual
      risk is human data-entry error. Highest default trust.
    * ``RESUME_PDF = 0.7`` — extracted from unstructured text via regex/heuristics.
      The values may be accurate, but the *extraction* step can mis-segment
      sections or misattribute fields, so we discount it relative to the CSV.

    The 0.9/0.7 gap is intentionally moderate: large enough that the structured
    source wins genuine conflicts by default, small enough that strong agreement
    or an only-source signal from the resume still produces healthy confidence.
    These are defaults only; any deployment can override them via configuration.
    """

    weights: dict[SourceType, float] = {
        SourceType.RECRUITER_CSV: 0.9,
        SourceType.RESUME_PDF: 0.7,
    }


class PipelineConfig(BaseModel):
    """Top-level runtime configuration assembled at the composition root."""

    projection: ProjectionConfig
    reliability: SourceReliabilityConfig = SourceReliabilityConfig()
