"""Unit tests for :class:`DateNormalizer`."""

from __future__ import annotations

import pytest

from src.normalizers.date import DateNormalizer

N = DateNormalizer()


@pytest.mark.parametrize("raw,expected", [
    ("2012", "2012"),            # year-only granularity preserved
    ("1934", "1934"),
    ("Jan 2019", "2019-01"),     # month name -> month precision
    ("January 2019", "2019-01"),
    ("2021-03", "2021-03"),
    ("2021-3", "2021-03"),
    ("03/2021", "2021-03"),
    ("12/2020", "2020-12"),
])
def test_partial_dates(raw, expected):
    out = N.normalize(raw)
    assert out.ok is True
    assert out.value == expected


def test_year_only_does_not_invent_month():
    out = N.normalize("2012")
    assert out.value == "2012"          # NOT "2012-01"


@pytest.mark.parametrize("raw", ["Present", "current", "ongoing", "N/A", "", "   ", "not a date"])
def test_non_dates_return_null(raw):
    out = N.normalize(raw)
    assert out.ok is False
    assert out.value is None


def test_invalid_month_rejected():
    assert N.normalize("2021-13").ok is False
