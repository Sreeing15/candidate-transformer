"""Unit tests for :class:`EmailNormalizer`."""

from __future__ import annotations

import pytest

from src.normalizers.email import EmailNormalizer

N = EmailNormalizer()


@pytest.mark.parametrize("raw,expected", [
    ("Ada.Lovelace@Example.com", "ada.lovelace@example.com"),
    ("  grace@navy.mil  ", "grace@navy.mil"),
    ("Knuth@Stanford.EDU", "knuth@stanford.edu"),
    ("Alan.Turing@Bletchley.UK", "alan.turing@bletchley.uk"),
])
def test_casing_and_whitespace_normalized(raw, expected):
    out = N.normalize(raw)
    assert out.ok is True
    assert out.value == expected


def test_casing_variants_agree():
    assert N.normalize("Ada.Lovelace@Example.com").value == N.normalize("ada.lovelace@example.com").value


@pytest.mark.parametrize("raw", ["not-an-email", "missing@tld", "@nobody.com", "a@b@c.com", "", "   "])
def test_invalid_returns_null(raw):
    out = N.normalize(raw)
    assert out.ok is False
    assert out.value is None


def test_distinct_locals_do_not_collapse():
    # dijkstra@ vs e.dijkstra@ must remain distinct (union of two, not agreement).
    assert N.normalize("dijkstra@utexas.edu").value != N.normalize("e.dijkstra@utexas.edu").value
