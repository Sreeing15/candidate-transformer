"""Unit tests for :class:`DictionaryEntityResolver`."""

from __future__ import annotations

from src.models.enums import MatchKey, SourceType
from src.models.records import CanonicalRecord, FieldValue
from src.resolution.matchers import EmailMatcher, NameCompanyMatcher, PhoneMatcher
from src.resolution.resolver import DictionaryEntityResolver


def _resolver() -> DictionaryEntityResolver:
    return DictionaryEntityResolver([EmailMatcher(), PhoneMatcher(), NameCompanyMatcher()])


def _rec(rid, source, **fields) -> CanonicalRecord:
    wrapped = {
        f: [FieldValue(value=v, source_type=source, source_id=rid) for v in (vs if isinstance(vs, list) else [vs])]
        for f, vs in fields.items()
    }
    return CanonicalRecord(source_type=source, source_id=rid, record_id=rid, fields=wrapped)


def test_links_two_records_by_email():
    a = _rec("csv:1", SourceType.RECRUITER_CSV, emails="ada@x.io", phones="+14155550101")
    b = _rec("pdf:1", SourceType.RESUME_PDF, emails="ada@x.io")
    clusters = _resolver().resolve([a, b])
    assert len(clusters) == 1
    assert len(clusters[0].records) == 2
    assert clusters[0].link_evidence[0].match_key is MatchKey.EMAIL


def test_links_by_phone_when_no_shared_email():
    a = _rec("csv:1", SourceType.RECRUITER_CSV, emails="grace@navy.mil", phones="+14155550102")
    b = _rec("pdf:1", SourceType.RESUME_PDF, phones="+14155550102")  # no email
    clusters = _resolver().resolve([a, b])
    assert len(clusters) == 1
    assert clusters[0].link_evidence[0].match_key is MatchKey.PHONE


def test_links_by_name_company_fallback():
    a = _rec("csv:1", SourceType.RECRUITER_CSV, full_name="Radia Perlman", company="Sun Microsystems")
    b = _rec("pdf:1", SourceType.RESUME_PDF, full_name="Radia Perlman", company="Sun Microsystems")
    clusters = _resolver().resolve([a, b])
    assert len(clusters) == 1
    assert clusters[0].link_evidence[0].match_key is MatchKey.NAME_COMPANY


def test_distinct_people_stay_separate():
    a = _rec("csv:1", SourceType.RECRUITER_CSV, emails="ada@x.io")
    b = _rec("csv:2", SourceType.RECRUITER_CSV, emails="grace@navy.mil")
    clusters = _resolver().resolve([a, b])
    assert len(clusters) == 2


def test_email_precedence_over_phone():
    # Same email but different phones -> still one cluster (email wins precedence).
    a = _rec("csv:1", SourceType.RECRUITER_CSV, emails="ada@x.io", phones="+14155550101")
    b = _rec("pdf:1", SourceType.RESUME_PDF, emails="ada@x.io", phones="+19999999999")
    assert len(_resolver().resolve([a, b])) == 1


def test_deterministic_regardless_of_input_order():
    a = _rec("csv:1", SourceType.RECRUITER_CSV, emails="ada@x.io")
    b = _rec("pdf:1", SourceType.RESUME_PDF, emails="ada@x.io")
    c = _rec("csv:2", SourceType.RECRUITER_CSV, emails="grace@navy.mil")
    forward = _resolver().resolve([a, b, c])
    reverse = _resolver().resolve([c, b, a])
    assert [cl.cluster_id for cl in forward] == [cl.cluster_id for cl in reverse]
    assert [sorted(r.record_id for r in cl.records) for cl in forward] == \
           [sorted(r.record_id for r in cl.records) for cl in reverse]


def test_record_without_keys_becomes_singleton():
    a = _rec("pdf:1", SourceType.RESUME_PDF, full_name="No Keys")  # name only, no company
    clusters = _resolver().resolve([a])
    assert len(clusters) == 1
    assert clusters[0].link_evidence == []


def test_blank_name_company_yields_no_key():
    # Whitespace-only name/company normalize to empty -> not a usable match key,
    # so two such records do NOT link on the fallback.
    a = _rec("csv:1", SourceType.RECRUITER_CSV, full_name="   ", company="   ")
    b = _rec("pdf:1", SourceType.RESUME_PDF, full_name="   ", company="   ")
    clusters = _resolver().resolve([a, b])
    assert len(clusters) == 2
    assert all(c.link_evidence == [] for c in clusters)
