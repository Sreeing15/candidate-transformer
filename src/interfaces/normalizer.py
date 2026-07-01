"""Normalization interface.

One normalizer handles one field *type* (phone, email, date, skill, country).
Normalizers are pure, independently testable functions wrapped in a class so they
can be registered and injected. The contract's key rule: when a value cannot be
normalized confidently, return ``ok=False`` / ``value=None`` rather than emitting
a guess. Guessing corrupts both data and the confidence signal downstream.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import ClassVar

from src.models.records import NormalizationOutcome


class BaseNormalizer(ABC):
    """Normalizes raw string values of a single field type into canonical form."""

    #: Logical field type this normalizer handles, e.g. ``"phone"`` or ``"skill"``.
    #: Used by the normalizer registry to route canonical fields to normalizers.
    field_type: ClassVar[str]

    @abstractmethod
    def normalize(self, value: str) -> NormalizationOutcome:
        """Normalize a single raw value.

        Implementations must be deterministic and side-effect free. They report
        the method used so it can be stamped onto the resulting
        :class:`~src.models.records.FieldValue` for provenance.
        """
        raise NotImplementedError
