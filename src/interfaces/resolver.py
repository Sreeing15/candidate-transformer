"""Entity-resolution interfaces.

Resolution is split into two roles so the matching *strategy* is decoupled from
the clustering *mechanism*:

* :class:`BaseMatcher` — extracts the deterministic blocking keys for one match
  dimension (email, phone, name+company) from a record. This is the seam where a
  fuzzy matcher would later slot in: a fuzzy matcher is "just another matcher"
  that emits normalized comparison keys, and the resolver is none the wiser.
* :class:`BaseEntityResolver` — consumes records + matchers and produces clusters.
  The shipped implementation uses Union-Find over shared keys (see
  ``docs/design_decisions.md``).

This separation is what lets us defer fuzzy matching as a documented trade-off
rather than an architectural omission.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import ClassVar

from src.models.enums import MatchKey
from src.models.records import CanonicalRecord
from src.models.resolution import CandidateCluster


class BaseMatcher(ABC):
    """Produces the set of blocking keys a record exposes for one match dimension."""

    #: Which match dimension this matcher implements (drives precedence).
    key: ClassVar[MatchKey]

    @abstractmethod
    def keys_for(self, record: CanonicalRecord) -> set[str]:
        """Return the normalized keys ``record`` exposes for this dimension.

        Two records that share any key from the same matcher are candidates to be
        linked. Returns an empty set when the record has no value for this
        dimension. Keys must be normalized so equality is exact and deterministic.
        """
        raise NotImplementedError


class BaseEntityResolver(ABC):
    """Groups source records into per-candidate clusters."""

    @abstractmethod
    def resolve(self, records: list[CanonicalRecord]) -> list[CandidateCluster]:
        """Cluster ``records`` so each cluster holds the records of one candidate.

        Must be deterministic: the same input always yields the same clusters with
        the same ``cluster_id`` ordering, independent of input order.
        """
        raise NotImplementedError
