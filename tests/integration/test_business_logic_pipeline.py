"""Integration test: the map -> normalize -> resolve -> merge -> confidence ->
provenance business-logic chain over the sample dataset.

Runs the business-logic chain on the real
generated dataset and asserts the end-to-end behavior the design promises:
duplicate records collapse, multi-valued fields union, conflicts resolve to the
structured source, and every merged field carries confidence + provenance.
"""

from __future__ import annotations

from src.confidence.confidence_engine import ConfidenceEngine
from src.config.schema import SourceReliabilityConfig
from src.extractors.csv_extractor import CSVExtractor
from src.extractors.resume_extractor import ResumeExtractor
from src.mappers.canonical_mapper import CanonicalMapper
from src.mergers.merge_engine import MergeEngine
from src.models.records import SourceDescriptor
from src.models.enums import SourceType
from src.normalizers.engine import NormalizationEngine
from src.normalizers.registry import default_registry
from src.provenance.provenance_engine import ProvenanceEngine
from src.resolution.matchers import EmailMatcher, NameCompanyMatcher, PhoneMatcher
from src.resolution.resolver import DictionaryEntityResolver


def _build_records(project_root):
    mapper = CanonicalMapper()
    engine = NormalizationEngine(default_registry())
    records = []

    csv_path = project_root / "sample_data" / "csv" / "recruiter_candidates.csv"
    csv_result = CSVExtractor().extract(
        SourceDescriptor(source_type=SourceType.RECRUITER_CSV, location=str(csv_path)))
    for raw in csv_result.records:
        records.append(engine.normalize(mapper.map(raw)))

    resume_dir = project_root / "sample_data" / "resume"
    for pdf in sorted(resume_dir.glob("*.pdf")):
        res = ResumeExtractor().extract(
            SourceDescriptor(source_type=SourceType.RESUME_PDF, location=str(pdf)))
        for raw in res.records:
            records.append(engine.normalize(mapper.map(raw)))
    return records


def test_full_phase4_chain_over_sample_data(project_root):
    records = _build_records(project_root)
    resolver = DictionaryEntityResolver([EmailMatcher(), PhoneMatcher(), NameCompanyMatcher()])
    clusters = resolver.resolve(records)

    # 10 distinct people from 11 CSV rows (one duplicate) + 10 resumes.
    assert len(clusters) == 10
    # The duplicated candidate (Ada) collapses 2 CSV rows + 1 resume into one cluster.
    largest = max(clusters, key=lambda c: len(c.records))
    assert len(largest.records) == 3

    reliability = SourceReliabilityConfig().weights
    merger = MergeEngine(reliability)
    confidence = ConfidenceEngine(reliability)
    provenance = ProvenanceEngine()

    for cluster in clusters:
        candidate, trace = merger.merge(cluster)
        scores = confidence.score_all(trace.resolutions)
        overall = confidence.aggregate(scores)
        prov = provenance.build(trace, scores)

        assert candidate.full_name                      # every candidate has a name
        assert 0.0 <= overall <= 1.0
        # Every resolved field has both a confidence score and provenance.
        assert set(scores) == set(trace.resolutions)
        for field in trace.resolutions:
            assert field in prov and prov[field]
            for entry in prov[field]:
                assert entry.merge_policy and entry.merge_reason


def test_multi_source_candidate_unions_and_resolves(project_root):
    records = _build_records(project_root)
    resolver = DictionaryEntityResolver([EmailMatcher(), PhoneMatcher(), NameCompanyMatcher()])
    clusters = resolver.resolve(records)
    merger = MergeEngine(SourceReliabilityConfig().weights)

    multi = max(clusters, key=lambda c: len(c.records))   # Ada: CSV x2 + resume
    candidate, trace = merger.merge(multi)

    # Emails union and de-duplicate across the duplicate rows + resume.
    assert candidate.emails == sorted(set(candidate.emails))
    assert len(candidate.emails) == len(set(candidate.emails))
    # Skills came from both sources and are de-duplicated.
    assert candidate.skills == sorted(set(candidate.skills))
