"""Unit tests for the projection path helpers."""

from __future__ import annotations

from src.projection.path import assign_path, resolve_source

SNAPSHOT = {
    "full_name": "Ada",
    "headline": None,
    "emails": ["a@x.io", "b@x.io"],
    "location": {"city": "SF", "country_iso2": "US"},
    "experience": [{"company": "Acme", "title": "Eng"}],
}


def test_resolve_simple_key():
    assert resolve_source(SNAPSHOT, "full_name") == (True, "Ada")


def test_resolve_present_but_null():
    # Distinguishes "present and null" from "absent" -> found is True.
    assert resolve_source(SNAPSHOT, "headline") == (True, None)


def test_resolve_absent_key():
    assert resolve_source(SNAPSHOT, "missing") == (False, None)


def test_resolve_array_index():
    assert resolve_source(SNAPSHOT, "emails[0]") == (True, "a@x.io")


def test_resolve_array_index_out_of_range():
    assert resolve_source(SNAPSHOT, "emails[9]") == (False, None)


def test_resolve_nested_dotted():
    assert resolve_source(SNAPSHOT, "location.city") == (True, "SF")


def test_resolve_nested_object_in_array():
    assert resolve_source(SNAPSHOT, "experience[0].company") == (True, "Acme")


def test_resolve_whole_array():
    assert resolve_source(SNAPSHOT, "emails") == (True, ["a@x.io", "b@x.io"])


def test_assign_simple():
    out: dict = {}
    assign_path(out, "name", "Ada")
    assert out == {"name": "Ada"}


def test_assign_nested_creates_intermediate_dicts():
    out: dict = {}
    assign_path(out, "contact.email", "a@x.io")
    assert out == {"contact": {"email": "a@x.io"}}


def test_assign_multiple_into_same_nest():
    out: dict = {}
    assign_path(out, "loc.city", "SF")
    assign_path(out, "loc.country", "US")
    assert out == {"loc": {"city": "SF", "country": "US"}}
