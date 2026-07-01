"""Confidence interface.

The Confidence Engine is a pure function of the :class:`ResolutionTrace` (plus
the static reliability weights it is constructed with). It never reads source
records or mutates values. Per-field scoring and overall aggregation are two
methods so the aggregation strategy can be reasoned about and changed
independently of the per-field model.

The deterministic model (reliability base + agreement bonus - conflict penalty,
then aggregation) is defined and justified in ``docs/design_decisions.md`` and
lives as named constants in ``src/confidence/model.py`` — never magic numbers.
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from src.models.resolution import FieldResolution


class BaseConfidenceModel(ABC):
    """Computes per-field and overall confidence from merge resolutions."""

    @abstractmethod
    def score_field(self, resolution: FieldResolution) -> float:
        """Return a confidence in ``[0.0, 1.0]`` for one resolved field."""
        raise NotImplementedError

    @abstractmethod
    def aggregate(self, field_scores: dict[str, float]) -> float:
        """Combine per-field scores into one overall confidence in ``[0.0, 1.0]``.

        The aggregation strategy (e.g. weighted mean over identity-bearing fields)
        is documented; it must be deterministic and order-independent.
        """
        raise NotImplementedError
