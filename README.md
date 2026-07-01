# Multi-Source Candidate Data Transformer

A deterministic, offline data pipeline that ingests candidate information from
multiple sources, resolves records describing the same person, merges conflicting
fields with explicit reasoning, scores confidence, preserves provenance, and emits
a validated JSON profile whose shape is driven entirely by configuration.

## Project overview

Recruiting data is fragmented and inconsistent: the same candidate appears in a
structured recruiter export and in an unstructured resume, with different email
casing, phone formats, skill spellings, and job titles. This project consolidates
those sources into one clean, canonical candidate — and, crucially, explains every
value it produces: where it came from, how it was normalized, why it won a
conflict, and how confident the system is in it.

## Assignment objective

Build a production-quality pipeline that takes candidate data from at least one
structured source (recruiter CSV) and one unstructured source (resume PDF),
transforms it into a single canonical model, and produces configurable JSON output.
The implementation is optimized for engineering quality, clean architecture,
explainability, determinism, and testability.

## Features

- **Multi-source ingestion** — recruiter CSV and resume PDF, with robust extractors
  that never raise on malformed input.
- **Canonical model** — one source-agnostic representation of a candidate.
- **Deterministic normalization** — emails, phones (E.164), dates, skills, and
  countries; unnormalizable values become null rather than guesses.
- **Entity resolution** — deterministic key precedence (email → phone →
  name+company) links records describing the same person.
- **Explainable merge** — pluggable merge policies pick a winner per field and
  record the reason in an immutable resolution trace.
- **Confidence scoring** — deterministic per-field and overall confidence.
- **Provenance** — full per-field lineage (source, extraction, normalization, merge
  policy, merge reason).
- **Configurable projection** — field selection, renaming, nesting, array
  extraction, missing-value policy, and confidence/provenance toggles.
- **Output validation** — projected output validated against a schema derived from
  the same configuration.
- **CLI** — a single command runs the whole pipeline and writes JSON.

## High-level architecture

The system is a sequence of single-responsibility layers behind interfaces, wired
by one composition root. The canonical model is the single source of truth; only
the projection layer reads output configuration.

```mermaid
flowchart LR
    A[Sources<br/>CSV + PDF] --> B[Extractors]
    B --> C[Canonical Mapper]
    C --> D[Normalization]
    D --> E[Entity Resolution]
    E --> F[Merge]
    F --> G[Confidence]
    F --> H[Provenance]
    G --> I[Projection]
    H --> I
    I --> J[Validation]
    J --> K[(Validated JSON)]
```

See [`docs/architecture.md`](docs/architecture.md) for full diagrams and workflows.

## Pipeline overview

1. **Extract** each source into raw, source-native records.
2. **Map** source field names to canonical paths (no value changes).
3. **Normalize** values and stamp the method used.
4. **Resolve** records into candidate clusters by shared keys.
5. **Merge** each field via its policy, emitting a resolution trace.
6. **Score** per-field and overall confidence from the trace.
7. **Attribute** provenance from the trace.
8. **Project** the candidate into the configured output shape.
9. **Validate** the output and write JSON.

## Repository structure

```
candidate-transformer/
├── main.py                     # CLI entry point
├── requirements.txt
├── config/
│   └── default_config.json     # Example projection + reliability configuration
├── sample_data/
│   ├── csv/                    # Generated recruiter CSV
│   ├── resume/                 # Generated resume PDFs (+ text/ sources)
│   └── generate_dataset.py     # Reproducible sample-data generator
├── src/
│   ├── models/                 # Canonical model + inter-layer contracts
│   ├── interfaces/             # Abstract layer contracts
│   ├── extractors/             # CSV + resume extraction, source detection
│   ├── mappers/                # Canonical mapper (+ normalizing wiring)
│   ├── normalizers/            # Email, phone, date, skill, country + engine
│   ├── resolution/             # Matchers + dictionary entity resolver
│   ├── mergers/                # Merge engine + policies
│   ├── confidence/             # Confidence engine
│   ├── provenance/             # Provenance engine
│   ├── projection/             # Projection engine + path expressions
│   ├── validators/             # Dynamic schema validator
│   ├── pipeline/               # Builder (composition root) + orchestrator
│   ├── config/                 # Config schema + loader
│   └── utils/                  # Small shared text helpers
├── tests/                      # unit, integration, edge-case suites
└── docs/                       # architecture, design decisions, future work
```

## Installation

Requires **Python 3.11+**.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Dependencies

| Dependency | Purpose |
|---|---|
| `pydantic[email]` | Canonical-model, config, and output-schema validation |
| `PyMuPDF` | Deterministic PDF text extraction |
| `phonenumbers` | Region-aware phone parsing / E.164 formatting |
| `pycountry` | ISO-3166 country normalization |
| `python-dateutil` | Tolerant partial-date parsing |

Rationale for each is recorded inline in `requirements.txt`.

## Running the project

```bash
python main.py \
  --csv sample_data/csv/recruiter_candidates.csv \
  --resume-dir sample_data/resume \
  --config config/default_config.json \
  --output output/profile.json
```

Regenerate the sample dataset (optional, reproducible):

```bash
python sample_data/generate_dataset.py
```

## Configuration

Configuration is JSON, validated before the pipeline runs. The `projection` block
controls the output: which fields to project (`from` = canonical source
expression, `path` = output location), whether to include `confidence` and
`provenance`, and the `on_missing` policy (`null`, `omit`, or `error`). The
optional `reliability` block sets per-source trust weights.

```json
{
  "projection": {
    "fields": [
      { "path": "id", "from": "candidate_id", "type": "string", "required": true },
      { "path": "primary_email", "from": "emails[0]", "type": "string" },
      { "path": "location.city", "from": "location.city", "type": "string" }
    ],
    "include_confidence": true,
    "include_provenance": true,
    "on_missing": "null"
  },
  "reliability": { "weights": { "recruiter_csv": 0.9, "resume_pdf": 0.7 } }
}
```

See [`config/default_config.json`](config/default_config.json) for the full example.

## Example input

Recruiter CSV row:

```
full_name,email,phone,location,country,current_title,company,skills,years_experience
Ada Lovelace,Ada.Lovelace@Example.com,(415) 555-0101,"San Francisco, CA",USA,Senior Software Engineer,Analytical Engines Inc,"JS, ReactJS, Node, Python, Python",8
```

Resume PDF (text):

```
Ada Lovelace
Software Engineer
ada.lovelace@example.com | +1 415-555-0101 | San Francisco

SKILLS
JavaScript, React, Node.js, Python

EXPERIENCE
Software Engineer — Analytical Engines Inc
Jan 2019 - Present
```

## Example output

The two records above resolve to one candidate. Emails/phones/skills are unioned
and de-duplicated; the conflicting title resolves to the structured source; every
field carries confidence and provenance (one field shown):

```json
{
  "id": "cand-0003",
  "full_name": "Ada Lovelace",
  "primary_email": "ada.lovelace@example.com",
  "emails": ["ada.lovelace@example.com"],
  "phones": ["+14155550101"],
  "headline": "Senior Software Engineer",
  "location": { "city": "San Francisco, CA", "country": "US" },
  "skills": ["JavaScript", "Node.js", "Python", "React"],
  "years_experience": 8.0,
  "current_company": "Analytical Engines Inc",
  "confidence": { "overall": 0.875, "fields": { "headline": 0.65, "emails": 1.0 } },
  "provenance": {
    "headline": [
      {
        "source_type": "recruiter_csv",
        "extraction_method": "structured_csv",
        "normalization_method": "verbatim",
        "merge_policy": "single_value",
        "merge_reason": "structured_preferred",
        "confidence": 0.65
      }
    ]
  }
}
```

## Testing

```bash
PYTHONPATH=. python -m pytest -q
```

The suite covers every layer with unit tests, integration tests over the real
sample dataset, and edge cases (malformed CSV, corrupt/empty PDFs, missing fields).
Determinism is asserted explicitly (resolution and merge produce identical results
regardless of input order).

## Design decisions

Key decisions — layered architecture with dependency injection, clean canonical
model with enrichment side-tables, merge-emits-trace with confidence/provenance as
pure readers, dictionary-based entity resolution, and configuration-driven
projection — are documented with alternatives and trade-offs in
[`docs/design_decisions.md`](docs/design_decisions.md).

## Future improvements

Planned extensions (additional sources; fuzzy resolution; ML-assisted confidence;
streaming and parallel batch processing) and the intentional scope boundaries are
described in [`docs/future_improvements.md`](docs/future_improvements.md).
