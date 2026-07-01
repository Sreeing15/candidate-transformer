"""Unit tests for :class:`ConfidenceEngine`.

These lock in the documented formula, including the two worked examples from the
engine's module docstring (agreement raises confidence; conflict lowers it).
"""

from __future__ import annotations

from src.confidence.confidence_engine import (
    AGREEMENT_BONUS,
    CONFLICT_PENALTY,
    MISSING_CORE_PENALTY,
    ConfidenceEngine,
)
from src.models.enums import MergeReason, SourceType
from src.models.resolution import FieldResolution, SourceContribution

CSV = SourceType.RECRUITER_CSV
PDF = SourceType.RESUME_PDF
RELIABILITY = {CSV: 0.9, PDF: 0.7}
ENGINE = ConfidenceEngine(RELIABILITY)


def _contrib(source, winner=True):
    return SourceContribution(source_type=source, source_id="x", value="v", winner=winner)


def _resolution(*, contributions, agreed=False, conflict=False, reason=MergeReason.ONLY_SOURCE):
    return FieldResolution(field="f", chosen_value="v", reason=reason, policy="p",
                           contributions=list(contributions), agreed=agreed, conflict=conflict)


def test_only_source_scores_base_reliability():
    res = _resolution(contributions=[_contrib(CSV)])
    assert ENGINE.score_field(res) == 0.9


def test_agreement_raises_confidence():
    # Worked example 1: CSV + resume agree -> base 0.9 + bonus.
    res = _resolution(contributions=[_contrib(CSV), _contrib(PDF)],
                      agreed=True, reason=MergeReason.AGREEMENT)
    assert ENGINE.score_field(res) == min(1.0, 0.9 + AGREEMENT_BONUS) == 1.0


def test_conflict_lowers_confidence():
    # Worked example 2: conflict, CSV wins -> base 0.9 - penalty.
    res = _resolution(contributions=[_contrib(CSV, winner=True), _contrib(PDF, winner=False)],
                      conflict=True, reason=MergeReason.STRUCTURED_PREFERRED)
    assert ENGINE.score_field(res) == 0.9 - CONFLICT_PENALTY == 0.65


def test_base_uses_winning_source_only():
    # Resume wins a conflict over CSV: base should be resume's 0.7, not CSV's 0.9.
    res = _resolution(contributions=[_contrib(PDF, winner=True), _contrib(CSV, winner=False)],
                      conflict=True)
    assert round(ENGINE.score_field(res), 2) == round(0.7 - CONFLICT_PENALTY, 2)


def test_score_clamped_to_unit_interval():
    res = _resolution(contributions=[_contrib(PDF, winner=False)])  # no winners
    assert ENGINE.score_field(res) == 0.0


def test_aggregate_is_mean_minus_missing_core_penalty():
    # Present: full_name + emails (two of three core fields). phones missing.
    scores = {"full_name": 1.0, "emails": 1.0}
    expected = 1.0 - MISSING_CORE_PENALTY * 1  # one core field (phones) absent
    assert ENGINE.aggregate(scores) == expected


def test_aggregate_no_penalty_when_all_core_present():
    scores = {"full_name": 0.9, "emails": 1.0, "phones": 0.8}
    assert round(ENGINE.aggregate(scores), 4) == round((0.9 + 1.0 + 0.8) / 3, 4)


def test_aggregate_empty_is_zero():
    assert ENGINE.aggregate({}) == 0.0


def test_scoring_is_deterministic():
    res = _resolution(contributions=[_contrib(CSV), _contrib(PDF)], agreed=True)
    assert ENGINE.score_field(res) == ENGINE.score_field(res)
