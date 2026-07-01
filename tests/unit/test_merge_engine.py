"""Unit tests for :class:`MergeEngine`."""

from __future__ import annotations

import pytest

from src.models.enums import MergeReason, SourceType
from src.models.records import CanonicalRecord, FieldValue
from src.models.resolution import CandidateCluster
from src.mergers.merge_engine import MergeEngine

CSV = SourceType.RECRUITER_CSV
PDF = SourceType.RESUME_PDF
RELIABILITY = {CSV: 0.9, PDF: 0.7}


def _fv(value, source, sid="x"):
    return FieldValue(value=value, source_type=source, source_id=sid)


def _rec(rid, source, **fields) -> CanonicalRecord:
    wrapped = {
        f: [_fv(v, source, rid) for v in (vs if isinstance(vs, list) else [vs])]
        for f, vs in fields.items()
    }
    return CanonicalRecord(source_type=source, source_id=rid, record_id=rid, fields=wrapped)


def _cluster(*records) -> CandidateCluster:
    return CandidateCluster(cluster_id="cand-0001", records=list(records))


def _engine() -> MergeEngine:
    return MergeEngine(RELIABILITY)


def test_merges_cluster_into_single_candidate():
    csv = _rec("csv:1", CSV, full_name="Ada Lovelace", emails="ada@x.io",
               headline="Senior Software Engineer", company="Acme",
               **{"location.city": "San Francisco", "location.country_iso2": "US"})
    pdf = _rec("pdf:1", PDF, full_name="Ada Lovelace", emails="ada2@x.io",
               headline="Software Engineer")
    candidate, trace = _engine().merge(_cluster(csv, pdf))

    assert candidate.candidate_id == "cand-0001"
    assert candidate.full_name == "Ada Lovelace"
    assert set(candidate.emails) == {"ada@x.io", "ada2@x.io"}      # union
    assert candidate.headline == "Senior Software Engineer"        # CSV wins conflict
    assert candidate.location.city == "San Francisco"


def test_trace_records_winner_source_policy_and_reason():
    csv = _rec("csv:1", CSV, headline="Senior Software Engineer")
    pdf = _rec("pdf:1", PDF, headline="Software Engineer")
    _, trace = _engine().merge(_cluster(csv, pdf))

    res = trace.resolutions["headline"]
    assert res.chosen_value == "Senior Software Engineer"
    assert res.policy == "single_value"
    assert res.reason is MergeReason.STRUCTURED_PREFERRED
    winners = [c for c in res.contributions if c.winner]
    assert len(winners) == 1 and winners[0].source_type is CSV


def test_routes_fields_to_expected_policies():
    csv = _rec("csv:1", CSV, emails=["a@x.io"], full_name="Ada",
               years_experience="8")
    _, trace = _engine().merge(_cluster(csv))
    assert trace.resolutions["emails"].policy == "union"
    assert trace.resolutions["full_name"].policy == "single_value"
    assert trace.resolutions["years_experience"].policy == "highest_confidence"


def test_assembles_structured_experience_and_education():
    pdf = _rec("pdf:1", PDF,
               experience=[{"title": "Engineer", "company": "Acme", "start": "2019-01", "end": None}],
               education=[{"degree": "BSc", "institution": "MIT", "end": "2012"}])
    candidate, _ = _engine().merge(_cluster(pdf))
    assert candidate.experience[0].company == "Acme"
    assert candidate.education[0].institution == "MIT"


def test_years_experience_coerced_to_float():
    csv = _rec("csv:1", CSV, years_experience="8")
    candidate, _ = _engine().merge(_cluster(csv))
    assert candidate.years_experience == 8.0


def test_non_numeric_years_experience_becomes_none():
    csv = _rec("csv:1", CSV, years_experience="senior")
    candidate, _ = _engine().merge(_cluster(csv))
    assert candidate.years_experience is None


def test_trace_is_immutable():
    csv = _rec("csv:1", CSV, full_name="Ada")
    _, trace = _engine().merge(_cluster(csv))
    with pytest.raises(Exception):
        trace.candidate_id = "tampered"          # frozen model rejects mutation


def test_merge_is_deterministic_regardless_of_record_order():
    csv = _rec("csv:1", CSV, headline="A", emails="a@x.io")
    pdf = _rec("pdf:1", PDF, headline="B", emails="b@x.io")
    c1, t1 = _engine().merge(_cluster(csv, pdf))
    c2, t2 = _engine().merge(_cluster(pdf, csv))
    assert c1.headline == c2.headline
    assert c1.emails == c2.emails                 # union sorted -> identical
    assert list(t1.resolutions) == list(t2.resolutions)  # same field ordering
