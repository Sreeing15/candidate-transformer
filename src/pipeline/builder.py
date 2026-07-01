"""Composition root.

:class:`PipelineBuilder` is the single place that knows about *concrete* classes.
It reads a :class:`PipelineConfig`, constructs each concrete layer, injects their
dependencies, and returns a ready :class:`Pipeline`. Centralizing construction
here (rather than letting layers ``new`` each other) means:

* dependencies are explicit and visible in one file;
* swapping an implementation (e.g. a fuzzy resolver) touches only this file;
* tests can bypass the builder and inject fakes directly into ``Pipeline``.

``build`` constructs every concrete layer once and injects it, so a reviewer can
see the entire dependency graph of the system in a single method.
"""

from __future__ import annotations

import logging

from src.config.schema import PipelineConfig
from src.confidence.confidence_engine import ConfidenceEngine
from src.extractors.csv_extractor import CSVExtractor
from src.extractors.resume_extractor import ResumeExtractor
from src.extractors.source_detector import SourceDetector
from src.mappers.canonical_mapper import CanonicalMapper
from src.mappers.normalizing_mapper import NormalizingMapper
from src.mergers.merge_engine import MergeEngine
from src.models.enums import SourceType
from src.normalizers.engine import NormalizationEngine
from src.normalizers.registry import default_registry
from src.pipeline.pipeline import Pipeline
from src.projection.projection_engine import ProjectionEngine
from src.provenance.provenance_engine import ProvenanceEngine
from src.resolution.matchers import EmailMatcher, NameCompanyMatcher, PhoneMatcher
from src.resolution.resolver import DictionaryEntityResolver
from src.validators.schema_validator import SchemaValidator


class PipelineBuilder:
    """Builds a fully-wired :class:`Pipeline` from configuration."""

    def __init__(self, config: PipelineConfig, logger: logging.Logger | None = None) -> None:
        self._config = config
        self._log = logger or logging.getLogger(__name__)

    def build(self) -> Pipeline:
        """Instantiate and inject all concrete layers, returning a ready pipeline.

        This is the single place that names concrete classes. Normalization is
        wired *into* the mapper via :class:`NormalizingMapper` (the mapper/
        normalization wiring the pipeline expects), so the pipeline surface stays
        focused on the major stages. Reliability weights flow from config into both
        the merge engine (tiebreak) and the confidence engine (base score).
        """
        reliability = self._config.reliability.weights

        mapper = NormalizingMapper(
            CanonicalMapper(), NormalizationEngine(default_registry()))
        resolver = DictionaryEntityResolver(
            [EmailMatcher(), PhoneMatcher(), NameCompanyMatcher()])

        return Pipeline(
            detector=SourceDetector(),
            extractors={
                SourceType.RECRUITER_CSV: CSVExtractor(),
                SourceType.RESUME_PDF: ResumeExtractor(),
            },
            mapper=mapper,
            resolver=resolver,
            merger=MergeEngine(reliability),
            confidence=ConfidenceEngine(reliability),
            provenance=ProvenanceEngine(),
            projection=ProjectionEngine(),
            validator=SchemaValidator(),
            config=self._config,
            logger=self._log,
        )
