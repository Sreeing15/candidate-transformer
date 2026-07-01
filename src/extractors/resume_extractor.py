"""Resume PDF extractor.

Responsibility: extract a single candidate's fields from a resume PDF using
deterministic parsing (PyMuPDF text extraction + regex/section heuristics) and
return one :class:`RawRecord` in source-native vocabulary.
Inputs: a :class:`SourceDescriptor` pointing at a ``.pdf`` file.
Outputs: an :class:`ExtractionResult` (one record, plus warnings). Never raises.
Why it exists: it is the unstructured-source implementation of
    :class:`BaseExtractor`. All resume-parsing heuristics live here, so the rest
    of the pipeline is unaware the data came from a PDF.

Design principles (per the brief): no LLMs; deterministic regex/heuristics; when a
field cannot be extracted confidently, return ``None`` (omit it) rather than guess.
The parser is section-aware (CONTACT line, SKILLS, EXPERIENCE, EDUCATION), which
matches conventional resume structure and the project's sample data.
"""

from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import ClassVar

import fitz  # PyMuPDF

from src.interfaces.extractor import BaseExtractor
from src.models.enums import SourceType
from src.models.records import (
    ExtractionResult,
    ExtractionWarning,
    RawRecord,
    SourceDescriptor,
)

logger = logging.getLogger(__name__)

_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
# Phone candidates: an optional leading +, then a run of digits/space/()-./ at least
# 7 digits long. Validation/E.164 is the normalizer's job; we only *find* candidates.
_PHONE_RE = re.compile(r"\+?\d[\d\s().\-]{6,}\d")
_URL_RE = re.compile(r"(?:https?://)?(?:www\.)?(?:linkedin\.com|github\.com|[\w.\-]+\.[a-z]{2,})/[\w./\-]+",
                     re.IGNORECASE)
_SECTION_HEADERS = {"SUMMARY", "SKILLS", "EXPERIENCE", "EDUCATION", "CONTACT"}
# Experience/education entry header: "Title <sep> Company". The separator may be
# any dash-like character WITH surrounding spaces. We allow a broad class because
# PDF text extraction frequently substitutes the original dash: e.g. an em-dash
# rendered by a base-14 font reads back as U+00B7 (middle dot). Requiring spaces
# around the separator protects hyphenated names/companies ("Berners-Lee",
# "Hewlett-Packard"), whose hyphens have no surrounding spaces. A line that *looks*
# like a date range (e.g. "Jan 2019 - Present") will also match this shape, so
# `_is_entry_header` additionally rejects lines whose two sides are both dates.
_ENTRY_RE = re.compile(r"^(?P<left>.+?)\s+[-–—·•]\s+(?P<right>.+)$")
# Date range tolerates any dash, since this line is only consulted *after* an
# entry header has been matched.
_DATE_RANGE_RE = re.compile(r"^(?P<start>.+?)\s*[-–—]\s*(?P<end>.+)$")
# Tokens that read as dates (a 4-digit year, a month name, or "Present"), used to
# tell an entry header apart from a date-range line.
_MONTH_WORDS = (
    "jan", "feb", "mar", "apr", "may", "jun",
    "jul", "aug", "sep", "oct", "nov", "dec",
)
_DATE_ONGOING = {"present", "current", "now", "ongoing"}


def _looks_like_date(token: str) -> bool:
    """Heuristic: does ``token`` read as a date rather than prose (a name/title)?"""
    t = token.strip().casefold()
    if t in _DATE_ONGOING:
        return True
    if re.fullmatch(r"\d{4}", t):                       # bare year
        return True
    if re.search(r"\b\d{4}\b", t) and any(m in t for m in _MONTH_WORDS):
        return True                                     # "jan 2019"
    if re.fullmatch(r"\d{1,2}[-/]\d{4}", t) or re.fullmatch(r"\d{4}[-/]\d{1,2}", t):
        return True                                     # 03/2021, 2021-03
    return False


class ResumeExtractor(BaseExtractor):
    """Extracts raw candidate fields from a resume PDF, deterministically."""

    source_type: ClassVar[SourceType] = SourceType.RESUME_PDF

    def can_handle(self, descriptor: SourceDescriptor) -> bool:
        """Return whether ``descriptor`` is a resume PDF."""
        return descriptor.source_type is SourceType.RESUME_PDF

    def extract(self, descriptor: SourceDescriptor) -> ExtractionResult:
        """Extract one record from the PDF; corrupt/empty PDFs yield a warning only."""
        path = Path(descriptor.location)
        if not path.is_file():
            return self._fail(None, f"file not found: {path}")

        try:
            with fitz.open(str(path)) as doc:
                text = "\n".join(page.get_text() for page in doc)
        except Exception as exc:  # PyMuPDF raises a variety of low-level errors
            return self._fail(path.name, f"unreadable/corrupt PDF: {exc}")

        if not text.strip():
            return self._fail(path.name, "PDF contained no extractable text")

        raw = self._parse(text)
        logger.info("Resume extract: parsed %d field(s) from %s", len(raw), path.name)
        record = RawRecord(source_type=self.source_type, source_id=path.name, raw=raw)
        return ExtractionResult(records=[record], warnings=[])

    # -- parsing ---------------------------------------------------------------

    def _parse(self, text: str) -> dict[str, object]:
        """Turn raw resume text into a source-native field dict (omitting unknowns)."""
        lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
        sections = self._split_sections(lines)
        head = sections.get("_head", [])

        raw: dict[str, object] = {}
        # Name + headline: first two non-section lines (a conventional resume layout).
        if head:
            raw["name"] = head[0]
        if len(head) > 1 and "@" not in head[1] and not _PHONE_RE.search(head[1]):
            raw["headline"] = head[1]

        emails = _EMAIL_RE.findall(text)
        if emails:
            raw["emails"] = self._dedupe_preserve(emails)
        phones = [m.group(0).strip() for m in _PHONE_RE.finditer(text)]
        if phones:
            raw["phones"] = self._dedupe_preserve(phones)

        links = [m.group(0) for m in _URL_RE.finditer(" ".join(head))]
        if links:
            raw["links"] = self._dedupe_preserve(links)

        if "SKILLS" in sections:
            skills = ", ".join(sections["SKILLS"])
            if skills.strip():
                raw["skills"] = skills
        if "EXPERIENCE" in sections:
            exp = self._parse_entries(sections["EXPERIENCE"], role_company=True)
            if exp:
                raw["experience"] = exp
        if "EDUCATION" in sections:
            edu = self._parse_entries(sections["EDUCATION"], role_company=False)
            if edu:
                raw["education"] = edu
        # Location: take it from the contact line if present (after a pipe).
        location = self._location_from_head(head)
        if location:
            raw["location"] = location
        return raw

    @staticmethod
    def _split_sections(lines: list[str]) -> dict[str, list[str]]:
        """Group lines under their uppercase section header; pre-header lines go to ``_head``."""
        sections: dict[str, list[str]] = {"_head": []}
        current = "_head"
        for line in lines:
            if line.upper() in _SECTION_HEADERS:
                current = line.upper()
                sections.setdefault(current, [])
            else:
                sections[current].append(line)
        return sections

    def _parse_entries(self, body: list[str], role_company: bool) -> list[dict]:
        """Parse EXPERIENCE/EDUCATION blocks into structured entries.

        Each entry is a header line ("Title — Company" / "Degree — Institution")
        optionally followed by a date or date-range line. Lines that don't fit the
        shape are skipped rather than force-fit (avoids guessing).
        """
        entries: list[dict] = []
        i = 0
        while i < len(body):
            if not self._is_entry_header(body[i]):
                i += 1
                continue
            header = _ENTRY_RE.match(body[i])
            entry: dict[str, object] = {}
            if role_company:
                entry["title"] = header.group("left").strip()
                entry["company"] = header.group("right").strip()
            else:
                entry["degree"] = header.group("left").strip()
                entry["institution"] = header.group("right").strip()
            # Optional following line: a date or date range (but not another header).
            if i + 1 < len(body) and not self._is_entry_header(body[i + 1]):
                start, end = self._parse_dates(body[i + 1])
                if start is not None:
                    entry["start"] = start
                if end is not None:
                    entry["end"] = end
                i += 2
            else:
                i += 1
            entries.append(entry)
        return entries

    @staticmethod
    def _is_entry_header(line: str) -> bool:
        """A header has the "X — Y" shape where neither side is purely a date.

        This is the reliable discriminator between an entry header
        ("Software Engineer — Analytical Engines Inc") and a date range
        ("Jan 2019 - Present"), independent of which dash character is used.
        """
        m = _ENTRY_RE.match(line)
        if not m:
            return False
        # If both sides look like date tokens, it's a date range, not a header.
        return not (_looks_like_date(m.group("left")) and _looks_like_date(m.group("right")))


    @staticmethod
    def _parse_dates(line: str) -> tuple[str | None, str | None]:
        """Split a date line into (start, end); a single token becomes the end (e.g. a grad year)."""
        if m := _DATE_RANGE_RE.match(line):
            return m.group("start").strip(), m.group("end").strip()
        token = line.strip()
        return (None, token) if token else (None, None)

    @staticmethod
    def _location_from_head(head: list[str]) -> str | None:
        """Pull a location token from the contact line (segment after the last pipe)."""
        for line in head:
            if "|" in line:
                tail = line.split("|")[-1].strip()
                # Avoid mistaking an email/phone-only tail for a location.
                if tail and "@" not in tail and not _PHONE_RE.fullmatch(tail):
                    return tail
        return None

    @staticmethod
    def _dedupe_preserve(items: list[str]) -> list[str]:
        """Order-preserving de-duplication (case-insensitive)."""
        seen: set[str] = set()
        out: list[str] = []
        for item in items:
            key = item.casefold()
            if key not in seen:
                seen.add(key)
                out.append(item)
        return out

    def _fail(self, source_id: str | None, message: str) -> ExtractionResult:
        logger.warning("Resume extract failed: %s", message)
        return ExtractionResult(
            records=[],
            warnings=[ExtractionWarning(
                source_type=self.source_type, source_id=source_id, message=message)],
        )
