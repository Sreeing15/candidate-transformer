"""Dictionary-based Entity Resolver.

Responsibility: group source records that describe the same candidate into
:class:`CandidateCluster`s, using deterministic key matching in a fixed precedence.
Inputs: a list of normalized :class:`CanonicalRecord`s; a precedence-ordered list
    of matchers (email, phone, name+company).
Outputs: a list of :class:`CandidateCluster`s with link evidence.
Why it exists: it is the concrete :class:`BaseEntityResolver`. It replaces the
    originally-planned Union-Find resolver with a simpler dictionary approach (see
    ``docs/design_decisions.md`` for the rationale): for this matching strategy,
    where each real candidate is described by at most a couple of records that
    share at least one key, connected-component clustering adds machinery without
    changing results.

Algorithm (exactly the configured precedence):
    For each record, in a deterministic order:
      1. try to match it to an existing cluster by a shared normalized email;
      2. else by a shared E.164 phone;
      3. else by a shared normalized name+company;
      4. else start a new cluster.
    After placing a record, register *all* of its keys against that cluster so a
    later record sharing any of them links in.

Determinism: records are processed in sorted ``record_id`` order and each
matcher's keys are tried in sorted order, so the produced clusters and their ids
are independent of input ordering.

Known limitation (documented, accepted): registering keys with first-wins means a
true transitive chain across *different* keys (A~B by email, B~C by phone, with A
and C sharing nothing) is the one case a graph approach would merge and this one
might not. That pattern cannot arise under the current strategy and data, and the
:class:`BaseEntityResolver` interface is unchanged so a graph resolver could drop
in later if requirements change.
"""

from __future__ import annotations

import logging

from src.interfaces.resolver import BaseEntityResolver, BaseMatcher
from src.models.enums import MatchKey
from src.models.records import CanonicalRecord
from src.models.resolution import CandidateCluster, LinkEvidence

logger = logging.getLogger(__name__)


class DictionaryEntityResolver(BaseEntityResolver):
    """Resolves records into clusters via precedence-ordered key dictionaries."""

    def __init__(self, matchers: list[BaseMatcher]) -> None:
        """Args:
        matchers: Matchers in *precedence order* (strongest key first). The order
            is honored exactly when deciding which existing cluster a record joins.
        """
        self._matchers = matchers

    def resolve(self, records: list[CanonicalRecord]) -> list[CandidateCluster]:
        """Cluster ``records`` deterministically and return them with link evidence."""
        ordered = sorted(records, key=lambda r: r.record_id)
        index: dict[tuple[MatchKey, str], int] = {}  # (dimension, key) -> cluster idx
        clusters: list[list[CanonicalRecord]] = []
        evidence: list[list[LinkEvidence]] = []

        for record in ordered:
            idx, link = self._find_cluster(record, index)
            if idx is None:
                idx = len(clusters)
                clusters.append([])
                evidence.append([])
            clusters[idx].append(record)
            if link is not None:
                evidence[idx].append(link)
            self._register_keys(record, idx, index)

        return [
            CandidateCluster(
                cluster_id=f"cand-{i + 1:04d}",
                records=recs,
                link_evidence=evidence[i],
            )
            for i, recs in enumerate(clusters)
        ]

    # -- helpers ---------------------------------------------------------------

    def _find_cluster(
        self, record: CanonicalRecord, index: dict[tuple[MatchKey, str], int],
    ) -> tuple[int | None, LinkEvidence | None]:
        """Return the cluster index this record links to (and the evidence), or
        ``(None, None)`` if it matches nothing. Precedence is honored: the first
        matcher (email) is tried before phone, before name+company."""
        for matcher in self._matchers:
            for key in sorted(matcher.keys_for(record)):
                existing = index.get((matcher.key, key))
                if existing is not None:
                    return existing, LinkEvidence(
                        match_key=matcher.key, value=key, record_ids=[record.record_id])
        return None, None

    def _register_keys(
        self, record: CanonicalRecord, idx: int,
        index: dict[tuple[MatchKey, str], int],
    ) -> None:
        """Point all of ``record``'s keys at cluster ``idx`` (first registration wins)."""
        for matcher in self._matchers:
            for key in matcher.keys_for(record):
                index.setdefault((matcher.key, key), idx)
