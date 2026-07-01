"""Path expressions for the Projection Engine.

Two small, pure helpers used only by projection:

* :func:`resolve_source` reads a value out of a candidate snapshot using a source
  expression like ``emails[0]``, ``location.city``, or ``experience[0].company``.
  It returns ``(found, value)`` so the caller can distinguish "absent" from a
  legitimately-null value and apply the configured missing-value policy.
* :func:`assign_path` writes a value into a (possibly nested) output dict using a
  dotted output path like ``contact.email``, creating intermediate dicts.

Both operate on plain dict/list snapshots (never on the canonical model), so
projection stays strictly read-only with respect to :class:`Candidate`.
"""

from __future__ import annotations

import re
from typing import Any

# One path segment: a name, optionally followed by [index]. e.g. "emails[0]".
_SEGMENT = re.compile(r"^(?P<name>[^.\[\]]+)(?:\[(?P<index>\d+)\])?$")

_MISSING = object()


def resolve_source(snapshot: dict[str, Any], expression: str) -> tuple[bool, Any]:
    """Resolve ``expression`` against ``snapshot``.

    Returns ``(found, value)``. ``found`` is False when any segment is absent or an
    index is out of range; in that case ``value`` is ``None``. A present-but-null
    value returns ``(True, None)`` so the caller can honor missing-value policy
    only for genuinely-absent data.
    """
    current: Any = snapshot
    for raw_segment in expression.split("."):
        match = _SEGMENT.match(raw_segment)
        if match is None:
            return False, None
        current = _step(current, match.group("name"))
        if current is _MISSING:
            return False, None
        index = match.group("index")
        if index is not None:
            current = _index(current, int(index))
            if current is _MISSING:
                return False, None
    return True, current


def _step(container: Any, name: str) -> Any:
    if isinstance(container, dict) and name in container:
        return container[name]
    return _MISSING


def _index(container: Any, index: int) -> Any:
    if isinstance(container, (list, tuple)) and 0 <= index < len(container):
        return container[index]
    return _MISSING


def assign_path(target: dict[str, Any], path: str, value: Any) -> None:
    """Write ``value`` into ``target`` at dotted ``path``, creating nested dicts."""
    segments = path.split(".")
    node = target
    for segment in segments[:-1]:
        existing = node.get(segment)
        if not isinstance(existing, dict):
            existing = {}
            node[segment] = existing
        node = existing
    node[segments[-1]] = value
