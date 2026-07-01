"""Schema Validation — validate projected output against the configured schema.

Responsibility: confirm a projected document matches the schema implied by the
:class:`ProjectionConfig` — required fields, data types, arrays, nested objects,
and email/phone formats — and fail with a clear message otherwise.
Inputs: a projected ``dict`` and the :class:`ProjectionConfig` that produced it.
Outputs: the same document on success (a hard error is raised on failure).
Why it exists: it is the output-side guarantee. Deriving the schema from the very
    config that drove projection means one source of truth: the validator can never
    drift from the projection contract.

Implementation: a Pydantic model is built dynamically from the field specs. Dotted
output paths become nested sub-models (so nested objects validate structurally);
``type: "array"`` validates that the value is a list; and email/phone formats are
inferred from the field's canonical source (``emails*`` -> e-mail, ``phones*`` ->
E.164) and enforced with real validators. ``extra="allow"`` lets the optional
``confidence``/``provenance`` sections pass through untouched. On success the
original document is returned unchanged (validation is a gate, not a transformer),
preserving field order in the emitted JSON.
"""

from __future__ import annotations

from typing import Annotated, Any, Optional

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    EmailStr,
    ValidationError,
    create_model,
)

from src.config.schema import FieldSpec, FieldType, ProjectionConfig
from src.interfaces.validator import BaseValidator
from src.models.canonical import _E164  # single source of truth for E.164 shape


class SchemaValidationError(ValueError):
    """Raised when projected output violates the configured schema."""


def _check_e164(value: str) -> str:
    if not _E164.match(value):
        raise ValueError("not a valid E.164 phone number")
    return value


PhoneStr = Annotated[str, AfterValidator(_check_e164)]

_PYTYPE: dict[FieldType, Any] = {
    "string": str,
    "integer": int,
    "number": float,
    "boolean": bool,
    "array": list,
    "object": dict,
}


class SchemaValidator(BaseValidator):
    """Validates projected output against a schema derived from the config."""

    def validate(self, data: dict[str, Any], config: ProjectionConfig) -> dict[str, Any]:
        """Validate ``data`` against ``config``'s schema; return it on success."""
        model = _build_model(config)
        try:
            model(**data)
        except ValidationError as exc:
            raise SchemaValidationError(_format(exc)) from exc
        return data


# -- dynamic model construction ------------------------------------------------

def _build_model(config: ProjectionConfig) -> type[BaseModel]:
    """Build a (possibly nested) Pydantic model from the projection field specs."""
    tree: dict[str, Any] = {}
    for spec in config.fields:
        segments = spec.path.split(".")
        node = tree
        for segment in segments[:-1]:
            node = node.setdefault(segment, {})
        node[segments[-1]] = spec
    return _model_from_tree("ProjectedOutput", tree)


def _model_from_tree(name: str, tree: dict[str, Any]) -> type[BaseModel]:
    fields: dict[str, tuple] = {}
    for key, node in tree.items():
        if isinstance(node, dict):
            submodel = _model_from_tree(f"{name}_{key}", node)
            fields[key] = (Optional[submodel], None)
        else:
            fields[key] = _leaf_field(node)
    return create_model(name, __config__=ConfigDict(extra="allow"), **fields)


def _leaf_field(spec: FieldSpec) -> tuple:
    """Return the ``(type, default)`` pair for one leaf field spec."""
    fmt = _format_for(spec)
    if spec.type == "array":
        element = {"email": EmailStr, "phone": PhoneStr}.get(fmt, Any)
        annotation: Any = list[element]  # type: ignore[valid-type]
    elif fmt == "email":
        annotation = EmailStr
    elif fmt == "phone":
        annotation = PhoneStr
    else:
        annotation = _PYTYPE[spec.type]

    if spec.required:
        return (annotation, ...)
    return (Optional[annotation], None)


def _format_for(spec: FieldSpec) -> str | None:
    """Infer an email/phone format from the field's canonical source field."""
    root = (spec.from_ or spec.path).split("[", 1)[0]
    if root == "emails":
        return "email"
    if root == "phones":
        return "phone"
    return None


def _format(exc: ValidationError) -> str:
    """Turn a Pydantic ValidationError into a compact, readable message."""
    lines = ["projected output failed schema validation:"]
    for error in exc.errors():
        location = ".".join(str(part) for part in error["loc"]) or "<root>"
        lines.append(f"  - {location}: {error['msg']}")
    return "\n".join(lines)
