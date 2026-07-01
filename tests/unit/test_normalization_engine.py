"""Unit tests for :class:`NormalizationEngine`."""

from __future__ import annotations

from src.models.enums import NormalizationMethod, SourceType
from src.models.records import CanonicalRecord, FieldValue
from src.normalizers.engine import NormalizationEngine
from src.normalizers.registry import default_registry

ENGINE = NormalizationEngine(default_registry())


def _fv(value, source=SourceType.RECRUITER_CSV):
    return FieldValue(value=value, source_type=source, source_id="row:2")


def _record(fields: dict[str, list[FieldValue]]) -> CanonicalRecord:
    return CanonicalRecord(source_type=SourceType.RECRUITER_CSV, source_id="row:2",
                           record_id="recruiter_csv:row:2", fields=fields)


def test_routes_each_field_to_its_normalizer():
    rec = ENGINE.normalize(_record({
        "emails": [_fv("Ada.Lovelace@Example.com")],
        "phones": [_fv("(415) 555-0101")],
        "location.country_iso2": [_fv("USA")],
    }))
    assert rec.fields["emails"][0].value == "ada.lovelace@example.com"
    assert rec.fields["emails"][0].method is NormalizationMethod.EMAIL_NORMALIZED
    assert rec.fields["phones"][0].value == "+14155550101"
    assert rec.fields["location.country_iso2"][0].value == "US"


def test_preserves_source_metadata():
    rec = ENGINE.normalize(_record({"emails": [_fv("a@x.io", SourceType.RESUME_PDF)]}))
    fv = rec.fields["emails"][0]
    assert fv.source_type is SourceType.RESUME_PDF
    assert fv.source_id == "row:2"


def test_drops_unnormalizable_values_rather_than_guessing():
    rec = ENGINE.normalize(_record({"phones": [_fv("garbage##"), _fv("(415) 555-0101")]}))
    # The junk number is dropped; only the valid one survives.
    assert [fv.value for fv in rec.fields["phones"]] == ["+14155550101"]


def test_dedupes_multivalued_scalar_fields():
    rec = ENGINE.normalize(_record({"skills": [_fv("JS"), _fv("JavaScript"), _fv("Python"), _fv("python")]}))
    assert rec.fields["skills"] != []
    values = [fv.value for fv in rec.fields["skills"]]
    assert values.count("JavaScript") == 1
    assert values.count("Python") == 1


def test_verbatim_fields_trimmed_not_normalized():
    rec = ENGINE.normalize(_record({"full_name": [_fv("  Ada   Lovelace ")]}))
    fv = rec.fields["full_name"][0]
    assert fv.value == "Ada Lovelace"
    assert fv.method is NormalizationMethod.VERBATIM


def test_structured_date_subfields_normalized():
    entry = {"title": "Engineer", "company": "X", "start": "Jan 2019", "end": "2012"}
    rec = ENGINE.normalize(_record({"experience": [_fv(entry)]}))
    out = rec.fields["experience"][0].value
    assert out["start"] == "2019-01"
    assert out["end"] == "2012"           # year-only granularity preserved
