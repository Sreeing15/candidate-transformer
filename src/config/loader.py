"""Runtime configuration loading and validation.

Responsibility: read a JSON configuration file from disk and validate it into a
strongly-typed :class:`PipelineConfig` *before* the pipeline runs.
Inputs: a filesystem path to a JSON config.
Outputs: a validated :class:`PipelineConfig`.
Why it exists: configuration is data and is validated as strictly as pipeline
    output. Failing fast here — with a clear message — means the pipeline never
    starts with a malformed projection spec, an unknown missing-value policy, or a
    bad reliability weight.

All structural validation (required keys, enum membership for ``on_missing`` and
field ``type``, weight ranges) is performed by the Pydantic models in
:mod:`src.config.schema`; this module only handles IO and turns parse/validation
failures into a single readable :class:`ConfigError`.
"""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import ValidationError

from src.config.schema import PipelineConfig


class ConfigError(ValueError):
    """Raised when a configuration file is missing, unparseable, or invalid."""


def load_config(path: str | Path) -> PipelineConfig:
    """Load, parse, and validate the config at ``path`` into a PipelineConfig."""
    config_path = Path(path)
    if not config_path.is_file():
        raise ConfigError(f"config file not found: {config_path}")

    try:
        raw = json.loads(config_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ConfigError(f"config file is not valid JSON ({config_path}): {exc}") from exc

    if not isinstance(raw, dict):
        raise ConfigError(
            f"config root must be a JSON object, got {type(raw).__name__} ({config_path})")

    try:
        return PipelineConfig(**raw)
    except ValidationError as exc:
        raise ConfigError(_format_validation_error(config_path, exc)) from exc


def _format_validation_error(config_path: Path, exc: ValidationError) -> str:
    """Turn a Pydantic ValidationError into a compact, readable message."""
    lines = [f"invalid configuration ({config_path}):"]
    for error in exc.errors():
        location = ".".join(str(part) for part in error["loc"]) or "<root>"
        lines.append(f"  - {location}: {error['msg']}")
    return "\n".join(lines)
