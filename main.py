"""Command-line entry point for the candidate transformer.

Usage::

    python main.py \\
      --csv sample_data/csv/recruiter_candidates.csv \\
      --resume-dir sample_data/resume \\
      --config config/default_config.json \\
      --output output/profile.json

The CLI is a thin shell around the pipeline: it validates arguments, loads and
validates configuration, detects each input source, runs the pipeline, and writes
the final JSON. All foreseeable failures (missing files, bad config, no inputs)
are reported as a single readable line on stderr with a non-zero exit code —
stack traces are never dumped at the user.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

from src.config.loader import ConfigError, load_config
from src.models.enums import SourceType
from src.models.records import SourceDescriptor
from src.pipeline.builder import PipelineBuilder


class CLIError(Exception):
    """A user-facing error that should print cleanly (no traceback)."""


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="candidate-transformer",
        description="Transform recruiter CSV + resume PDFs into validated candidate JSON.",
    )
    parser.add_argument("--csv", required=True, help="Path to the recruiter CSV file.")
    parser.add_argument("--resume-dir", required=True,
                        help="Directory containing resume PDF files.")
    parser.add_argument("--config", required=True,
                        help="Path to the JSON pipeline configuration.")
    parser.add_argument("--output", required=True,
                        help="Path to write the final JSON output.")
    parser.add_argument("--verbose", action="store_true",
                        help="Enable info/warning logging to stderr.")
    return parser


def _validate_inputs(csv: Path, resume_dir: Path, config: Path) -> list[Path]:
    """Validate CLI paths and return the sorted list of resume PDFs."""
    if not csv.is_file():
        raise CLIError(f"CSV file not found: {csv}")
    if not config.is_file():
        raise CLIError(f"config file not found: {config}")
    if not resume_dir.is_dir():
        raise CLIError(f"resume directory not found: {resume_dir}")
    resumes = sorted(resume_dir.glob("*.pdf"))
    if not resumes:
        raise CLIError(f"no resume PDFs found in: {resume_dir}")
    return resumes


def _descriptors(csv: Path, resumes: list[Path]) -> list[SourceDescriptor]:
    """Build typed source descriptors for every input file."""
    descriptors = [SourceDescriptor(source_type=SourceType.RECRUITER_CSV, location=str(csv))]
    descriptors += [
        SourceDescriptor(source_type=SourceType.RESUME_PDF, location=str(pdf))
        for pdf in resumes
    ]
    return descriptors


def run_cli(argv: list[str] | None = None) -> int:
    """Parse ``argv``, execute the pipeline, and write output. Returns exit code."""
    args = build_arg_parser().parse_args(argv)
    logging.basicConfig(
        level=logging.INFO if args.verbose else logging.ERROR,
        format="%(levelname)s %(name)s: %(message)s",
        stream=sys.stderr,
    )

    try:
        csv, resume_dir = Path(args.csv), Path(args.resume_dir)
        config_path, output_path = Path(args.config), Path(args.output)

        resumes = _validate_inputs(csv, resume_dir, config_path)
        config = load_config(config_path)

        pipeline = PipelineBuilder(config).build()
        results = pipeline.run(_descriptors(csv, resumes))

        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(
            json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    except (CLIError, ConfigError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    print(f"Wrote {len(results)} candidate(s) to {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(run_cli())
