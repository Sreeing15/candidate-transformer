"""Validation interface.

The Validator enforces that projected output matches the schema implied by the
configuration: types, required fields, dates, arrays, phones, nested objects. The
shipped implementation builds a Pydantic model dynamically from the
:class:`ProjectionConfig` field specs so the validation rules are
derived from the same config that drove projection — one source of truth.

Validation failure is a hard stop for that record (no silent pass-through), but
the pipeline isolates it per-candidate so one invalid record cannot abort a batch.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from src.config.schema import ProjectionConfig


class BaseValidator(ABC):
    """Validates a projected output document against the configured schema."""

    @abstractmethod
    def validate(self, data: dict[str, Any], config: ProjectionConfig) -> dict[str, Any]:
        """Validate ``data`` against the schema derived from ``config``.

        Returns the validated (and possibly type-coerced) document on success,
        and raises a validation error on failure. Never returns invalid data.
        """
        raise NotImplementedError
