"""Pipeline orchestrator.

:class:`Pipeline` wires the layers together and owns the *order* of execution —
nothing else. It contains no business logic: every transform lives behind an
injected interface. This is the payoff of designing interfaces first: the
orchestrator reads as a literal restatement of the architecture diagram, and any
layer can be replaced or mocked in tests by passing a different implementation to
the constructor.

The orchestration reads as a literal restatement of the architecture: extract,
map+normalize, resolve, merge, score confidence, attribute provenance, project,
and validate — one stage per collaborator.
"""

from __future__ import annotations

import logging
import uuid
from typing import Any

from src.config.schema import PipelineConfig
from src.interfaces.confidence import BaseConfidenceModel
from src.interfaces.extractor import BaseExtractor, BaseSourceDetector
from src.interfaces.mapper import BaseCanonicalMapper
from src.interfaces.merger import BaseMerger
from src.interfaces.projection import BaseProjection
from src.interfaces.provenance import BaseProvenanceTracker
from src.interfaces.resolver import BaseEntityResolver
from src.interfaces.validator import BaseValidator
from src.models.records import RawRecord, SourceDescriptor
from src.pipeline.context import RunContext
from src.projection.projection_engine import ProjectionError
from src.validators.schema_validator import SchemaValidationError


class Pipeline:
    """Coordinates the layered candidate-transformation pipeline.

    Every collaborator is injected through the constructor (constructor
    injection). The pipeline never instantiates a concrete layer itself — that is
    the composition root's job (see :mod:`src.pipeline.builder`). The normalizer
    is reached through the mapper/normalization wiring rather than appearing here,
    keeping this surface focused on the major stages.
    """

    def __init__(
        self,
        *,
        detector: BaseSourceDetector,
        extractors: dict[Any, BaseExtractor],
        mapper: BaseCanonicalMapper,
        resolver: BaseEntityResolver,
        merger: BaseMerger,
        confidence: BaseConfidenceModel,
        provenance: BaseProvenanceTracker,
        projection: BaseProjection,
        validator: BaseValidator,
        config: PipelineConfig,
        logger: logging.Logger | None = None,
    ) -> None:
        self._detector = detector
        self._extractors = extractors
        self._mapper = mapper
        self._resolver = resolver
        self._merger = merger
        self._confidence = confidence
        self._provenance = provenance
        self._projection = projection
        self._validator = validator
        self._config = config
        self._log = logger or logging.getLogger(__name__)

    def run(self, sources: list[SourceDescriptor]) -> list[dict[str, Any]]:
        """Execute the full pipeline over ``sources`` and return validated outputs.

        Orchestration: extract -> map+normalize -> resolve -> merge -> confidence
        -> provenance -> project -> validate. Each candidate is processed
        independently, so a projection or validation failure for one record is
        logged and skipped rather than aborting the batch.
        """
        context = RunContext(run_id=str(uuid.uuid4()))

        raw_records = self._extract_all(sources, context)
        canonical = [self._mapper.map(record) for record in raw_records]
        clusters = self._resolver.resolve(canonical)
        self._log.info(
            "run %s: %d record(s) -> %d candidate(s)",
            context.run_id, len(canonical), len(clusters))

        outputs: list[dict[str, Any]] = []
        for cluster in clusters:
            document = self._process_cluster(cluster)
            if document is not None:
                outputs.append(document)
        return outputs

    # -- stages ----------------------------------------------------------------

    def _extract_all(
        self, sources: list[SourceDescriptor], context: RunContext,
    ) -> list[RawRecord]:
        """Extract every source, routing by type and collecting warnings."""
        records: list[RawRecord] = []
        for descriptor in sources:
            extractor: BaseExtractor | None = self._extractors.get(descriptor.source_type)
            if extractor is None:
                self._log.warning("no extractor for %s (%s); skipping",
                                  descriptor.source_type, descriptor.location)
                continue
            result = extractor.extract(descriptor)
            records.extend(result.records)
            for warning in result.warnings:
                context.warn(warning)
                self._log.warning("extraction: %s", warning.message)
        return records

    def _process_cluster(self, cluster) -> dict[str, Any] | None:
        """Merge -> score -> attribute -> project -> validate one cluster.

        Returns the validated document, or ``None`` if projection/validation
        failed (the failure is logged and isolated to this candidate).
        """
        candidate, trace = self._merger.merge(cluster)

        field_confidence = {
            field: self._confidence.score_field(resolution)
            for field, resolution in trace.resolutions.items()
        }
        overall = self._confidence.aggregate(field_confidence)
        provenance = self._provenance.build(trace, field_confidence)

        enriched = candidate.model_copy(update={
            "field_confidence": field_confidence,
            "overall_confidence": overall,
            "provenance": provenance,
        })

        try:
            projected = self._projection.project(enriched, self._config.projection)
            return self._validator.validate(projected, self._config.projection)
        except (ProjectionError, SchemaValidationError) as exc:
            self._log.error("dropping candidate %s: %s", candidate.candidate_id, exc)
            return None
