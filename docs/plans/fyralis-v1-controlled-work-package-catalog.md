# Fyralis v1 Controlled Work-Package Catalog — historical

- **Status:** superseded historical catalog; do not use for implementation or authorization
- **Authoritative replacement:**
  `docs/plans/fyralis-v1-reviewer-implementation-plan.md`, accepted revision 3
- **Purpose:** make primitive definitions, functions, component assembly and integrations separately understandable, approvable and stoppable
- **Parent plan:** [Fyralis v1 Full Implementation Plan](fyralis-v1-full-implementation-plan.md)
- **Date:** 2026-08-09
- **Inventory:** 33 PWP primitives, 100 FWP functions, 20 CAWP component assemblies, 14 required IWPs including N5R, and one optional N7A assay IWP

> This catalog is retained as history only. Its leaf-package governance and structured semantic
> record contracts were superseded. Current work follows the reviewer plan's simple
> natural-language lifecycle tools, runtime-owned binding/batching and lightweight task briefs.

## 1. Control model

The parent plan's WP0–WP19 packages remain scheduling and delivery bundles. They do **not** grant blanket authority to implement everything inside them. The leaf authorization units are:

```text
PWP — one primitive definition and implementation
  -> FWP — one observable function over approved primitives
    -> CAWP — one public component assembled from approved functions
      -> IWP — one cross-component integration behavior
```

Qualification and production work can consume only accepted IWP receipts. An engineer or agent may receive one or several disjoint leaf packages, but each package retains its own review, tests, receipt and accept/reject decision.

The catalog is a complete inventory of intended v1 work, not a command to freeze the entire future system before code begins. Only the current contract frontier and its immediate successor may be definition-locked. Packages beyond that horizon remain visible as `draft` with explicit unresolved decisions, so runtime evidence can improve their definitions without invalidating unrelated accepted work.

This structure gives the architecture/product authority four explicit control points:

1. **Primitive approval:** Is this concept necessary, correctly defined and small enough?
2. **Function approval:** Is this the exact operation Fyralis should permit over those primitives?
3. **Component approval:** Are the approved functions assembled behind the intended minimal public port without hidden behavior?
4. **Integration approval:** Does one exact end-to-end behavior work on the composed tree without broadening the claim?

No downstream pass can compensate for an unapproved or failed upstream package.

For this implementation, the user is the default architecture/product authority. That authority may explicitly delegate a named review, but an implementer or agent cannot infer delegation, approve its own package or treat a parent WP/tranche assignment as approval of its leaves.

## 2. Package lifecycle and change control

Every leaf package moves through the same states:

```text
draft
  -> definition_review
  -> approved_to_implement
  -> implemented
  -> isolated_proven
  -> composed_proven
  -> accepted
```

`approved_to_implement` and `accepted` require an authority other than the implementer. The authority may pause, reject or request a new version at either point. A rejected definition creates no implementation claim.

Every package manifest records:

```yaml
id: PWP-M04
kind: primitive
title: Supersession
version: 1
status: approved_to_implement
definition_digest: sha256:...
contract_dependencies: [PWP-M01]
implementation_dependencies: []
contract_frontier: CFR-C
approval_class: critical
owner: lane-b
approver: architecture-authority
writable_paths: []
public_contracts: []
tests: []
integration_consumers: [IWP-N6, IWP-N9, IWP-N10]
receipt_namespace: artifacts/primitives/PWP-M04/...
invalidates_when_changed: [FWP-M03, FWP-M06, CAWP-05, IWP-N6, IWP-N9, IWP-N10]
```

The canonical manifests live under:

```text
architecture/work_packages/primitives.yaml
architecture/work_packages/functions.yaml
architecture/work_packages/components.yaml
architecture/work_packages/integrations.yaml
architecture/work_packages/dependency-lock.yaml
```

The dependency lock stores the exact accepted definition/implementation receipt digests consumed by every downstream package. Tooling rejects a package whose declared dependency receipt is missing, stale, failed or replaced.

Tables below sometimes abbreviate consecutive IDs, such as `PWP-E03-E07`, for readability. Canonical YAML manifests must expand every dependency to its full individual ID; ranges and wildcards are invalid there.

### 2.1 Mandatory split rule

A leaf package must be split again when it:

- defines more than one independently rejectable domain concept;
- exposes more than one independently observable operation;
- writes more than one component-owned table family;
- requires a public contract change unrelated to its stated behavior;
- cannot be proved with one isolated test command and one bounded receipt; or
- is estimated to exceed five focused engineering days after its contracts and dependencies are ready.

Trivial scalar wrappers may stay in one foundation package only when they have no independent lifecycle or policy. Evidence, Object, Proposition, provenance, binding, supersession, retirement and currentness may never be collapsed into a generic domain-model package.

### 2.2 Change invalidation

- A PWP definition change invalidates every dependent FWP, CAWP and IWP receipt.
- An FWP public-contract or governed-effect change invalidates its CAWP and consuming IWPs.
- A behavior-preserving internal FWP change reruns its isolated proof, CAWP conformance and directly consuming IWPs.
- A CAWP wiring/configuration change invalidates directly consuming IWPs.
- An IWP change never edits a lower-level contract to force a pass; it returns the first divergent boundary to its owner.
- No agent updates accepted definitions, dependency locks or qualification thresholds without a new authority decision.

### 2.3 Progressive contract frontiers

`IWP-N0` establishes the manifest/receipt machinery and accepts only the first contract frontier. It does not freeze every PWP, FWP, CAWP and IWP in v1. Before a later integration begins, its named **Contract Frontier Receipt** must bind the exact definitions, counterexamples, public effects and dependency edges needed by that integration:

| Frontier | New or extended contract packages | Definition scope | Unlocks |
|---|---|---|---|
| CFR-A | PWP-S01-S04/E01-E07; FWP-A01-A04/C01-C04/E01-E06; CAWP-01-03; IWP-N0/N1/N2 | scope, access, source occurrence, Evidence candidate/Evidence, connector normalization and Evidence durability | N1, N2 |
| CFR-B | PWP-O01-O04; FWP-O01-O06; CAWP-04; IWP-N3 | Object identity, alias/source reference, binding, merge and grounding | N3 |
| CFR-C | PWP-M01-M06/X01-X05/X07/X09; FWP-M01-M10/J01/J03-J07/R01-R02/S01-S03/D01-D03/W01; CAWP-05-07/09-12 direct subsets; IWP-N4/N5/N5R/N6 | Proposition, Object grounding, provenance, currentness, direct run/action/commit, direct context/exposure and typed readback contracts | N4, N5, N5R, N6 |
| CFR-D | FWP-J01-J07/R01-R04/S01-S03/D01-D03/W01 full adaptive behavior; CAWP-06/07/09-12 full; IWP-N7/N8 plus N7A assay contract | bounded Search, semantic protocol, editor, repair and adaptive assimilation | N7, N8; optional N7A after CFR-I provider selection |
| CFR-E | PWP-X06; FWP-O04/M05-M08/W02-W05/W09; CAWP-13; IWP-N9 | source/binding correction, reconciliation work and pending/settled coverage | N9 |
| CFR-F | FWP-J02/R01-R04/W05-W08/W10; CAWP-14; IWP-N10 | complete question runs, grounded-answer paths and coverage-qualified absence | N10 |
| CFR-G | FWP-P01-P16; CAWP-16 operational subset plus CAWP-02 synthetic; IWP-N11 | product operations and synthetic connector execution | N11 |
| CFR-H | PWP-X08/V01-V03; FWP-R05-R08/V01-V05/P17-P20; CAWP-08/15/16 full; IWP-N12 | projections, evaluation, baselines, scale, recovery and release proof | N12, WP17 |
| CFR-I | FWP-G02/CS01-CS04/CJ01-CJ04/CG01-CG04; CAWP-17-20; extension/qualification manifests | selected provider, real connectors, N7A/WP14A, qualification, pilot and production extensions | WP9A, N7A, WP14A, WP15, WP18, WP19 as separately authorized |

At most the active frontier and its immediate successor may be `definition_review` or later. All other future packages stay `draft`. A frontier receipt is immutable, but accepting CFR-C never freezes CFR-H. If an accepted earlier definition changes, normal dependency invalidation still applies; progressive freezing reduces the invalidation surface rather than weakening it.

The only horizon exception is an explicitly authorized `CFR-I/N7A-provider` subreceipt while CFR-D is active. It may freeze only FWP-G02, CAWP-20, the selected provider/model configuration, call-attempt contract and N7A authority/cost/stop rules. It does not advance any connector, qualification, pilot or production definition and expires with that N7A candidate.

### 2.4 Approval classes

Every PWP, CAWP and IWP is **critical** and receives an individual authority decision. An FWP is also critical when it changes canonical state, access/authority, lifecycle/currentness, concurrency/replay, external side effects, model/provider behavior or a public contract.

A pure deterministic FWP may be marked **mechanical** only when it has no write, policy decision, provider call or independent semantic choice. Up to eight mechanical FWPs with the same accepted frontier and component may share one review meeting and signed batch packet. The receipt still records a separate approve/reject status and digest for every listed FWP; accepting the batch is not blanket authority, one rejected item does not inherit another's pass, and later invalidation remains per package.

The authority may promote any mechanical package to critical. An implementer may not demote a package, infer a class or batch a package lacking an accepted classification.

### 2.5 Test-assertion ownership

Every normative requirement receives a stable `assertion_id` and exactly one owning proof layer:

| Owner | Assertions it proves exhaustively |
|---|---|
| PWP | meaning, identity/equality, serialization and pure domain invariants |
| FWP | operation result/error contract, governed effects, access and stateful fault/concurrency behavior |
| CAWP | public-port wiring, selector/configuration, table ownership and reference/production conformance |
| IWP | cross-component checkpoints, restart, load-bearing dependencies and composed access/failure behavior |

Higher layers retain the smallest smoke or counterfactual needed to prove composition, but they reference lower receipts instead of copying complete lower-level suites. CI rejects an unowned assertion, two exhaustive owners for the same assertion, or an upper-layer test that silently becomes the only proof of a lower contract.

## 3. Primitive work packages

A primitive is a durable domain/control concept with identity, canonical representation, invariants or lifecycle. A PWP contains no orchestration and exposes no product workflow.

Every PWP must produce:

1. a plain-language definition and explicit non-definition;
2. canonical typed schema and serialization/digest rules;
3. equality, identity, tenant/access and version behavior;
4. positive, boundary, negative and counterexample fixtures;
5. pure invariant/property tests;
6. PostgreSQL constraints and migration tests when stateful;
7. a definition receipt and a separate implementation receipt; and
8. a downstream invalidation list; and
9. the stable assertion IDs it owns. Every PWP is approval-class `critical`.

### 3.1 Scope and authority primitives

| ID | Primitive | Definition boundary | Isolated implementation and proof | First consumers |
|---|---|---|---|---|
| PWP-S01 | Tenant scope and principal | `TenantId`, `PrincipalId`, authenticated actor class and mandatory scope; no authorization decision | opaque nonempty types, canonical encoding, cross-tenant inequality and missing-scope rejection | every FWP |
| PWP-S02 | Stable identity, digest and clock | canonical IDs, command IDs, payload/config digests and tenant-monotonic versions; no wall-clock semantic ordering | canonical byte fixtures, collision-domain separation, monotonic allocation and concurrent allocation tests | Evidence, Object, Run and Memory FWPs |
| PWP-S03 | Access label | opaque, versioned label and conservative combination relation; no compartment semantics beyond the approved v1 policy | lattice/table fixtures, no-widen properties, serialization and hidden-label noninterference | FWP-A01, FWP-A03, Evidence and Memory FWPs |
| PWP-S04 | Authority and capability | operation decision, authority-profile reference and digest-bound run capability; no client-authored authority | tamper/expiry/wrong-operation/wrong-run properties and deny-by-default fixtures | FWP-A01, FWP-A02 and every mutating workflow |

### 3.2 Source and Evidence primitives

| ID | Primitive | Definition boundary | Isolated implementation and proof | First consumers |
|---|---|---|---|---|
| PWP-E01 | Source occurrence | one provider occurrence envelope with source instance, external identity, revision input and delivery metadata; not canonical Evidence | golden connector payloads, stable/volatile field separation and malformed-envelope rejection | FWP-C01 |
| PWP-E02 | Evidence candidate | normalized candidate proposed to the Evidence Ledger; no semantic Object or Proposition decision | canonicalization, stable-payload digest, access-label presence and connector differential fixtures | FWP-E01 |
| PWP-E03 | Evidence | immutable committed source occurrence with content, author, time, locator, topology and tenant Evidence version; not a belief | immutability, canonical digest, tenant/version constraints and recorded/observed-time tests | FWP-E01, Retrieval and Memory provenance |
| PWP-E04 | Source item and revision | provider-declared edit identity, revision capability/order, predecessor and event kind; no current-head selection by itself | full-snapshot/patch/independent fixtures, gaps, branches, deletes and incomparable-order cases | FWP-E02, FWP-E04 |
| PWP-E05 | Source-head decision | append-only decision selecting the current revision under one frozen connector policy; not a rewrite of Evidence | concurrent head race, conflict/gap resolution, as-of reconstruction and one-current-head properties | FWP-E02, FWP-R01, FWP-W02 |
| PWP-E06 | Evidence append receipt and outbox event | immutable result of Evidence admission and exactly one downstream disposition; not semantic completion | duplicate/conflict receipt equality, routing truth table, acknowledgement-loss and transaction fault matrix | FWP-E01, FWP-C03, FWP-W01, FWP-W02 |
| PWP-E07 | Connector checkpoint and source coverage | durable provider progress plus immutable coverage/health snapshot; not canonical company truth | append-before-checkpoint crashes, gap/degraded coverage, frozen-clock replay and multi-instance isolation | FWP-C02, FWP-C03, FWP-C04, FWP-R01 |

### 3.3 Object and identity primitives

| ID | Primitive | Definition boundary | Isolated implementation and proof | First consumers |
|---|---|---|---|---|
| PWP-O01 | Object | stable identity with type/display metadata and tenant Object version; mutable company state is excluded | registration identity, immutable ID, tenant separation and as-of version fixtures | all Object FWPs and Proposition grounding |
| PWP-O02 | Object alias and source reference | normalized alias candidate and unique provider-native identity reference; alias uniqueness is not assumed | Unicode normalization, same-name ambiguity, source-ref uniqueness and replay conflict tests | FWP-O02, FWP-O03 |
| PWP-O03 | Binding slot and decision | one append-only selected resolution decision per Evidence mention/author slot, including unresolved/ambiguous outcomes; no guessed Object | single-chain constraints, selected-as-of queries, concurrent initial/correction CAS, resolver-version shadowing and outbox fault matrix | FWP-O03, FWP-O04, Reconciliation |
| PWP-O04 | Object merge | append-only loser-to-winner identity decision; no automatic split or bulk rewrite | cycle/second-successor rejection, merge-root determinism, acknowledgement recovery and historical-link preservation | FWP-O05 and all canonical Object reads |

### 3.4 Semantic memory primitives

| ID | Primitive | Definition boundary | Isolated implementation and proof | First consumers |
|---|---|---|---|---|
| PWP-M01 | Proposition | immutable atomic natural-language meaning, `source_claim` or `synthesis` kind, access label and creation identity; no mutable truth flag | nonempty/atomic fixtures, canonical normalization, same-name/different-Object cases and immutable-row enforcement | every Memory FWP |
| PWP-M02 | Proposition-Object association | immutable grounding link from one Proposition to one canonical Object; no inheritance solely from a replaced target | actor removal, exact-alias ambiguity, zero-link legality and merge-root read tests | FWP-O06, FWP-M01, FWP-M03 |
| PWP-M03 | Evidence provenance and basis | `expresses` or `supports` Evidence link plus creation-basis flag and minimal-sufficient-basis rule; no hidden inference-only support | role/kind matrix, one-to-eight basis property, effective/access-compatible basis and obsolete-support tests | FWP-M01 through FWP-M04, Reconciliation and QA |
| PWP-M04 | Supersession | immutable one-way link from a new same-kind Proposition to one current predecessor; no refinement edge or resurrection | one-successor, acyclicity, same-kind, concurrent replacement and successor-retirement/no-reactivation tests | FWP-M03, FWP-M06, Reconciliation |
| PWP-M05 | Retirement | append-only explicit lifecycle record with visible Evidence reasons; no inverse Proposition and no predecessor revival | current-target precondition, reason Evidence, repeated retirement and historical reconstruction tests | FWP-M04, FWP-M06, Reconciliation |
| PWP-M06 | Currentness and settled currentness | `CURRENT` as immutable lifecycle derivation and `SETTLED_CURRENT` as basis/reconciliation-qualified product predicate; not a mutable boolean | recorded-as-of truth tables, pending-before-job, source/binding transition coverage and missing-coverage fail-closed tests | FWP-M05, FWP-R02, FWP-W05, FWP-W06 |

### 3.5 Execution and workflow primitives

| ID | Primitive | Definition boundary | Isolated implementation and proof | First consumers |
|---|---|---|---|---|
| PWP-X01 | Run, attempt and transition | durable assimilation/question logical run, immutable attempt configuration and optimistic state transition; not canonical memory | legal/illegal transition properties, resume, contention cap and policy/config rollover | Journal and workflow FWPs |
| PWP-X02 | Exposure handle and capability manifest | run-local opaque handle plus exact readable/searchable/mutable authority; no hidden-record existence leak | guessing, replay, wrong-run, wrong-operation, expiration and redaction tests | Retrieval, Protocol, Editor and QA |
| PWP-X03 | Context bundle and search portfolio | deterministic bounded model-visible records, ordering, truncation and coverage; not canonical storage | byte-identical replay, budget, closure, omission reporting and hidden-record noninterference | FWP-R02, FWP-R03, FWP-S01 |
| PWP-X04 | Semantic action plan | strict `remember`, `support`, `replace` or `retire` final batch or no-write outcome; not executable rows | schema/action conflict, handle authority, final-batch-only and malformed-plan properties | FWP-S02, FWP-D01 |
| PWP-X05 | Mutation plan and commit receipt | deterministic row/effect plan plus one winning logical-run commit receipt; no semantic repair | deterministic IDs/digests, action-to-row mapping, replay and full rollback matrices | FWP-D03, FWP-M08, recovery |
| PWP-X06 | Reconciliation transition and work records | typed source/binding transition, job, page, direct-target account, completion and coverage receipt; not a second semantic path | paging, coalescing, pending truth tables, stale trigger and restart properties | FWP-W02 through FWP-W05 |
| PWP-X07 | Question answer segment and citation | typed fact/source-view/synthesis/qualification/coverage/unknown segment with visible support; no free-form uncited answer | schema, citation visibility, qualified absence, policy-revocation and trusted-render tests | FWP-W06, FWP-W07 |
| PWP-X08 | Projection generation and watermark | rebuildable candidate-search generation pinned to canonical cutoffs; never canonical truth | rebuild equivalence, pin/failure, catch-up and deleted-index tests | FWP-R05 through FWP-R07 |
| PWP-X09 | Retrieval environment and source authority snapshot | frozen authority profiles, source coverage, selected projection, access/pipeline versions and evaluation clock; no live mid-run fallback | digest replay, freshness/authority-domain fixtures and live-health noninterference | FWP-R01, Bootstrap, Search and QA |

### 3.6 Evaluation primitives

| ID | Primitive | Definition boundary | Isolated implementation and proof | First consumers |
|---|---|---|---|---|
| PWP-V01 | Evaluation case and hidden oracle | model-visible source emissions separated physically from latent truth, semantic keys and expected effects | hidden-label import denial, deterministic seed, planted defect and case shrink tests | FWP-V01 through FWP-V03 |
| PWP-V02 | Corpus/custody manifest | signed open/sealed case population, exposure history and retirement rules; no runtime authority | exact counts/digests, disjointness, aggregate-only custody and unsealing invalidation tests | WP14A, WP17 and WP18 |
| PWP-V03 | Fairness vector and evaluation receipt | exact comparison inputs/budgets/exposure plus immutable measured result; no claim beyond its evidence class | budget conformance, missing-case denominator, receipt composition and quality/cost accounting | FWP-V03 through FWP-V05 |

## 4. Function implementation work packages

A function is one observable operation over approved primitives. A FWP may implement one public-port method or one indivisible governed effect. It may not alter a primitive definition.

Every FWP must produce:

1. frozen request/result/error contracts;
2. a pure/reference behavior where practical;
3. the production implementation behind one public port;
4. positive, negative, boundary, property and access tests;
5. acknowledgement-loss/concurrency/fault tests when stateful;
6. evidence that it writes only its component-owned state;
7. one isolated-proof command and receipt; and
8. the exact CAWP and IWP consumers it unlocks;
9. its authority-approved `critical` or `mechanical` classification; and
10. the assertion IDs it owns plus the lower receipts it references without duplicating.

### 4.1 Access, connector and Evidence functions

| ID | Function and frozen effect | Primitive dependencies | Required isolated proof | Component |
|---|---|---|---|---|
| FWP-A01 | `authorize(operation, context) -> Decision` denies by default and returns a versioned decision | PWP-S01, S03, S04 | complete operation/actor allow-deny table, stale policy and cross-tenant cases | CAWP-01 |
| FWP-A02 | `issue_capability(decision, run_scope) -> Capability` binds exact handles/actions/run/digest/expiry | PWP-S01, S02, S04, X02 | tamper, expiry, wrong-run/action and client-forgery rejection | CAWP-01 |
| FWP-A03 | `combine_access(labels) -> AccessLabel` derives the conservative result without widening | PWP-S03 | table/property proof for every label combination and order independence where specified | CAWP-01 |
| FWP-A04 | `can_read(principal, label) -> bool` evaluates one versioned access decision without side effects | PWP-S01, S03 | allow/deny table, missing/stale policy, tenant mismatch and deterministic replay | CAWP-01 |
| FWP-C01 | `normalize(RawEnvelope) -> EvidenceCandidate` performs source-only normalization | PWP-E01, E02, S03 | golden provider payloads, stable/volatile digest fields and proof of zero semantic inference | CAWP-02 |
| FWP-C02 | `poll_or_receive(checkpoint) -> DeliveryBatch` handles transport, pagination/backfill and retry | PWP-E01, E07 | duplicate/out-of-order delivery, rate limits, gaps, restart and redaction | CAWP-02 |
| FWP-C03 | `advance_checkpoint(receipts) -> Checkpoint` advances only through durably admitted items | PWP-E06, E07 | crash before append, between items and after append/before checkpoint | CAWP-02 |
| FWP-C04 | `coverage_snapshot(request) -> SourceCoverageSnapshot` freezes visible instances, gaps and health | PWP-E07, X09 | clock freeze, multiple instances, degraded coverage and live-health noninterference | CAWP-02 |
| FWP-E01 | `append(candidate) -> EvidenceAppendResult` atomically admits immutable Evidence and one route | PWP-E02 through E06, S01-S03 | duplicate/conflict/head/outbox transaction matrix and concurrent delivery convergence | CAWP-03 |
| FWP-E02 | `select_head(candidate) -> HeadDisposition` applies the frozen connector capability/order during append | PWP-E04, E05, E06 | newer/older/equal/incomparable/gap/branch races and full-snapshot exception | CAWP-03 |
| FWP-E03 | `get(request) -> EvidenceRecord` returns one scoped immutable record | PWP-E03, S01, S03 | missing/wrong-tenant/hidden/as-of cases | CAWP-03 |
| FWP-E04 | `revisions(query) -> EvidenceRevisionSet` reconstructs lineage/head as of a cutoff | PWP-E03 through E05, S02 | out-of-order history, authorized head decision and recorded-as-of fixtures | CAWP-03 |
| FWP-E05 | `source_context(query) -> EvidencePage` returns deterministic topology-aware source context | PWP-E03 through E05, E07 | thread/issue ordering, pagination, cutoff, access and truncation | CAWP-03 |
| FWP-E06 | `resolve_head_conflict(command) -> HeadReceipt` appends one authorized idempotent head decision and route | PWP-E04-E06, S04 | command replay/conflict, wrong authority, concurrent resolution and outbox fault matrix | CAWP-03 |

### 4.2 Object and identity functions

| ID | Function and frozen effect | Primitive dependencies | Required isolated proof | Component |
|---|---|---|---|---|
| FWP-O01 | `register(command) -> ObjectRecord` creates or replays one authorized stable Object | PWP-O01, O02, S01-S04 | source-ref replay, changed-payload conflict, admin policy and acknowledgement recovery | CAWP-04 |
| FWP-O02 | `get_many(query) -> ObjectSet` performs scoped ID/source-ref/alias candidate lookup | PWP-O01, O02, O04, S01, S03 | ambiguous aliases, merge roots, cutoffs and hidden/cross-tenant cases | CAWP-04 |
| FWP-O03 | `resolve(request) -> ResolutionResult` applies source ref, unique alias, then bounded resolver/abstention | PWP-O01 through O03, X09 | exact/ambiguous/unknown cases, zero invention and resolver-version replay | CAWP-04 |
| FWP-O04 | `correct_binding(command) -> BindingCorrectionReceipt` appends one expected-current successor and route | PWP-O03, E03, S04, X06 | initial/correction races, stale predecessor, same payload replay, outbox fault and active-run staleness | CAWP-04 |
| FWP-O05 | `merge(command) -> ObjectMergeReceipt` appends one cycle-free loser-to-winner decision | PWP-O01, O04, S04 | cycle/second successor, root resolution, command conflict and history preservation | CAWP-04 |
| FWP-O06 | `ground(request) -> GroundingResult` purely matches issued Objects/aliases in generated meaning | PWP-O01, O02, M01, M02, X02 | actor removal on replace, same-name ambiguity, unknowns, zero-link and no policy decision | CAWP-04 |

### 4.3 Canonical semantic-memory functions

| ID | Function and frozen effect | Primitive dependencies | Required isolated proof | Component |
|---|---|---|---|---|
| FWP-M01 | `remember(action) -> EffectPlan` creates one Proposition with Object links and sufficient basis | PWP-M01 through M03, X04 | source-claim/synthesis roles, one-to-eight basis, duplicate candidate and deterministic row plan | CAWP-05 |
| FWP-M02 | `support(action) -> EffectPlan` adds provenance only to one current compatible target | PWP-M01, M03, M06, X04 | kind-role matrix, no text/lifecycle mutation, access compatibility and replay | CAWP-05 |
| FWP-M03 | `replace(action) -> EffectPlan` creates a same-kind successor with independently grounded Objects | PWP-M01 through M04, X04 | actor removal, one successor, cycle, current target, no blind Object inheritance and batch conflicts | CAWP-05 |
| FWP-M04 | `retire(action) -> EffectPlan` appends explicit retirement with Evidence and no inverse | PWP-M01, M03, M05, M06, X04 | current target, reason Evidence, no opposite invention, no predecessor revival and replay | CAWP-05 |
| FWP-M05 | `current(query, coverage) -> MemoryPage` returns only correctly qualified current records | PWP-M01 through M06, X06 | CURRENT/SETTLED_CURRENT truth tables, missing/mismatched coverage and access/cutoff cases | CAWP-05 |
| FWP-M06 | `history(query) -> MemoryHistory` reconstructs Proposition lifecycle and provenance as recorded | PWP-M01 through M06, S02 | supersession/retirement sequences, timestamp-to-version resolution and no wall-clock tie dependence | CAWP-05 |
| FWP-M07 | `affected_by(query) -> AffectedMemory` selects direct Evidence-linked current successors deterministically | PWP-E03, O03, M01 through M06 | direct/context separation, successor resolution, access and bounded deterministic ordering | CAWP-05 |
| FWP-M08 | `commit(plan) -> CommitReceipt` atomically validates and writes the complete canonical batch | PWP-M01 through M06, X05, X06 | every-statement fault matrix, CAS/stale cases, one winning run and exact replay effects | CAWP-05 |
| FWP-M09 | `commit_for_run(scoped_query) -> CommitReceipt?` recovers only an authorized scoped receipt | PWP-S01, S03, X05 | wrong-tenant/principal/run denial, lost acknowledgement and no model/search replay | CAWP-05 |
| FWP-M10 | `get(query) -> PropositionRecord` returns one scoped canonical Proposition with closure | PWP-M01-M06, S01, S03 | missing/wrong-tenant/hidden/cutoff cases and exact Object/provenance/lifecycle closure | CAWP-05 |

### 4.4 Run-journal and context functions

| ID | Function and frozen effect | Primitive dependencies | Required isolated proof | Component |
|---|---|---|---|---|
| FWP-J01 | `begin_or_load(assimilation) -> RunSnapshot` creates/reloads one digest-bound logical run | PWP-X01, S01, S02, X09 | identical replay, changed config/policy linked-run behavior and concurrent begin | CAWP-06 |
| FWP-J02 | `begin_or_load(question) -> QuestionRunSnapshot` creates a read-only question run | PWP-X01, X07, S01-S04 | zero semantic capability, client-request replay and budget/version capture | CAWP-06 |
| FWP-J03 | `append_transition(transition) -> RunSnapshot` accepts only legal optimistic transitions | PWP-X01 | full transition property table, stale version and crash/restart | CAWP-06 |
| FWP-J04 | `expose(handles) -> ExposureMap` records exact model-visible authority | PWP-X02, S04 | hidden/unguessable handles, wrong-run replay and redaction | CAWP-06 |
| FWP-J05 | `record_attempt_and_budget(event) -> BudgetState` audits every physical model/search attempt | PWP-X01, S02 | reserve/send/response/indeterminate states, caps and concurrent accounting | CAWP-06 |
| FWP-J06 | `mark_terminal(command) -> RunSnapshot` records one legal terminal outcome | PWP-X01 | every terminal state, optimistic conflict, repeated command and immutable transition history | CAWP-06 |
| FWP-J07 | `repair_from_commit(scoped_receipt) -> RunSnapshot` repairs a stale journal from one canonical receipt | PWP-X01, X05 | lost commit response, wrong receipt scope and no duplicate call/write | CAWP-06 |
| FWP-R01 | `freeze_environment(request) -> RetrievalEnvironmentSnapshot` captures cutoffs, authority, coverage and projection choice | PWP-E07, X08, X09, S01-S03 | digest replay, later Evidence/health isolation and selected-backend pinning | CAWP-07 |
| FWP-R02 | `bootstrap(request) -> ContextBundle` executes the exact deterministic Bootstrap algorithm | PWP-E03-E05, O01-O04, M01-M06, X03, X09 | ordering, closure, token budget, alternate perspectives, access and counterfactual removal | CAWP-07 |
| FWP-R03 | `search_batch(request) -> SearchBatchResult` executes one/two-question bounded deterministic Search | PWP-X02, X03, X09 | per-question results, merged portfolio, two rounds, budgets, access and no live provider fetch | CAWP-07 |
| FWP-R04 | `rehydrate(candidates) -> CanonicalRecords` converts candidate handles to cutoff-safe canonical records | PWP-E03, M01-M06, X08, X09 | stale/deleted/hidden candidates, generation mismatch and canonical equality | CAWP-07 |
| FWP-R05 | `catch_up(request) -> ProjectionReceipt` consumes canonical outbox events into a rebuildable generation | PWP-X08 | idempotent consumption, lag/watermark and crash recovery | CAWP-08 |
| FWP-R06 | `rebuild(request) -> ProjectionReceipt` rebuilds without changing canonical bytes | PWP-X08 | delete/rebuild equivalence, generation isolation and access-safe documents | CAWP-08 |
| FWP-R07 | `status(request) -> ProjectionStatus` reports generation, watermarks, config and health without selecting it | PWP-X08, X09 | lag/health/config states, access scope and read-only repeatability | CAWP-08 |
| FWP-R08 | `pin_for_query(request) -> ProjectionQueryLease` selects one immutable generation or fails explicitly | PWP-X08, X09 | unavailable pin, generation change, no mid-run fallback and lease expiry | CAWP-08 |

### 4.5 Model, semantic-protocol and editor functions

| ID | Function and frozen effect | Primitive dependencies | Required isolated proof | Component |
|---|---|---|---|---|
| FWP-G01 | `complete(request) -> ModelResult` performs provider transport only | PWP-S02, X01 | serialization, timeout/cancel, effective-model capture, cost cap, redaction and indeterminate-send policy | CAWP-09 |
| FWP-G02 | `selected_provider_complete(request) -> ModelResult` implements one explicitly authorized provider adapter | PWP-S02, X01 | recorded/sandbox fixtures, idempotency/status capability, kill switch and disabled-default wiring | CAWP-20 |
| FWP-S01 | `render_turn(request) -> ModelRequest` renders trusted instructions and untrusted evidence separately | PWP-X02-X04, X09 | golden prompts, injection boundaries, token budget and version digest | CAWP-10 |
| FWP-S02 | `decode_turn(response) -> SemanticTurnResponse` strictly decodes context/final/unresolved envelopes | PWP-X04 | duplicate/unknown fields, action schemas, turn/search/action limits and stable safe diagnostics | CAWP-10 |
| FWP-S03 | `deliberate(request) -> SemanticTurnResponse` composes render, gateway and decode without storage authority | PWP-X01-X04 | scripted transcripts, all response paths, physical-call cap and no canonical writes | CAWP-10 |
| FWP-D01 | `validate(request) -> ValidatedEditPlan` performs the ordered structural/access/lifecycle checks | PWP-M01-M06, X02, X04, X06, S01-S04 | every ordered error, pending ownership, same-kind replacement, duplicate and malformed-plan properties | CAWP-11 |
| FWP-D02 | `apply_grounding(validated, grounding) -> GroundedEditPlan` interprets only pure matches/ambiguities/unknowns | PWP-O01-O03, M01, M02, X04 | no semantic rewriting, partial/unknown policy, replace actor removal and deterministic outcome | CAWP-11 |
| FWP-D03 | `bind(request) -> MutationPlan` allocates deterministic IDs and exact rows with all expected cutoffs | PWP-S02, M01-M06, X05, X06 | row snapshots, plan digest, action mapping, stale binding/object/semantic cutoffs and replay | CAWP-11 |

### 4.6 Workflow, answering and evaluation functions

| ID | Function and frozen effect | Primitive dependencies | Required isolated proof | Component |
|---|---|---|---|---|
| FWP-W01 | `assimilate(command) -> Outcome` sequences the approved ports under one bounded run | PWP-X01-X05, X09 | no-change, direct write, search, repair, unresolved, stale rebase, crash recovery and zero hidden writes | CAWP-12 |
| FWP-W02 | `schedule_transition(event) -> ReconciliationJob` coalesces one source/binding correction subject | PWP-E05, O03, X06 | exclusive routing, rapid decisions, tenant lease, target freeze and idempotent restart | CAWP-13 |
| FWP-W03 | `select_impact(transition) -> ImpactSet` separates mandatory direct targets from context | PWP-E03-E05, O03, M01-M06, X06 | source and binding cases, successor resolution, >16 targets, access and deterministic order | CAWP-13 |
| FWP-W04 | `reconcile_page(command) -> PageReceipt` runs admission/review through ordinary assimilation and atomic accounts | PWP-M03-M06, X05, X06 | zero-target admission, paging, unchanged basis, stale trigger, partial restart and no premature completion | CAWP-13 |
| FWP-W05 | `coverage(query) -> ReconciliationCoverage` derives pending/settled status without waiting for job creation | PWP-E05, O03, M06, X06 | head/binding advance before outbox, coalesced completion, cutoff and mismatched receipt | CAWP-13 |
| FWP-W06 | `answer(request) -> GroundedAnswerDraft` executes read-only object/context/search/model flow | PWP-X01-X03, X07, X09 | current/history/perspective/conflict/absence cases, budgets and zero canonical writes | CAWP-14 |
| FWP-W07 | `validate_answer(draft) -> ValidatedAnswerSegments` validates schema, handles, access and lifecycle only | PWP-M03, M06, X07, S03 | uncited fact, hidden support, policy revocation, wrong qualifier/coverage and no hidden entailment judge | CAWP-14 |
| FWP-W08 | `render_answer(validated) -> GroundedAnswer` renders only typed segments through trusted templates | PWP-X07 | free-form field rejection, ordered rendering, qualification/coverage/unknown templates and injection | CAWP-14 |
| FWP-W09 | `reconcile(command) -> ReconciliationOutcome` composes scheduling, impact, pages and completion through approved ports | PWP-X01, X05, X06 | source/binding outcomes, restart, page failure, stale trigger and no second semantic path | CAWP-13 |
| FWP-W10 | `answer_service(request) -> GroundedAnswer` composes draft, validation and trusted rendering read-only | PWP-X01-X03, X07, X09 | every answer path, budget, policy change, zero canonical write and exact child receipts | CAWP-14 |
| FWP-V01 | `simulate(seed, manifest) -> World` creates deterministic visible Evidence and hidden oracle state | PWP-V01, V02 | seed replay, oracle separation, vividness and scaled population checks | CAWP-15 |
| FWP-V02 | `run(request) -> EvaluationReceipt` executes cases, substitutions, faults and first-divergence capture | PWP-V01-V03 | planted defects, hidden-label denial, missing-case failure, custody and repeatability | CAWP-15 |
| FWP-V03 | `score(effects) -> Metrics` applies exact fields, approved paraphrases and blinded adjudication | PWP-V01-V03 | reviewer calibration, disagreements, missing reviews, denominators and metamorphic equivalence | CAWP-15 |
| FWP-V04 | `run_baseline(protocol) -> BaselineReceipt` executes Raw-RAG or rolling summary under the fairness vector | PWP-V02, V03 | tuning exposure, answer-budget conformance, ingestion/QA cost separation and replay | CAWP-15 |
| FWP-V05 | `compare(request) -> ComparisonReceipt` compares only compatible complete receipts | PWP-V03 | digest mismatch, incomplete population, confidence/category reporting and no unsupported status promotion | CAWP-15 |

### 4.7 Product, operations and provider-extension functions

| ID | Function and frozen effect | Primitive dependencies | Required isolated proof | Component |
|---|---|---|---|---|
| FWP-P01 | `ingest(command) -> EvidenceAppendResult` authenticates/authorizes and calls only connector/Evidence ports | PWP-S01-S04, E02, E06, X02 | schema, auth/denial, no-SQL handler, wrong capability and append receipt propagation | CAWP-16 |
| FWP-P02 | `process(command) -> RunOutcome` authorizes and schedules one assimilation request | PWP-S01-S04, X01, X02 | wrong operation/run, duplicate scheduling, kill switch and typed outcome | CAWP-16 |
| FWP-P03 | `ask(request) -> GroundedAnswer` authorizes and calls only AnswerService | PWP-S01-S04, X07 | schema, tenant/access, policy revocation, no write dependency and response propagation | CAWP-16 |
| FWP-P04 | `inspect(query) -> ScopedRecords` exposes Evidence/provenance/history/run status through read ports | PWP-S01-S04, E03, M01-M06, X01 | hidden/wrong-tenant/overbroad query denial, pagination and redaction | CAWP-16 |
| FWP-P05 | `resolve_source_head(command) -> HeadReceipt` authorizes one source-head decision | PWP-S01-S04, E04-E06 | wrong operation/source/tenant, command replay and audit trail | CAWP-16 |
| FWP-P06 | `register_object(command) -> ObjectRecord` authorizes one Object registration | PWP-S01-S04, O01, O02 | wrong policy/source/tenant, command conflict and audit trail | CAWP-16 |
| FWP-P07 | `merge_objects(command) -> ObjectMergeReceipt` authorizes one Object merge | PWP-S01-S04, O01, O04 | wrong scope, cycle/conflict propagation and audit trail | CAWP-16 |
| FWP-P08 | `correct_binding(command) -> BindingCorrectionReceipt` authorizes one binding correction | PWP-S01-S04, O03 | wrong scope/expected decision, replay and audit trail | CAWP-16 |
| FWP-P09 | `replay(command) -> RunOutcome` re-enters one frozen eligible run without repeating external work | PWP-S01-S04, X01, X05 | wrong run/config, receipt recovery, zero duplicate provider/retrieval calls and audit trail | CAWP-16 |
| FWP-P10 | `request_reconciliation(command) -> ReconciliationOutcome` authorizes one typed correction transition | PWP-S01-S04, X06 | wrong transition/target, duplicate scheduling, pending state and audit trail | CAWP-16 |
| FWP-P11 | `control_connector(command) -> ControlReceipt` pauses/resumes one connector or dead-letter item | PWP-S01-S04, E07 | wrong connector/tenant, replay, resume position and no canonical edit | CAWP-16 |
| FWP-P12 | `run_connector_worker(item) -> WorkerReceipt` executes one delivery/outbox checkpoint unit | PWP-E06, E07, X01 | ordering, crash/restart, dead-letter handoff, graceful shutdown and idempotency | CAWP-16 |
| FWP-P13 | `run_semantic_worker(item) -> WorkerReceipt` executes one assimilation or reconciliation unit | PWP-O03, X01, X06 | lease/fencing, restart, typed terminal result and no double schedule | CAWP-16 |
| FWP-P14 | `run_projection_worker(item) -> WorkerReceipt` executes one projection catch-up/rebuild unit | PWP-X01, X08 | crash/restart, generation isolation, dead letter and idempotency | CAWP-16 |
| FWP-P15 | `emit_observability(event) -> AuditReceipt` records redacted trace/metric/log data only | PWP-S03, X01 | secret/private-content redaction, access inheritance, metric completeness and no truth-store behavior | CAWP-16 |
| FWP-P16 | `set_kill_switch(command) -> ControlReceipt` stops new provider/assimilation attempts under explicit authority | PWP-S04, X01 | tamper/wrong scope, activation latency, in-flight fail-closed and audit completeness | CAWP-16 |
| FWP-P17 | `backup(command) -> BackupReceipt` creates one verified canonical backup | PWP-E03-E06, O01-O04, M01-M06, X05 | consistency point, encryption/access, receipt digest and acknowledged-state inclusion | CAWP-16 |
| FWP-P18 | `restore(command) -> RestoreReceipt` restores one verified backup into an approved target | PWP-E03-E06, O01-O04, M01-M06, X05 | wrong target/authority, byte/effect equality, RPO/RTO and post-restore checks | CAWP-16 |
| FWP-P19 | `migrate(command) -> MigrationReceipt` performs one reviewed forward schema migration | PWP-S02, S04, X05 | fresh/upgrade fixtures, interruption/restart, corrective forward migration and no destructive down migration | CAWP-16 |
| FWP-P20 | `rollback_application(command) -> RollbackReceipt` selects one schema-compatible prior app or fails closed | PWP-S02, S04, X05 | compatibility matrix, wrong artifact/authority, canonical read/write checks and roll-forward recovery | CAWP-16 |
| FWP-CS01 | Slack `normalize` implements FWP-C01 for one workspace/source-instance contract | PWP-E01-E07, X09 | message/thread/edit/delete golden fixtures and access/source identity mapping | CAWP-17 |
| FWP-CS02 | Slack `poll_or_receive` implements FWP-C02 | PWP-E01, E07 | authorized sandbox pagination/backfill/live delivery/rate-limit/outage tests | CAWP-17 |
| FWP-CS03 | Slack `advance_checkpoint` implements FWP-C03 | PWP-E06, E07 | batch crash boundaries, replay and resume tests | CAWP-17 |
| FWP-CS04 | Slack `coverage_snapshot` implements FWP-C04 | PWP-E07, X09 | workspace/channel coverage, known gaps and frozen health | CAWP-17 |
| FWP-CJ01 | Jira Cloud `normalize` implements FWP-C01 for one site/project topology | PWP-E01-E07, X09 | issue/comment/workflow/edit/delete golden fixtures and access/source identity mapping | CAWP-18 |
| FWP-CJ02 | Jira Cloud `poll_or_receive` implements FWP-C02 | PWP-E01, E07 | authorized sandbox pagination/backfill/live delivery/rate-limit/gap tests | CAWP-18 |
| FWP-CJ03 | Jira Cloud `advance_checkpoint` implements FWP-C03 | PWP-E06, E07 | batch crash boundaries, replay and resume tests | CAWP-18 |
| FWP-CJ04 | Jira Cloud `coverage_snapshot` implements FWP-C04 | PWP-E07, X09 | site/project coverage, known gaps and frozen health | CAWP-18 |
| FWP-CG01 | GitHub `normalize` implements FWP-C01 for one installation/repository topology | PWP-E01-E07, X09 | issue/PR/comment/event/edit/delete golden fixtures and access/source identity mapping | CAWP-19 |
| FWP-CG02 | GitHub `poll_or_receive` implements FWP-C02 | PWP-E01, E07 | authorized sandbox pagination/backfill/webhook/rate-limit/gap tests | CAWP-19 |
| FWP-CG03 | GitHub `advance_checkpoint` implements FWP-C03 | PWP-E06, E07 | batch crash boundaries, replay and resume tests | CAWP-19 |
| FWP-CG04 | GitHub `coverage_snapshot` implements FWP-C04 | PWP-E07, X09 | installation/repository coverage, known gaps and frozen health | CAWP-19 |

## 5. Component assembly work packages

A CAWP contains no new domain rule. It proves that an approved set of FWPs implements exactly one Section 6 component behind its public ports, owns only its declared state and passes one reusable conformance suite. If assembly requires new behavior, work returns to a PWP or FWP rather than hiding the behavior in wiring.

Every CAWP receipt binds its PWP/FWP receipts, public API digest, owned tables, implementation selector, configuration, CAWP-owned assertion IDs and conformance results. Every CAWP is approval-class `critical`.

| ID | Component assembly | Required FWP receipts | Assembly proof | Parent scheduling packages |
|---|---|---|---|---|
| CAWP-01 | Access Policy | A01-A04 | deny-by-default port conformance and capability noninterference | WP2, WP16 |
| CAWP-02 | Connector SDK and synthetic adapter | C01-C04 | synthetic connector conformance and SDK contract kit | WP3 |
| CAWP-03 | Evidence Ledger | E01-E06 | reference/PostgreSQL equivalence, table ownership and Evidence fault matrix | WP4 |
| CAWP-04 | Object Registry and Resolver | O01-O06 | deterministic/scripted resolver conformance, table ownership and Object/binding fault matrices | WP5 |
| CAWP-05 | Canonical Semantic Memory | M01-M10 | reference/PostgreSQL equivalence, state-machine properties and full semantic transaction matrix | WP6 |
| CAWP-06 | Run Journal and Working Memory | J01-J07 | assimilation/question transition conformance, recovery and retention/redaction | WP7 |
| CAWP-07 | Bootstrap and Retrieval | R01-R04 | deterministic candidate-to-canonical conformance, budgets and hidden-record noninterference | WP8 |
| CAWP-08 | Derived Projections | R05-R08 | rebuild/pin/catch-up conformance with deletion equivalence | WP8A |
| CAWP-09 | Model Gateway core and scripted adapter | G01 | scripted gateway conformance with zero external provider authority | WP9 |
| CAWP-10 | Semantic Protocol | S01-S03 | prompt/decoder/reasoner transcript conformance under scripted gateway | WP9 |
| CAWP-11 | Memory Editor | D01-D03 | validation/grounding/binding differential and property suite | WP10 |
| CAWP-12 | Assimilation Coordinator | W01 | sequencing-only architecture proof plus direct/adaptive workflow suite | WP11 |
| CAWP-13 | Reconciliation | W02-W05 and W09 | source/binding correction, paging, coverage and restart suite | WP12 |
| CAWP-14 | Grounded Answering | W06-W08 and W10 | read-only dependency proof, citation/render and QA suite | WP13 |
| CAWP-15 | Evaluation | V01-V05 | oracle isolation, custody, scoring, baseline and receipt conformance | WP14 |
| CAWP-16 | Product and Operations | P01-P20 | API/worker/observability/recovery composition and operations suite | WP16 |
| CAWP-17 | Slack connector extension | CS01-CS04 plus CAWP-02 SDK receipt | provider-specific connector conformance and sandbox N11 receipt | WP15 |
| CAWP-18 | Jira Cloud connector extension | CJ01-CJ04 plus CAWP-02 SDK receipt | provider-specific connector conformance and sandbox N11 receipt | WP15 |
| CAWP-19 | GitHub connector extension | CG01-CG04 plus CAWP-02 SDK receipt | provider-specific connector conformance and sandbox N11 receipt | WP15 |
| CAWP-20 | Selected live-model adapter extension | G02 plus CAWP-09 gateway contract receipt | provider protocol/sandbox conformance, kill-switched by default | WP9A |

### 5.1 Public-port coverage audit

| Component | Public methods/effects and their owning FWP |
|---|---|
| Access Policy | `can_read` A04; `combine_basis` A03; `authorize` A01; capability issuance A02 |
| Connector SDK | `normalize` C01; `poll_or_receive` C02; durable checkpoint C03; coverage `snapshot` C04 |
| Evidence Ledger | `append` E01 with head selection E02; `get` E03; `revisions` E04; `source_context` E05; authorized head resolution E06 |
| Object Registry/Resolver/Grounder | `register` O01; `get_many` O02; `resolve` O03; `correct_binding` O04; `merge` O05; `ground` O06 |
| Canonical Semantic Memory | action effects M01-M04; `current` M05; `history` M06; `affected_by` M07; writer `commit` M08; `commit_for_run` M09; reader `get` M10 |
| Run Journal | assimilation/question `begin_or_load` J01/J02; `append_transition` J03; `expose` J04; attempt/budget audit J05; `mark_terminal` J06; receipt repair J07 |
| Bootstrap/Retrieval | environment freeze R01; Bootstrap `build` R02; `search_batch` R03; canonical rehydration R04 |
| Projection Service | `catch_up` R05; `rebuild` R06; `status` R07; `pin_for_query` R08 |
| Model Gateway | scripted/core `complete` G01; selected provider implementation G02 |
| Semantic Protocol | prompt render S01; strict decode S02; `deliberate` S03 |
| Memory Editor | `validate` D01; grounding interpretation D02; `bind` D03 |
| Assimilation | public `assimilate` W01 |
| Reconciliation | schedule/impact/page internals W02-W04; `coverage` W05; public `reconcile` W09 |
| Grounded Answering | draft W06; structural validation W07; trusted rendering W08; public `answer` W10 |
| Evaluation | simulation V01; public `run` V02; effect scoring V03; baseline run V04; public `compare` V05 |
| Product and Operations | each authenticated command, worker, observability, control and recovery operation is separately P01-P20 |

This audit must remain complete under contract lint: every public method has exactly one FWP owner, and every FWP names exactly one CAWP. Adding a public method without a new or explicitly revised FWP fails WP0/CI.

## 6. Integration implementation work packages

An IWP proves one observable composition increment on the authoritative tree. It owns integration fixtures and orchestration tests only; it never owns a primitive, production function or canonical table.

Every IWP must:

1. bind exact accepted PWP, FWP and CAWP receipt digests;
2. name one behavior, starting state, input and expected checkpoints;
3. use real selected non-model implementations, with only explicitly declared scripted model/source boundaries;
4. declare exclusions so its claim cannot expand silently;
5. include the smallest relevant failure/restart and access case;
6. prove the intended intermediate component was load-bearing when that matters;
7. run from a clean disposable environment using `make slice SLICE=N#`; optional provider-calling N7A instead uses protected `make assay-early` and cannot run in default CI;
8. emit one immutable `integration_accepted` or `integration_failed` receipt; and
9. require an explicit acceptance decision before its dependent IWP begins; and
10. own only composition assertions while binding the lower assertion receipts it relies on. Every IWP is approval-class `critical`.

### IWP-N0 — Executable control and first contract frontier

- **Behavior:** the executable package-control system validates, the complete v1 inventory is visible, and CFR-A freezes only the scope/access/source/Evidence definitions needed for N1/N2.
- **Requires:** approved CFR-A definitions; draft manifests for every later PWP/FWP/CAWP/IWP with unresolved choices explicit rather than silently delegated.
- **Implements:** manifest schemas, package state transitions, approval classes, assertion ownership, dependency/invalidation lock, receipt writer, schema round trips, dependency-cycle/missing-receipt checks and two-reader behavior prediction for CFR-A.
- **Excludes:** runtime or persistence claim.
- **Tests:** unknown versions/fields, malformed values, illegal state transitions, invalid approval batching, duplicate/unowned assertions, digest drift, undeclared invalidation, over-horizon definition locks and conflicting CFR-A reader interpretations.
- **Receipt:** `artifacts/integration/N0/CFR-A/<contract_digest>/<run_id>/receipt.json`; later frontiers issue sibling immutable CFR receipts before their consumers begin.
- **Acceptance unlocks:** N1/N2 leaf implementation and CFR-B definition review only. It does not freeze or authorize the rest of v1.

### IWP-N1 — Raw normalization

- **Behavior:** one frozen synthetic `SourceOccurrence` becomes exactly one canonical `EvidenceCandidate`.
- **Requires:** accepted CFR-A; PWP-S01-S03, PWP-E01-E02; FWP-C01; CAWP-02 synthetic normalizer assembly.
- **Implements:** only the synthetic normalization route and its golden bytes.
- **Excludes:** database, Object, Proposition, model and semantic decisions.
- **Tests:** valid upsert/delete/correction envelopes, malformed payload, stable/volatile digest fields, source-instance isolation and zero-semantic-inference assertion.
- **Receipt:** exact raw/candidate/digest bytes plus CAWP-02 receipt.
- **Acceptance unlocks:** IWP-N2.

### IWP-N2 — Evidence durability

- **Behavior:** the accepted N1 candidate commits idempotently to real PostgreSQL as immutable Evidence with the correct head and exclusive route.
- **Requires:** N1 and accepted CFR-A; PWP-E03-E07; FWP-E01-E06; CAWP-01 and CAWP-03.
- **Implements:** schema/migration, append, head selection, receipt/outbox and scoped read path.
- **Excludes:** Object and Proposition work.
- **Tests:** duplicates, changed payload, concurrent delivery, patch gap, full-snapshot gap policy, out-of-order history, crash after each statement and acknowledgement loss.
- **Receipt:** Evidence/head/outbox/version digests and fault-matrix result.
- **Acceptance unlocks:** IWP-N3 and Evidence-dependent FWP development.

### IWP-N3 — Identity grounding

- **Behavior:** N2 Evidence resolves exact source identities/aliases, records one selected binding decision and produces a pure grounding result.
- **Requires:** N2 and accepted CFR-B; PWP-O01-O04; FWP-O01-O06; CAWP-04.
- **Implements:** registration/lookup/resolution/binding/merge/grounding through Object public ports.
- **Excludes:** automatic Object invention, Proposition creation and model-backed resolver selection.
- **Tests:** exact source ref, unique/ambiguous alias, unresolved mention, concurrent initial binding, selected-as-of cutoff, merge root and actor-removal grounding.
- **Receipt:** Object/binding versions, selected decision and grounding result digests.
- **Acceptance unlocks:** semantic-memory FWPs and IWP-N4.

### IWP-N4 — Durable no-change deliberation

- **Behavior:** durable Evidence and Objects enter one run, deterministic Bootstrap reaches the scripted semantic protocol, and `no_change` completes without a semantic commit.
- **Requires:** N3 and accepted CFR-C; PWP-X01-X04/X09; FWP-J01/J03-J07, R01-R02, S01-S03, W01; CAWP-06, CAWP-07, CAWP-09 scripted, CAWP-10 and CAWP-12 direct subset.
- **Implements:** exact-trigger Bootstrap, run state, handle exposure, scripted gateway/protocol and coordinator no-write branch.
- **Excludes:** Memory Editor, semantic mutation, adaptive Search, Reconciliation and QA.
- **Tests:** exact state transitions, Evidence survives, no `memory_commits`, replay, timeout/unresolved and policy/config digest mismatch.
- **Receipt:** run/turn/context/output/terminal digests with zero semantic rows and zero external calls.
- **Acceptance unlocks:** IWP-N5.

### IWP-N5 — Direct remember

- **Behavior:** one scripted `remember` crosses Validator, Grounder, Binder and the real Semantic Ledger atomically.
- **Requires:** N4 and accepted CFR-C; PWP-M01-M03/M06/X05; FWP-M01/M05/M08/M09, D01-D03; CAWP-05 and CAWP-11.
- **Implements:** minimal valid write path only.
- **Excludes:** support, replacement, retirement, Search and QA.
- **Tests:** source-claim and synthesis fixtures, sufficient basis, access label, Object links, exact rows, transaction faults, replay and lost response recovery.
- **Receipt:** action, plan, commit and canonical row digests.
- **Acceptance unlocks:** IWP-N5R.

### IWP-N5R — Deterministic current-fact readback

- **Behavior:** the exact Proposition committed by N5 is read through canonical current/Proposition/Evidence public ports and represented as one typed, visibly cited source-qualified fact segment using the final PWP-X07 schema.
- **Requires:** N5; CFR-C; PWP-X07; FWP-A04, E03, M05 and M10; CAWP-01/03/05.
- **Implements:** an integration-only readback probe and segment-schema fixture. It is not a runtime AnswerService, owns no product port or table and is removed from authoritative composition after producing its receipt; N10 later proves the real CAWP-14 path.
- **Excludes:** Grounded Answering component implementation, QuestionRun, Search, history, perspective conflict, reconciliation coverage, absence claims, live model and any canonical write.
- **Tests:** exact Proposition/Evidence/segment bytes, hidden Evidence denial, missing citation rejection, citation counterfactual removal and before/after canonical database equality.
- **Receipt:** query/Proposition/Evidence/typed-segment digests plus a zero-write proof and architecture proof that no readback service entered runtime composition.
- **Acceptance unlocks:** IWP-N6. No component may retain or expose the integration probe as a second answer path.

### IWP-N6 — Complete edit engine

- **Behavior:** `support`, `replace` and `retire` plus multi-action batches preserve every semantic-memory invariant.
- **Requires:** N5R and accepted CFR-C; PWP-M04-M06; FWP-M02-M09 and full FWP-D01-D03; full CAWP-05/CAWP-11.
- **Implements:** all approved action effects, exact duplicate/current/history and atomic batch handling.
- **Excludes:** adaptive Search and Reconciliation orchestration.
- **Tests:** same-kind replace, actor removal, one successor, no resurrection, no inverse on retire, obsolete/access-incompatible basis, duplicate after grounding, concurrent targets and full rollback.
- **Receipt:** reference/PostgreSQL differential, property/mutation and fault-matrix results.
- **Acceptance unlocks:** IWP-N7 and correction function implementation.

### IWP-N7 — One adaptive Search

- **Behavior:** turn 1 requests one question, real Search returns a bounded portfolio, and that result changes the final N5/N6 plan.
- **Requires:** N6 and accepted CFR-D; PWP-X03/X09; FWP-R03-R04 and adaptive FWP-W01; full CAWP-07/CAWP-12.
- **Implements:** one Search round with one question.
- **Excludes:** second question/round, repair, reconciliation and live model.
- **Tests:** candidate ordering, canonical rehydration, access, token budget and counterfactual removal/restoration proving the result is load-bearing.
- **Receipt:** question/result/portfolio/final-plan digests plus counterfactual proof.
- **Acceptance unlocks:** IWP-N8 and, only with separate provider authority, optional IWP-N7A.

### IWP-N7A — Optional early thesis assay

- **Behavior:** on six frozen open-development cases, the selected real model proposes semantic effects first from authorized gold context and then from the accepted N7 Retrieval result; the harness scores both without granting any canonical mutation capability.
- **Requires:** N7; CFR-D; the selected CFR-I provider contract; accepted WP9A/CAWP-20 adapter receipt; accepted CAWP-07/09/10 runtime receipts; and the WP14D-A scenario/effect-matcher/cost-audit receipt.
- **Implements:** a disposable, nonqualifying model/retrieval assay only. Each case uses at most three logical model calls in each of two context conditions. If `A` is the proved maximum physical attempts per logical call, authority must preauthorize exactly the worst-case ceiling `36 * A` plus a monetary cap; an adapter without a proved `A` is `not_authorized`.
- **Excludes:** sealed cases, QA quality, canonical writes, pilot data, connector breadth, qualification, deployment and architecture expansion.
- **Tests:** zero Ledger capability, principal-visible handles only, wrong-target/invented-Object/access catastrophe detection, exact call/cost accounting, gold-context first divergence and real-retrieval substitution.
- **Directional gate:** zero access, wrong-target, partial-write or invented-Object catastrophes; governed-effect macro-F1 at least 0.70 with gold context; and no more than a 0.15 absolute drop with real Retrieval. Thresholds and the six-case manifest freeze before calls.
- **Receipt:** immutable `early_thesis_assay_passed`, `early_thesis_assay_failed` or `early_thesis_assay_not_authorized`, binding all bytes, cases, calls, effects and costs. N8 may proceed regardless. A pass may unlock implementation of exactly one authority-selected WP15 connector, never qualification or the three-connector bundle; a failure blocks external connector breadth until a behavior-changing repair, provider-free N7 rerun and a fresh N7A or later WP14A pass.

### IWP-N8 — Bounded deliberation

- **Behavior:** the complete three-turn/two-round/four-question protocol always writes one final atomic batch or terminates safely.
- **Requires:** N7 and accepted CFR-D; full FWP-J01-J07/R01-R04/S01-S03/D01-D03/W01 and CAWP-06/07/09/10/11/12. N7A is optional and never a core dependency.
- **Implements:** all bounded Search, structural repair, exhaustion, stale-rebase and indeterminate-transport paths.
- **Excludes:** real provider qualification and Reconciliation.
- **Tests:** every legal transcript, invalid tool order, final-turn Search rejection, caps, safe diagnostic repair, no intermediate writes, lease loss and rebase limit.
- **Receipt:** transcript/state/action/call-count/effect digests for every branch.
- **Acceptance unlocks:** IWP-N9, WP14D-B semantic-evaluator work and independent sealed-semantic population materialization.

### IWP-N9 — Source and binding correction

- **Behavior:** one source revision and one selected-binding correction each mark affected memory pending, admit the new decision, review every direct target and preserve history/unaffected bytes.
- **Requires:** N8 and accepted CFR-E; PWP-X06; FWP-O04, M05-M08, W02-W05 and W09; CAWP-13.
- **Implements:** typed correction scheduling, deterministic impact, admission, paging, target accounts, completion and coverage.
- **Excludes:** QA generation beyond coverage assertions.
- **Tests:** zero/many targets, >16 targets, rapid coalescing, sole/independent basis, binding same/different grounding, trigger change mid-page, partial restart and pending-before-job visibility.
- **Receipt:** old/new decision, target-set/page/account/completion and unaffected-state digests.
- **Acceptance unlocks:** IWP-N10.

### IWP-N10 — Grounded question answering

- **Behavior:** a question over N9 memory returns only typed, visibly supported and coverage-qualified segments with zero canonical writes.
- **Requires:** N9 and accepted CFR-F; PWP-X07; FWP-J02, R01-R04, W05-W08 and W10; CAWP-14.
- **Implements:** current, history, perspective, conflict, reasons, change and qualified-absence answer paths.
- **Excludes:** live-model quality claim and memory mutation.
- **Tests:** every factual segment cited, hidden handle denial, pending correction coverage, connector gaps, policy revocation before release, prompt injection and before/after database equality.
- **Receipt:** question-run/context/search/segment/citation/render digests and zero-write proof.
- **Acceptance unlocks:** WP14D-B completion, WP14A, IWP-N11/IWP-N12 development and independent sealed-QA/biography population materialization.

### IWP-N11 — Connector operations

- **Behavior:** a connector performs backfill, live update, edit/delete, gap/restart and the accepted N2-N10 path.
- **Requires:** N10 and accepted CFR-G; FWP-P01-P16 and CAWP-16; CAWP-02 synthetic or one separately accepted CAWP-17 Slack, CAWP-18 Jira Cloud or CAWP-19 GitHub extension.
- **Implements:** one connector/source instance per receipt; synthetic is mandatory for core.
- **Excludes:** transfer of one connector's qualification to another.
- **Tests:** auth/scope, pagination, checkpoint, outage/dead letter, edit/delete, access mapping, redaction and complete end-to-end replay.
- **Receipt:** `connector_slice_accepted` binding connector, authority profile, core receipts and exact config.
- **Acceptance unlocks:** synthetic core surface or that connector's separate qualification.

### IWP-N12 — Long-horizon composed system

- **Behavior:** exact Company90 and CompanyYear manifests traverse the authoritative provider-free path, rebuild projections, answer questions and run both baseline pipelines.
- **Requires:** N0-N11 synthetic plus N5R and accepted CFR-H; CAWP-08, CAWP-15 and CAWP-16; FWP-R05-R08/V01-V05/P17-P20. N7A is not required.
- **Implements:** scaled provider-free composition, faults, biographies, baselines, recovery and clean receipt aggregation.
- **Excludes:** real-model comparative-quality, pilot, production and activation claims.
- **Tests:** complete sealed provider-free populations, counterevidence/required-context gates, projection deletion/rebuild, load, backup/restore, metamorphic variants and fairness-vector conformance.
- **Receipt:** `integrated_provider_free_candidate` child-receipt graph; WP17 still performs the clean-snapshot release decision.
- **Acceptance unlocks:** WP17 release proof and, after exact adapter composition, WP18.

## 7. Traceability and authority dashboard

The generated dashboard is not a second plan. It is a view over the four canonical manifests and dependency lock. For each row it shows definition, implementation, isolated proof, composed proof, accepted digest and invalidated dependents.

| Concept under control | Primitive packages | Function packages | Component assembly | First integration | Full correction/read proof |
|---|---|---|---|---|---|
| Source occurrence and Evidence | E01-E07 | C01-C04, E01-E06 | CAWP-02/03 | N1/N2 | N9/N11/N12 |
| Object identity | O01-O04 | O01-O06 | CAWP-04 | N3 | N9/N10 |
| Proposition and grounding | M01-M03 | M01, O06, D01-D03 | CAWP-05/11 | N5 | N9/N10 |
| Support/supersession/retirement/currentness | M03-M06 | M02-M06/M08 | CAWP-05 | N6 | N9/N10/N12 |
| Run, authority and recovery | S01-S04, X01-X02/X05 | A01-A04, J01-J07, M09 | CAWP-01/06 | N4/N5 | N8/N12 |
| Context and Search | X03/X08/X09 | R01-R07 | CAWP-07/08 | N4/N7 | N10/N12 |
| Reconciliation | X06 | O04, W02-W05 | CAWP-13 | N9 | N10/N12 |
| Typed cited segment/readback | X07 | A04, E03, M05, M10 | integration-only probe; no CAWP | N5R | N10/N12/WP18 through CAWP-14 |
| Answering | X07 | J02, W06-W08, W10 | CAWP-14 | N10 | N12/WP18 |
| Evaluation and baselines | V01-V03 | V01-V05 | CAWP-15 | N12 | WP17/WP18 |

### 7.1 Authority review packet

Before requesting approval, the owner supplies a compact packet:

```text
package ID and one-sentence purpose
contract frontier and approval class
plain-language definition/effect
what it explicitly does not mean or do
dependency receipt digests
public schema/API diff
state/table effects
five representative examples
three dangerous counterexamples
test list and exact command
owned assertion IDs and referenced lower receipts
failure/recovery behavior
downstream receipts invalidated by later change
implementation estimate and writable paths
```

The authority can approve the definition, approve implementation, accept the proof, reject it or request a split. Silence is not approval.

### 7.2 Controlled execution order

The default approval sequence is:

```text
Gate A — control mechanism plus scope/access/source/Evidence primitives -> N0, N1, N2
Gate B — Object primitives/functions -> N3
Gate C — Proposition/provenance/currentness plus direct readback -> N4, N5, N5R, N6
Gate D — context/protocol/editor functions -> N7, optional N7A, N8
Gate E — correction work primitives/functions -> N9
Gate F — answer primitives/functions -> N10
Gate G — connector/operations functions -> N11
Gate H — evaluation/projection/scale functions -> N12, WP17
Gate I — separately authorized CAWP-17/18/19 connectors, CAWP-20 real-model adapter and production extensions
```

Within a gate, independent FWP implementations may run in parallel only after that gate's Contract Frontier Receipt accepts all shared PWP definitions. Integration stays sequential except that optional N7A is an authority-gated assay that does not block N8. A lane may not consume another lane's unaccepted bytes, and the authority may stop after any package without leaving the repository in an ambiguous claimed state. Definition review never advances more than one frontier beyond the active implementation gate.

### 7.3 Two concrete control examples

**Supersession:** first approve PWP-M04's definition that supersession is one-way, same-kind, single-successor and nonreactivating. Only then may FWP-M03 implement `replace`. CAWP-05 proves that implementation inside Semantic Memory without adding another lifecycle edge. IWP-N6 proves direct replacement, IWP-N9 proves replacement during correction, and IWP-N10 proves current/history answers. Changing “retiring a successor does not revive its predecessor” later visibly invalidates all five receipts.

**Binding correction:** first approve PWP-O03's single append-only decision chain and expected-current correction rule. FWP-O04 then implements only the correction command/receipt/outbox. CAWP-04 proves Object Registry behavior. IWP-N3 proves ordinary binding, IWP-N9 proves correction and affected-memory repair, and IWP-N10 proves pending coverage in answers. An agent cannot alter Proposition Object links directly to make the integration pass.

## 8. Definition of controlled completion

The fine-grained implementation is complete only when:

1. every required PWP is definition-approved, implemented, isolated-proven and accepted;
2. every required FWP is bound to the exact accepted PWP digests and has an isolated receipt;
3. every required CAWP contains only accepted FWPs, owns only declared state and passes conformance;
4. required IWP-N0 through IWP-N12, with mandatory IWP-N5R inserted after N5, pass sequentially on one exact tree;
5. the dependency lock has no stale, missing, failed or unaccepted receipt;
6. the traceability dashboard maps every requirement to exactly one owning package and at least one proof;
7. parent WP completion is computed from leaf receipts rather than asserted manually; and
8. optional IWP-N7A, provider, connector, pilot and production packages remain separately visible and cannot be mistaken for core completion; and
9. every accepted package has one approval class and every normative assertion has exactly one owning proof layer.
