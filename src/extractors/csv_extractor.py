"""Recruiter CSV extractor.

Responsibility: read a recruiter CSV into one :class:`RawRecord` per data row,
robustly, in source-native vocabulary (no cleaning or canonical renaming).
Inputs: a :class:`SourceDescriptor` pointing at a ``.csv`` file.
Outputs: an :class:`ExtractionResult` (records + warnings). Never raises on bad data.
Why it exists: it is the structured-source implementation of
    :class:`BaseExtractor`; it isolates all CSV-format robustness (encoding,
    duplicate/unknown columns, ragged rows, empty cells) so no other layer needs
    to know the source was a CSV.

Robustness contract handled here:
* missing file / unreadable -> single warning, empty result;
* empty file / header-only -> empty result (with an informational warning);
* duplicate header columns -> values collected into a list under that key;
* unknown columns -> preserved verbatim (the mapper decides what to ignore);
* empty string cells -> represented as ``None`` (i.e. missing);
* ragged rows (too few/many fields) -> aligned to the header with a warning.
"""

from __future__ import annotations

import csv
import logging
from pathlib import Path
from typing import ClassVar

from src.interfaces.extractor import BaseExtractor
from src.models.enums import SourceType
from src.models.records import (
    ExtractionResult,
    ExtractionWarning,
    RawRecord,
    SourceDescriptor,
)

logger = logging.getLogger(__name__)


class CSVExtractor(BaseExtractor):
    """Extracts raw records from a recruiter CSV without ever failing on bad input."""

    source_type: ClassVar[SourceType] = SourceType.RECRUITER_CSV

    def can_handle(self, descriptor: SourceDescriptor) -> bool:
        """Return whether ``descriptor`` is a recruiter CSV."""
        return descriptor.source_type is SourceType.RECRUITER_CSV

    def extract(self, descriptor: SourceDescriptor) -> ExtractionResult:
        """Parse the CSV into raw records, collecting warnings for any problems."""
        path = Path(descriptor.location)
        warnings: list[ExtractionWarning] = []

        if not path.is_file():
            return self._fail(warnings, None, f"file not found: {path}")

        try:
            # utf-8-sig transparently strips a BOM if present.
            text = path.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeDecodeError) as exc:
            return self._fail(warnings, None, f"unreadable CSV: {exc}")

        reader = csv.reader(text.splitlines())
        try:
            header = next(reader)
        except StopIteration:
            warnings.append(self._warn(None, "empty CSV (no header)"))
            return ExtractionResult(records=[], warnings=warnings)

        header = [h.strip() for h in header]
        records: list[RawRecord] = []
        for line_no, row in enumerate(reader, start=2):  # line 1 was the header
            if not any(cell.strip() for cell in row):
                continue  # skip fully blank lines silently
            record = self._row_to_record(header, row, line_no, warnings)
            records.append(record)

        if not records:
            warnings.append(self._warn(None, "CSV contained a header but no data rows"))
        logger.info("CSV extract: %d record(s), %d warning(s) from %s",
                    len(records), len(warnings), path.name)
        return ExtractionResult(records=records, warnings=warnings)

    # -- helpers ---------------------------------------------------------------

    def _row_to_record(
        self, header: list[str], row: list[str], line_no: int,
        warnings: list[ExtractionWarning],
    ) -> RawRecord:
        """Align one row to the header, handling raggedness and duplicate columns."""
        if len(row) != len(header):
            warnings.append(self._warn(
                f"row:{line_no}",
                f"ragged row: {len(row)} fields vs {len(header)} columns; aligned best-effort",
            ))
        raw: dict[str, object] = {}
        for col, value in zip(header, row):  # zip stops at the shorter -> safe alignment
            cell = value.strip()
            normalized_cell: object | None = cell if cell else None
            if col in raw:
                # Duplicate header column: accumulate non-null values into a list.
                existing = raw[col]
                bucket = existing if isinstance(existing, list) else [existing]
                if normalized_cell is not None:
                    bucket.append(normalized_cell)
                raw[col] = bucket
            else:
                raw[col] = normalized_cell
        return RawRecord(source_type=self.source_type, source_id=f"row:{line_no}", raw=raw)

    def _fail(self, warnings: list[ExtractionWarning], source_id: str | None,
              message: str) -> ExtractionResult:
        """Log + record a fatal-for-this-file problem and return an empty result."""
        logger.warning("CSV extract failed: %s", message)
        warnings.append(self._warn(source_id, message))
        return ExtractionResult(records=[], warnings=warnings)

    def _warn(self, source_id: str | None, message: str) -> ExtractionWarning:
        return ExtractionWarning(
            source_type=self.source_type, source_id=source_id, message=message,
        )
