"""Unit tests for :class:`CountryNormalizer`."""

from __future__ import annotations

import pytest

from src.normalizers.country import CountryNormalizer

N = CountryNormalizer()


@pytest.mark.parametrize("raw,expected", [
    ("USA", "US"),
    ("United States", "US"),
    ("United Kingdom", "GB"),
    ("UK", "GB"),                 # informal alias
    ("Netherlands", "NL"),
    ("Germany", "DE"),
    ("Deutschland", "DE"),        # informal alias
    ("France", "FR"),
])
def test_known_countries_map_to_alpha2(raw, expected):
    out = N.normalize(raw)
    assert out.ok is True
    assert out.value == expected


@pytest.mark.parametrize("raw", ["Atlantis", "Narnia", "", "   ", "XYZ"])
def test_unknown_country_returns_null(raw):
    out = N.normalize(raw)
    assert out.ok is False
    assert out.value is None
