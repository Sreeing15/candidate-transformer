"""Unit/functional tests for the command-line interface."""

from __future__ import annotations

import json

import pytest

from main import build_arg_parser, run_cli


def test_missing_required_arguments_exits():
    # argparse exits (SystemExit) when required flags are absent.
    with pytest.raises(SystemExit):
        build_arg_parser().parse_args([])


def test_parses_all_arguments():
    args = build_arg_parser().parse_args([
        "--csv", "a.csv", "--resume-dir", "d", "--config", "c.json", "--output", "o.json"])
    assert args.csv == "a.csv" and args.resume_dir == "d"
    assert args.config == "c.json" and args.output == "o.json"


def test_missing_csv_reports_error(tmp_path, project_root, capsys):
    code = run_cli([
        "--csv", str(tmp_path / "nope.csv"),
        "--resume-dir", str(project_root / "sample_data" / "resume"),
        "--config", str(project_root / "config" / "default_config.json"),
        "--output", str(tmp_path / "out.json")])
    assert code == 1
    assert "CSV file not found" in capsys.readouterr().err


def test_missing_config_reports_error(tmp_path, project_root, capsys):
    code = run_cli([
        "--csv", str(project_root / "sample_data" / "csv" / "recruiter_candidates.csv"),
        "--resume-dir", str(project_root / "sample_data" / "resume"),
        "--config", str(tmp_path / "missing.json"),
        "--output", str(tmp_path / "out.json")])
    assert code == 1
    assert "config file not found" in capsys.readouterr().err


def test_empty_resume_dir_reports_error(tmp_path, project_root, capsys):
    empty = tmp_path / "resumes"
    empty.mkdir()
    code = run_cli([
        "--csv", str(project_root / "sample_data" / "csv" / "recruiter_candidates.csv"),
        "--resume-dir", str(empty),
        "--config", str(project_root / "config" / "default_config.json"),
        "--output", str(tmp_path / "out.json")])
    assert code == 1
    assert "no resume PDFs found" in capsys.readouterr().err


def test_invalid_config_reports_error(tmp_path, project_root, capsys):
    bad = tmp_path / "bad.json"
    bad.write_text('{ "projection": { "fields": [], "on_missing": "explode" } }', encoding="utf-8")
    code = run_cli([
        "--csv", str(project_root / "sample_data" / "csv" / "recruiter_candidates.csv"),
        "--resume-dir", str(project_root / "sample_data" / "resume"),
        "--config", str(bad),
        "--output", str(tmp_path / "out.json")])
    assert code == 1
    assert "invalid configuration" in capsys.readouterr().err


def test_successful_run_writes_output(tmp_path, project_root, capsys):
    output = tmp_path / "profile.json"
    code = run_cli([
        "--csv", str(project_root / "sample_data" / "csv" / "recruiter_candidates.csv"),
        "--resume-dir", str(project_root / "sample_data" / "resume"),
        "--config", str(project_root / "config" / "default_config.json"),
        "--output", str(output)])
    assert code == 0
    assert output.is_file()
    data = json.loads(output.read_text(encoding="utf-8"))
    assert len(data) == 10                                  # 10 distinct candidates
    assert all("id" in doc and "full_name" in doc for doc in data)
    assert "Wrote 10 candidate(s)" in capsys.readouterr().out
