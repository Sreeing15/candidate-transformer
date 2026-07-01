"""Canonical-mapping interface.

A mapper performs *structural* translation only: it renames source-native field
names to canonical field paths and reshapes a :class:`RawRecord` into a
:class:`CanonicalRecord`. It does NOT clean or validate values — that is the
Normalization Engine's job. Keeping rename separate from normalize means each
source needs only a small declarative field-mapping, and normalizers stay
source-agnostic and independently testable.
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from src.models.records import CanonicalRecord, RawRecord


class BaseCanonicalMapper(ABC):
    """Maps one source's raw field names onto canonical field paths."""

    @abstractmethod
    def map(self, record: RawRecord) -> CanonicalRecord:
        """Translate ``record`` into canonical vocabulary without altering values.

        Unknown source fields are dropped (not an error). Multi-valued source
        fields become lists of :class:`~src.models.records.FieldValue`, each tagged
        with the record's source so provenance survives the rename.
        """
        raise NotImplementedError
