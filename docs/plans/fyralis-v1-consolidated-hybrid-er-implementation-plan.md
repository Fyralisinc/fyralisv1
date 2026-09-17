# Fyralis v1 consolidated hybrid entity-resolution implementation plan

## Status and objective

- Status: accepted implementation plan, started 2026-09-17.
- Parent implementation: M0-M12 in
  `docs/plans/fyralis-v1-zero-seed-entity-resolution-implementation-plan.md`.
- Architecture: `docs/architecture/fyralis-consolidated-er-flow.drawio`.
- Objective: replace the active human-review branch with a two-state
  `resolved | ambiguous` flow, add deterministic lexical/fuzzy/embedding candidate evidence,
  persist isolated LLM ambiguity decisions, and permit the two automatic provisional-promotion
  paths selected by the user.
- Evaluation boundary: this change adds executable component and integration proof, but no new
  benchmark corpus, live-model quality claim, deployment or production activation.

## Non-negotiable boundaries

1. Canonical Evidence is persisted before extraction or resolution.
2. Native source identifiers outrank every lexical, fuzzy, embedding or LLM signal.
3. Authoritative conflicts are vetoes, never negative weights.
4. Lexical, fuzzy and embedding techniques produce candidate evidence; none writes an Object.
5. Each LLM request contains exactly one ambiguous mention and its bounded local candidates.
   Batching controls scheduling only; unrelated cases never share prompt context.
6. Every LLM output passes deterministic schema, access, span, candidate-membership, kind,
   conflict, cutoff and expected-predecessor checks before any effect.
7. Active resolution exposes only `RESOLVED` and `AMBIGUOUS`. Detailed reason/effect codes remain
   internal and historical records remain readable.
8. A provisional identity remains outside canonical consumers until promotion.
9. Promotion has exactly two automatic paths:
   - path 1: one verified, profile-authorized native identifier with no conflict;
   - path 2: qualified independent Evidence with stable kind, required source-item/source diversity
     and no conflict.
10. `ObjectRegistry` remains the sole canonical Object and binding writer.
11. Unchanged ambiguous context is not repeatedly sent to the LLM; new Evidence or a versioned
    policy/model change is required.
12. No database transaction spans extraction, embedding transport or an LLM call.

## Human-sized implementation chunks

### C1 — Architecture and replacement contract

Deliver:

- consolidated and detailed Draw.io diagrams;
- this implementation plan;
- explicit lifecycle and cleanup ownership;
- a material decision record.

Commit: `Document consolidated hybrid ER implementation`.

### C2 — Deterministic candidate ensemble

Status: completed 2026-09-17 in the second implementation commit.

Deliver:

- typed lexical and bounded fuzzy generators using standard-library deterministic algorithms;
- an injected provider-neutral embedding transport;
- bounded mention-context and Evidence-backed identity-profile construction;
- exact cosine re-scoring and stable top-K union with existing exact/provisional candidates;
- generator/model/input digests and raw similarity provenance;
- pure tests for order stability, homonyms, short-token restraint, authoritative precedence and
  embedding-only recall.

No candidate score gains canonical authority. The first executable core scores the existing frozen
Object identity snapshot in-process. A separately persisted vector projection is deliberately not
added until a demonstrated scale requirement justifies a second ER index lifecycle.

Closeout: candidate generator v3 now adds typed token-Jaccard, bounded SequenceMatcher fuzzy
similarity and optional pinned embedding evidence. The service builds one bounded mention-context
query plus Evidence-backed Object profiles from the frozen Registry/binding snapshot, validates
vector count/dimensions/finiteness, recomputes exact cosine similarity and records the
model/digest/dimensions in generator/configuration provenance. Exact identifiers and hard conflicts
are unchanged; no migration, Object command or canonical effect was added.

Commit: `Add deterministic fuzzy and embedding candidates`.

### C3 — Durable ambiguity and isolated LLM adjudication

Status: completed 2026-09-17 in the third implementation commit.

Deliver:

- `ResolutionState = resolved | ambiguous` and stable ambiguity reason contracts;
- one durable ambiguity case per mention/candidate snapshot;
- count-or-age dispatch eligibility;
- a single-case LLM adjudicator port and strict typed categories:
  `existing_object | same_provisional | new_identity | ambiguous | conflict`;
- immutable attempt/output receipts;
- a deterministic post-LLM validator;
- replay, unchanged-context suppression, access and case-isolation tests.

The dispatcher may release several calls in one run, but invokes the adjudicator once per case.

Closeout: ambiguity cases now freeze one mention, candidate/shadow chain, bounded local context,
opaque candidate references and access provenance. Count-or-age eligibility releases independent
single-case calls through an injected adjudicator; attempts are immutable per
case/context/model digest, and an unchanged context is not selected again for that model. Typed
model categories remain nonauthoritative until the deterministic gate rechecks candidate
membership, kind, authority, complete search and hard-conflict vetoes. Provider failures and
invalid outputs fail closed to `AMBIGUOUS`. The PostgreSQL proof is collected but skips in this
shell because local PostgreSQL is unavailable; migration replay and durable replay tests remain in
the suite for a database-enabled environment.

Commit: `Add isolated LLM ambiguity adjudication`.

### C4 — Runtime cutover and automatic promotion

Status: completed 2026-09-17 in the fourth implementation commit.

Deliver:

- active runtime maps every observation to only `RESOLVED` or `AMBIGUOUS`;
- deterministic success and valid LLM outcomes share one resolved-effect router;
- existing Object selection binds through `ObjectRegistry`;
- same/new provisional outcomes observe or form contained identities;
- ambiguous outcomes enqueue cases and never open human review;
- promotion path 2 admits qualified independent Evidence as well as path 1 verified native identity;
- active composition no longer constructs, exposes or recovers `ReviewService`;
- historical review contracts, tables, rows and readers remain preserved for audit;
- PostgreSQL replay, crash-gap, access, promotion and no-review-production tests.

Commit: `Cut ER runtime to two-state automatic resolution`.

Closeout: active composition now owns durable ambiguity cases/effects and optionally injects one
provider-neutral adjudicator. It no longer constructs or exposes `ReviewService`, and runtime
recovery routes completed validated attempts instead of recovering human decisions. Existing
Object selections receive their own LLM-adjudicated ObjectRegistry binding basis and immutable
case/attempt provenance; same/new identity selections stay inside provisional services. Every
runtime outcome now carries `resolved | ambiguous`, while historical detailed dispositions and
review readers remain loadable. Provisional promotion policy v2 keeps the single verified native
identifier path and adds a conservative second path requiring at least three independent source
items across at least two source instances with stable kind and no conflicting native identity.
PostgreSQL proves migration replay, isolated LLM-to-Object effect/replay, zero active review rows,
the independent-Evidence threshold, and the preserved native path.

### C5 — Integration, cleanup and closeout

Status: completed 2026-09-17 in the fifth implementation commit.

Deliver:

- global producer/consumer audit for review and superseded runtime dispositions;
- migration replay and public-contract updates;
- focused ER/Object/app/workflow tests, Ruff and strict mypy;
- current-position, journey, decision, learning and TODO updates where materially required;
- exact inventory of active removal versus historical compatibility retention.

Commit: `Close consolidated hybrid ER integration`.

Closeout inventory:

- Added: three forward-only migrations, public two-state/ambiguity contracts, isolated adjudicator
  and embedding ports, deterministic effect recovery, LLM binding provenance and promotion policy
  v2.
- Modified: candidate generation, runtime composition/orchestration/telemetry, provisional
  promotion evaluation, Object binding validation, tests, public snapshot and learning records.
- Superseded/retired from active paths: candidate-v2 as the default generator, review-case creation,
  pending-review recovery, `REVIEW_PENDING` production and active promotion access to `ReviewStore`.
- Preserved for compatibility: every historical migration and row; `ReviewService`, review
  contracts/store readers, reviewed binding provenance and legacy detailed runtime dispositions.
- Deleted: no historical evidence. `EntityResolutionApplication.review` and active review wiring
  were removed; no temporary dual-read/write or feature flag remains.
- Deferred: live embedding/model selection and quality/cost qualification, deployment and production
  traffic. Existing TODO-20260809-012 remains their gate.

## Significant-change lifecycle

### Added

- lexical/fuzzy/embedding candidate evidence and provider-neutral embedding port;
- two-state active resolution contract;
- durable ambiguity, LLM attempt and validated decision records;
- isolated LLM dispatcher/adjudicator port;
- automatic independent-Evidence promotion authorization.

### Modified

- candidate generation, scoring and provenance;
- ER runtime orchestration, telemetry and composition;
- provisional formation/observation/promotion routing;
- Object binding provenance only where a validated LLM selection reaches an existing Object;
- migrations, public contracts, tests and architecture documentation.

### Superseded in active runtime

- `REVIEW_PENDING` as an active runtime outcome;
- automatic creation and recovery of review cases;
- reviewer-owned promotion as a current resolution dependency;
- exact/initials-only candidate generation as the complete deterministic candidate ensemble.

### Retired from composition

- `ReviewService` construction and exposure in `EntityResolutionApplication`;
- pending-review recovery during Evidence processing.

### Deleted

- No historical migration, review row, receipt, binding provenance or compatibility reader.
- Review implementation code is deleted only if the final producer/consumer audit proves it has no
  historical read/replay responsibility. Otherwise it remains uncomposed and explicitly legacy.

### Deliberately preserved

- external `EvidenceCandidate`, canonical Evidence and source-profile contracts;
- all M0-M12 migrations, frozen artifacts, receipts and binding history;
- exact identifier precedence, kind/access/temporal gates and expected-predecessor safety;
- provisional containment and append-only resolution history;
- `ObjectRegistry` as sole canonical writer;
- CompanyYear compatibility path under TODO-20260903-069;
- production inactivity.

## Completion gate

The work is complete only when:

- each chunk is committed independently;
- active composition has no human-review producer or recovery path;
- the deterministic ensemble includes exact, lexical, fuzzy and embedding evidence;
- ambiguous cases are durable, isolated and LLM outputs are deterministically validated;
- both promotion paths pass focused PostgreSQL proof;
- historical review data remains readable;
- focused tests, migration replay, Ruff and strict mypy pass;
- unrelated user changes remain unmodified; and
- the completed branch is pushed and a pull request is opened.

## 2026-09-17 post-simulation amendment — Cross-app bridges and generic projects

The first persisted company simulation exposed two concrete gaps. App-local Slack and GitHub IDs
for one person remained separate because no authoritative cross-source identifier existed, and the
LLM could classify a stable generic project as `new_identity` while deterministic provisional
policy still rejected that Object kind.

The smallest replacement lifecycle is:

- add versioned Slack, Jira and GitHub profiles that accept connector-verified `verified_email` or
  `verified_project_id` annotations and normalize them into a tenant-scoped source reference;
- prefer that trusted reference over an overlapping app-local observation, while preserving every
  earlier profile version and persisted extraction receipt;
- allow an unmapped connector-verified tenant reference to form/promote its own identity even when
  lexical similarity finds an existing Object; never attach that reference through similarity;
- add generic-project formation/promotion policy v3 for documents and generic project mentions in
  Slack, retaining the same three-source-item/two-source-instance gate;
- add a Codex-login-authenticated adjudicator, locked to `gpt-5.6-luna`, using one isolated case and
  strict structured output per invocation without an API key;
- supersede the scenario-v1 expectation that repeated stable project names are unrelated with a
  separately frozen scenario-v2 oracle; preserve v1 byte-for-byte;
- leave schemas, migrations, canonical Object authority, historical review data and production
  activation unchanged. No compatibility dual write or cleanup flag is introduced.

Focused extraction/runtime proof must show one verified email resolving across Slack and GitHub,
and one repeated project promoting only after the independent-Evidence threshold. Scenario v2 must
retain perfect safety and clustering metrics before a paid live-model run is authorized.
