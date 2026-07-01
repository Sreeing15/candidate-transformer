# Design Decisions

This document records the load-bearing engineering decisions in the project. Each
entry states the decision, the alternatives considered, why the approach was
selected, and the trade-offs accepted.

---

## 1. Layered architecture with constructor dependency injection

**Decision.** Structure the system as a linear sequence of single-responsibility
layers behind interfaces (`src/interfaces/`), wired together by one composition
root (`PipelineBuilder`). Every collaborator is passed in through a constructor;
no layer constructs its own dependencies, and there is no global mutable state
(per-run state lives in a `RunContext`).

**Alternatives considered.** Internal instantiation (each layer `new`s its
collaborators); a service locator / singletons.

**Why selected.** Internal instantiation hard-wires implementations and forces
monkeypatching in tests; a service locator hides dependencies and reintroduces
global state. Constructor injection makes every dependency explicit in one file,
swappable, and trivially mockable, and keeps the pipeline free of shared state so
batch work is safely parallelizable later.

**Trade-offs.** Slightly more upfront wiring code and interface boilerplate, in
exchange for testability and a pipeline that reads like the architecture diagram.

---

## 2. Clean canonical model with enrichment side-tables

**Decision.** The canonical `Candidate` holds plain, typed values. Confidence and
provenance live in three side-tables keyed by field path (`field_confidence`,
`overall_confidence`, `provenance`) rather than being attached to each value.

**Alternatives considered.** Wrapping every field as
`Field[T] = {value, confidence, provenance}`.

**Why selected.** Per-field wrappers pollute every read site
(`candidate.full_name.value`), complicate serialization, and make "disable
confidence/provenance" awkward because the wrapper is always present. Side-tables
keep values clean and make toggling enrichment a trivial projection-time choice.

**Trade-offs.** Enrichment is keyed by field path, so the side-table keys must stay
in sync with field names — enforced by keeping both derived from the same merge
trace.

---

## 3. Merge emits a ResolutionTrace; Confidence and Provenance are pure readers

**Decision.** The Merge Engine records every field decision (contributions, winner,
policy, reason) into an immutable `ResolutionTrace`. The Confidence and Provenance
engines read that trace and never touch source records or recompute merges. Merge
never computes confidence.

**Alternatives considered.** Have merge compute confidence and provenance inline
while picking winners, returning a fully-enriched candidate in one pass.

**Why selected.** The one-pass approach collapses three distinct responsibilities
into one function, making each independently untestable and the merge logic hard to
read. A trace that captures the *facts* of each decision lets scoring and lineage
be developed, tested, and changed in isolation.

**Trade-offs.** One extra in-memory structure per candidate (the trace); negligible
against the clarity and testability gained.

---

## 4. Dictionary-based entity resolution

**Decision.** Resolve records into candidates with a deterministic dictionary
resolver: for each record, look it up by normalized email, then E.164 phone, then
normalized name+company; if none matches, start a new candidate. All of a record's
keys are registered so a later record sharing any of them links in.

**Alternatives considered.**
- *Union-Find over a shared-key graph* (connected components).
- *Sequential bucketing* by one key at a time.
- *Fuzzy similarity clustering* (edit distance on names/emails).

**Why selected.** Union-Find is the right tool only when identity links form
transitive chains across *different* keys (A–B by email, B–C by phone, A and C
sharing nothing). That cannot arise here: each candidate is described by at most a
few records that share at least one strong key directly, and strong keys are unique
across candidates. When every cluster is small and internally shares a key, the
dictionary computes the same result as connected components with far less
machinery — matching the project's priorities of determinism and explainability.
Sequential bucketing breaks transitivity even in easy cases; fuzzy clustering adds
threshold tuning and non-determinism the pipeline deliberately avoids.

**Trade-offs.** With first-wins key registration, a transitive cross-key chain
could in principle land in separate clusters. This is documented and cannot occur
under the current strategy/data. The `BaseEntityResolver` interface is unchanged,
so a graph-based resolver can replace this one without touching the rest of the
pipeline if a future source mix makes such chains realistic.

---

## 5. Match-key precedence: email -> phone -> name+company (location excluded)

**Decision.** Use normalized email as the strongest identity key, E.164 phone next,
and normalized name+company as a weak fallback used only when both are present.
Location is never a match key.

**Alternatives considered.** Including location or job title as a key; treating all
keys as equal.

**Why selected.** Email and phone are near-unique identity signals; name+company is
weaker and reserved for records lacking both. Location is low-cardinality and
shared by unrelated people, so it would cause false merges. Precedence makes the
strongest available evidence decide the link.

**Trade-offs.** Two different people with the same name at the same company would be
merged via the fallback key. This is the weakest key by design and is documented;
strong keys dominate whenever present.

---

## 6. Normalizers return null rather than guessing; extractors never raise

**Decision.** A normalizer that cannot produce a confident result returns null
(the value is dropped) instead of emitting a best guess. Extractors never raise on
malformed input; they record a warning and return best-effort records.

**Alternatives considered.** Best-effort coercion (e.g. assume a default region for
ambiguous phones); failing the run on the first bad record.

**Why selected.** Guessed values silently corrupt downstream confidence and output;
a null is honest and auditable. Non-raising extractors let one malformed row or
corrupt PDF degrade gracefully instead of aborting a batch.

**Trade-offs.** Some recoverable values are dropped conservatively (e.g. a phone
with no inferable region). Preferred over fabricating data.

---

## 7. Configuration-driven projection

**Decision.** The output shape is defined by declarative configuration (field
selection, renaming, nesting, array extraction, missing-value policy, confidence/
provenance toggles). The Projection Engine is the only layer that reads config, and
it treats the candidate as read-only.

**Alternatives considered.** A hardcoded `to_output()` method on the candidate.

**Why selected.** Hardcoding couples the canonical model to a single output
contract and forces a code change for every new consumer or field rename. A
declarative config lets one canonical model serve many output shapes and keeps the
model config-blind.

**Trade-offs.** A small path-expression and projection layer to build and test,
in exchange for output flexibility with zero model changes.

---

## 8. Output schema validated by a Pydantic model built from the config

**Decision.** Validate projected output against a Pydantic model generated
dynamically from the same projection field specs that produced it, enforcing types,
required fields, arrays, nested objects, and email/phone formats.

**Alternatives considered.** A separate hand-written schema; no output validation.

**Why selected.** Deriving the schema from the projection config gives one source
of truth — the validator cannot drift from the projection contract. Skipping
validation would let malformed output escape silently.

**Trade-offs.** Format specifics (email/phone) are inferred from a field's
canonical source rather than declared explicitly in config; documented and
sufficient for the supported fields.

---

## 9. Focused third-party dependencies over hand-rolled parsing

**Decision.** Use `pydantic` for all validation, `phonenumbers` for phone parsing,
`pycountry` for country codes, `python-dateutil` for partial dates, and a single
PDF engine (`PyMuPDF`) for text extraction.

**Alternatives considered.** Hand-rolled phone/date/country parsing; multiple PDF
libraries with fallback.

**Why selected.** Phone, date, and country handling are deceptively complex and
error-prone to hand-roll; these libraries are authoritative, offline, and
deterministic. A single PDF engine keeps extraction behavior reproducible.

**Trade-offs.** A handful of well-scoped dependencies instead of zero, each chosen
to remove a class of correctness bugs. Rationale is recorded inline in
`requirements.txt`.
