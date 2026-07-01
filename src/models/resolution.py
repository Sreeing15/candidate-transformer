"""Entity-resolution and merge-reasoning models.

This module holds the two contracts that make the Merge -> Confidence ->
Provenance separation work:

* :class:`CandidateCluster` — the Entity Resolver's output: the set of source
  records judged to describe the same person, plus the evidence for that judgement.
* :class:`ResolutionTrace` — the Merge Engine's *reasoning* output. It records,
  per field, every source that offered a value and which one won and why. The
  Confidence Engine and Provenance Engine are pure readers of this trace; they
  never touch source records or chosen values directly. This is the seam that
  keeps three closely-related concerns as three single-responsibility layers.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict

from src.models.enums import MatchKey, MergeReason, NormalizationMethod, SourceType
from src.models.records import CanonicalRecord


class LinkEvidence(BaseModel):
    """Why two or more records were linked into the same cluster.

    One entry per shared key. Makes clustering auditable: a reviewer can see that
    records R1 and R2 were merged because they shared a normalized email.
    """

    match_key: MatchKey
    value: str
    record_ids: list[str]


class CandidateCluster(BaseModel):
    """A group of source records resolved to one real-world candidate."""

    cluster_id: str
    records: list[CanonicalRecord]
    link_evidence: list[LinkEvidence] = []


class SourceContribution(BaseModel):
    """One source's offered value for one field, as seen by the merge engine.

    Carries the normalization ``method`` that produced the value (so provenance
    can report it) and a ``winner`` flag marking whether this contribution's value
    survived into the merged result (so confidence and provenance know which
    sources actually back the chosen value). Frozen: a contribution is a historical
    fact recorded by merge and never edited afterward.
    """

    model_config = ConfigDict(frozen=True)

    source_type: SourceType
    source_id: str
    value: Any
    method: NormalizationMethod = NormalizationMethod.VERBATIM
    input_confidence: float | None = None
    winner: bool = False


class FieldResolution(BaseModel):
    """The full record of how one field's value was decided.

    Stores not just the winner but every contribution and the policy/reason, so
    the decision is fully inspectable and the downstream engines can score and
    attribute it without re-deriving anything. Frozen so the trace is read-only
    for the Confidence and Provenance engines.
    """

    model_config = ConfigDict(frozen=True)

    field: str
    chosen_value: Any
    reason: MergeReason
    policy: str  # name of the MergePolicy that produced this resolution
    contributions: list[SourceContribution]
    agreed: bool = False    # 2+ sources offered the same chosen value
    conflict: bool = False  # 2+ sources offered differing values


class ResolutionTrace(BaseModel):
    """Per-candidate merge reasoning: one FieldResolution per resolved field.

    Immutable after creation (``frozen``): the Confidence and Provenance engines
    are pure readers and must never modify it. This immutability is the contract
    that keeps the Merge -> Confidence -> Provenance layering acyclic and safe.
    """

    model_config = ConfigDict(frozen=True)

    candidate_id: str
    resolutions: dict[str, FieldResolution] = {}
