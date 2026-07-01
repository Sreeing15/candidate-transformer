"""Closed vocabularies used across the pipeline.

Centralizing these as enums (rather than bare strings) gives us exhaustiveness
checking, prevents typos in business logic, and documents the full set of values
a reviewer needs to reason about. All enums inherit from ``str`` so they serialize
cleanly to JSON and compare naturally with string literals.
"""

from __future__ import annotations

from enum import Enum


class SourceType(str, Enum):
    """Every data source the pipeline can ingest.

    The implementation intentionally ships only the two sources below. Future
    sources (GitHub, LinkedIn, ATS JSON, Recruiter Notes) are added by appending
    a member here and implementing one extractor — no pipeline change required.
    """

    RECRUITER_CSV = "recruiter_csv"
    RESUME_PDF = "resume_pdf"


class MatchKey(str, Enum):
    """Deterministic keys used by entity resolution, in precedence order.

    EMAIL is the strongest signal, PHONE next, and NAME_COMPANY is the weakest
    fallback. Location is intentionally NOT a match key.
    """

    EMAIL = "email"
    PHONE = "phone"
    NAME_COMPANY = "name_company"


class MergeReason(str, Enum):
    """Why a particular value won during merge. Recorded for inspectability."""

    ONLY_SOURCE = "only_source"               # exactly one source offered a value
    AGREEMENT = "agreement"                    # multiple sources offered the same value
    SOURCE_RELIABILITY = "source_reliability"  # more reliable source preferred
    STRUCTURED_PREFERRED = "structured_preferred"  # structured beat unstructured
    HIGHER_INPUT_CONFIDENCE = "higher_input_confidence"  # final tiebreak
    UNION = "union"                            # multi-value field: union of all sources


class NormalizationMethod(str, Enum):
    """How a value was normalized. Travels with the value for provenance."""

    PHONE_E164 = "phone_e164"
    EMAIL_NORMALIZED = "email_normalized"
    DATE_YYYY_MM = "date_yyyy_mm"
    SKILL_CANONICAL = "skill_canonical"
    COUNTRY_ISO = "country_iso"
    VERBATIM = "verbatim"  # value passed through unchanged (already clean / no rule)


class ExtractionMethod(str, Enum):
    """How a value was originally pulled from its source.

    Recorded in provenance so a reviewer can see whether a field came from a
    structured column read or from heuristic text parsing. There is one method
    per supported source today; the mapping lives in the Provenance Engine.
    """

    STRUCTURED_CSV = "structured_csv"   # read directly from a named CSV column
    PDF_TEXT = "pdf_text"               # parsed from extracted resume text
