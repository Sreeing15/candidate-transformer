"""Unit tests for :class:`CSVExtractor`."""

from __future__ import annotations

from pathlib import Path

from src.extractors.csv_extractor import CSVExtractor
from src.models.enums import SourceType
from src.models.records import SourceDescriptor

EX = CSVExtractor()


def _descriptor(path: Path) -> SourceDescriptor:
    return SourceDescriptor(source_type=SourceType.RECRUITER_CSV, location=str(path))


def _write(tmp_path: Path, content: str) -> Path:
    p = tmp_path / "in.csv"
    p.write_text(content, encoding="utf-8")
    return p


def test_extracts_rows_with_native_field_names(tmp_path):
    csv = "full_name,email,phone\nAda Lovelace,ada@x.io,(415) 555-0101\n"
    result = EX.extract(_descriptor(_write(tmp_path, csv)))
    assert len(result.records) == 1
    rec = result.records[0]
    assert rec.source_type is SourceType.RECRUITER_CSV
    assert rec.raw["full_name"] == "Ada Lovelace"
    assert rec.raw["email"] == "ada@x.io"
    assert rec.raw["phone"] == "(415) 555-0101"


def test_empty_cells_become_none(tmp_path):
    csv = "full_name,email,phone\nGrace,,415.555.0102\n"
    rec = EX.extract(_descriptor(_write(tmp_path, csv))).records[0]
    assert rec.raw["email"] is None       # missing modeled as None, not ""


def test_unknown_columns_preserved(tmp_path):
    csv = "full_name,mystery\nAda,keep-me\n"
    rec = EX.extract(_descriptor(_write(tmp_path, csv))).records[0]
    assert rec.raw["mystery"] == "keep-me"   # mapper, not extractor, decides to ignore


def test_duplicate_columns_collected_into_list(tmp_path):
    csv = "full_name,email,email\nAda,a@x.io,b@y.io\n"
    rec = EX.extract(_descriptor(_write(tmp_path, csv))).records[0]
    assert rec.raw["email"] == ["a@x.io", "b@y.io"]


def test_ragged_row_aligned_with_warning(tmp_path):
    csv = "full_name,email,phone\nAda,a@x.io\n"   # missing phone field
    result = EX.extract(_descriptor(_write(tmp_path, csv)))
    rec = result.records[0]
    assert rec.raw["full_name"] == "Ada"
    assert "phone" not in rec.raw or rec.raw.get("phone") is None
    assert any("ragged" in w.message for w in result.warnings)


def test_blank_lines_skipped(tmp_path):
    csv = "full_name\nAda\n\n\nGrace\n"
    result = EX.extract(_descriptor(_write(tmp_path, csv)))
    assert [r.raw["full_name"] for r in result.records] == ["Ada", "Grace"]


def test_bom_is_stripped(tmp_path):
    p = tmp_path / "bom.csv"
    p.write_bytes("\ufefffull_name,email\nAda,a@x.io\n".encode("utf-8"))
    rec = EX.extract(_descriptor(p)).records[0]
    assert "full_name" in rec.raw           # header not polluted by BOM
