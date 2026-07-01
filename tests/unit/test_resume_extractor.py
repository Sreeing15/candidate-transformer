"""Unit tests for :class:`ResumeExtractor`.

These build a tiny PDF in-test (via the same render helper the dataset generator
uses) so the test is self-contained and does not depend on the sample dataset.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.extractors.resume_extractor import ResumeExtractor
from src.models.enums import SourceType
from src.models.records import SourceDescriptor

EX = ResumeExtractor()

RESUME_TEXT = """Ada Lovelace
Software Engineer
ada.lovelace@example.com | +1 415-555-0101 | San Francisco
github.com/adalovelace

SKILLS
JavaScript, React, Node.js, Python

EXPERIENCE
Software Engineer — Analytical Engines Inc
Jan 2019 - Present

EDUCATION
BSc Mathematics — University of London
2012
"""


@pytest.fixture()
def resume_pdf(tmp_path) -> Path:
    import fitz
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    y = 70
    for line in RESUME_TEXT.splitlines():
        page.insert_text((60, y), line, fontsize=11, fontname="helv")
        y += 16
    out = tmp_path / "ada.pdf"
    doc.save(str(out))
    doc.close()
    return out


def _extract(path: Path):
    desc = SourceDescriptor(source_type=SourceType.RESUME_PDF, location=str(path))
    return EX.extract(desc)


def test_single_record_with_name_and_headline(resume_pdf):
    rec = _extract(resume_pdf).records[0]
    assert rec.source_type is SourceType.RESUME_PDF
    assert rec.raw["name"] == "Ada Lovelace"
    assert rec.raw["headline"] == "Software Engineer"


def test_contact_fields_extracted(resume_pdf):
    rec = _extract(resume_pdf).records[0]
    assert rec.raw["emails"] == ["ada.lovelace@example.com"]
    assert rec.raw["phones"][0].replace(" ", "").startswith("+1415")
    assert rec.raw["location"] == "San Francisco"
    assert any("github.com" in link for link in rec.raw["links"])


def test_skills_section_captured(resume_pdf):
    rec = _extract(resume_pdf).records[0]
    assert "JavaScript" in rec.raw["skills"]
    assert "Node.js" in rec.raw["skills"]


def test_experience_entry_parsed(resume_pdf):
    rec = _extract(resume_pdf).records[0]
    exp = rec.raw["experience"][0]
    assert exp["title"] == "Software Engineer"
    assert exp["company"] == "Analytical Engines Inc"
    assert exp["start"] == "Jan 2019"
    assert exp["end"] == "Present"


def test_education_entry_parsed(resume_pdf):
    rec = _extract(resume_pdf).records[0]
    edu = rec.raw["education"][0]
    assert edu["degree"] == "BSc Mathematics"
    assert edu["institution"] == "University of London"
    assert edu["end"] == "2012"
