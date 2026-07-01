# Architecture

A deterministic, offline pipeline that ingests candidate data from multiple
sources, resolves records that describe the same person, merges conflicting
fields with explicit reasoning, scores confidence, preserves provenance, and
projects a validated JSON document driven entirely by configuration.

---

## Overall architecture

The system is a linear sequence of single-responsibility layers, each hidden
behind an interface in `src/interfaces/` and wired by one composition root
(`PipelineBuilder`). The canonical model is the single source of truth every layer
after merge reasons about; only the projection layer reads output configuration.

```mermaid
flowchart LR
    A[Sources<br/>CSV + PDF] --> B[Extractors]
    B --> C[Canonical Mapper]
    C --> D[Normalization Engine]
    D --> E[Entity Resolver]
    E --> F[Merge Engine]
    F --> G[Confidence Engine]
    F --> H[Provenance Engine]
    G --> I[Projection Engine]
    H --> I
    I --> J[Schema Validator]
    J --> K[(Validated JSON)]
```

---

## Responsibilities of each layer

| Layer | Responsibility |
|---|---|
| **Source detection / Extractors** | Identify each input and parse it into `RawRecord`s in source-native vocabulary. Never raise on malformed input; emit warnings instead. |
| **Canonical Mapper** | Translate source field names to canonical paths. No cleaning, validation, merging, or confidence. |
| **Normalization Engine** | Apply the right normalizer per field (email, phone, date, skill, country); stamp the method; drop unnormalizable values rather than guessing. |
| **Entity Resolver** | Group records describing the same person into clusters using deterministic key precedence. |
| **Merge Engine** | Resolve each field across a cluster via a merge policy; emit the merged `Candidate` and an immutable `ResolutionTrace`. Never computes confidence. |
| **Confidence Engine** | Read the trace and assign per-field and overall confidence. |
| **Provenance Engine** | Read the trace and build per-field lineage entries. |
| **Projection Engine** | Shape the candidate into the configured output (selection, rename, nesting, arrays, missing-value policy, confidence/provenance toggles). Read-only. |
| **Schema Validator** | Validate projected output against a schema derived from the same config. |

---

## Component diagram

```mermaid
flowchart TB
    subgraph Composition Root
        Builder[PipelineBuilder] --> Pipeline
    end
    subgraph Ingestion
        Detector[SourceDetector]
        CSV[CSVExtractor]
        Resume[ResumeExtractor]
    end
    subgraph Transform
        Mapper[CanonicalMapper]
        Norm[NormalizationEngine]
        Registry[NormalizerRegistry]
    end
    subgraph Resolve & Merge
        Resolver[DictionaryEntityResolver]
        Matchers[Email / Phone / NameCompany matchers]
        Merge[MergeEngine]
        Policies[Merge Policies]
    end
    subgraph Enrich
        Conf[ConfidenceEngine]
        Prov[ProvenanceEngine]
    end
    subgraph Output
        Proj[ProjectionEngine]
        Valid[SchemaValidator]
    end
    Pipeline --> Detector --> CSV & Resume --> Mapper --> Norm --> Resolver --> Merge --> Conf & Prov --> Proj --> Valid
    Norm -.uses.-> Registry
    Resolver -.uses.-> Matchers
    Merge -.uses.-> Policies
```

---

## Complete data flow

One record from each source, followed end-to-end (matches sample candidate
*Ada Lovelace*, who appears in a CSV row and a resume with deliberate
inconsistencies).

1. **Extract.** `CSVExtractor` emits a `RawRecord` keyed by CSV headers
   (`full_name`, `email`, `phone`, `skills` as a delimited string, ...);
   `ResumeExtractor` emits a `RawRecord` keyed by resume sections
   (`name`, `emails` list, `experience` list of dicts, ...).
2. **Map.** The Canonical Mapper renames fields to canonical paths and wraps each
   value as a source-tagged `FieldValue` (`email`,`email_alt` -> `emails`;
   `current_title` -> `headline`; `country` -> `location.country_iso2`), without
   cleaning values.
3. **Normalize.** Emails are lowercased, phones become E.164 (`(415) 555-0101` ->
   `+14155550101`), skills are canonicalized (`JS` -> `JavaScript`) and
   de-duplicated, countries become ISO alpha-2 (`USA` -> `US`), experience dates
   become `YYYY-MM`/`YYYY`. Unnormalizable values are dropped.
4. **Resolve.** Both records share the normalized email, so they cluster into one
   `CandidateCluster` with link evidence recording the shared email.
5. **Merge.** Each field is resolved by its policy: `emails`/`phones`/`skills`
   union and de-duplicate; `headline` conflicts (`Senior Software Engineer` vs
   `Software Engineer`) and the structured CSV value wins with reason
   `STRUCTURED_PREFERRED`. An immutable `ResolutionTrace` records every decision.
6. **Confidence.** Each field is scored from source reliability plus an agreement
   bonus or minus a conflict penalty; the overall score aggregates them.
7. **Provenance.** Each merged field gets lineage entries (source, extraction
   method, normalization method, merge policy, merge reason, confidence).
8. **Project.** The configured fields are selected, renamed, and nested (e.g.
   `emails[0]` -> `primary_email`); confidence/provenance sections are attached if
   enabled; the missing-value policy is applied.
9. **Validate.** The projected document is validated against a schema built from
   the config, then written to JSON.

---

## Canonical model

`Candidate` (in `src/models/canonical.py`) is source-agnostic and config-blind:

- **Identity/contact:** `candidate_id`, `full_name`, `emails` (validated
  addresses), `phones` (validated E.164), `links`.
- **Profile:** `headline`, `years_experience`, `skills`, `location`
  (`raw`/`city`/`country_iso2`).
- **Structured history:** `experience[]` and `education[]` (organization, role,
  `start`/`end` as `YYYY-MM` or `YYYY`).
- **Enrichment side-tables:** `field_confidence`, `overall_confidence`, and
  `provenance` (keyed by field path).

Values are plain and validated (invalid emails or non-E.164 phones cannot enter
the model). Enrichment is stored beside the values, not wrapped around them.

---

## Entity resolution

Records are processed in sorted id order. For each record the resolver tries match
keys in precedence — **normalized email -> E.164 phone -> normalized
name+company** — against per-key lookup dictionaries. The first hit assigns the
record to that cluster; if nothing matches, a new cluster is created. All of the
record's keys are then registered (first-wins), so a later record sharing any key
joins the same cluster. Sorted processing and sorted key iteration make the
clusters and their ids independent of input order. Location is never a key.

---

## Merge workflow

The Merge Engine gathers every source's values per field and routes each field to
a policy:

- **Union** (`emails`, `phones`, `skills`, `links`) — de-duplicated, sorted union.
- **Single-value** (`full_name`, `headline`, `company`, `location.*`) — one winner;
  conflicts prefer the more reliable / structured source.
- **Highest-confidence** (`years_experience`) — the most confident source wins.
- **Experience-union** (`experience`, `education`) — union of entries,
  de-duplicated by organization + role.

Each policy returns a `FieldResolution` capturing the chosen value, all
contributions (with a `winner` flag), the policy name, the merge reason, and
agreement/conflict flags. The engine assembles the `Candidate` and emits an
immutable `ResolutionTrace`. It never computes confidence.

---

## Confidence workflow

The Confidence Engine reads the trace only. Per field:

```
base  = max source-reliability weight among winning contributions
score = base + AGREEMENT_BONUS   (if sources agreed)
             - CONFLICT_PENALTY  (if sources conflicted)
field_confidence = clamp(score, 0, 1)
```

Overall confidence is the mean of field scores minus a small penalty per missing
core identity field (`full_name`, `emails`, `phones`), clamped to `[0, 1]`. The
computation is fully deterministic.

---

## Provenance workflow

The Provenance Engine reads the trace only. For each field it emits one entry per
*winning* contribution, containing the source, extraction method (from a static
source-to-method map), normalization method (carried on the contribution), merge
policy, merge reason, and the field's confidence when available. Single-valued
conflicts attribute only the winning source; union fields attribute every
contributing source.

---

## Projection workflow

The Projection Engine is the only layer that reads output configuration and treats
the candidate as read-only (it works from a fresh snapshot). For each configured
field it resolves a source expression (`emails[0]`, `location.city`,
`experience[0].company`), writes it to the output path (supporting nested/renamed
output), and applies the missing-value policy (`null` / `omit` / `error`, with
`required` always erroring). Confidence and provenance are attached as optional
top-level sections mapped to the output field names, so toggling them never changes
the projected values.

---

## Sequence diagram (single run)

```mermaid
sequenceDiagram
    participant CLI as main.py
    participant B as PipelineBuilder
    participant P as Pipeline
    participant X as Extractors
    participant R as Resolver
    participant M as MergeEngine
    participant E as Confidence + Provenance
    participant O as Projection + Validator

    CLI->>B: load config, build()
    B-->>CLI: Pipeline
    CLI->>P: run(sources)
    P->>X: extract each source
    X-->>P: RawRecords
    P->>P: map + normalize
    P->>R: resolve(records)
    R-->>P: CandidateClusters
    loop per candidate
        P->>M: merge(cluster)
        M-->>P: Candidate + ResolutionTrace
        P->>E: score + attribute (read trace)
        E-->>P: confidence + provenance
        P->>O: project + validate
        O-->>P: validated document
    end
    P-->>CLI: documents
    CLI->>CLI: write JSON
```

---

## Repository structure

```mermaid
flowchart TB
    root[candidate-transformer]
    root --> main[main.py — CLI]
    root --> src[src/]
    root --> tests[tests/]
    root --> docs[docs/]
    root --> config[config/]
    root --> sample[sample_data/]
    src --> models[models/ — canonical model + contracts]
    src --> interfaces[interfaces/ — layer abstractions]
    src --> extractors[extractors/]
    src --> mappers[mappers/]
    src --> normalizers[normalizers/]
    src --> resolution[resolution/]
    src --> mergers[mergers/]
    src --> confidence[confidence/]
    src --> provenance[provenance/]
    src --> projection[projection/]
    src --> validators[validators/]
    src --> pipeline[pipeline/ — builder + orchestrator]
    src --> cfg[config/ + utils/]
```

See the repository `README.md` for installation, usage, and the directory listing.
