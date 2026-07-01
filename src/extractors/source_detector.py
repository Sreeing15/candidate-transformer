"""Source detection.

Responsibility: decide which :class:`SourceType` a given input path is, producing
a :class:`SourceDescriptor` for the extractor registry to route on.
Inputs: a file path and an optional caller-supplied type hint (e.g. from the
    ``--csv`` / ``--resume`` CLI flags).
Outputs: a :class:`SourceDescriptor`.
Why it exists: routing is a real but tiny responsibility; isolating it behind the
    :class:`BaseSourceDetector` interface keeps the pipeline from sniffing files
    inline and makes routing independently testable and overridable.

Detection policy: an explicit hint always wins (the CLI knows what it passed).
Otherwise fall back to file extension. We deliberately keep this simple — content
sniffing (magic bytes) is a documented future enhancement, unnecessary for the
two supported sources.
"""

from __future__ import annotations

from pathlib import Path

from src.interfaces.extractor import BaseSourceDetector
from src.models.enums import SourceType
from src.models.records import SourceDescriptor

_EXTENSION_MAP = {
    ".csv": SourceType.RECRUITER_CSV,
    ".pdf": SourceType.RESUME_PDF,
}


class SourceDetector(BaseSourceDetector):
    """Resolves a path to a :class:`SourceDescriptor` via hint then extension."""

    def detect(self, location: str, hint: SourceType | None = None) -> SourceDescriptor:
        """Return a descriptor for ``location``.

        Args:
            location: Filesystem path to the input.
            hint: Explicit source type (takes precedence over extension sniffing).

        Raises:
            ValueError: if no hint is given and the extension is unrecognized.
                This is a configuration error, not bad *data*, so it is surfaced
                rather than swallowed.
        """
        if hint is not None:
            return SourceDescriptor(source_type=hint, location=location)
        suffix = Path(location).suffix.lower()
        source_type = _EXTENSION_MAP.get(suffix)
        if source_type is None:
            raise ValueError(
                f"cannot detect source type for '{location}'; "
                f"pass an explicit hint or use a supported extension {sorted(_EXTENSION_MAP)}"
            )
        return SourceDescriptor(source_type=source_type, location=location)
