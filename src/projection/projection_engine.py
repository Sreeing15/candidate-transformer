"""Projection Engine — shape a canonical candidate into configured output.

Responsibility: produce the output document described by a :class:`ProjectionConfig`
— select fields, rename/nest them, extract array elements, optionally attach
confidence and provenance, and apply the missing-value policy.
Inputs: one :class:`Candidate` (read-only) and a :class:`ProjectionConfig`.
Outputs: a fresh ``dict`` — the projected document.
Why it exists: it is the single layer that reads runtime configuration, keeping the
    canonical model config-blind and reusable for any output shape. The same
    candidate can be projected many different ways.

Read-only guarantee: the engine works from ``candidate.model_dump()`` (a fresh
snapshot) and never touches the candidate itself.

Missing-value policy (per field), where "missing" means the source expression did
not resolve (absent key / out-of-range index) or resolved to null:
* ``required`` field missing -> always an error (overrides ``on_missing``);
* ``on_missing = "error"`` -> raise :class:`ProjectionError`;
* ``on_missing = "omit"``  -> the field is left out of the output;
* ``on_missing = "null"``  -> the field is written as ``null``.

Confidence/provenance, when enabled, are attached under top-level ``confidence``
and ``provenance`` keys, mapped from the candidate's side-tables to the output
field names, so toggling them never changes the projected field values.
"""

from __future__ import annotations

from typing import Any

from src.config.schema import ProjectionConfig, FieldSpec
from src.interfaces.projection import BaseProjection
from src.models.canonical import Candidate
from src.normalizers.registry import NormalizerRegistry
from src.projection.path import assign_path, resolve_source


class ProjectionError(ValueError):
    """Raised when a required/error-policy field cannot be projected."""


class ProjectionEngine(BaseProjection):
    """Transforms a candidate into a configured output document (read-only)."""

    def __init__(self, registry: NormalizerRegistry | None = None) -> None:
        """Args:
        registry: Optional normalizer registry, used only when a field spec names a
            projection-time ``normalize`` step. Absent by default (projection does
            not normalize unless explicitly configured to).
        """
        self._registry = registry

    def project(self, candidate: Candidate, config: ProjectionConfig) -> dict[str, Any]:
        """Return the projected document for ``candidate`` under ``config``."""
        snapshot = candidate.model_dump(mode="python")  # fresh, read-only copy
        output: dict[str, Any] = {}
        confidence: dict[str, float | None] = {}
        provenance: dict[str, list[dict[str, Any]]] = {}

        for spec in config.fields:
            source_expr = spec.from_ or spec.path
            found, value = resolve_source(snapshot, source_expr)

            if found and value is not None and spec.normalize:
                value = self._apply_normalize(spec, value)

            if not found or value is None:
                if not self._emit_missing(spec, config, output):
                    continue  # omitted
            else:
                assign_path(output, spec.path, value)

            root = self._canonical_root(source_expr)
            if config.include_confidence:
                confidence[spec.path] = candidate.field_confidence.get(root)
            if config.include_provenance:
                provenance[spec.path] = [
                    p.model_dump(mode="python") for p in candidate.provenance.get(root, [])
                ]

        if config.include_confidence:
            output["confidence"] = {
                "overall": candidate.overall_confidence,
                "fields": confidence,
            }
        if config.include_provenance:
            output["provenance"] = provenance
        return output

    # -- helpers ---------------------------------------------------------------

    @staticmethod
    def _emit_missing(spec: FieldSpec, config: ProjectionConfig, output: dict) -> bool:
        """Apply the missing-value policy. Returns True if a value (null) was
        written, False if the field should be omitted. Raises on error/required."""
        if spec.required or config.on_missing == "error":
            raise ProjectionError(
                f"field {spec.path!r} (from {spec.from_ or spec.path!r}) is "
                f"{'required but ' if spec.required else ''}missing")
        if config.on_missing == "omit":
            return False
        assign_path(output, spec.path, None)  # on_missing == "null"
        return True

    def _apply_normalize(self, spec: FieldSpec, value: Any) -> Any:
        """Apply an optional projection-time normalizer named by the field spec."""
        if self._registry is None:
            return value
        normalizer = self._registry.get(spec.normalize)  # type: ignore[arg-type]
        if normalizer is None:
            return value
        outcome = normalizer.normalize(str(value))
        return outcome.value if outcome.ok else value

    @staticmethod
    def _canonical_root(expression: str) -> str:
        """The canonical side-table key backing a source expression.

        Side-tables are keyed by canonical field (``emails``, ``experience``,
        ``location.city``); strip any array index so ``emails[0]`` and
        ``experience[0].company`` map to ``emails`` / ``experience``.
        """
        return expression.split("[", 1)[0]
