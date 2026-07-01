"""Match-key matchers.

Responsibility: each matcher extracts the normalized blocking keys a record
exposes for one match dimension (email, phone, or name+company).
Inputs: one normalized :class:`CanonicalRecord`.
Outputs: a set of string keys (empty when the record has no value for the dimension).
Why they exist: they isolate "what makes two records the same person" from the
    resolver's clustering mechanism. Swapping or adding a match dimension (e.g. a
    future fuzzy matcher) means adding a matcher — the resolver is unchanged.

Because matchers run *after* normalization, emails are already lowercased and
phones are E.164, so equality is exact. Name and company are not normalized by a
dedicated normalizer, so the name+company matcher applies :func:`normalize_key`
(casefold + whitespace collapse) itself.
"""

from __future__ import annotations

from typing import ClassVar

from src.interfaces.resolver import BaseMatcher
from src.models.enums import MatchKey
from src.models.records import CanonicalRecord
from src.utils.text import normalize_key


def _values(record: CanonicalRecord, field: str) -> list:
    return [fv.value for fv in record.fields.get(field, [])]


class EmailMatcher(BaseMatcher):
    """Keys a record by each of its normalized email addresses."""

    key: ClassVar[MatchKey] = MatchKey.EMAIL

    def keys_for(self, record: CanonicalRecord) -> set[str]:
        return {str(v) for v in _values(record, "emails") if v}


class PhoneMatcher(BaseMatcher):
    """Keys a record by each of its E.164 phone numbers."""

    key: ClassVar[MatchKey] = MatchKey.PHONE

    def keys_for(self, record: CanonicalRecord) -> set[str]:
        return {str(v) for v in _values(record, "phones") if v}


class NameCompanyMatcher(BaseMatcher):
    """Keys a record by ``normalized_full_name|normalized_company`` (the fallback).

    Returns an empty set unless *both* a name and a company are present, since
    either alone is too weak to assert identity.
    """

    key: ClassVar[MatchKey] = MatchKey.NAME_COMPANY

    def keys_for(self, record: CanonicalRecord) -> set[str]:
        names = _values(record, "full_name")
        companies = _values(record, "company")
        if not names or not companies:
            return set()
        name = normalize_key(str(names[0]))
        company = normalize_key(str(companies[0]))
        if not name or not company:
            return set()
        return {f"{name}|{company}"}
