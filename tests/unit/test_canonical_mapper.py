"""Unit tests for :class:`CanonicalMapper`."""

from __future__ import annotations

from src.mappers.canonical_mapper import CanonicalMapper
from src.models.enums import NormalizationMethod, SourceType
from src.models.records import RawRecord

MAP = CanonicalMapper()


def _csv(raw: dict) -> RawRecord:
    return RawRecord(source_type=SourceType.RECRUITER_CSV, source_id="row:2", raw=raw)


def _resume(raw: dict) -> RawRecord:
    return RawRecord(source_type=SourceType.RESUME_PDF, source_id="ada.pdf", raw=raw)


def test_renames_source_fields_to_canonical():
    rec = MAP.map(_csv({"full_name": "Ada", "current_title": "Engineer"}))
    assert [fv.value for fv in rec.fields["full_name"]] == ["Ada"]
    assert [fv.value for fv in rec.fields["headline"]] == ["Engineer"]


def test_does_not_normalize_values():
    # Casing/format preserved; method stays VERBATIM (mapper never normalizes).
    rec = MAP.map(_csv({"email": "Ada.Lovelace@Example.com"}))
    fv = rec.fields["emails"][0]
    assert fv.value == "Ada.Lovelace@Example.com"
    assert fv.method is NormalizationMethod.VERBATIM
    assert fv.input_confidence is None  # never assigns confidence


def test_multiple_source_columns_into_one_field():
    rec = MAP.map(_csv({"email": "a@x.io", "email_alt": "b@y.io",
                        "phone": "111", "mobile": "222"}))
    assert {fv.value for fv in rec.fields["emails"]} == {"a@x.io", "b@y.io"}
    assert {fv.value for fv in rec.fields["phones"]} == {"111", "222"}


def test_delimited_skills_split():
    rec = MAP.map(_csv({"skills": "JS, React, Python"}))
    assert [fv.value for fv in rec.fields["skills"]] == ["JS", "React", "Python"]


def test_unknown_columns_dropped():
    rec = MAP.map(_csv({"full_name": "Ada", "notes": "ignore me"}))
    assert "notes" not in rec.fields
    assert all("ignore" not in str(fv.value) for vs in rec.fields.values() for fv in vs)


def test_empty_values_skipped():
    rec = MAP.map(_csv({"full_name": "Ada", "email": None, "phone": ""}))
    assert "emails" not in rec.fields
    assert "phones" not in rec.fields


def test_resume_company_derived_from_experience():
    rec = MAP.map(_resume({"name": "Ada",
                           "experience": [{"title": "Eng", "company": "Analytical Engines Inc"}]}))
    assert [fv.value for fv in rec.fields["company"]] == ["Analytical Engines Inc"]


def test_record_id_is_stable_and_unique():
    rec = MAP.map(_csv({"full_name": "Ada"}))
    assert rec.record_id == "recruiter_csv:row:2"
