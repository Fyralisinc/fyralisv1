# Fyralis v1 zero-seed entity-resolution implementation plan

## Status and purpose

- Status: M0-M12 implementation and provider-free scenario qualification completed on 2026-09-06.
  Production traffic remains separately unauthorized, and the CompanyYear compatibility path is
  preserved because its equivalence gate did not pass.
- Parent design: `docs/plans/fyralis-v1-entity-resolution-evolution-plan.md`.
- Objective: implement the accepted ER1-ER7 design so Fyralis can start with no canonical Objects
  or pre-existing source-ID-to-Object mappings, form contained provisional identities from
  canonical Evidence and promote only qualified identities through the existing `ObjectRegistry`.
- Activation boundary: milestone completion does not authorize production traffic. Contextual
  linking, automatic provisional formation and source/type policies remain inactive until their
  named gates pass.

The implementation is sequential. A later component may be exercised as a pure provider-free
reference model, but it may not enter the active runtime or gain canonical authority before every
preceding gate passes.

## 1. Frozen M0 contracts

### 1.1 Ingestion boundary

The external ingestion system supplies the current `EvidenceCandidate` contract unchanged. Fyralis
does not require raw provider payload ownership, but identity-bearing information is usable only
when it survives normalization in one of the existing fields:

- canonical `content`;
- `author_locator`;
- `source_locator`; or
- versioned, source-profile-defined `attributes`.

Every source instance must have a registered `SourceDescriptor` before append. Fyralis appends the
candidate first and performs ER against the returned canonical `Evidence`, never against an
uncommitted candidate. Mention coordinates are relative to the exact persisted Evidence content.

Derived mentions, candidates, scores, decisions and provisional identities do not become
`EvidenceCandidate.attributes`. Those attributes contribute to the immutable Evidence payload
digest, so derived ER output belongs in separately versioned, Evidence-anchored records.

### 1.2 Source identity profile

M2 introduces a versioned `SourceIdentityProfile` selected by source type and profile version. A
profile declares only trusted interpretation rules:

```text
profile identity and version
source type
supported native token and attribute forms
identity-bearing namespaces
namespace-to-allowed-Object-kind mapping
parser identity and version
whether one verified identifier may qualify promotion
normalization assumptions needed to validate canonical offsets
```

The profile does not contain Object IDs, customer-specific seed mappings, candidate thresholds or
benchmark gold. An unrecognized attribute or token is ordinary Evidence text/metadata and grants no
identity authority.

Initial benchmark profiles cover Slack-style user identity, Jira-style project identity and
GitHub-style user/repository identity. These are provider-free profile fixtures, not connector or
production activation claims. All current `ObjectKind` values remain representable, while initial
automatic policy qualification is restricted to `PERSON`, `PROJECT` and `SYSTEM`.

### 1.3 Zero-seed authority

An empty Object Registry is a supported starting state. The frozen authority rules are:

1. Mention extraction requires no canonical Object.
2. An unknown mention first produces an unresolved canonical binding outcome or a noncanonical
   resolution case; it never creates an Object through the existing exact binder.
3. A valid unknown mention may form a provisional identity only after the ER1-ER5 gates authorize
   Stage 6 and the selected source/type policy permits it.
4. A plain name may support a provisional identity but may not alone authorize automatic
   promotion.
5. One verified provider-native identifier may authorize promotion only when its frozen source
   profile declares the namespace identity-bearing for the proposed Object kind.
6. Otherwise promotion requires reviewed approval or a qualified rule over independent Evidence.
7. Duplicate delivery and repeated revisions of the same source observation do not count as
   independent promotion support.
8. Conflicting authoritative identifiers block automatic linking, consolidation and promotion.
9. Same-name provisional identities do not consolidate merely because their normalized names
   match.
10. Every promotion calls deterministic `ObjectRegistry.register`, records the
    provisional-to-canonical result and corrects eligible bindings through their exact current
    predecessor.

Unresolved and review outcomes are successful conservative behavior. A fully functional ER system
does not imply that every mention resolves automatically.

### 1.4 Provisional containment

Before promotion, a provisional identity has no `ObjectId` or Object `RunHandle` and is forbidden
from:

- `EvidenceObjectBinding.object_ids` and resolved Object-to-Evidence postings;
- ordinary Retrieval exposure and generated-language grounding;
- Object-local State ownership or participation;
- legacy Proposition association;
- question-answer authority;
- Investigation Object routing; and
- Scientific Learning episode identity.

The no-leakage checks are required at the database, public-contract, Retrieval, State, Memory,
answering, Investigation, Learning, export and snapshot boundaries.

### 1.5 Processing order and recovery

The target runtime order for a newly inserted semantic-route Evidence item is:

```text
Evidence append
  -> durable ER processing
  -> exact/review/unresolved/provisional terminal outcome
  -> semantic assimilation
```

Later binding correction, contextual link, provisional promotion or identity lifecycle change
enters the existing reconciliation path. No database transaction spans extraction, candidate
generation, review, model inference or semantic execution. ER work uses stable command IDs,
canonical request digests, leased ownership and replayable terminal receipts following existing
Fyralis workflow patterns.

The active runtime is not reordered in M0. Provider-free milestone harnesses may orchestrate the
target order explicitly until M12 changes composition and proves recovery.

### 1.6 Detector, scorer and review boundaries

- Deterministic native parsing is the Stage 2 control.
- Generic extraction is English-first and lives behind an application-selected capability. Model
  confidence is mention evidence, not identity authority.
- Any GLiNER, lexical-distance, trigram, embedding or reranker implementation begins in benchmark
  or shadow mode and is admitted only after a measured incremental result.
- Contextual scoring emits features and an estimate; a separate versioned policy decides review,
  unresolved or eligible automatic link.
- Review is initially a typed command surface plus CLI. A web UI is not required to prove the
  canonical review lifecycle.
- Contextual activation is scoped by exact source profile and Object kind. Exact-only behavior is
  the rollback path.

No external model or matching dependency is added by M0.

## 2. Required milestones and gates

### M1 — Frozen benchmark and current baseline (ER1)

Add an adjudicated empty/incomplete-registry corpus, manifest, deterministic scorer, current exact
resolver control, access and order permutations and deliberately injected failure controls. It must
separate extraction, candidate, scorer and policy failures and pass the non-negotiable ER1 safety
invariants with zero runtime or schema change.

Status: complete on 2026-09-03. `benchmarks/entity_resolution_v1` freezes 28 exact
`EvidenceCandidate` cases, source/Object-kind thresholds, safety limits, an adjudicated control and
the digest of today's exact baseline. The open-world current control accepts only the stripped
runtime projection. Eight focused tests prove manifest integrity, the perfect control, deterministic
baseline, gold isolation and injected false-link/merge, missed-mention, stale-correction, access,
provisional-leak and order-dependence failures. No runtime or canonical contract changed.

### M2 — ER foundation contracts and persistence

Add the smallest `fyralis.entity_resolution` contract surface, source identity profiles, immutable
mention observations, extraction receipts and access-safe PostgreSQL persistence. Add no candidate,
contextual or provisional tables before their owning milestone.

Status: complete on 2026-09-03. The new component stores immutable, Evidence-anchored extraction
receipts and source-native or generic mention observations, including durable no-mention outcomes.
Its mapping-free Slack, Jira, GitHub and generic-document profiles are versioned and snapshotted in
each receipt. Writes require visible canonical Evidence, exact Evidence-relative spans and a profile
matching the retained source descriptor; reads reapply current Evidence access. No extractor,
candidate, binding, Object creation, provisional identity, runtime sequencing or activation was
added.

### M3 — Source-aware and generic mention extraction (ER2)

Implement deterministic native parsers, one replaceable generic extractor, exact Evidence-relative
offset validation, overlap reconciliation, type uncertainty, restricted-Evidence filtering and
versioned replay. ER2 passes only when false extraction and no-mention cases remain durable
no-binding outcomes.

Status: complete on 2026-09-03 against the versioned `entity_resolution_v2` extraction corpus. The
mapping-free control deterministically parses Slack/Jira tokens and normalized GitHub/Jira span
annotations, runs a replaceable English generic extractor, preserves type uncertainty and applies
native-first overlap reconciliation. Canonical Evidence is re-read under the request Principal;
native claims are re-derived before persistence; rejected annotations and overlap decisions are
durable bounded diagnostics. Every ER2 extraction and safety metric passes at 1,000,000 ppm with no
canonical link, Object, provisional identity or runtime activation. Later resolution metrics remain
intentionally failing.

### M4 — Explainable exact binding (ER3)

Record exact resolution basis, matched source reference or alias, mention observation, extractor
and normalizer versions, configuration digest, candidate-set digest where applicable and stable
reason codes. Verify that a source reference belongs to the same visible Evidence span. Preserve
historical bindings as readable legacy rows and retain current expected-predecessor correction.

Status: complete on 2026-09-03. `ExactBindingService` accepts only a visible persisted mention
observation and invokes the unchanged exact Object Registry resolution mechanism. New ER decisions
record source-reference, canonical-name, approved-alias, mixed or no-match basis; exact matched IDs;
observation/extraction/profile provenance; version/configuration/candidate-set digests; and stable
reason codes. Historical and current direct-runtime rows remain readable as
`legacy_exact_unknown_basis`. Same-policy replay is unchanged; a changed policy requires a new
resolver version and exact predecessor. No fuzzy/contextual path can resolve through M4.

### M5 — Bounded candidate generation

Implement exact identifier/name/alias generators, trusted type filters, conservative normalized
lexical generators, stable bounded union, hard conflicts, feature provenance and frozen candidate
snapshots. Optional trigram, edit-distance or semantic features require benchmark ablation and stay
nonauthoritative.

Status: complete on 2026-09-03. `CandidateGenerationService` accepts only a visible persisted
mention observation, reads a repeatable version-fenced identity snapshot through the public Object
Registry boundary and stores one immutable candidate set. Exact source references rank first;
exact canonical names and approved aliases retain ambiguity; conservative initials/initial-surname
matching is type constrained; representative Objects are deduplicated; every retained candidate
records generator features and passed hard filters. Native identifier/type disagreements produce
hard conflicts, while a native identifier agreeing with one same-surface Object suppresses weaker
same-surface alternatives. Work and output are bounded by explicit Object/identity scan and top-K
limits. Candidate persistence, loss or failure cannot write or change a binding or Object.

The provider-free candidate control passes the frozen ER4 candidate gate at 1,000,000 ppm for exact
candidate correctness, top-five recall, identifier-conflict detection, extraction, replay, order
and access, with every safety count zero and no authorized Object link. Benchmark interval metadata
is filtered at the Evidence event time; the current Object Registry snapshot exposes today's
append-only identity rows, while durable runtime alias/source-reference intervals remain owned by
M11. No trigram, edit-distance, embedding, model, scorer, review or runtime-activation path is added.

### M6 — Review and correction bridge (ER4)

Persist resolution cases and append-only review decisions. Support selection, Object search,
unresolved, extraction rejection and alias/provisional recommendations. Approved selection invokes
the public expected-predecessor Object binding command; the review store never edits canonical
Object or binding rows directly.

Status: complete on 2026-09-03. `ReviewService` opens one immutable Evidence-visible case over a
frozen candidate set and records one append-only reviewer decision before any canonical side effect.
Candidate selection, bounded typed search/selection of another existing Object, unresolved and
extraction-rejection outcomes, alias approval/rejection and provisional recommendation are typed
dispositions. Selection invokes only `ObjectRegistry.bind` with the exact predecessor captured when
the case opened and stores candidate-set/case/decision provenance on the new reviewed binding. Alias
approval invokes only the public Object alias command; every other disposition records an explicit
no-canonical-effect receipt. Stable Object command identities let replay finish a missing effect
without duplicating identity state. A stale predecessor records reviewer intent but cannot overwrite
the newer binding.

The provider-free review-assistance control uses only the gold-free runtime projection, qualified
extraction/candidate core and conservative routing rules. It passes the full frozen ER4 gate at
1,000,000 ppm for review/reject/provisional recommendation, exact binding, correction, downstream
authority, replay, order and access as well as every earlier extraction/candidate metric; all safety
counts remain zero. It forms no provisional identity and does not activate contextual or runtime
resolution.

### M7 — Contextual scorer in shadow mode

Build versioned interpretable pair features, offline calibration, source/type policies and shadow
receipts. Compare exact-only, candidate-only and contextual outcomes without changing canonical
bindings.

Status: complete on 2026-09-03 as a structural/provider-free shadow implementation, not ER5
qualification. `ContextualShadowService` scores every frozen candidate with integer contributions
for generator strength/agreement, normalized canonical-token coverage, native extraction, type
specificity and hard conflicts. A deterministic pool-adjacent-violators fit turns frozen offline
score buckets into monotonic empirical probability bands. A separate stable policy supplies exact
source-profile/Object-kind link, margin and review thresholds for `PERSON`, `PROJECT` and `SYSTEM`.

Each immutable receipt compares exact-only, candidate-only and contextual-policy decisions and pins
the candidate-set, scorer configuration, calibration and policy digests. A contextual result is
named only `contextual_link_recommended`; neither scoring nor persistence exposes an Object command.
Hard conflicts reject the candidate/contextual lanes while preserving the exact-control comparison;
missing policies, ambiguity and truncated search fail to review/unresolved. Exact ambiguity beyond
top-K is now an explicit candidate-set conflict rather than a false unique match.

The frozen `entity_resolution_contextual_v1` asset contains 280 synthetic aggregate calibration
observations and exact shadow-policy bytes. It qualifies deterministic fitting, digests and shadow
mechanics only; it is deliberately not production data or an ER5 precision/calibration claim. M8
must add the separately adjudicated positive/homonym/conflict/no-match pair gate before any
recommendation can become canonical.

### M8 — Qualified contextual linking (ER5)

Add trusted commit checks for Evidence visibility, mention coordinates, frozen registry/binding
selection, candidate membership, hard conflicts and exact policy/model digests. Activation and
rollback are per source profile and Object kind. ER5 requires reviewed precision, false-link,
calibration, review-rate and order-stability gates.

Status: complete on 2026-09-03 for the provider-free `generic-document` / `person` scope. Scorer v2
adds bounded prior-binding context obtained through a public, Evidence-access-filtered Object
snapshot. Context overlap excludes the mention surface; support is counted once per immutable
source-item root, so repeated revisions cannot manufacture independence. The qualified policy
requires two visible independent Evidence roots, at least 500,000 ppm overlap, 990,000 ppm
calibrated probability and the existing 200,000 ppm winner margin.

`QualifiedContextualLinkService` admits only an immutable `contextual_link_recommended` receipt
whose selected Object belongs to the same complete candidate snapshot and whose scorer,
calibration and policy bytes exactly match the source/kind activation rule. It rechecks current and
supporting Evidence access, canonical mention coordinates, score/candidate membership, conflicts
and independent source roots. `ObjectRegistry.bind` then atomically compares the frozen global
Registry and binding cutoffs plus the exact current predecessor before appending the canonical
`qualified_contextual` binding. The binding retains the shadow, candidate, scorer, calibration,
policy and ER5 qualification digests. Removing the activation rule rejects new contextual commits;
the exact binder remains unchanged.

The separately frozen `entity_resolution_contextual_v2` corpus is gold-blind at runtime and held
out from calibration fitting. Its 13 adjudicated positive, insufficient-support, no-context,
homonym, wrong-candidate, conflict, no-match, access and order cases pass at 1,000,000 ppm reviewed
link precision, zero false links, 10,000 ppm calibration error, 384,615 ppm review rate and
1,000,000 ppm decision/order/access correctness. This provider-free gate does not wire production
traffic or authorize additional source/type pairs. M9 provisional identity formation is next.

### M9 — Provisional identity formation

Add deterministic provisional identity, eligibility, observation, rejection and expiration
lifecycle; local provisional candidate lookup; duplicate suppression; and exhaustive containment
proof. Automatic creation remains inactive until ER1-ER5 pass.

Status: complete on 2026-09-03 for the qualified `generic-document` / `person` scope, with no active
runtime wiring. `ProvisionalIdentityService` accepts only one visible immutable extraction,
candidate and scorer-v2 shadow chain whose exact/candidate/contextual outcomes prove a credible
unknown mention: one constrained kind, generic extraction, a qualified person-name shape, no exact
selection, no contextual review/reject/link outcome, no hard conflict, no incomplete Object scan
and no candidate at 200,000 ppm or above. The policy pins the exact M8 scorer, calibration,
contextual policy and ER5 qualification digests.

Formation writes only the `entity_resolution` schema. The provisional ID is deterministic from
tenant, originating shadow decision and formation-policy digest. Origin and supporting observations
retain immutable Evidence/extraction lineage and a source-instance/source-item independence key;
replay and concurrent duplicate creation converge without granting canonical authority. Local
lookup is bounded, access-filtered and exact-name-only; same-name identities remain separate and
ambiguous. Rejection and expiration append terminal decisions, remove the identity from active
lookup and prevent the same shadow/policy from recreating it. M10 promotion/consolidation is next.

### M10 — Promotion and consolidation (ER6)

Add independent-Evidence evaluation, reviewed and qualified promotion, deterministic Object
registration, provisional consolidation, expected-predecessor binding correction, reconciliation
and crash recovery. Promotion must create exactly one canonical Object and no partial authority.

### M11 — Alias and identifier lifecycle (ER7)

Add proposed/approved/rejected/superseded assertions, evidence-backed source identifier state,
accepted temporal intervals, must-link/cannot-link inputs, canonical-name provenance and direct
dependency reconsideration without global clustering.

### M12 — Runtime integration, cutover and qualification

Wire the target Evidence-to-ER-to-semantics order, provider-free external-candidate ingestion,
restart/concurrency/revision/access/scale proof, portable export and database preservation. Replace
the active CompanyYear-specific mention discovery only after equivalence and full-system gates pass,
then remove the temporary dual path. Production activation remains separately authorized.

## 3. Significant-change lifecycle inventory

### Added over M1-M12

- a frozen ER benchmark and provider-free reference controls;
- `fyralis.entity_resolution` contracts and implementations;
- stage-owned forward-only migrations and ER command receipts;
- source identity profiles, mention observations, candidate/review/provisional/lifecycle records;
- ER workflow ownership and operational diagnostics; and
- versioned proof artifacts and documentation closeouts.

### Modified over M1-M12

- Object binding input and stored explanation at M4;
- application composition and Evidence-to-semantics sequencing at M12;
- binding consumers, snapshots, exports and public contract snapshots only when their owning
  milestone requires it; and
- CompanyYear ingestion at the final cutover.

### Superseded and retired

- CompanyYear `_mentions` and direct per-record binding orchestration are superseded only by the M12
  generic ER path.
- Any shadow contextual path is retired after activation or rejection; it does not remain as an
  unowned second resolver.
- Compatibility readers receive an owner, removal evidence and cleanup gate in the milestone that
  creates them.

### Deliberately preserved

- the current `EvidenceCandidate`, `Evidence`, Object and binding public meaning until explicitly
  versioned;
- `ObjectRegistry` as sole canonical identity writer;
- exact source-reference precedence and explicit ambiguity/unresolved behavior;
- all historical Objects, aliases, source references, bindings, merges, migrations, receipts,
  databases and failed proof artifacts;
- resolved-only temporal Object-to-Evidence postings;
- separate Object and binding clocks and current stale-selection checks;
- current State-first runtime and explicit legacy Proposition compatibility; and
- exact-only behavior as the contextual-policy rollback path.

### Outside M1-M12

- global relationship graph or graph database;
- periodic global clustering or transitive merge policy;
- reversible canonical Object split;
- autonomous detector/scorer/policy promotion;
- unrestricted multilingual policy activation; and
- production traffic.

## 4. Milestone closeout rule

Every milestone closes independently with:

- exact added, modified, superseded, retired, deleted and preserved inventory;
- affected runtime, contract, schema, migration, configuration, test, proof and documentation
  accounting;
- focused component and PostgreSQL gates proportional to the milestone;
- architecture, Ruff, strict mypy and public-contract checks when affected;
- broader regression proof before any active wiring change;
- a current-position update and dated `journey.md` entry;
- a decision record only when a material choice is resolved;
- a TODO update only when deferred work changes status; and
- narrow claims that distinguish provider-free mechanics, live quality, deployment and production.

M5 begins from the current repository bytes on branch `feature/zero-seed-entity-resolution` after
the M4 exact-binding closeout passes.

## 5. M1 closeout inventory

### Added

- `benchmarks/entity_resolution_v1/{README.md,cases.jsonl,policy.json,manifest.json}`;
- `src/fyralis/evaluation/entity_resolution_benchmark.py` as an evaluation-only loader, runtime
  projection, exact control, gold control, scorer and error taxonomy;
- `scripts/run_entity_resolution_benchmark.py`; and
- `tests/evaluation/test_entity_resolution_benchmark.py`.

### Modified

- this implementation plan, `docs/learnings/journey.md` and `docs/learnings/decisions.md` record the
  M1 state and threshold decision.
- Runtime paths, canonical/public contracts, schemas, migrations, configuration, dependencies,
  composition, selectors and production state are unchanged.

### Superseded, retired or deleted

- Nothing. The current exact resolver remains the active implementation; the M1 exact control is an
  evaluation snapshot, not a second runtime resolver.

### Preserved

- The current `EvidenceCandidate`, Evidence ledger, Object Registry, bindings, aliases, source
  references, merge lineage, receipts, migrations and every downstream consumer.
- Existing failed proof artifacts and historical benchmark versions.
- Exact-only active behavior and all existing production/deployment boundaries.

### Proof and known repository gates

- The eight focused M1 tests pass; M1 files pass Ruff; all 131 source files pass strict mypy;
  architecture and public-contract snapshot checks pass; the benchmark runner reproduces its frozen
  baseline and its gold control passes every gate.
- The repository-wide formatter check remains red on 37 pre-existing files outside M1. The broad
  suite reports 109 pre-existing environment/artifact failures, chiefly missing checked-out
  `artifacts/evaluation` inputs and unavailable local PostgreSQL role/database, while 607 tests pass
  and 429 skip. M1 does not modify or manufacture those historical artifacts.
- `docs/learnings/todo.md` and `docs/learnings/learnings.md` require no M1 change: no deferral changed
  status and the implementation confirmed already-frozen benchmark/gold-isolation principles rather
  than producing a new reusable lesson.

## 6. M2 closeout inventory

### Added

- `fyralis.entity_resolution` public contracts, stable payload identities, mapping-free source
  identity profiles, reader/writer ports and PostgreSQL store;
- `entity_resolution/001_extraction.sql`, owning only immutable extraction receipts and mention
  observations; and
- six pure contract tests plus seven PostgreSQL store tests covering replay/conflict, durable
  no-mention outcomes, exact spans and profiles, access isolation, concurrency and fault rollback.

### Modified

- the dependency manifest places `entity_resolution` after its public `foundation`, `evidence` and
  `objects` dependencies;
- the migration manifest and replay proof include the new schema and its two tables;
- the public-contract collector and snapshot expose the new ER contracts; and
- this plan, `docs/learnings/journey.md` and `docs/learnings/decisions.md` record M2 state and its
  persistence decision.

Runtime composition, Evidence/Object/binding contracts, semantic routing, configuration, selectors
and production state are unchanged.

### Superseded, retired or deleted

- Nothing. M2 has no extractor or resolver and does not compete with the current exact binding
  runtime.
- No compatibility, dual-read, dual-write, feature-flag or background-worker path was introduced.

### Preserved

- the exact `EvidenceCandidate` and canonical Evidence bytes, source descriptors, Objects, aliases,
  source references, bindings, merge lineage, retrieval postings and every downstream consumer;
- `ObjectRegistry` as the only canonical identity writer; and
- all historical migrations, receipts, databases, failed proof artifacts and exact-only behavior.

### Proof and known repository gates

- Six pure M2 tests and all eight M1 tests pass. Seven PostgreSQL M2 cases plus full migration
  apply/replay pass against an isolated UTF-8 PostgreSQL 17 instance with the repository-required
  pgvector extension. The fault cases prove both ER tables roll back together.
- M1/M2 files pass Ruff; all 138 source files pass strict mypy; architecture and public-contract
  snapshot checks pass.
- An initial disposable PostgreSQL 18 proof environment was unusable because this workstation has
  pgvector installed only for PostgreSQL 17. A SQL-ASCII PostgreSQL 17 retry demonstrated byte-valued
  text incompatibility in existing persistence code; the repository-equivalent UTF-8 rerun passed.
  Both disposable clusters were removed and neither failure indicates an M2 product-code defect.
- The pre-existing broad-suite and repository-wide formatter failures recorded at M1 were not rerun:
  M2 changes no active composition, and focused database/static coverage exercises its complete
  executable surface.
- `docs/learnings/todo.md` and `docs/learnings/learnings.md` require no M2 change: no deferral changed
  status, and the temporary database setup produced no durable product-engineering lesson. M3 owns
  extraction implementation and qualification.

## 7. M3 closeout inventory

### Added

- `benchmarks/entity_resolution_v2` as a versioned ER2 extension that preserves all ER1
  adjudication and adds normalized source-span structure only to ER003, ER004 and ER021;
- the `SourceIdentityAnnotation`, extraction request/result, generic proposal and bounded diagnostic
  contracts; deterministic native parsers, the replaceable generic-extractor port, provider-free
  English control, native-first span reconciliation and canonical-Evidence extraction service;
- `entity_resolution/002_extraction_diagnostics.sql`; and
- six pure extraction tests, three additional benchmark tests and three PostgreSQL service tests.

### Modified

- extraction requests and receipts now carry up to 64 immutable diagnostics; the PostgreSQL row
  adapter round-trips them through strict JSON validation;
- native observation persistence re-derives each claim from the exact canonical Evidence bytes and
  frozen source profile instead of trusting caller-supplied reference/digest fields;
- the profile catalog adds immutable Jira profile version 2 for structured display spans while
  preserving Jira version 1 unchanged;
- the benchmark evaluator and runner add a mapping-free extraction control and an ER2-only gate;
  default current/gold execution remains on frozen ER1 while extraction selects ER2; and
- migration counts, public-contract snapshot, tests, this plan, `journey.md`, `decisions.md` and
  `learnings.md` reflect M3.

Runtime composition, `EvidenceCandidate` schema, Evidence/Object/binding schemas and behavior,
semantic routing, configuration, selectors and production state are unchanged. The versioned
`identity_annotations.v1` convention uses only the existing string-valued attributes field.

### Superseded, retired or deleted

- Nothing. Frozen `entity_resolution_v1`, its file digests and its current-baseline digest remain
  byte-for-byte intact.
- Jira source profile v1 remains addressable; v2 does not mutate it. The provider-free generic
  control is behind a port and has not superseded CompanyYear `_mentions` or entered composition.
- No compatibility, dual-read, dual-write, feature-flag, worker or model path was introduced.

### Preserved

- all ER1 inputs, gold, baseline output, thresholds and failure evidence;
- the exact public `EvidenceCandidate` shape and all historical Evidence, Objects, aliases, source
  references, bindings, merge lineage, retrieval postings, migrations, receipts and consumers;
- `ObjectRegistry` as the sole canonical identity writer and exact-only active behavior; and
- the M12 CompanyYear cutover/cleanup gate.

### Proof and known repository gates

- The v2 extraction control passes global and every source/Object-kind extraction slice at
  1,000,000 ppm for mention precision/recall, overlap, type uncertainty, native annotation, replay,
  order and access. All five safety counts remain zero. Full ER quality remains red as intended
  because M3 emits no candidates, bindings, decisions or provisional identities.
- Twenty-three pure M1-M3 tests pass. Ten PostgreSQL ER cases plus full 48-migration apply/replay
  pass on an isolated UTF-8 PostgreSQL 17 instance; tests cover native trust reconstruction,
  diagnostics replay, changed-pipeline conflict, durable rejected/no-mention outcomes and zero
  Object/binding writes.
- M1-M3 files pass Ruff; all 139 source files pass strict mypy; architecture and public-contract
  snapshot checks pass. `git diff --check` reports only the pre-existing trailing blank line in the
  user's `pyproject.toml` change.
- During implementation, enriching the ER1 fixture in place was recognized as violating the frozen-
  artifact lifecycle and corrected before qualification by restoring all v1 hashes and creating v2.
  A diagnostic JSONB round-trip initially failed because strict enum contracts were hydrated as
  Python dictionaries; the row adapter now validates at the JSON boundary and the regression is
  covered. No failed database or benchmark artifact was substituted for a pass.
- The pre-existing broad-suite and repository-wide formatter failures recorded at M1 were not rerun
  because M3 changes no active composition. `docs/learnings/todo.md` requires no change because no
  deferral changed status. M4 owns explainable exact binding.

## 8. M4 closeout inventory

### Added

- typed binding basis and decision-reason enums plus complete explanation provenance on canonical
  `EvidenceObjectBinding` rows;
- `BindingExplanationInput`, `BindMentionObservationRequest`, the observation reader method and
  `ExactBindingService`;
- `objects/007_binding_explanations.sql`; and
- four PostgreSQL exact-binding tests plus historical-contract and migration-shape coverage.

### Modified

- `ObjectRegistry.bind` computes the exact name/alias/source-reference match facts, representative
  candidates, candidate-set digest, basis and stable reason codes inside its existing transaction;
- unchanged comparison now includes the explanation. A changed configuration under the same
  resolver version fails; a versioned correction still requires the exact current predecessor;
- Object result hydration maps nullable historical columns and old receipt JSON to the explicit
  legacy basis; and
- Object/ER public contracts, the migration manifest/count, public snapshot, this plan and learning
  records reflect ER3.

Runtime composition, extraction policy, candidate/contextual behavior, Object identity mutation,
posting semantics, semantic routing, configuration, selectors and production state are unchanged.

### Superseded, retired or deleted

- Nothing. The active CompanyYear/direct `BindEvidenceRequest(explanation=None)` route remains an
  explicit compatibility path owned by M12; it writes/reads only the legacy unknown basis and
  cannot claim ER explanation provenance.
- Cleanup gate: after M12 cuts every active producer to persisted observations, a global constructor
  and receipt/snapshot audit must find no current direct bind lacking explanation. Then require
  explanation for new commands while retaining null-column and old-JSON readers forever.
- No fuzzy resolver, candidate store, dual write, worker or feature flag was added.

### Preserved

- all historical binding decisions, command receipts, outbox events, correction chains, binding
  sequences and resolved-only temporal postings;
- exact source-reference precedence, exact normalized name/alias ambiguity, representative Object
  selection and stale-predecessor behavior;
- all Evidence, Objects, aliases, source references, merges, migrations, downstream consumers and
  frozen ER1/ER2 artifacts; and
- `ObjectRegistry` as sole canonical binding and identity writer.

### Proof and known repository gates

- Fifty-nine PostgreSQL Object/ER/migration tests pass together on isolated UTF-8 PostgreSQL 17.
  They cover source-reference/name/alias/no-match explanations, exact replay, concurrent bind,
  stale/versioned correction, temporal postings, access, native-span trust, legacy rows and full
  49-migration replay.
- The focused pure ER/benchmark/legacy-contract suite passes; M1-M4 files pass Ruff; all 140 source
  files pass strict mypy; architecture and public-contract snapshot checks pass.
- No live model, provider, fuzzy scorer, active composition or broad suite ran. The broad repository
  failures remain those recorded at M1; `git diff --check` still reports only the pre-existing
  trailing blank line in the user's `pyproject.toml` change.
- `docs/learnings/todo.md` adds TODO-20260903-069 for the M12 direct-bind compatibility cleanup.
  `learnings.md` needs no M4 entry because the work applied already-recorded append-only
  compatibility and strict-hydration lessons. M5 owns bounded nonauthoritative candidates.

## 9. M5 closeout inventory

### Added

- public Object identity-snapshot contracts and a read-only `ObjectRegistry.identity_snapshot`
  capability with registry/binding cutoffs, representative IDs and bounded alias/source-reference
  provenance;
- candidate generator/filter/conflict/evidence/set contracts, stable payload identities,
  `CandidateGenerationService` and the provider-free exact/typed-lexical candidate core;
- `entity_resolution/003_candidate_sets.sql`, owning immutable noncanonical candidate snapshots;
- the candidate benchmark control and ER4-only gate over the preserved v2 corpus; and
- four pure candidate cases plus four PostgreSQL snapshot/service/replay/access/rollback cases.

### Modified

- `EntityResolutionStore` writes, rehydrates and access-checks candidate sets and returns frozen
  command results before consulting a later Object Registry version;
- the Object Registry exposes only a repeatable read snapshot through its public port; ER code does
  not query Object tables directly;
- the benchmark runner accepts `--control candidate`; it still defaults current/gold to frozen v1
  and extraction/candidate to frozen v2 without modifying either corpus;
- migration counts, Object/ER public contracts, public snapshot, focused tests, this plan,
  `journey.md`, `decisions.md` and `learnings.md` reflect M5.

Runtime composition, canonical Object/binding rows and commands, exact binding behavior, semantic
routing, configuration, selectors and production state are unchanged.

### Superseded, retired or deleted

- Nothing. Candidate sets are a new noncanonical record and do not replace exact binding or the
  M12-owned direct-binding compatibility path.
- No candidate score, review command, contextual policy, provisional identity, worker, dual write,
  feature flag, external package or active resolver selector was added.

### Preserved

- all frozen ER1/ER2 bytes and baseline digests, historical migrations/receipts and failed proof
  artifacts;
- exact source-reference precedence, exact name/alias ambiguity, merge representatives, append-only
  bindings, current pointers, outbox events and resolved-only postings;
- every Evidence, Object, alias, source reference and downstream canonical consumer; and
- `ObjectRegistry` as sole canonical identity/binding writer and exact-only active behavior.

### Proof and known repository gates

- The candidate control reaches 1,000,000 ppm for global and every frozen source/Object-kind
  top-five candidate recall, exact-candidate correctness and identifier-conflict detection. M3
  extraction/replay/order/access gates also remain at 1,000,000 ppm, all five safety counts are zero
  and the full quality gate remains red only on deliberately unimplemented decision/authority work.
- Eighty-five PostgreSQL Object/ER/migration tests pass together on isolated UTF-8 PostgreSQL 17,
  including full 50-migration apply/replay. They cover bounded exact-complete snapshots, immutable
  candidate replay after Registry advancement, changed-request conflict, current access,
  transaction rollback and unchanged exact resolution when candidate persistence fails.
- The focused pure candidate/benchmark suite passes; M1-M5 files pass Ruff; all 141 source files
  pass strict mypy; architecture and public-contract snapshot checks pass. `git diff --check`
  reports only the pre-existing trailing blank line in the user's `pyproject.toml` change.
- No broad suite, live provider/model or production traffic ran. `todo.md` needs no M5 change:
  runtime alias/source-reference intervals are already assigned to M11, runtime composition to M12
  and direct-bind compatibility cleanup to TODO-20260903-069. M6 owns the review/correction bridge.

## 10. M6 closeout inventory

### Added

- review case, decision, effect, disposition, typed Object search and service contracts plus stable
  request/effect identities;
- `entity_resolution/004_review.sql`, storing immutable Evidence/candidate-anchored cases, one
  append-only decision per case and one optional canonical-effect receipt per decision;
- reviewed-binding provenance through `objects/008_reviewed_binding_provenance.sql` and the public
  current-binding read seam needed to capture an exact predecessor;
- a gold-free review-assistance benchmark control and ER4 gate; and
- six PostgreSQL review scenarios plus one deterministic benchmark scenario.

### Modified

- `ObjectRegistry.bind` accepts an explicitly reviewed Object only with complete candidate, review
  case and decision provenance; it resolves merge representatives and remains the sole writer of
  binding rows, current pointers, postings and reconciliation events;
- `EntityResolutionStore` records/replays review intent and effects, validates candidate membership
  and hard conflicts, and reapplies current Evidence visibility on every read;
- `ReviewService` records intent before invoking deterministic public Object commands, supports
  bounded typed Object search and resumes a missing effect on command replay;
- reviewed bindings now expose their case/decision IDs and reviewer-selection reason while legacy
  and exact non-review bindings forbid those fields; and
- the migration manifest/count, benchmark runner, public snapshot, focused tests, this plan,
  `journey.md`, `decisions.md` and `todo.md` reflect M6.

Runtime composition, contextual scoring/linking, automatic provisional formation, canonical Object
creation, semantic routing, configuration, selectors, deployment and production state are unchanged.

### Superseded, retired or deleted

- Nothing. Review is a new noncanonical command/effect ledger and does not replace exact binding,
  candidate records or the M12-owned direct-binding compatibility path.
- No review UI, background effect worker, contextual model/scorer, provisional identity, dual write,
  feature flag, external package or active resolver selector was added.
- TODO-20260903-070 owns automatic recovery of persisted review decisions lacking effects at M12;
  command replay already resumes them synchronously, and stale-predecessor conflicts remain safely
  unapplied until a refreshed candidate set/case is reviewed.

### Preserved

- all frozen ER1/ER2 bytes and digests, historical migrations/receipts and prior proof results;
- append-only binding history, exact-current predecessor rules, current pointers, outbox events,
  resolved-only postings, Object representatives and old nullable binding rows/receipt JSON;
- all Evidence, Objects, aliases, source references, semantic consumers and exact-only active
  behavior; and
- `ObjectRegistry` as the sole canonical identity and binding authority.

### Proof and known repository gates

- The review-assistance control passes every frozen global and source/Object-kind quality threshold
  at 1,000,000 ppm with all five safety counts zero. It reads no adjudication fields, creates no
  provisional identity and grants authority only to unique qualified exact results.
- Ninety-one Object/ER/migration PostgreSQL tests pass together on isolated UTF-8 PostgreSQL 17,
  including full 52-migration apply/replay. Review coverage includes correction history and posting
  replacement, deterministic replay, typed search outside a candidate set, public alias mutation,
  no-effect provisional recommendation, hard-conflict/access rejection, stale-predecessor safety and
  recovery after intent persistence.
- Thirty-eight focused pure ER/benchmark/Object-contract tests pass; M0-M6 files pass Ruff; all 142
  source files pass strict mypy; architecture and public-contract snapshot checks pass. Frozen ER1
  and ER2 hashes remain unchanged. `git diff --check` reports only the pre-existing trailing blank
  line in the user's `pyproject.toml` change.
- No broad suite, live provider/model, review UI or production traffic ran. `learnings.md` needs no
  M6 entry because the implementation applied existing append-only/replay/predecessor lessons rather
  than exposing a new engineering failure. M7 contextual scoring in shadow mode is next.

## 11. M7 closeout inventory

### Added

- contextual feature, calibration, policy, pair-score, exact/candidate/contextual decision and
  immutable shadow-receipt contracts;
- a deterministic integer pair scorer, pool-adjacent-violators calibration fit, source/kind policy
  evaluator and `ContextualShadowService`;
- `entity_resolution/005_contextual_shadow.sql`, anchoring every receipt to its immutable candidate,
  observation, extraction and Evidence lineage;
- `benchmarks/entity_resolution_contextual_v1`, a hash-frozen synthetic structural calibration and
  policy fixture whose README explicitly forbids treating it as ER5 qualification; and
- five pure scorer/calibration/policy cases, one exact-truncation regression and three PostgreSQL
  shadow persistence/replay/access/rollback cases.

### Modified

- candidate generation emits an explicit hard diagnostic when exact ambiguity exceeds top-K, so a
  bounded snapshot cannot masquerade as a unique exact match;
- `EntityResolutionStore` writes, validates, rehydrates and access-checks shadow receipts and rejects
  pair scores or selections outside the frozen candidate set;
- the public ER API exports the shadow scorer/store seams and all pinned-digest helpers; and
- the migration manifest/count, public snapshot, focused tests, this plan, `journey.md`,
  `decisions.md` and `learnings.md` reflect M7.

Runtime composition, exact/review canonical binding behavior, contextual commit authority,
provisional identity, semantic routing, configuration, selectors, deployment and production state
are unchanged. No external model, embedding, fuzzy-matching or new third-party package is used.

### Superseded, retired or deleted

- Nothing. Shadow receipts compare existing stages and neither replace nor alter extraction,
  candidate, review or binding records.
- The synthetic structural calibration/policy is not eligible for M8 activation. It must remain
  shadow-only or be superseded by a separately versioned adjudicated ER5 artifact; its historical
  receipts and bytes remain readable either way.
- No dual write, feature flag, runtime selector, provider call, worker or canonical contextual bind
  path was added.

### Preserved

- all frozen ER1/ER2 and contextual-v1 bytes/digests, prior migration/proof history and historical
  Object/ER receipts;
- exact source-reference precedence, exact name/alias ambiguity, review behavior, append-only binding
  history, postings/outbox semantics and Object representatives;
- every Evidence, Object, alias, source reference and semantic consumer plus exact-only active
  behavior; and
- `ObjectRegistry` as the sole canonical identity/binding writer.

### Proof and known repository gates

- The frozen contextual-v1 fit reproduces its expected monotonic model, scorer/calibration/policy
  digests and 280-sample aggregate exactly. Pure cases prove interpretable contribution sums,
  conservative exact ambiguity/conflict/no-candidate/truncation handling and stable source/kind
  routing. This is structural shadow proof, not measured ER5 link quality.
- One hundred Object/ER/migration PostgreSQL tests pass together on isolated UTF-8 PostgreSQL 17,
  including full 53-migration apply/replay. Shadow cases prove immutable replay, no review/Object/
  binding writes, current Evidence access, changed-policy command conflict and transaction rollback.
- Forty-four focused pure ER/benchmark/Object-contract tests pass; M0-M7 files pass Ruff; all 143
  source files pass strict mypy; architecture and public-contract snapshot checks pass. Frozen ER1
  and ER2 hashes remain unchanged. `git diff --check` reports only the pre-existing trailing blank
  line in the user's `pyproject.toml` change.
- No broad suite, live provider/model or production traffic ran. `todo.md` needs no M7 change: M8 is
  the next ordinary plan milestone rather than an unowned deferral. LRN-20260903-309 records the
  authoritative top-K truncation guardrail. M8 qualified contextual linking is next.

## 12. M8 closeout inventory

### Added

- scorer-v2 prior-binding context features with visible supporting-Evidence provenance and
  source-item-root independence;
- a bounded, repeatable, access-filtered `ObjectRegistry.binding_context_snapshot` public read port;
- exact source-profile/Object-kind activation contracts, the frozen provider-free ER5 activation
  and `QualifiedContextualLinkService`;
- `objects/009_qualified_contextual_binding.sql`, adding qualified contextual basis and complete
  shadow/scorer/calibration/policy/qualification provenance to canonical binding history;
- `benchmarks/entity_resolution_contextual_v2`, a separately hash-frozen 13-case held-out
  adjudication corpus, policy, qualification digest and gold-blind runner; and
- one pure scorer regression, three qualification-gate tests and three PostgreSQL contextual
  commit/access/staleness scenarios.

### Modified

- contextual pair scores now retain the exact supporting Evidence IDs for each context feature;
- `ObjectRegistry.bind` accepts a qualified Object only with complete contextual provenance and
  atomically enforces the candidate snapshot's exact Registry version and tenant-wide binding
  watermark before creating or correcting a binding;
- binding contracts distinguish `qualified_contextual` from human `reviewed_contextual` decisions
  and use an accurate unique-contextual-candidate reason;
- the existing benchmark runner adds an explicit `qualified` ER5 control; and
- the migration manifest/count, dependency/public-contract snapshots, focused tests, this plan,
  `journey.md` and `decisions.md` reflect M8.

Runtime composition, provisional identity formation, automatic Object creation, semantic routing,
application configuration/selectors, deployment and production traffic are unchanged. No external
model, embedding service, fuzzy library or new third-party package is used.

### Superseded, retired or deleted

- The M7 contextual-v1 fixture remains immutable structural proof but is superseded for activation
  eligibility by contextual-v2's separately adjudicated qualification digest. Existing M7 receipts
  remain readable and cannot pass the v2 activation digest checks.
- Nothing is deleted. The qualified service is not wired into active runtime composition. Removing
  its one `generic-document` / `person` activation rule is the exact-only rollback path; no dual
  writer or background worker exists.
- The strict tenant-wide Registry/binding cutoff is intentionally conservative. A changed cutoff
  rejects the commit and requires a fresh candidate/score cycle; no relaxed per-candidate fence is
  introduced before measured scale need.

### Preserved

- the exact `EvidenceCandidate`, all frozen ER1/ER2/contextual-v1 bytes, historical migrations,
  receipts, binding decisions and prior proof results;
- source-reference precedence, exact name/alias ambiguity, review behavior, append-only correction
  history, resolved-only postings, outbox/reconciliation semantics and merge representatives;
- every Evidence, Object, alias, source reference and semantic consumer plus the currently active
  exact-only runtime; and
- `ObjectRegistry` as the sole canonical identity and binding writer.

### Proof and known repository gates

- The gold-blind contextual-v2 control passes its 13 held-out cases at 1,000,000 ppm reviewed link
  precision, zero false links, 10,000 ppm calibration error, 384,615 ppm review rate and 1,000,000
  ppm decision, order and access correctness. An injected false link fails both precision and
  safety limits.
- One hundred four Object/ER/migration PostgreSQL tests pass together on isolated UTF-8 PostgreSQL
  17, including full 54-migration apply/replay. M8 coverage proves exact-unresolved correction,
  canonical provenance/replay, invisible-support rejection, exact-only rollback, exact digest
  mismatch, and stale Registry/binding cutoff rejection.
- Forty-eight focused non-PostgreSQL ER/benchmark/Object-contract tests pass; all 145 source files
  pass strict mypy; M8 files pass Ruff; architecture and public-contract snapshot checks pass.
  Frozen ER1, ER2 and contextual-v1 hashes remain unchanged. `git diff --check` reports only the
  pre-existing trailing blank line in the user's `pyproject.toml` change.
- No broad suite, live provider/model or production traffic ran. `todo.md` and `learnings.md` need
  no M8 change: production/runtime activation remains owned by M12, and implementation applied the
  already-frozen Evidence-independence and append-only cutoff rules. M9 provisional identity
  formation is next.

## 13. M9 closeout inventory

### Added

- a frozen-digest provisional formation policy for the already-qualified
  `generic-document` / `person` scope;
- deterministic provisional identity, decision and observation contracts plus public resolver and
  persistence ports;
- `entity_resolution/006_provisional_identities.sql`, containing noncanonical identity roots,
  append-only current-decision derivation, Evidence-anchored observations and replay receipts;
- `ProvisionalIdentityService` and `PostgresProvisionalIdentityStore` with qualified formation,
  bounded local exact-name lookup, supporting observation, rejection and expiration; and
- PostgreSQL concurrency, access, duplicate, lifecycle, replay, fault-matrix and canonical-
  containment tests plus static downstream contract/source containment checks.

### Modified

- the ER public contract snapshot, dependency snapshot and migration manifest/count include the M9
  noncanonical component surface;
- the accepted automatic-Object-creation TODO is resumed now that ER1-ER5 have passed, while M10
  still owns promotion and M12 owns active runtime sequencing; and
- this plan, `journey.md`, `decisions.md`, `learnings.md` and `todo.md` record the M9 boundary and
  proof.

Runtime composition, canonical Object/binding schemas, semantic consumers, configuration,
selectors, deployment and production traffic are unchanged. The existing `EvidenceCandidate`
contract remains exact and no external model, embedding service, fuzzy library or new third-party
package is used.

### Superseded, retired or deleted

- Nothing. No canonical or runtime path is replaced in M9, and no historical migration, receipt or
  benchmark byte is changed.
- Rejection and expiration supersede an identity's prior `open` decision through append-only rows;
  they do not delete the identity or its Evidence history.
- Promotion, consolidation, canonical Object registration, binding correction and reconciliation
  are deliberately absent and owned by M10. Active Evidence-to-ER orchestration remains owned by
  M12.

### Preserved

- all frozen ER1, ER2, contextual-v1 and contextual-v2 bytes/digests and prior proof history;
- every Evidence, Object, alias, source reference, binding, merge, semantic row and current runtime
  behavior;
- exact-only rollback, qualified contextual activation boundaries, append-only Object identity and
  resolved-only postings; and
- `ObjectRegistry` as the sole canonical identity and binding writer.

### Proof and known repository gates

- The qualified policy digest is
  `ee750a0f2aee04e1b4bd5aaeebcd2d78dfdaa71cae42d8be0fce1bf3327d3df3`. Empty-registry proof forms
  one stable provisional without any Object, binding, posting, Proposition, Object State,
  Investigation or Learning row. Existing exact candidates, type ambiguity, unsupported source/
  kind and unqualified free-form names reject.
- One hundred nineteen Object/ER/migration PostgreSQL tests pass together on isolated UTF-8
  PostgreSQL 17, including full 55-migration apply/replay. M9 adds concurrent duplicate collapse,
  cross-principal duplicate handling, observation deduplication, same-name non-consolidation,
  append-only terminal state, terminal replay, current Evidence access and every injected creation,
  observation and transition transaction boundary.
- Focused non-PostgreSQL ER/evaluation containment tests pass; all 147 source files pass strict
  mypy; M9 files pass Ruff; architecture and public-contract snapshot checks pass. Frozen ER1,
  ER2, contextual-v1 and contextual-v2 hashes remain unchanged. `git diff --check` reports only the
  pre-existing trailing blank line in the user's `pyproject.toml` change.
- No broad application suite, live provider/model, runtime composition, deployment or production
  traffic ran. LRN-20260903-310 records the access-filtered bounded-scan completeness rule. M10
  deterministic promotion and consolidation is next.

## 14. M10 closeout inventory

### Added

- an opt-in version-2 zero-seed formation policy for already-verified Slack, Jira and GitHub native
  identity observations while preserving the frozen M9 generic-person policy unchanged;
- a source/type-scoped promotion policy, independent source-item Evidence summary, reviewed and
  native-qualified promotion service, deterministic provisional-family consolidation and public
  promotion/store contracts;
- `entity_resolution/007_provisional_resolution.sql`, extending append-only provisional terminal
  decisions and review dispositions and adding durable resolution intents plus Object/binding
  effect receipts; and
- twelve PostgreSQL scenarios for reviewed promotion, native promotion, independent plain-name
  restraint, canonical/provisional consolidation, family carry-forward, source-reference races,
  access rechecks and recovery at every ER/Object command gap.

### Modified

- source-native provisional formation derives a stable provider/profile/namespace/value proposed
  name, and later observations compare that same stable identity rather than display-token text;
- provisional reads now reapply access to the entire recursive consolidation family before any
  canonical action, and resolution completion rechecks the exact open source and provisional target
  decisions;
- `ReviewDisposition` can authorize provisional promotion or exactly one canonical/provisional
  consolidation target; those review decisions remain no-effect records until the promotion service
  owns the canonical bridge;
- the promotion saga records its immutable binding/predecessor plan before calling the public
  `ObjectRegistry`, records each returned receipt, then appends the terminal provisional decision
  only after every binding resolves to the one canonical Object; and
- the migration manifest/count, public contract snapshot, tests, this plan, `journey.md`,
  `decisions.md`, `learnings.md` and `todo.md` reflect ER6.

The active runtime composition, semantic consumers, configuration, selectors, deployment and
production traffic remain unchanged. The existing `EvidenceCandidate` is unchanged. No direct ER
write to Object tables, external model, embedding service, fuzzy library or new third-party package
was added.

### Superseded, retired or deleted

- Nothing is deleted. The M9 version-1 formation policy and every historical migration, benchmark,
  provisional decision, Object receipt and binding remain immutable/readable.
- A matching source reference registered during the promotion gap supersedes new-Object creation:
  replay returns the existing Object and records the provisional as consolidated, never as a second
  canonical identity.
- No background recovery worker or active Evidence-to-ER orchestration is added. Synchronous command
  replay closes every proven gap; M12 still owns durable runtime scheduling/recovery and activation.
- Alias/identifier assertion lifecycle, temporal validity, must-link/cannot-link inputs and targeted
  dependency reconsideration remain unimplemented and are owned by M11.

### Preserved

- all frozen ER1, ER2, contextual-v1 and contextual-v2 bytes/digests and prior proof history;
- `ObjectRegistry.register` and `ObjectRegistry.bind` as the only writers of canonical Objects,
  bindings, postings and reconciliation outbox events;
- exact source-reference uniqueness, merge representatives, append-only binding correction,
  resolved-only postings, current Evidence access and provisional downstream containment; and
- exact-only active behavior and separately gated M8 contextual activation.

### Proof and known repository gates

- The opt-in zero-seed formation-v2 digest is
  `06e4c0417d1b09b8150cbc617ae916baecd0f7ca4632f23a573036d77d53c083`; the promotion-v1 policy
  digest is `12629d150dddf7a67c564334a3bd4a9f7e41d479554877fa40a8d654ac47f60c` and pins the frozen ER2
  native-identity case digest. Plain independent names remain review-only; one verified
  identity-bearing native reference qualifies within an enabled source/type rule.
- One hundred thirty-one Object/ER/migration PostgreSQL tests pass together on isolated UTF-8
  PostgreSQL 16 with pgvector, including full 56-migration apply/replay. ER6 creates exactly one
  Object, corrects exact predecessors, promotes consolidated families, converges a concurrent
  source-reference registration to the existing Object and recovers from intent, Object command,
  effect, binding command and completion failures without partial terminal authority.
- Fifty focused non-PostgreSQL ER/evaluation/Object-contract tests pass; all 148 source files pass
  strict mypy; Ruff, architecture and public-contract snapshot checks pass. Frozen ER1, ER2,
  contextual-v1 and contextual-v2 hashes remain unchanged. `git diff --check` reports only the
  pre-existing trailing blank line in the user's `pyproject.toml` change.
- No broad application suite, live provider/model, runtime composition, deployment or production
  traffic ran. LRN-20260903-311 records the PostgreSQL view-expansion migration lesson. M11
  evidence-backed alias and identifier lifecycle is next.

## 15. M11 closeout inventory

### Added

- `objects/010_identity_lifecycle.sql`: append-only alias status decisions and active-alias view,
  temporal source-reference assignments/reassignment, canonical-name decision history, Object
  command receipts and outbox kinds for every new canonical mutation;
- `entity_resolution/008_identity_lifecycle.sql`: Evidence-backed alias proposals/decisions/effects,
  source-identifier observations/effects, local must-link/cannot-link constraints, canonical-name
  selections/effects, normalized direct dependencies and replayable reconsideration receipts;
- public lifecycle contracts plus `PostgresIdentityLifecycleStore` and
  `IdentityLifecycleService`, with intent-before-Object-effect recovery for alias and canonical-name
  changes and deterministic replay for source reassignment and reconsideration; and
- six focused PostgreSQL cases covering approved/rejected alias history, exact/candidate removal,
  direct-only candidate/binding reconsideration, source-time reassignment, historical Evidence,
  must-link/cannot-link filtering, canonical-name provenance and command replay.

### Modified

- Object exact resolution, grounding, binding and identity snapshots consume only the latest
  approved alias status; the stable alias row and every status decision remain reconstructable;
- source-reference binding and candidate snapshots use the immutable Evidence source timestamp
  (`source_updated_at`, then `source_created_at`, then recorded time) against accepted half-open
  validity intervals. Current resolution uses the Registry clock, while reassignment closes the old
  interval and creates a new assignment without rewriting its Object ownership history;
- Object registration now records initial canonical-name provenance, explicit name selection appends
  a decision before updating the current projection, and identity-history reads expose Registry
  cutoffs while withholding inaccessible Evidence provenance;
- `ReviewService` alias approval and rejection both invoke the public Object alias-status command;
  no review/ER store writes canonical identity tables;
- opt-in candidate generator v2 consumes local current must-link/cannot-link inputs, turns canonical
  rejected/superseded aliases into local exclusions, supplies bounded Object hints, and records the
  exact alias, source-reference, canonical-name or constraint IDs actually used; and
- reconsideration selects only the latest candidate snapshot per affected observation and current
  exact bindings, regenerates/rebinds them through existing public services, identifies reviewed
  cases and provisional/promotion origins without overruling review authority, and never expands
  transitively.

The external `EvidenceCandidate`, source profile catalog, contextual scorer/policies, provisional
formation/promotion policies, active runtime composition, semantic consumers, configuration,
selectors, deployment and production traffic are unchanged. No relationship graph, global
clustering, embeddings, NER dependency, model/provider call or new third-party package was added.
The frozen benchmark contains no case requiring Object type correction, so the parent plan's
conditional type-correction operation remains deliberately unimplemented rather than speculative.

### Superseded, retired or deleted

- Permanent alias lookup semantics are superseded by the current append-only alias decision; direct
  runtime reads from `objects.object_aliases` are retired in favor of
  `objects.current_object_aliases`. The base rows are preserved as historical identity facts.
- The one-row-for-all-time source-reference uniqueness constraint is retired. A partial uniqueness
  constraint now protects one default current assignment while source-proven, non-overlapping
  historical intervals remain readable. Existing source-reference IDs/rows are preserved and
  backfilled as unbounded legacy assignments.
- No migration, Object, Evidence, candidate set, review, binding, provisional, promotion receipt or
  benchmark artifact is deleted. `add_alias` and `add_source_reference` remain supported canonical
  APIs and now feed the lifecycle representation; they are not temporary dual-write paths.
- Background scheduling of reconsideration, Evidence-to-ER orchestration, activation and production
  recovery remain absent and are owned only by M12.

### Preserved

- all frozen ER1, ER2, contextual-v1 and contextual-v2 bytes/digests and prior proof history;
- `ObjectRegistry` as the sole writer of canonical Objects, alias status, source-reference
  assignments, names, bindings, postings and Object outbox events;
- append-only expected-predecessor binding correction, merge representatives, resolved-only
  postings, current Evidence access and provisional downstream containment;
- exact-only current runtime behavior and separately gated contextual/provisional activation; and
- candidate operation without relationship hints or optional embeddings.

### Proof and known repository gates

- One hundred thirty-seven Object/ER/migration PostgreSQL tests pass together on isolated UTF-8
  PostgreSQL 16 with pgvector, including full 58-migration apply/replay. Rejected aliases disappear
  from future exact and opt-in candidate lookup; one correction regenerates/rebinds only current
  direct dependents. Source-reference reassignment resolves historical and boundary-time Evidence
  to the correct Object, and all alias/reference/name/decision/binding history remains readable.
- Twenty-one focused frozen benchmark/contextual/candidate tests pass; all 149 source files pass
  strict mypy; Ruff, architecture and regenerated public-contract snapshot checks pass. Frozen ER1,
  ER2, contextual-v1 and contextual-v2 hashes remain unchanged. `git diff --check` reports only the
  pre-existing trailing blank line in the user's `pyproject.toml` change.
- No broad application suite, live provider/model, runtime composition, deployment or production
  traffic ran. LRN-20260903-312 records the historical-versus-current dependency-index rule. M12
  runtime integration, qualification, cutover and cleanup is next.

## 16. M12 runtime and scenario-quality closeout inventory

### Added

- `entity_resolution/009_runtime_jobs.sql`, durable runtime jobs, pinned binding predecessors and
  telemetry for exact, contextual, review, unresolved, rejected, provisional and promoted outcomes;
- opt-in `EntityResolutionRuntimeService` composition before both assimilation and reconciliation,
  inheriting the already-leased parent workflow rather than introducing a competing ER worker;
- deterministic pending-review recovery, including terminal `stale_predecessor` effects, and inline
  direct-dependency reconsideration after configured identity lifecycle mutations;
- the hash-frozen `entity_resolution_scenarios_v1` corpus, independent oracle, B-cubed/pairwise/
  mention/candidate/link/safety scorer, CLI runner and injected-failure tests; and
- PostgreSQL scenarios for all three activation modes, empty-registry native promotion, contained
  plain-name reuse, no-mention completion, type contradiction, replay, concurrency and access.

### Modified

- application composition accepts an explicit versioned ER activation and invokes ER before
  semantics; no ER runtime is composed when configuration is absent;
- explainable binding carries extraction-owned allowed Object kinds. Exact name, alias and native
  reference resolution filters incompatible kinds before a canonical write and records
  `object_kind_conflict`;
- review recovery applies Evidence access in SQL before its bound, so hidden work cannot starve
  visible work; and
- public contracts, migrations, export tables, tests and documentation include runtime and quality.

### Superseded, retired or deleted

- Effectless review decisions no longer remain pending forever after replay. Successful effects and
  stale selection predecessors both receive terminal rows.
- Unfiltered explainable exact binding is superseded by extraction-kind-constrained binding.
  Legacy explanation-free commands retain their historical behavior and readers.
- Nothing is deleted. Direct CompanyYear `_mentions` remains an explicit compatibility path because
  its generated corpus has opaque author locators without exact display-name span/native IDs; the
  replacement-equivalence gate did not pass.

### Preserved

- the exact external `EvidenceCandidate`, historical migrations/receipts/bindings and frozen ER
  benchmarks;
- `ObjectRegistry` as the sole canonical identity writer, provisional containment and exact-only
  rollback;
- parent assimilation/reconciliation lease ownership; and
- production inactivity and TODO-20260903-069's evidence-gated CompanyYear cleanup.

### Proof and measured boundary

- The 20-event/seven-scenario corpus has 21 mentions. The real zero-seed PostgreSQL runtime scores
  1,000,000 ppm for mention precision/recall/kind, disposition, candidate recall@1/@5, auto-link
  precision, pairwise precision/recall/F1 and B-cubed precision/recall/F1, with zero false links,
  merges, splits, unauthorized exposures or provisional leaks. Automatic coverage is 476,190 ppm
  because conservative unresolved/provisional outcomes are intentional.
- The isolated PostgreSQL 16/pgvector run processes 19 visible Evidence items in 24,495.249 ms:
  1,289.224 ms mean, 2,141.427 ms p95 and 2,173.383 ms maximum per Evidence. It creates ten Objects
  from verified native IDs, leaves four person observations contained and seven unresolved; every
  runtime job is terminal. The full disposable database is 15,080,471 bytes and includes 21
  extraction observations/candidate/shadow records plus 12 provisional identity roots.
- Focused ER/Object/migration/evaluation suites, broader app/workflow regressions, Ruff, strict mypy
  over 151 source files, architecture and public contracts pass. No live provider, connector,
  deployment or production traffic was exercised.
- The complete 1,259-test repository collection was also executed with PostgreSQL: 1,142 tests
  passed and 117 historical evaluation/script tests failed because their checked-out
  `artifacts/evaluation` corpora, live receipts or frozen preflight bytes are absent. No failure is
  in ER, Object identity, migration, app or workflow code; missing immutable evidence was not
  manufactured to turn those unrelated gates green.
