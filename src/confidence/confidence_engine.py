"""Confidence Engine — deterministic scoring from the ResolutionTrace.

Responsibility: assign a per-field confidence in ``[0, 1]`` to each merge
decision, then aggregate those into one overall candidate confidence.
Inputs: individual :class:`FieldResolution`s (per field) and the map of per-field
    scores (for aggregation); source-reliability weights are injected at construction.
Outputs: floats in ``[0, 1]``.
Why it exists: it turns the merge *reasoning* into a trustworthiness signal,
    cleanly separated from merge so the scoring model can change independently. It
    is a pure reader of the (immutable) trace — it never modifies it.

Formula (per field):

    base      = max source-reliability weight among the winning contributions
    score     = base + AGREEMENT_BONUS   (if sources agreed)
                     - CONFLICT_PENALTY  (if sources conflicted)
    field_confidence = clamp(score, 0.0, 1.0)

Aggregation (overall):

    overall = mean(field_confidence over all resolved fields)
              - MISSING_CORE_PENALTY * (number of core identity fields absent)
    overall = clamp(overall, 0.0, 1.0)

where core identity fields are full_name, emails, phones. Everything is
deterministic: no randomness, no order dependence (mean and max are commutative).

Worked examples (see also docs/design_decisions.md):

* Two agreeing sources for ``emails`` (CSV + resume both present the same address):
  base = max(0.9, 0.7) = 0.9; agreed -> +0.10; conflict -> none.
  field_confidence = clamp(1.00) = 1.00. Agreement raises confidence.

* Conflicting ``headline`` (CSV "Senior Software Engineer" vs resume
  "Software Engineer"; CSV wins as structured): base = 0.9; conflict -> -0.25.
  field_confidence = clamp(0.65) = 0.65. Conflict lowers confidence.
"""

from __future__ import annotations

from src.interfaces.confidence import BaseConfidenceModel
from src.models.resolution import FieldResolution

# Named constants — no magic numbers in the scoring logic.
AGREEMENT_BONUS = 0.10
CONFLICT_PENALTY = 0.25
MISSING_CORE_PENALTY = 0.05
CORE_FIELDS = ("full_name", "emails", "phones")


def _clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, value))


class ConfidenceEngine(BaseConfidenceModel):
    """Deterministic confidence model over merge resolutions."""

    def __init__(self, reliability: dict) -> None:
        """Args:
        reliability: ``{SourceType: weight}`` providing the per-field base score.
        """
        self._reliability = reliability

    def score_field(self, resolution: FieldResolution) -> float:
        """Confidence in ``[0, 1]`` for one resolved field."""
        winners = [c for c in resolution.contributions if c.winner]
        if not winners:
            return 0.0
        base = max(self._reliability.get(c.source_type, 0.0) for c in winners)
        score = base
        if resolution.agreed:
            score += AGREEMENT_BONUS
        if resolution.conflict:
            score -= CONFLICT_PENALTY
        return _clamp(score)

    def aggregate(self, field_scores: dict[str, float]) -> float:
        """Combine per-field scores into one overall confidence in ``[0, 1]``."""
        if not field_scores:
            return 0.0
        mean = sum(field_scores.values()) / len(field_scores)
        missing_core = sum(1 for f in CORE_FIELDS if f not in field_scores)
        return _clamp(mean - MISSING_CORE_PENALTY * missing_core)

    def score_all(self, resolutions: dict[str, FieldResolution]) -> dict[str, float]:
        """Convenience: score every field of a trace. (Pure; no aggregation.)"""
        return {field: self.score_field(res) for field, res in resolutions.items()}
