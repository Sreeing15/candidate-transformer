"""Merge policies.

Each policy resolves *one field* from all the sources' values for it and returns a
:class:`FieldResolution` describing the decision. Keeping each strategy in its own
small class (rather than branching inside the Merge Engine) means every rule is
independently testable and the engine simply routes a field to a policy.

Policies in this module:
* :class:`UnionMergePolicy` — multi-valued scalar fields (emails, phones, skills,
  links): the de-duplicated union of all sources.
* :class:`SingleValuePolicy` — single-valued fields (full_name, headline, ...):
  pick one value; on conflict prefer the more reliable / structured source.
* :class:`HighestConfidencePolicy` — single-valued fields where the most confident
  source should win (e.g. years_experience).
* :class:`ExperienceMergePolicy` — structured experience/education lists: union of
  entries, de-duplicated by organization + role.

Common rules: a policy never invents a value (the result is always drawn from the
inputs); every contribution is recorded; the ``winner`` flag marks contributions
whose value survived, so confidence/provenance know which sources back the result.
All policies are deterministic — ties break on a stable, documented ordering.
"""

from __future__ import annotations

from typing import Any

from src.interfaces.merger import MergeContext, MergePolicy
from src.models.enums import MergeReason, SourceType
from src.models.records import FieldValue
from src.models.resolution import FieldResolution, SourceContribution
from src.utils.text import normalize_key


def _reliability(ctx: MergeContext, source: SourceType) -> float:
    """Reliability weight for a source (0.0 if unconfigured)."""
    return ctx.reliability.get(source, 0.0)


def _contribution(fv: FieldValue, winner: bool) -> SourceContribution:
    return SourceContribution(
        source_type=fv.source_type,
        source_id=fv.source_id,
        value=fv.value,
        method=fv.method,
        input_confidence=fv.input_confidence,
        winner=winner,
    )


class UnionMergePolicy(MergePolicy):
    """Union of de-duplicated scalar values across all sources."""

    name = "union"

    def merge(self, field: str, values: list[FieldValue], ctx: MergeContext) -> FieldResolution:
        seen: set[str] = set()
        union: list[Any] = []
        for fv in values:
            key = str(fv.value).casefold()
            if key not in seen:
                seen.add(key)
                union.append(fv.value)
        union.sort(key=lambda v: str(v))  # deterministic output order
        sources = {fv.source_type for fv in values}
        contributions = [_contribution(fv, winner=True) for fv in values]
        return FieldResolution(
            field=field, chosen_value=union, reason=MergeReason.UNION, policy=self.name,
            contributions=contributions, agreed=len(sources) >= 2, conflict=False,
        )


class SingleValuePolicy(MergePolicy):
    """Single winning value; conflicts resolved by reliability then confidence."""

    name = "single_value"

    def merge(self, field: str, values: list[FieldValue], ctx: MergeContext) -> FieldResolution:
        distinct = {str(fv.value).casefold() for fv in values}
        if len(distinct) == 1:
            return self._unanimous(field, values)
        return self._conflict(field, values, ctx)

    def _unanimous(self, field: str, values: list[FieldValue]) -> FieldResolution:
        sources = {fv.source_type for fv in values}
        agreed = len(sources) >= 2
        reason = MergeReason.AGREEMENT if agreed else MergeReason.ONLY_SOURCE
        contributions = [_contribution(fv, winner=True) for fv in values]
        return FieldResolution(
            field=field, chosen_value=values[0].value, reason=reason, policy=self.name,
            contributions=contributions, agreed=agreed, conflict=False,
        )

    def _conflict(self, field: str, values: list[FieldValue], ctx: MergeContext) -> FieldResolution:
        # Deterministic winner: highest reliability, then highest input confidence,
        # then lexicographically smallest value.
        winner = sorted(
            values,
            key=lambda fv: (
                -_reliability(ctx, fv.source_type),
                -(fv.input_confidence or 0.0),
                str(fv.value),
            ),
        )[0]
        reason = self._conflict_reason(winner, values, ctx)
        contributions = [
            _contribution(fv, winner=(fv.value == winner.value and fv.source_type == winner.source_type))
            for fv in values
        ]
        return FieldResolution(
            field=field, chosen_value=winner.value, reason=reason, policy=self.name,
            contributions=contributions, agreed=False, conflict=True,
        )

    @staticmethod
    def _conflict_reason(winner: FieldValue, values: list[FieldValue], ctx: MergeContext) -> MergeReason:
        losers = [fv for fv in values if fv is not winner]
        # Structured (CSV) beating unstructured (resume) is the common, nameable case.
        if winner.source_type is SourceType.RECRUITER_CSV and any(
                fv.source_type is SourceType.RESUME_PDF for fv in losers):
            return MergeReason.STRUCTURED_PREFERRED
        if any(_reliability(ctx, winner.source_type) > _reliability(ctx, fv.source_type) for fv in losers):
            return MergeReason.SOURCE_RELIABILITY
        return MergeReason.HIGHER_INPUT_CONFIDENCE


class HighestConfidencePolicy(MergePolicy):
    """Single value chosen by the highest confidence signal.

    Score per source = explicit ``input_confidence`` when present, else the source
    reliability weight. Used for fields where the most trustworthy single number
    should win outright (e.g. years_experience).
    """

    name = "highest_confidence"

    def merge(self, field: str, values: list[FieldValue], ctx: MergeContext) -> FieldResolution:
        distinct = {str(fv.value).casefold() for fv in values}

        def score(fv: FieldValue) -> float:
            return fv.input_confidence if fv.input_confidence is not None else _reliability(ctx, fv.source_type)

        winner = sorted(values, key=lambda fv: (-score(fv), str(fv.value)))[0]
        sources = {fv.source_type for fv in values}
        if len(distinct) == 1:
            reason = MergeReason.AGREEMENT if len(sources) >= 2 else MergeReason.ONLY_SOURCE
            conflict = False
        else:
            reason = MergeReason.HIGHER_INPUT_CONFIDENCE
            conflict = True
        contributions = [
            _contribution(fv, winner=(fv.value == winner.value and fv.source_type == winner.source_type))
            for fv in values
        ]
        return FieldResolution(
            field=field, chosen_value=winner.value, reason=reason, policy=self.name,
            contributions=contributions, agreed=(not conflict and len(sources) >= 2),
            conflict=conflict,
        )


class ExperienceMergePolicy(MergePolicy):
    """Union of structured experience/education entries, de-duplicated by org+role.

    Entries are dicts. Two entries are "the same" if their organization
    (company/institution) and role (title/degree) match after normalization. A
    deliberately simple rule; reconciling roles by overlapping dates is a
    documented future enhancement.
    """

    name = "experience_union"

    def merge(self, field: str, values: list[FieldValue], ctx: MergeContext) -> FieldResolution:
        seen: set[tuple[str, str]] = set()
        merged: list[dict] = []
        for fv in values:
            entry = fv.value if isinstance(fv.value, dict) else {}
            key = self._entry_key(entry)
            if key not in seen:
                seen.add(key)
                merged.append(entry)
        merged.sort(key=self._entry_key)  # deterministic order
        sources = {fv.source_type for fv in values}
        contributions = [_contribution(fv, winner=True) for fv in values]
        return FieldResolution(
            field=field, chosen_value=merged, reason=MergeReason.UNION, policy=self.name,
            contributions=contributions, agreed=len(sources) >= 2, conflict=False,
        )

    @staticmethod
    def _entry_key(entry: dict) -> tuple[str, str]:
        org = entry.get("company") or entry.get("institution") or ""
        role = entry.get("title") or entry.get("degree") or ""
        return normalize_key(str(org)), normalize_key(str(role))
