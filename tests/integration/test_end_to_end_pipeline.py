"""Integration tests for the fully-wired pipeline built via PipelineBuilder.

Builds the real pipeline via :class:`PipelineBuilder` and runs it end-to-end over
the sample dataset, exercising projection, config, validation, and output shaping
together.
"""

from __future__ import annotations

from src.config.schema import FieldSpec, PipelineConfig, ProjectionConfig
from src.config.loader import load_config
from src.models.enums import SourceType
from src.models.records import SourceDescriptor
from src.pipeline.builder import PipelineBuilder


def _sources(project_root) -> list[SourceDescriptor]:
    csv = project_root / "sample_data" / "csv" / "recruiter_candidates.csv"
    descriptors = [SourceDescriptor(source_type=SourceType.RECRUITER_CSV, location=str(csv))]
    for pdf in sorted((project_root / "sample_data" / "resume").glob("*.pdf")):
        descriptors.append(SourceDescriptor(source_type=SourceType.RESUME_PDF, location=str(pdf)))
    return descriptors


def test_full_pipeline_over_sample_data(project_root):
    config = load_config(project_root / "config" / "default_config.json")
    pipeline = PipelineBuilder(config).build()
    results = pipeline.run(_sources(project_root))

    assert len(results) == 10                       # 11 CSV rows (1 dup) + 10 resumes -> 10 people
    for doc in results:
        assert doc["id"] and doc["full_name"]        # required fields present
        assert "confidence" in doc and "provenance" in doc
        assert 0.0 <= doc["confidence"]["overall"] <= 1.0
        # Provenance entries carry the five required attributes.
        for entries in doc["provenance"].values():
            for entry in entries:
                assert entry["source_type"] and entry["extraction_method"]
                assert entry["normalization_method"] and entry["merge_policy"]
                assert entry["merge_reason"]


def test_per_candidate_failure_is_isolated(project_root):
    # Radia Perlman's CSV country is "Atlantis", which the country normalizer
    # rejects -> she has no country_iso2. Requiring country therefore drops exactly
    # that one candidate while the other nine still succeed (failure isolation).
    projection = ProjectionConfig(
        fields=[
            FieldSpec(path="full_name", from_="full_name", required=True),
            FieldSpec(path="country", from_="location.country_iso2", type="string", required=True),
        ],
        on_missing="null")
    pipeline = PipelineBuilder(PipelineConfig(projection=projection)).build()
    results = pipeline.run(_sources(project_root))

    assert len(results) == 9                                  # one dropped, nine kept
    assert all(doc.get("country") for doc in results)
    assert "Radia Perlman" not in {doc["full_name"] for doc in results}


def test_confidence_and_provenance_toggles_off(project_root):
    projection = ProjectionConfig(
        fields=[FieldSpec(path="full_name", from_="full_name", required=True)],
        include_confidence=False, include_provenance=False)
    pipeline = PipelineBuilder(PipelineConfig(projection=projection)).build()
    results = pipeline.run(_sources(project_root))

    assert len(results) == 10
    assert all(set(doc.keys()) == {"full_name"} for doc in results)


def test_omit_policy_drops_absent_fields(project_root):
    # country_iso2 is absent for candidates whose CSV has no country; with "omit"
    # those documents simply lack the key rather than carrying a null.
    projection = ProjectionConfig(
        fields=[
            FieldSpec(path="full_name", from_="full_name", required=True),
            FieldSpec(path="country", from_="location.country_iso2", type="string"),
        ],
        on_missing="omit")
    pipeline = PipelineBuilder(PipelineConfig(projection=projection)).build()
    results = pipeline.run(_sources(project_root))

    assert results
    assert any("country" not in doc for doc in results)      # at least one omitted
    # Where country IS present, it is a real value, never a null (that would be the
    # "null" policy, not "omit").
    assert all(doc["country"] is not None for doc in results if "country" in doc)
