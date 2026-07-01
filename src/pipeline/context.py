"""Per-run execution context.

A fresh :class:`RunContext` is created for each pipeline invocation. It collects
warnings and carries a run id, so the pipeline keeps **no module-level mutable
state**. This is what makes batch processing safely parallelizable later: each
unit of work owns its context, and nothing is shared.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from src.models.records import ExtractionWarning


@dataclass
class RunContext:
    """Mutable, per-run scratch space. One instance per pipeline run.

    Deliberately a plain dataclass (not a Pydantic model): it is internal,
    short-lived, and frequently appended to, so we want cheap mutation rather
    than validation on every write.
    """

    run_id: str
    warnings: list[ExtractionWarning] = field(default_factory=list)

    def warn(self, warning: ExtractionWarning) -> None:
        """Record a non-fatal warning encountered during the run."""
        self.warnings.append(warning)
