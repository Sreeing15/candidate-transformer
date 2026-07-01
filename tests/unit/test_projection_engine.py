"""Unit tests for :class:`ProjectionEngine`."""

from __future__ import annotations

import pytest

from src.config.schema import FieldSpec, ProjectionConfig
from src.models.canonical import Candidate, Experience, Location
from src.models.enums import ExtractionMethod, MergeReason, NormalizationMethod, SourceType
from src.models.provenance import Provenance
from src.projection.projection_engine import ProjectionEngine, ProjectionError

ENGINE = ProjectionEngine()


def _candidate(**overrides) -> Candidate:
    base = dict(
        candidate_id="cand-0001",
        full_name="Ada Lovelace",
        emails=["ada@x.io", "ada.alt@x.io"],
        phones=["+14155550101"],
        location=Location(raw="San Francisco", city="San Francisco", country_iso2="US"),
        headline="Engineer",
        years_experience=8.0,
        skills=["Python", "React"],
        experience=[Experience(company="Analytical Engines Inc", title="Engineer")],
        field_confidence={"emails": 1.0, "full_name": 0.9, "headline": 0.65},
        overall_confidence=0.88,
        provenance={
            "emails": [Provenance(
                field="emails", source_type=SourceType.RECRUITER_CSV, source_id="row:2",
                extraction_method=ExtractionMethod.STRUCTURED_CSV,
                normalization_method=NormalizationMethod.EMAIL_NORMALIZED,
                merge_policy="union", merge_reason=MergeReason.UNION, confidence=1.0)],
        },
    )
    base.update(overrides)
    return Candidate(**base)


def _config(fields, **kw) -> ProjectionConfig:
    return ProjectionConfig(fields=[FieldSpec(**f) for f in fields], **kw)


def test_field_selection_only_includes_listed_fields():
    out = ENGINE.project(_candidate(), _config([{"path": "full_name"}]))
    assert out == {"full_name": "Ada Lovelace"}


def test_field_renaming_via_from():
    out = ENGINE.project(_candidate(), _config([{"path": "id", "from": "candidate_id"}]))
    assert out == {"id": "cand-0001"}


def test_nested_output_path():
    out = ENGINE.project(_candidate(), _config([
        {"path": "contact.city", "from": "location.city"}]))
    assert out == {"contact": {"city": "San Francisco"}}


def test_array_element_extraction():
    out = ENGINE.project(_candidate(), _config([{"path": "primary_email", "from": "emails[0]"}]))
    assert out == {"primary_email": "ada@x.io"}


def test_nested_source_from_array_of_objects():
    out = ENGINE.project(_candidate(), _config([
        {"path": "current_company", "from": "experience[0].company"}]))
    assert out == {"current_company": "Analytical Engines Inc"}


def test_whole_array_projected():
    out = ENGINE.project(_candidate(), _config([{"path": "emails", "from": "emails", "type": "array"}]))
    assert out == {"emails": ["ada@x.io", "ada.alt@x.io"]}


def test_include_confidence_adds_section():
    out = ENGINE.project(_candidate(), _config(
        [{"path": "emails", "from": "emails", "type": "array"}], include_confidence=True))
    assert out["confidence"]["overall"] == 0.88
    assert out["confidence"]["fields"]["emails"] == 1.0


def test_exclude_confidence_by_default():
    out = ENGINE.project(_candidate(), _config([{"path": "full_name"}]))
    assert "confidence" not in out


def test_include_provenance_maps_to_output_field_name():
    out = ENGINE.project(_candidate(), _config(
        [{"path": "primary_email", "from": "emails[0]"}], include_provenance=True))
    assert "primary_email" in out["provenance"]
    entry = out["provenance"]["primary_email"][0]
    assert entry["source_type"] == "recruiter_csv"
    assert entry["merge_policy"] == "union"


def test_exclude_provenance_by_default():
    out = ENGINE.project(_candidate(), _config([{"path": "full_name"}]))
    assert "provenance" not in out


def test_missing_policy_null_writes_null():
    cand = _candidate(headline=None)
    out = ENGINE.project(cand, _config([{"path": "headline"}], on_missing="null"))
    assert out == {"headline": None}


def test_missing_policy_omit_drops_field():
    cand = _candidate(headline=None)
    out = ENGINE.project(cand, _config(
        [{"path": "full_name"}, {"path": "headline"}], on_missing="omit"))
    assert out == {"full_name": "Ada Lovelace"}


def test_missing_policy_error_raises():
    cand = _candidate(headline=None)
    with pytest.raises(ProjectionError):
        ENGINE.project(cand, _config([{"path": "headline"}], on_missing="error"))


def test_required_missing_raises_regardless_of_policy():
    cand = _candidate(headline=None)
    with pytest.raises(ProjectionError):
        ENGINE.project(cand, _config(
            [{"path": "headline", "required": True}], on_missing="null"))


def test_projection_does_not_mutate_candidate():
    cand = _candidate()
    before = cand.model_dump()
    ENGINE.project(cand, _config([{"path": "primary_email", "from": "emails[0]"}],
                                 include_confidence=True, include_provenance=True))
    assert cand.model_dump() == before


def test_projection_time_normalize_hook_applied():
    # A field spec may name a projection-time normalizer; here "country" maps a
    # free-text country to ISO alpha-2 at projection time.
    from src.normalizers.registry import default_registry

    engine = ProjectionEngine(default_registry())
    cand = _candidate(location=Location(raw="UK", city="London", country_iso2="United Kingdom"))
    out = engine.project(cand, _config([
        {"path": "country", "from": "location.country_iso2", "normalize": "country"}]))
    assert out == {"country": "GB"}
