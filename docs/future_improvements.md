# Future Improvements

This document separates deliberate scope decisions from potential future work, so a
reviewer can tell what was intentionally left out from what is simply not built yet.

## Intentional scope decisions (not missing functionality)

These were consciously excluded to keep the implementation focused, offline, and
deterministic. Each is supported by the architecture and requires no redesign.

- **Two sources only (Recruiter CSV, Resume PDF).** Additional sources are added by
  implementing one `BaseExtractor` plus a small field mapping and registering it —
  no pipeline change.
- **Exact-key entity resolution.** Deterministic and explainable by design; fuzzy
  matching was deliberately deferred (see below).
- **In-process, single-run execution.** Batch processing is stateless per candidate;
  parallelism and streaming are optimizations, not prerequisites.
- **No network calls, no LLMs, no randomness.** Every stage is reproducible.

## Near-term: additional sources

Each new source is one extractor and one mapping table; the canonical model,
resolver, merge, confidence, provenance, projection, and validation layers are
unchanged.

- **Recruiter Notes (free text).** Extract entities from unstructured notes; map to
  canonical fields with an appropriately low source-reliability weight.
- **ATS JSON.** A structured, high-reliability source; a thin extractor over a known
  JSON schema.
- **GitHub (public REST API).** Enrich with public profile, primary email, and
  language/skill signals. Requires opting into network access.
- **LinkedIn.** Profile-derived roles, skills, and education, subject to access and
  terms-of-use constraints.

## Long-term: capability enhancements

- **Fuzzy entity resolution.** Add similarity matchers (name edit distance,
  email-typo distance) behind the existing `BaseMatcher` interface. If cross-key
  transitive chains become possible, swap the dictionary resolver for a
  connected-components (Union-Find) resolver — the `BaseEntityResolver` interface is
  unchanged, so nothing else moves.
- **ML-assisted confidence.** Replace the additive confidence formula with a learned
  model over the same `ResolutionTrace` features (agreement, conflict, source mix).
  The Confidence Engine boundary already isolates this change.
- **Streaming ingestion.** Process records as they arrive rather than in a batch,
  emitting/updating candidates incrementally.
- **Parallel batch processing.** Per-candidate work is independent and holds no
  shared state, so clusters can be merged/scored/projected in parallel across
  workers.
- **Incremental updates.** Persist resolved candidates and update them when new
  records arrive, rather than recomputing the full batch.
- **Richer experience reconciliation.** Match roles across sources by organization
  and overlapping dates instead of the current organization + role de-duplication.
