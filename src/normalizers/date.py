"""Date normalization to ``YYYY`` or ``YYYY-MM`` (partial dates supported).

Responsibility: turn a free-text date token into a canonical partial-date string,
preserving the granularity actually present (year-only stays year-only), or
``None`` when no date is present (e.g. "Present").
Inputs: one raw date string.
Outputs: a :class:`NormalizationOutcome` with ``"YYYY"`` / ``"YYYY-MM"`` or ``None``.
Why it exists: resumes contain dates in many forms ("Jan 2019", "2012",
    "03/2021"); the canonical model standardizes on partial ISO so dates sort and
    compare uniformly. Crucially it must NOT invent a month the source didn't give.

Approach (interview-friendly trade-off): regex first to decide *granularity*
deterministically, then ``dateutil`` only to resolve month *names*. This avoids a
bespoke month-name table while keeping us in control of whether the output is
year- or month-precision — ``dateutil`` alone can't tell us which fields were
present, so we never let it fabricate a month.
"""

from __future__ import annotations

import re

from dateutil import parser as dateutil_parser

from src.interfaces.normalizer import BaseNormalizer
from src.models.enums import NormalizationMethod
from src.models.records import NormalizationOutcome

_FAIL = NormalizationOutcome(value=None, method=NormalizationMethod.DATE_YYYY_MM, ok=False)

# Tokens that are explicitly "not a date" — an ongoing role's end, etc.
_NON_DATES = {"present", "current", "now", "ongoing", "to date", "n/a", ""}

_YEAR_ONLY = re.compile(r"^\s*(\d{4})\s*$")
_YYYY_MM = re.compile(r"^\s*(\d{4})[-/](\d{1,2})\s*$")          # 2021-03 / 2021/3
_MM_YYYY = re.compile(r"^\s*(\d{1,2})[-/](\d{4})\s*$")          # 03/2021
_HAS_MONTH_WORD = re.compile(r"[A-Za-z]{3,}")                    # "Jan", "January"


def _ok(value: str) -> NormalizationOutcome:
    return NormalizationOutcome(value=value, method=NormalizationMethod.DATE_YYYY_MM)


class DateNormalizer(BaseNormalizer):
    """Normalizes partial/ambiguous dates to ``YYYY`` or ``YYYY-MM``."""

    field_type = "date"

    def normalize(self, value: str) -> NormalizationOutcome:
        """Return a partial-ISO date string, or an ``ok=False`` null outcome."""
        if value is None or value.strip().casefold() in _NON_DATES:
            return _FAIL.model_copy(update={"note": "no date / ongoing"})
        raw = value.strip()

        if m := _YEAR_ONLY.match(raw):
            return _ok(m.group(1))

        if m := _YYYY_MM.match(raw):
            return self._compose(m.group(1), m.group(2), raw)
        if m := _MM_YYYY.match(raw):
            return self._compose(m.group(2), m.group(1), raw)

        # Month-name forms ("Jan 2019", "January 2019"): use dateutil to resolve
        # the month, but only accept month-precision when a month word is present.
        if _HAS_MONTH_WORD.search(raw):
            try:
                dt = dateutil_parser.parse(raw, default=dateutil_parser.parse("2000-01-01"))
            except (ValueError, OverflowError):
                return _FAIL.model_copy(update={"note": "unparseable"})
            return _ok(f"{dt.year:04d}-{dt.month:02d}")

        return _FAIL.model_copy(update={"note": "unrecognized date format"})

    @staticmethod
    def _compose(year: str, month: str, raw: str) -> NormalizationOutcome:
        """Validate a numeric month and emit ``YYYY-MM``."""
        month_i = int(month)
        if not 1 <= month_i <= 12:
            return _FAIL.model_copy(update={"note": f"month out of range in '{raw}'"})
        return _ok(f"{int(year):04d}-{month_i:02d}")
