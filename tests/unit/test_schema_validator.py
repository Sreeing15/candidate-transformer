"""Unit tests for :class:`SchemaValidator`."""

from __future__ import annotations

import pytest

from src.config.schema import FieldSpec, ProjectionConfig
from src.validators.schema_validator import SchemaValidationError, SchemaValidator

VALIDATOR = SchemaValidator()


def _config(fields, **kw) -> ProjectionConfig:
    return ProjectionConfig(fields=[FieldSpec(**f) for f in fields], **kw)


def test_valid_document_passes_and_returns_unchanged():
    config = _config([
        {"path": "id", "from": "candidate_id", "type": "string", "required": True},
        {"path": "years", "from": "years_experience", "type": "number"},
    ])
    data = {"id": "cand-0001", "years": 8.0}
    assert VALIDATOR.validate(data, config) == data


def test_missing_required_field_fails():
    config = _config([{"path": "id", "from": "candidate_id", "required": True}])
    with pytest.raises(SchemaValidationError, match="id"):
        VALIDATOR.validate({}, config)


def test_type_mismatch_fails():
    config = _config([{"path": "years", "from": "years_experience", "type": "number"}])
    with pytest.raises(SchemaValidationError, match="years"):
        VALIDATOR.validate({"years": "not-a-number"}, config)


def test_array_type_enforced():
    config = _config([{"path": "skills", "from": "skills", "type": "array"}])
    with pytest.raises(SchemaValidationError, match="skills"):
        VALIDATOR.validate({"skills": "python"}, config)   # string, not list


def test_nested_object_validated():
    config = _config([
        {"path": "location.city", "from": "location.city", "type": "string", "required": True},
    ])
    # Nested required field present -> ok.
    assert VALIDATOR.validate({"location": {"city": "SF"}}, config) == {"location": {"city": "SF"}}
    # Nested required field missing -> fails.
    with pytest.raises(SchemaValidationError):
        VALIDATOR.validate({"location": {}}, config)


def test_email_format_enforced():
    config = _config([{"path": "primary_email", "from": "emails[0]", "type": "string"}])
    assert VALIDATOR.validate({"primary_email": "ada@x.io"}, config)
    with pytest.raises(SchemaValidationError, match="primary_email"):
        VALIDATOR.validate({"primary_email": "not-an-email"}, config)


def test_email_array_format_enforced():
    config = _config([{"path": "emails", "from": "emails", "type": "array"}])
    assert VALIDATOR.validate({"emails": ["a@x.io", "b@y.io"]}, config)
    with pytest.raises(SchemaValidationError):
        VALIDATOR.validate({"emails": ["a@x.io", "bad"]}, config)


def test_phone_format_enforced():
    config = _config([{"path": "phones", "from": "phones", "type": "array"}])
    assert VALIDATOR.validate({"phones": ["+14155550101"]}, config)
    with pytest.raises(SchemaValidationError, match="phones"):
        VALIDATOR.validate({"phones": ["415-555-0101"]}, config)   # not E.164


def test_confidence_and_provenance_sections_pass_through():
    config = _config([{"path": "full_name", "type": "string"}])
    data = {"full_name": "Ada", "confidence": {"overall": 0.9, "fields": {}}, "provenance": {}}
    assert VALIDATOR.validate(data, config) == data   # extra sections allowed
