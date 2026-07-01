"""Provenance Engine — lineage built entirely from the ResolutionTrace.

Responsibility: produce the per-field provenance side-table — for each field, the
list of :class:`Provenance` entries describing which source(s) back the chosen
value and how it was produced and selected.
Inputs: an immutable :class:`ResolutionTrace`; optionally the per-field confidence
    map (to stamp confidence onto each entry).
Outputs: ``{field_path: [Provenance, ...]}``.
Why it exists: it makes every output value auditable without coupling lineage to
    the value itself. Like the Confidence Engine, it is a pure reader of the trace
    and never modifies it.

Each provenance entry is assembled from a *winning* contribution plus the field's
resolution, giving exactly the required lineage fields: source, extraction method,
normalization method, merge policy, and merge reason (and confidence when known).
No timestamps or extra metadata are added. For a single-valued field the entry is
the winning source; for a union field every contributing source is a winner and so
appears, fully attributing each unioned value.
"""

from __future__ import annotations

from src.interfaces.provenance import BaseProvenanceTracker
from src.models.enums import ExtractionMethod, SourceType
from src.models.provenance import Provenance
from src.models.resolution import ResolutionTrace

# Static source -> extraction-method map. One method per supported source today;
# if a source ever had multiple extractors this would move onto the record.
_EXTRACTION_METHOD: dict[SourceType, ExtractionMethod] = {
    SourceType.RECRUITER_CSV: ExtractionMethod.STRUCTURED_CSV,
    SourceType.RESUME_PDF: ExtractionMethod.PDF_TEXT,
}


class ProvenanceEngine(BaseProvenanceTracker):
    """Derives the provenance side-table from a merge trace."""

    def build(
        self,
        trace: ResolutionTrace,
        field_confidence: dict[str, float] | None = None,
    ) -> dict[str, list[Provenance]]:
        """Return ``{field: [Provenance, ...]}`` derived purely from ``trace``."""
        confidence = field_confidence or {}
        provenance: dict[str, list[Provenance]] = {}
        for field, resolution in trace.resolutions.items():
            entries = [
                Provenance(
                    field=field,
                    source_type=contribution.source_type,
                    source_id=contribution.source_id,
                    extraction_method=_EXTRACTION_METHOD.get(
                        contribution.source_type, ExtractionMethod.STRUCTURED_CSV),
                    normalization_method=contribution.method,
                    merge_policy=resolution.policy,
                    merge_reason=resolution.reason,
                    confidence=confidence.get(field),
                )
                for contribution in resolution.contributions
                if contribution.winner
            ]
            if entries:
                provenance[field] = entries
        return provenance
