"""Merge interfaces.

The Merge Engine turns a :class:`CandidateCluster` into a merged
:class:`Candidate` *and* a :class:`ResolutionTrace`. Per-field decisions are
delegated to :class:`MergePolicy` objects so that "how emails merge" (union) and
"how a single title is chosen" (precedence) are separate, testable, swappable
strategies rather than branches in one giant function.

Crucially, merge records *reasoning* (the trace) but does not compute confidence
scores or build provenance. It only knows enough about confidence to use
*input* confidence as a final tiebreak — it never produces the resolved
confidence scores. That keeps the Merge -> Confidence -> Provenance layering acyclic.
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from pydantic import BaseModel

from src.models.canonical import Candidate
from src.models.enums import SourceType
from src.models.records import FieldValue
from src.models.resolution import CandidateCluster, FieldResolution, ResolutionTrace


class MergeContext(BaseModel):
    """Read-only context a policy needs to decide a field.

    Holds the candidate id (for the trace) and the static source-reliability
    weights. Passing this in (rather than letting policies reach for globals)
    keeps policies pure and unit-testable in isolation.
    """

    candidate_id: str
    reliability: dict[SourceType, float]


class MergePolicy(ABC):
    """Strategy for resolving one field from all sources' values."""

    #: Stable policy name recorded in the trace (e.g. ``"union_dedupe"``).
    name: str

    @abstractmethod
    def merge(
        self, field: str, values: list[FieldValue], ctx: MergeContext
    ) -> FieldResolution:
        """Resolve ``field`` from ``values`` and return the decision + reasoning.

        Must never invent a value: ``chosen_value`` is always drawn from
        ``values`` (or a union/dedupe of them). Determinism is required — ties are
        broken by the documented precedence, then input confidence, then a stable
        ordering, never by input order or hash iteration.
        """
        raise NotImplementedError


class BaseMerger(ABC):
    """Merges a cluster into one candidate, emitting the reasoning trace."""

    @abstractmethod
    def merge(self, cluster: CandidateCluster) -> tuple[Candidate, ResolutionTrace]:
        """Produce the merged candidate (enrichment side-tables left empty) and the
        :class:`ResolutionTrace` describing every field decision. The Confidence
        and Provenance engines consume the trace to fill the side-tables."""
        raise NotImplementedError
