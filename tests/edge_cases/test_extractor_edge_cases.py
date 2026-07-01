"""Edge-case tests for extractor robustness.

The defining contract for extractors is "never raise on bad input". These tests
assert that pathological inputs produce warnings + empty results instead of
exceptions, so the pipeline can keep processing other records.
"""

from __future__ import annotations

from pathlib import Path

from src.extractors.csv_extractor import CSVExtractor
from src.extractors.resume_extractor import ResumeExtractor
from src.models.enums import SourceType
from src.models.records import SourceDescriptor

CSV = CSVExtractor()
RESUME = ResumeExtractor()


def _csv_desc(p: Path) -> SourceDescriptor:
    return SourceDescriptor(source_type=SourceType.RECRUITER_CSV, location=str(p))


def _pdf_desc(p: Path) -> SourceDescriptor:
    return SourceDescriptor(source_type=SourceType.RESUME_PDF, location=str(p))


def test_csv_missing_file_warns_not_raises(tmp_path):
    result = CSV.extract(_csv_desc(tmp_path / "nope.csv"))
    assert result.records == []
    assert any("not found" in w.message for w in result.warnings)


def test_csv_completely_empty(tmp_path):
    p = tmp_path / "empty.csv"
    p.write_text("", encoding="utf-8")
    result = CSV.extract(_csv_desc(p))
    assert result.records == []
    assert any("empty" in w.message.lower() for w in result.warnings)


def test_csv_header_only(tmp_path):
    p = tmp_path / "headeronly.csv"
    p.write_text("full_name,email\n", encoding="utf-8")
    result = CSV.extract(_csv_desc(p))
    assert result.records == []
    assert any("no data" in w.message.lower() for w in result.warnings)


def test_resume_missing_file_warns_not_raises(tmp_path):
    result = RESUME.extract(_pdf_desc(tmp_path / "nope.pdf"))
    assert result.records == []
    assert any("not found" in w.message for w in result.warnings)


def test_resume_corrupt_pdf_warns_not_raises(tmp_path):
    p = tmp_path / "corrupt.pdf"
    p.write_bytes(b"%PDF-1.4 this is not really a pdf \x00\x01\x02")
    result = RESUME.extract(_pdf_desc(p))
    assert result.records == []
    assert any("corrupt" in w.message.lower() or "unreadable" in w.message.lower()
               for w in result.warnings)


def test_resume_empty_text_pdf_warns(tmp_path):
    import fitz
    doc = fitz.open()
    doc.new_page()  # blank page, no text
    p = tmp_path / "blank.pdf"
    doc.save(str(p))
    doc.close()
    result = RESUME.extract(_pdf_desc(p))
    assert result.records == []
    assert any("no extractable text" in w.message for w in result.warnings)
