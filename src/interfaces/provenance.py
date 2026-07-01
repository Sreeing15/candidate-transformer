"""Provenance interface.

The Provenance Engine reads the :class:`ResolutionTrace` (and, optionally, the
already-computed per-field confidence) and produces the provenance side-table:
for each field, the list of :class:`Provenance` entries describing which sources
contributed and how. Like confidence, it is a pure reader of the trace and never
alters values.
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from src.models.provenance import Provenance
from src.models.resolution import ResolutionTrace


class BaseProvenanceTracker(ABC):
    """Builds the per-field provenance side-table from a merge trace."""

    @abstractmethod
    def build(
        self,
        trace: ResolutionTrace,
        field_confidence: dict[str, float] | None = None,
    ) -> dict[str, list[Provenance]]:
        """Return ``{field_path: [Provenance, ...]}`` derived from ``trace``.

        ``field_confidence`` is threaded in (when available) so each provenance
        entry can carry the field's confidence, keeping the two enrichment
        side-tables consistent. Passing ``None`` simply omits the confidence on
        the entries.
        """
        raise NotImplementedError
