"""Merge Engine — orchestrates policies into a merged candidate + trace.

Responsibility: for one :class:`CandidateCluster`, gather every source's values
per field, route each field to its merge policy, assemble the merged
:class:`Candidate`, and emit the :class:`ResolutionTrace` describing every
decision. It orchestrates; it embeds no merge logic of its own.
Inputs: one resolved :class:`CandidateCluster`; the source-reliability weights.
Outputs: ``(Candidate, ResolutionTrace)`` — the merged values (enrichment
    side-tables left empty) and the immutable reasoning trace.
Why it exists: it is the single place that turns "several records of one person"
    into "one candidate", while delegating *how* each field merges to swappable
    policies and recording *why* into the trace for the downstream engines.

It NEVER computes confidence or provenance — those are separate engines that read
the trace. Merge only uses static reliability (via the policies) as a tiebreak.
"""

from __future__ import annotations

import logging
from collections import defaultdict

from src.interfaces.merger import BaseMerger, MergeContext, MergePolicy
from src.models.canonical import Candidate, Education, Experience, Location
from src.models.records import FieldValue
from src.models.resolution import CandidateCluster, FieldResolution, ResolutionTrace
from src.mergers.policies import (
    ExperienceMergePolicy,
    HighestConfidencePolicy,
    SingleValuePolicy,
    UnionMergePolicy,
)

logger = logging.getLogger(__name__)


class MergeEngine(BaseMerger):
    """Merges a cluster into one candidate by orchestrating field policies."""

    def __init__(
        self,
        reliability: dict,
        policies: dict[str, MergePolicy] | None = None,
        default_policy: MergePolicy | None = None,
    ) -> None:
        """Args:
        reliability: ``{SourceType: weight}`` used by policies for tiebreaks.
        policies: Optional override of the field -> policy routing table.
        default_policy: Policy for fields not in the table (defaults to single-value).
        """
        self._reliability = reliability
        self._default = default_policy or SingleValuePolicy()
        self._policies = policies or self._default_policies()

    def merge(self, cluster: CandidateCluster) -> tuple[Candidate, ResolutionTrace]:
        """Resolve every field of ``cluster`` and return the candidate + trace."""
        by_field: dict[str, list[FieldValue]] = defaultdict(list)
        for record in cluster.records:
            for field, values in record.fields.items():
                by_field[field].extend(values)

        ctx = MergeContext(candidate_id=cluster.cluster_id, reliability=self._reliability)
        resolutions: dict[str, FieldResolution] = {}
        for field in sorted(by_field):  # sorted -> deterministic trace ordering
            policy = self._policies.get(field, self._default)
            resolutions[field] = policy.merge(field, by_field[field], ctx)

        candidate = self._assemble(cluster.cluster_id, resolutions)
        trace = ResolutionTrace(candidate_id=cluster.cluster_id, resolutions=resolutions)
        logger.info("merged cluster %s: %d field(s)", cluster.cluster_id, len(resolutions))
        return candidate, trace

    # -- routing ---------------------------------------------------------------

    @staticmethod
    def _default_policies() -> dict[str, MergePolicy]:
        union = UnionMergePolicy()
        single = SingleValuePolicy()
        experience = ExperienceMergePolicy()
        return {
            "emails": union, "phones": union, "skills": union, "links": union,
            "full_name": single, "headline": single, "company": single,
            "location.city": single, "location.country_iso2": single,
            "years_experience": HighestConfidencePolicy(),
            "experience": experience, "education": experience,
        }

    # -- assembly --------------------------------------------------------------

    def _assemble(self, candidate_id: str, resolutions: dict[str, FieldResolution]) -> Candidate:
        """Build the canonical Candidate from the chosen values (side-tables empty)."""
        chosen = {field: res.chosen_value for field, res in resolutions.items()}

        location = self._build_location(chosen)
        return Candidate(
            candidate_id=candidate_id,
            full_name=chosen.get("full_name"),
            emails=chosen.get("emails", []),
            phones=chosen.get("phones", []),
            location=location,
            links=chosen.get("links", []),
            headline=chosen.get("headline"),
            years_experience=self._to_float(chosen.get("years_experience")),
            skills=chosen.get("skills", []),
            experience=[Experience(**e) for e in chosen.get("experience", [])],
            education=[Education(**e) for e in chosen.get("education", [])],
        )

    @staticmethod
    def _build_location(chosen: dict) -> Location | None:
        city = chosen.get("location.city")
        country = chosen.get("location.country_iso2")
        if city is None and country is None:
            return None
        return Location(raw=city, city=city, country_iso2=country)

    @staticmethod
    def _to_float(value: object) -> float | None:
        if value is None:
            return None
        try:
            return float(value)
        except (TypeError, ValueError):
            return None
