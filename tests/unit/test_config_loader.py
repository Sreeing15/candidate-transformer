"""Unit tests for :func:`load_config`."""

from __future__ import annotations

import json

import pytest

from src.config.loader import ConfigError, load_config
from src.models.enums import SourceType

VALID = {
    "projection": {
        "fields": [
            {"path": "id", "from": "candidate_id", "type": "string", "required": True},
            {"path": "primary_email", "from": "emails[0]", "type": "string"},
        ],
        "include_confidence": True,
        "on_missing": "null",
    },
    "reliability": {"weights": {"recruiter_csv": 0.8, "resume_pdf": 0.6}},
}


def _write(tmp_path, data, name="config.json"):
    path = tmp_path / name
    path.write_text(json.dumps(data) if not isinstance(data, str) else data, encoding="utf-8")
    return path


def test_loads_valid_config(tmp_path):
    config = load_config(_write(tmp_path, VALID))
    assert config.projection.include_confidence is True
    assert config.projection.on_missing == "null"
    assert config.projection.fields[0].from_ == "candidate_id"   # alias populated
    assert config.reliability.weights[SourceType.RECRUITER_CSV] == 0.8


def test_defaults_applied_when_optional_missing(tmp_path):
    minimal = {"projection": {"fields": [{"path": "full_name"}]}}
    config = load_config(_write(tmp_path, minimal))
    assert config.projection.on_missing == "null"          # default
    assert config.projection.include_provenance is False    # default
    assert config.reliability.weights[SourceType.RESUME_PDF] == 0.7  # default


def test_missing_file_raises_config_error(tmp_path):
    with pytest.raises(ConfigError, match="not found"):
        load_config(tmp_path / "nope.json")


def test_invalid_json_raises_config_error(tmp_path):
    with pytest.raises(ConfigError, match="not valid JSON"):
        load_config(_write(tmp_path, "{ not json ]", name="bad.json"))


def test_non_object_root_raises(tmp_path):
    with pytest.raises(ConfigError, match="must be a JSON object"):
        load_config(_write(tmp_path, [1, 2, 3]))


def test_invalid_on_missing_value_raises(tmp_path):
    bad = {"projection": {"fields": [{"path": "x"}], "on_missing": "explode"}}
    with pytest.raises(ConfigError, match="on_missing"):
        load_config(_write(tmp_path, bad))


def test_invalid_field_type_raises(tmp_path):
    bad = {"projection": {"fields": [{"path": "x", "type": "widget"}]}}
    with pytest.raises(ConfigError):
        load_config(_write(tmp_path, bad))


def test_missing_required_projection_key_raises(tmp_path):
    with pytest.raises(ConfigError):
        load_config(_write(tmp_path, {"reliability": {"weights": {}}}))
