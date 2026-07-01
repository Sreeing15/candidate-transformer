"""Normalizer registry.

Responsibility: hold the mapping from a logical field type (``"phone"``,
``"email"``, ...) to a concrete normalizer instance, so callers (the future
Normalization Engine, and tests) resolve normalizers by type rather than importing
each concrete class.
Inputs: a set of normalizer instances (injected).
Outputs: ``get(field_type)`` returns the matching normalizer, or ``None``.
Why it exists: it is the seam that decouples "which fields exist" from "how each
    field type is normalized". Adding a new field type means registering one
    normalizer here — no change to consumers. Construction stays in the composition
    root, keeping this free of hidden instantiation.
"""

from __future__ import annotations

from src.interfaces.normalizer import BaseNormalizer


class NormalizerRegistry:
    """Resolves normalizers by their ``field_type``."""

    def __init__(self, normalizers: list[BaseNormalizer]) -> None:
        """Index the provided normalizers by ``field_type`` (last one wins on clash)."""
        self._by_type: dict[str, BaseNormalizer] = {n.field_type: n for n in normalizers}

    def get(self, field_type: str) -> BaseNormalizer | None:
        """Return the normalizer for ``field_type``, or ``None`` if unregistered."""
        return self._by_type.get(field_type)

    def field_types(self) -> list[str]:
        """Return the registered field types (sorted, for deterministic listing)."""
        return sorted(self._by_type)


def default_registry() -> NormalizerRegistry:
    """Construct a registry with all built-in normalizers and default settings.

    A convenience factory for the composition root and tests. Concrete classes are
    imported lazily here (the one place that knows them) to keep import graphs flat.
    """
    from src.normalizers.country import CountryNormalizer
    from src.normalizers.date import DateNormalizer
    from src.normalizers.email import EmailNormalizer
    from src.normalizers.phone import PhoneNormalizer
    from src.normalizers.skill import SkillNormalizer

    return NormalizerRegistry([
        PhoneNormalizer(),
        EmailNormalizer(),
        DateNormalizer(),
        SkillNormalizer(),
        CountryNormalizer(),
    ])
