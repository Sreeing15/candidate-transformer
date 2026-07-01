"""Unit tests for :class:`SkillNormalizer`."""

from __future__ import annotations

import pytest

from src.models.enums import NormalizationMethod
from src.normalizers.skill import SkillNormalizer

N = SkillNormalizer()


@pytest.mark.parametrize("raw,expected", [
    ("JS", "JavaScript"),
    ("Java Script", "JavaScript"),
    ("ReactJS", "React"),
    ("react.js", "React"),
    ("Node", "Node.js"),
    ("nodejs", "Node.js"),
    ("Cpp", "C++"),
    ("c++", "C++"),
    ("STP", "Spanning Tree Protocol"),
    ("OOP", "Object-Oriented Programming"),
])
def test_aliases_canonicalize(raw, expected):
    out = N.normalize(raw)
    assert out.ok is True
    assert out.value == expected
    assert out.method is NormalizationMethod.SKILL_CANONICAL


def test_unknown_skill_passes_through_trimmed():
    out = N.normalize("  Quantum Computing  ")
    assert out.value == "Quantum Computing"
    assert out.method is NormalizationMethod.VERBATIM  # signals "no alias rule applied"


def test_duplicate_spellings_canonicalize_equal():
    # "Python" and "python" both -> "Python" so a later dedupe collapses them.
    assert N.normalize("Python").value == N.normalize("python").value == "Python"


def test_empty_returns_null():
    assert N.normalize("").ok is False
