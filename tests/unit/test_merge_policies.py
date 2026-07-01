"""Unit tests for the merge policies."""

from __future__ import annotations

from src.interfaces.merger import MergeContext
from src.models.enums import MergeReason, SourceType
from src.models.records import FieldValue
from src.mergers.policies import (
    ExperienceMergePolicy,
    HighestConfidencePolicy,
    SingleValuePolicy,
    UnionMergePolicy,
)

CSV = SourceType.RECRUITER_CSV
PDF = SourceType.RESUME_PDF
RELIABILITY = {CSV: 0.9, PDF: 0.7}


def _ctx() -> MergeContext:
    return MergeContext(candidate_id="cand-0001", reliability=RELIABILITY)


def _fv(value, source, conf=None):
    return FieldValue(value=value, source_type=source, source_id="x", input_confidence=conf)


# -- UnionMergePolicy ---------------------------------------------------------

def test_union_dedupes_and_sorts():
    res = UnionMergePolicy().merge("skills",
        [_fv("Python", CSV), _fv("python", PDF), _fv("React", PDF)], _ctx())
    assert res.chosen_value == ["Python", "React"]   # deduped (case-insensitive), sorted
    assert res.reason is MergeReason.UNION
    assert res.agreed is True                         # two sources contributed


def test_union_single_source_not_agreed():
    res = UnionMergePolicy().merge("emails", [_fv("a@x.io", CSV)], _ctx())
    assert res.agreed is False
    assert all(c.winner for c in res.contributions)


# -- SingleValuePolicy --------------------------------------------------------

def test_single_value_agreement():
    res = SingleValuePolicy().merge("full_name",
        [_fv("Ada Lovelace", CSV), _fv("Ada Lovelace", PDF)], _ctx())
    assert res.chosen_value == "Ada Lovelace"
    assert res.reason is MergeReason.AGREEMENT
    assert res.agreed is True and res.conflict is False
    assert sum(c.winner for c in res.contributions) == 2  # both back the value


def test_single_value_only_source():
    res = SingleValuePolicy().merge("headline", [_fv("Engineer", CSV)], _ctx())
    assert res.reason is MergeReason.ONLY_SOURCE
    assert res.conflict is False


def test_single_value_conflict_prefers_structured_csv():
    res = SingleValuePolicy().merge("headline",
        [_fv("Senior Software Engineer", CSV), _fv("Software Engineer", PDF)], _ctx())
    assert res.chosen_value == "Senior Software Engineer"   # CSV wins
    assert res.reason is MergeReason.STRUCTURED_PREFERRED
    assert res.conflict is True
    winners = [c for c in res.contributions if c.winner]
    assert len(winners) == 1 and winners[0].source_type is CSV


def test_single_value_conflict_is_deterministic():
    a = SingleValuePolicy().merge("headline", [_fv("A", CSV), _fv("B", PDF)], _ctx())
    b = SingleValuePolicy().merge("headline", [_fv("B", PDF), _fv("A", CSV)], _ctx())
    assert a.chosen_value == b.chosen_value == "A"   # CSV reliability wins both orders


def test_single_value_conflict_source_reliability_reason():
    # Reliability inverted (resume more reliable) so the winner is PDF, not CSV:
    # the structured-preferred label does not apply, but reliability still decides.
    ctx = MergeContext(candidate_id="c", reliability={CSV: 0.5, PDF: 0.9})
    res = SingleValuePolicy().merge("headline", [_fv("from_csv", CSV), _fv("from_pdf", PDF)], ctx)
    assert res.chosen_value == "from_pdf"
    assert res.reason is MergeReason.SOURCE_RELIABILITY


def test_single_value_conflict_higher_input_confidence_reason():
    # Equal reliability -> the tiebreak is input confidence; winner is PDF so the
    # structured-preferred label does not apply.
    ctx = MergeContext(candidate_id="c", reliability={CSV: 0.7, PDF: 0.7})
    res = SingleValuePolicy().merge(
        "headline", [_fv("from_csv", CSV, conf=0.4), _fv("from_pdf", PDF, conf=0.9)], ctx)
    assert res.chosen_value == "from_pdf"
    assert res.reason is MergeReason.HIGHER_INPUT_CONFIDENCE


# -- HighestConfidencePolicy --------------------------------------------------

def test_highest_confidence_picks_most_confident():
    res = HighestConfidencePolicy().merge("years_experience",
        [_fv("8", CSV, conf=0.6), _fv("10", PDF, conf=0.95)], _ctx())
    assert res.chosen_value == "10"
    assert res.reason is MergeReason.HIGHER_INPUT_CONFIDENCE


def test_highest_confidence_falls_back_to_reliability():
    # No explicit input_confidence -> uses reliability (CSV 0.9 > PDF 0.7).
    res = HighestConfidencePolicy().merge("years_experience",
        [_fv("8", CSV), _fv("10", PDF)], _ctx())
    assert res.chosen_value == "8"


def test_highest_confidence_single_source_only_source():
    res = HighestConfidencePolicy().merge("years_experience", [_fv("8", CSV)], _ctx())
    assert res.reason is MergeReason.ONLY_SOURCE


# -- ExperienceMergePolicy ----------------------------------------------------

def test_experience_union_dedupes_by_org_and_role():
    e1 = {"title": "Engineer", "company": "Acme", "start": "2019-01"}
    e1_dup = {"title": "engineer", "company": "ACME", "start": "2019-01"}  # same after normalize
    e2 = {"title": "Lead", "company": "Globex"}
    res = ExperienceMergePolicy().merge("experience",
        [_fv(e1, CSV), _fv(e1_dup, PDF), _fv(e2, PDF)], _ctx())
    assert len(res.chosen_value) == 2                  # dup collapsed
    assert res.reason is MergeReason.UNION


def test_experience_union_keeps_distinct_entries():
    e1 = {"degree": "BSc", "institution": "MIT"}
    e2 = {"degree": "PhD", "institution": "MIT"}
    res = ExperienceMergePolicy().merge("education", [_fv(e1, PDF), _fv(e2, PDF)], _ctx())
    assert len(res.chosen_value) == 2
