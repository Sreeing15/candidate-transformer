"""Map-then-normalize composition adapter.

Responsibility: present the mapper and the normalization engine to the pipeline as
a single :class:`BaseCanonicalMapper` step — ``map`` translates source fields to
canonical, then the normalization engine cleans the values.
Inputs: one :class:`RawRecord`.
Outputs: one normalized :class:`CanonicalRecord`.
Why it exists: the :class:`~src.pipeline.pipeline.Pipeline` reaches normalization
    "through the mapper/normalization wiring" rather than as a separate injected
    stage. This thin adapter is that wiring: the two layers remain distinct,
    independently-tested classes; the adapter only sequences them at the
    composition root. It adds no logic of its own.
"""

from __future__ import annotations

from src.interfaces.mapper import BaseCanonicalMapper
from src.models.records import CanonicalRecord, RawRecord
from src.normalizers.engine import NormalizationEngine


class NormalizingMapper(BaseCanonicalMapper):
    """Runs mapping followed by normalization as one canonical-mapping step."""

    def __init__(self, mapper: BaseCanonicalMapper, engine: NormalizationEngine) -> None:
        self._mapper = mapper
        self._engine = engine

    def map(self, record: RawRecord) -> CanonicalRecord:
        """Map ``record`` to canonical vocabulary, then normalize its values."""
        return self._engine.normalize(self._mapper.map(record))
