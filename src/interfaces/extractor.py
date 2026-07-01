"""Extraction-layer interfaces.

An extractor turns one source file into :class:`ExtractionResult`. The contract's
defining rule: ``extract`` MUST NOT raise on malformed input. Bad rows, corrupt
PDFs, and missing fields become warnings + best-effort records, never exceptions.
This is what lets the pipeline "continue processing whenever possible".

Adding a new source type (LinkedIn, ATS JSON, ...) means writing one subclass and
registering it — no existing code changes. That extensibility is the whole point
of designing interfaces before implementations.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import ClassVar

from src.models.enums import SourceType
from src.models.records import ExtractionResult, SourceDescriptor


class BaseSourceDetector(ABC):
    """Decides which :class:`SourceType` an input is.

    Detection is a tiny but real responsibility (CLI hint first, then content/
    extension sniffing). It is an interface so it can be swapped or stubbed in
    tests without touching the pipeline.
    """

    @abstractmethod
    def detect(self, location: str, hint: SourceType | None = None) -> SourceDescriptor:
        """Return a descriptor for ``location``.

        Args:
            location: Path to the input file.
            hint: Optional caller-supplied type (e.g. from the ``--csv`` flag),
                which takes precedence over sniffing.
        """
        raise NotImplementedError


class BaseExtractor(ABC):
    """Parses one source type into raw records. Never raises on bad input."""

    #: The source type this extractor owns. Used by the registry to route inputs.
    source_type: ClassVar[SourceType]

    @abstractmethod
    def can_handle(self, descriptor: SourceDescriptor) -> bool:
        """Return whether this extractor handles ``descriptor``'s source type."""
        raise NotImplementedError

    @abstractmethod
    def extract(self, descriptor: SourceDescriptor) -> ExtractionResult:
        """Extract records from the described source.

        Implementations must catch their own parsing errors and represent them as
        :class:`~src.models.records.ExtractionWarning` entries on the returned
        result, returning whatever records could be salvaged.
        """
        raise NotImplementedError
