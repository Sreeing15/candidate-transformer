"""Projection interface.

The Projection Layer is the *only* layer that reads runtime configuration. It
shapes a :class:`Candidate` into the requested output dict: field selection,
renaming, nested paths, per-field projection-normalization, optional confidence/
provenance inclusion, and the missing-value policy. It MUST treat the candidate
as read-only — projection never mutates the canonical model, so the same
candidate can be projected many ways.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from src.config.schema import ProjectionConfig
from src.models.canonical import Candidate


class BaseProjection(ABC):
    """Transforms a canonical candidate into a configured output document."""

    @abstractmethod
    def project(self, candidate: Candidate, config: ProjectionConfig) -> dict[str, Any]:
        """Return the projected output dict for ``candidate`` under ``config``.

        Implementations must not modify ``candidate``. The returned dict is a
        fresh structure honoring the config's selection, renaming, nesting, and
        ``on_missing`` policy.
        """
        raise NotImplementedError
