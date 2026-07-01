"""Unit tests for :class:`PhoneNormalizer`."""

from __future__ import annotations

import pytest

from src.normalizers.phone import PhoneNormalizer

US = PhoneNormalizer(default_region="US")


@pytest.mark.parametrize("raw,expected", [
    ("(415) 555-0101", "+14155550101"),
    ("415.555.0102", "+14155550102"),
    ("+1 415-555-0101", "+14155550101"),
    ("+1.650.555.0107", "+16505550107"),
    ("+44 20 7946 0103", "+442079460103"),   # explicit country code wins over region
    ("+31 20 555 0109", "+31205550109"),
])
def test_valid_numbers_become_e164(raw, expected):
    out = US.normalize(raw)
    assert out.ok is True
    assert out.value == expected


def test_differently_formatted_same_number_agree():
    # The agreement case that lets merge dedupe to one phone.
    assert US.normalize("(415) 555-0101").value == US.normalize("+1 415-555-0101").value


@pytest.mark.parametrize("raw", ["N/A", "garbage##", "12", "", "   ", "phone: none"])
def test_malformed_returns_null(raw):
    out = US.normalize(raw)
    assert out.ok is False
    assert out.value is None


def test_no_region_requires_country_code():
    n = PhoneNormalizer(default_region=None)
    assert n.normalize("(415) 555-0101").ok is False       # no + and no region
    assert n.normalize("+14155550101").value == "+14155550101"
