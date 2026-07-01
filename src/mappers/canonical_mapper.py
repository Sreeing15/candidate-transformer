"""Canonical Mapper — source vocabulary to canonical vocabulary.

Responsibility: translate a source-native :class:`RawRecord` into a
:class:`CanonicalRecord` by renaming fields to canonical paths and wrapping each
value as a source-tagged :class:`FieldValue`. **That is its only job.**
Inputs: one :class:`RawRecord` (raw source field names -> raw values).
Outputs: one :class:`CanonicalRecord` (canonical field paths -> ``[FieldValue]``).
Why it exists: it is the single seam where source-specific field naming is
    contained. Every other layer speaks canonical vocabulary, so adding a source
    means adding a mapping table here — nothing downstream changes.

Explicitly NOT done here (each belongs to a later, separate layer):
* no value normalization (values stay verbatim; method is ``VERBATIM``);
* no validation; no merging; no confidence assignment.

The only structural work performed is field *translation*: splitting a delimited
cell into multiple canonical values (a naming/shape concern), and — for resumes —
surfacing the primary employer from the first experience entry into the internal
``company`` field used by the name+company match key. These are renames/projections
of existing data, not value cleaning.
"""

from __future__ import annotations

from dataclasses import dataclass

from src.interfaces.mapper import BaseCanonicalMapper
from src.models.enums import NormalizationMethod, SourceType
from src.models.records import CanonicalRecord, FieldValue, RawRecord
from src.utils.text import split_multi


@dataclass(frozen=True)
class FieldMapping:
    """One source-field -> canonical-field rule.

    Attributes:
        canonical: Target canonical field path (e.g. ``"emails"``, ``"location.city"``).
        split: Source cell is a delimited string to split into multiple values.
        is_list: Source value is already a list of values.
        is_struct: Values are structured entries (dicts), e.g. experience/education.
    """

    canonical: str
    split: bool = False
    is_list: bool = False
    is_struct: bool = False


# Recruiter CSV: source column -> canonical field. Unlisted columns (e.g. "notes")
# are intentionally dropped.
_CSV_MAP: dict[str, FieldMapping] = {
    "full_name": FieldMapping("full_name"),
    "email": FieldMapping("emails"),
    "email_alt": FieldMapping("emails"),
    "phone": FieldMapping("phones"),
    "mobile": FieldMapping("phones"),
    "skills": FieldMapping("skills", split=True),
    "current_title": FieldMapping("headline"),
    "company": FieldMapping("company"),
    "location": FieldMapping("location.city"),
    "country": FieldMapping("location.country_iso2"),
    "years_experience": FieldMapping("years_experience"),
    "linkedin": FieldMapping("links"),
}

# Resume: source field (as produced by ResumeExtractor) -> canonical field.
_RESUME_MAP: dict[str, FieldMapping] = {
    "name": FieldMapping("full_name"),
    "headline": FieldMapping("headline"),
    "emails": FieldMapping("emails", is_list=True),
    "phones": FieldMapping("phones", is_list=True),
    "links": FieldMapping("links", is_list=True),
    "skills": FieldMapping("skills", split=True),
    "location": FieldMapping("location.city"),
    "experience": FieldMapping("experience", is_list=True, is_struct=True),
    "education": FieldMapping("education", is_list=True, is_struct=True),
}

_MAPS: dict[SourceType, dict[str, FieldMapping]] = {
    SourceType.RECRUITER_CSV: _CSV_MAP,
    SourceType.RESUME_PDF: _RESUME_MAP,
}


class CanonicalMapper(BaseCanonicalMapper):
    """Translates raw records of any supported source into canonical records."""

    def map(self, record: RawRecord) -> CanonicalRecord:
        """Rename ``record``'s fields to canonical paths; leave values untouched."""
        mapping = _MAPS.get(record.source_type)
        if mapping is None:
            # Unknown source: emit an empty canonical record rather than guessing.
            return self._empty(record)

        fields: dict[str, list[FieldValue]] = {}
        for source_field, raw_value in record.raw.items():
            rule = mapping.get(source_field)
            if rule is None or raw_value is None:
                continue
            for value in self._expand(raw_value, rule):
                if value in (None, ""):
                    continue
                fields.setdefault(rule.canonical, []).append(
                    self._wrap(value, record))

        self._derive_company(record, fields)
        return CanonicalRecord(
            source_type=record.source_type,
            source_id=record.source_id,
            record_id=self._record_id(record),
            fields=fields,
        )

    # -- helpers ---------------------------------------------------------------

    @staticmethod
    def _expand(raw_value: object, rule: FieldMapping) -> list[object]:
        """Turn a raw source value into the list of canonical values it represents."""
        if rule.is_list:
            return list(raw_value) if isinstance(raw_value, list) else [raw_value]
        if rule.split and isinstance(raw_value, str):
            return split_multi(raw_value)
        return [raw_value]

    def _wrap(self, value: object, record: RawRecord) -> FieldValue:
        """Wrap a value as a verbatim, source-tagged FieldValue (no confidence)."""
        return FieldValue(
            value=value,
            source_type=record.source_type,
            source_id=record.source_id,
            method=NormalizationMethod.VERBATIM,
            input_confidence=None,
        )

    def _derive_company(self, record: RawRecord, fields: dict[str, list[FieldValue]]) -> None:
        """For resumes, surface the primary employer (first experience entry's
        company) into the internal ``company`` field used by the name+company match
        key. This is a projection of existing data, not value cleaning."""
        if record.source_type is not SourceType.RESUME_PDF or "company" in fields:
            return
        for fv in fields.get("experience", []):
            entry = fv.value
            company = entry.get("company") if isinstance(entry, dict) else None
            if company:
                fields["company"] = [self._wrap(company, record)]
                return

    @staticmethod
    def _record_id(record: RawRecord) -> str:
        """Stable, unique id for the record across the whole run."""
        return f"{record.source_type.value}:{record.source_id}"

    def _empty(self, record: RawRecord) -> CanonicalRecord:
        return CanonicalRecord(
            source_type=record.source_type,
            source_id=record.source_id,
            record_id=self._record_id(record),
            fields={},
        )
