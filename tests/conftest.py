"""Shared pytest fixtures.

Provides filesystem paths to the project root and the generated sample data so
tests can run against the real fixtures without hardcoding paths.
"""

from __future__ import annotations

from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="session")
def project_root() -> Path:
    """Absolute path to the repository root."""
    return PROJECT_ROOT


@pytest.fixture(scope="session")
def sample_csv() -> Path:
    """Path to the generated recruiter CSV."""
    return PROJECT_ROOT / "sample_data" / "csv" / "recruiter_candidates.csv"


@pytest.fixture(scope="session")
def resume_dir() -> Path:
    """Directory of generated resume PDFs."""
    return PROJECT_ROOT / "sample_data" / "resume"
