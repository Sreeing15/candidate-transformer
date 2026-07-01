"""Integration test: run the real extractors over the generated sample dataset.

This is not a full-pipeline test (resolution/merge come in later phases); it
verifies that the shipped extractors successfully parse the actual sample files,
which keeps the dataset and extractors honest about each other.
"""

from __future__ import annotations

from src.extractors.csv_extractor import CSVExtractor
from src.extractors.resume_extractor import ResumeExtractor
from src.models.enums import SourceType
from src.models.records import SourceDescriptor


def test_sample_csv_parses_all_candidates(sample_csv):
    result = CSVExtractor().extract(
        SourceDescriptor(source_type=SourceType.RECRUITER_CSV, location=str(sample_csv)))
    # 10 candidates + 1 intentional duplicate row = 11 records.
    assert len(result.records) == 11
    names = {r.raw["full_name"] for r in result.records}
    assert {"Ada Lovelace", "Grace Hopper", "Radia Perlman"} <= names
    # The unknown 'notes' column is preserved for the mapper to ignore later.
    assert any("notes" in r.raw for r in result.records)


def test_all_sample_resumes_parse(resume_dir):
    extractor = ResumeExtractor()
    pdfs = sorted(resume_dir.glob("*.pdf"))
    assert len(pdfs) == 10
    for pdf in pdfs:
        result = extractor.extract(
            SourceDescriptor(source_type=SourceType.RESUME_PDF, location=str(pdf)))
        assert len(result.records) == 1, f"failed to parse {pdf.name}"
        raw = result.records[0].raw
        assert "name" in raw and raw["name"]            # every resume yields a name
        assert "skills" in raw                          # and a skills section


def test_missing_email_resume_still_parses(resume_dir):
    # Grace Hopper's resume intentionally omits email; extraction must still succeed
    # and simply not include an 'emails' key.
    pdf = resume_dir / "grace_hopper.pdf"
    raw = ResumeExtractor().extract(
        SourceDescriptor(source_type=SourceType.RESUME_PDF, location=str(pdf))
    ).records[0].raw
    assert raw["name"] == "Grace Hopper"
    assert "emails" not in raw or not raw["emails"]
    assert raw["phones"]                                # phone is present
