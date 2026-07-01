"""Unit tests for :class:`ProvenanceEngine`."""

from __future__ import annotations

from src.models.enums import (
    ExtractionMethod,
    MergeReason,
    NormalizationMethod,
    SourceType,
)
from src.models.resolution import FieldResolution, ResolutionTrace, SourceContribution
from src.provenance.provenance_engine import ProvenanceEngine

CSV = SourceType.RECRUITER_CSV
PDF = SourceType.RESUME_PDF
ENGINE = ProvenanceEngine()


def _contrib(source, method=NormalizationMethod.VERBATIM, winner=True):
    return SourceContribution(source_type=source, source_id="row:2", value="v",
                              method=method, winner=winner)


def _trace(resolutions):
    return ResolutionTrace(candidate_id="cand-0001", resolutions=resolutions)


def test_entry_contains_all_required_fields():
    res = FieldResolution(field="emails", chosen_value=["a@x.io"], reason=MergeReason.UNION,
                          policy="union",
                          contributions=[_contrib(CSV, NormalizationMethod.EMAIL_NORMALIZED)])
    prov = ENGINE.build(_trace({"emails": res}))
    entry = prov["emails"][0]
    # source, extraction method, normalization method, merge policy, merge reason.
    assert entry.source_type is CSV
    assert entry.source_id == "row:2"
    assert entry.extraction_method is ExtractionMethod.STRUCTURED_CSV
    assert entry.normalization_method is NormalizationMethod.EMAIL_NORMALIZED
    assert entry.merge_policy == "union"
    assert entry.merge_reason is MergeReason.UNION


def test_extraction_method_tracks_source():
    res = FieldResolution(field="headline", chosen_value="Engineer",
                          reason=MergeReason.ONLY_SOURCE, policy="single_value",
                          contributions=[_contrib(PDF)])
    prov = ENGINE.build(_trace({"headline": res}))
    assert prov["headline"][0].extraction_method is ExtractionMethod.PDF_TEXT


def test_only_winning_contributions_appear():
    # A conflict: CSV won, resume lost. Provenance should list only CSV.
    res = FieldResolution(field="headline", chosen_value="Senior Engineer",
                          reason=MergeReason.STRUCTURED_PREFERRED, policy="single_value",
                          contributions=[_contrib(CSV, winner=True), _contrib(PDF, winner=False)],
                          conflict=True)
    prov = ENGINE.build(_trace({"headline": res}))
    assert len(prov["headline"]) == 1
    assert prov["headline"][0].source_type is CSV


def test_union_attributes_every_contributing_source():
    res = FieldResolution(field="skills", chosen_value=["Python", "React"],
                          reason=MergeReason.UNION, policy="union",
                          contributions=[_contrib(CSV), _contrib(PDF)], agreed=True)
    prov = ENGINE.build(_trace({"skills": res}))
    assert {p.source_type for p in prov["skills"]} == {CSV, PDF}


def test_confidence_is_stamped_when_provided():
    res = FieldResolution(field="emails", chosen_value=["a@x.io"], reason=MergeReason.UNION,
                          policy="union", contributions=[_contrib(CSV)])
    prov = ENGINE.build(_trace({"emails": res}), field_confidence={"emails": 0.95})
    assert prov["emails"][0].confidence == 0.95


def test_confidence_absent_when_not_provided():
    res = FieldResolution(field="emails", chosen_value=["a@x.io"], reason=MergeReason.UNION,
                          policy="union", contributions=[_contrib(CSV)])
    prov = ENGINE.build(_trace({"emails": res}))
    assert prov["emails"][0].confidence is None
