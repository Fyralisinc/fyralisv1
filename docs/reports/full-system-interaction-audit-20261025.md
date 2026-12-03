# Full-system interaction audit — 2026-10-25

The audit now starts from the current system, rather than the latest Alpen failure. It finds
independent problems in source ingestion, inquiry identity, human-answer processing, capability
history, authority, provider adapters, HTTP delivery and scheduling. Improving the assimilation
prompt alone cannot resolve them.

The recurring cause is **incompatible contracts between components that are individually guarded**.
The effective contract includes meaning and scope, supported states, authority, payload limits,
time, durable effects and recovery. Those parts are maintained in different places. Local admission
can correctly reject an input while the system has already promised that interaction, performed
part of it, or made legitimate work unreachable. Earlier component proofs did not establish the
whole interaction's success or progress.

This is a broad source/interaction investigation with bounded executable probes, **not a completed
qualification of every function or every possible interaction**. The remaining coverage is explicit
below. No product fixes are claimed here. The stopped Alpen run stays stopped.

## Scope, source and lifecycle

Candidate checkout: `codex/alpen-harness-live-loop-20261024`, HEAD
`3bdd37ceb5c26fdd11249e066818440daf4e87d3`, including its preserved dirty changes. Do not transfer
these observations to local-main, another checkout, or the frozen v8 runtime by branch name alone.

[The plan](../plans/full-system-interaction-audit-20261025.md) defines the audit unit and owners.
The source census accounts for **339 runtime Python files across 15 packages, 197 operator scripts,
79 frontend files and 159 SQL migrations**. It extracts 52 RuntimeApplication fields, 61
cross-component import pairs, model producers, native tool registrations, HTTP roots, workers,
codecs and concrete domain edges. Imports and AST calls identify candidates; they do not prove
actual dynamic execution or correctness.

The merged [coverage ledger](../../artifacts/full-system-interaction-audit-20261025/coverage-closeout.json)
binds all 774 source hashes with zero drift during this audit. The initial pass inspected selected
spans in 195 runtime files; further source reviews expanded this to **321 runtime files**, five
operators and four frontend files. The remaining 18 runtime files are package export modules:
AST classification finds only imports, assignments/export-list extensions and docstrings there,
without treating their imported implementations as proved. The other 192 operators and 75 frontend
files remain structural-only. Migration order/DDL was inventoried and four receipt/trigger files
received selected source inspection; no migration was applied. Large files are not certified
because one branch was read. The initial and intermediate coverage snapshots remain preserved.

| Owner ledger | Interaction coverage | What it establishes |
| --- | --- | --- |
| [Foundation](../../artifacts/full-system-interaction-audit-20261025/foundation-inventory.json) | 20 boundary families: Evidence, sources, identity, State, Memory, Retrieval, tools and artifacts | Named contracts/variants and selected source branches; specific pure controls only |
| [Domain](../../artifacts/full-system-interaction-audit-20261025/domain/inventory.json) | Initial 20 families, 43 domain edges, 96 files; 299 whole and 61 partial function inspections | Initial ledger explicitly leaves 698 functions structural-only; the later 26-file supplement adds reviewed ranges and another counterexample, without summing overlapping function coverage |
| [Protocol](../../artifacts/full-system-interaction-audit-20261025/protocol/inventory.json) | 32 dispatch/delegation producers, 39 MCP registration sites, 23 supported branches | Native/stateless/atomic/rebased/compatibility codecs and adapter joins; named SDK/compiler/runner controls |
| [Operations](../../artifacts/full-system-interaction-audit-20261025/operations/inventory.json) | 33 edges, 52 runtime fields, 21 HTTP roots/111 path predicates, 12 workers, 266 decode sites | Current configuration expressions and selected service/API/worker joins; three in-memory boundary probes |

The owner counts overlap and must not be summed into a unique interaction count. All 52 runtime
fields are accounted for: 51 explicit constructor bindings plus default `work_installation=None`,
conditionally supplied by `CompanyWorkInstallation.bind`. Dynamic provider selection, callbacks,
SQL effects and deployed host bindings remain separately named proof obligations.

Source supplements include all fourteen Answering modules plus six shared Question/prompt modules;
26 domain/store/admission/recovery seams; 28 workflow/source/installation/product seams; all eight
remaining thin HTTP adapters; and 45 foundational source/identity/retrieval/SQL surfaces. They record
the exact inspected and unexamined ranges. Even within inspected modules, unexamined functions and
all unexecuted transitions remain open; source breadth is not a behavioral completeness claim.

Added: audit scripts, source/edge/inspection ledgers, pure probes and receipts, this report and a
plan. Modified: current-position, journey and reusable learning records. Added/modified product
runtime, contracts, schemas, migrations, configuration, frontend or schedulers: **none**.
Superseded/retired/deleted runtime paths, data or compatibility contracts: **none**. Existing
uncommitted work, failed artifacts, historical decisions and unfinished run evidence are preserved.
No feature flag, dual writer, new reviewer, new store or compatibility layer is introduced.

## Full product loops, including paths without recent failures

| Intended loop | Current components and important distinctions | Present audit / remaining proof |
| --- | --- | --- |
| Source → company understanding | Capture/custody → normalization → Evidence receipt/head/outbox → identity/grounding → assimilation/reconciliation → State/Memory → Retrieval | Source/receipt namespace counterexample; revision controls pass. Real capture, grounding, canonical publication and source-quality preservation across all adapters are not executed here. |
| Goal → informed action → later observation | Goal → Gap → Next → human decision/authority or question → expectation/Work → outcome → separate intake → updated Gap/Learning | 43 domain joins enumerate these alternatives. Inferred Goal adoption is deliberately absent; decision authority cannot be inferred from knowledge. Full native lifecycle/retry and semantic outcome quality remain unqualified. |
| Capability gap → right person → answer → learned capability → reassessment | Capability/Request assessment → canonical inquiry → evidence-backed Person role → attributed immutable answer → assimilation/Learning → versioned capability → linked Request review | Distinct-scope inquiry and late-answer counterexamples expose lost obligations/partial continuation. No employee is contacted; no answer is invented. Actual DB/API execution and races remain open gates. |
| Request → authorized execution → accepted outcome | Description/feasibility → commitment/resources → current binding/preparation → Work plan → granted tool/action journal → report → customer acceptance → outcome learning | Worker starvation and HTTP size mismatch reproduced; seven local WorkRunner wire cases pass. Work completion does not imply Request fulfillment; live effects/reservations remain unqualified. |
| Changed or revoked evidence → every dependent read and future decision | Evidence visibility/head → identity family/State support → capability/Goal currentness → saved/current Ask, Request and Work → reauthorization or stale result | Existing guards and SQL change triggers inspected. One identity-reader parity concern remains unproved; no claim of a security failure. Every cross-reader revocation/restart schedule still needs native execution. |
| Completion cadence → recurring improvement | Five completed batches → eligible Learning job → explicit host poll → research/identity/Goal review → bounded yield/continuation → independent later outcome | Worker construction and eligibility are separate from scheduler activation. A durable running job can be yielded with no live process. No stopped job is resumed and no new model-quality result is claimed. |

## Reproduced contract failures and policy incompatibilities

These eleven groups are independent of the latest stopped batch. Pure probes use the actual named
contracts/functions with injected IO where stated. They are not PostgreSQL, model or production
proof. Exact reproductions, controls and limits are retained alongside the ledgers.

| ID | Violated requirement and affected paths | Executed evidence | Smallest repair direction and required successful gate |
| --- | --- | --- | --- |
| F03 — source command identity | `DocumentConnectorRuntime._process_page` hashes kind/document/change but omits source_instance_id; revision and entitlement receipts are keyed tenant+command. Two legitimate installations can collide. | [Document probe](../../artifacts/full-system-interaction-audit-20261025/document_namespace_probe.json): valid normalized same-key revisions from Plant A/B get the same command, different digests; actual canonical append early replay branch raises “document command replay changed its payload.” Entitlement IDs also collide. Injected receipt IO, no DB. | Namespace commands by the actual source, using existing identity machinery. Preserve old receipt/replay semantics explicitly. Prove same-source exact replay and changed-payload rejection, distinct-source success, both command kinds and page restart. |
| O01 — work progress | `WorkWorker` globally LIMITs oldest due rows before resolving principal; the configured preview resolves one actor and polls limit=1. Skipped foreign/unresolvable work stays at the head forever. | [Worker probe](../../artifacts/full-system-interaction-audit-20261025/operations/worker-fairness-probe.json): actual worker polls three times with zero progress; removing only the foreign fixture row makes current work run. Fake connection, no actual WorkService/PG. | Make bounded selection match the configured scope, preserving authorization and fairness. Require eligible work to progress with older inaccessible rows while foreign work remains unchanged; include lease/revocation cases affected by the chosen change. |
| O02 — deliverable tool envelope | `WorkToolCommand` accepts arguments_json up to 1,048,576 characters; actual `/work/tools/invoke` inherits a 16,384-byte total body cap. Frontend forwards the DTO. | [Actual ASGI probe](../../artifacts/full-system-interaction-audit-20261025/operations/work-http-delivery-probe.json): small legal request reaches fake dispatcher/200; DTO-valid 20,121-byte envelope gets413 before dispatch. | Decide one effective invocation envelope and reflect it in issuance, client and route. Prove legal boundary success and actionable oversize rejection. Do not raise every body cap. |
| D01 — late human answer | Request answer saves/processes source and Learning, then `_link_review(feedback=False)` rejects execution/acceptance states. UI still offers “Submit answer and reassess” in those states. | [Domain probe](../../artifacts/full-system-interaction-audit-20261025/domain/probes.json): actual `assessment_transition` rejects late regular assessment; existing feedback disposition preserves in_progress/cancelled. Service ordering and UI join source-inspected, no full DB answer executed. | Reuse outcome-feedback semantics or reject before side effects with an explicit resumable result. Prove after-start answers and concurrent state changes through intake, learning, linking, saved read and exact retry without changing delivery/acceptance. |
| D02 — capability history meaning | Definition REVISE retains old episodes but validates step keys only for newly supplied episodes. Episodes do not name definition_version. | Actual `apply_capability_changes` accepts definition v2 with only `review`, retaining an episode for absent `deploy`. History remains saved; this is ambiguous association, not evidence erasure or execution authority. | Choose and encode historical episode-to-definition interpretation. Prove rename/removal/reorder through store publication/current and historical readback; do not relabel or erase old work. |
| D03 — usable authority windows | AuthorityBinding/Delegation accept naive timestamps; actual active predicates compare with aware host time and raise TypeError. Affected consumers include Decision admission and available-authority views. | Both current public contracts accept input then fail during use. Twelve related Work/expectation/grant/Request window controls reject naive inputs correctly. | Reuse existing aware-time validation on both optional endpoints, and prove active/inactive/expired plus wire/storage roundtrip. No indiscriminate history rewrite. |
| D04 — lossless context projection | Supported direct compatibility batch Learning drops capability_need, capability_review_required, capability_context, working_explanation, explanation_search_count and goal_context on roundtrip. | Fully validated typed projection/reconstruction reproduces all six losses. Canonical run_seed_batch currently loops individual requests; dormant `_call_hypothesis_model_batch` is not an active default bypass. | Preserve all supported nondefault fields or explicitly reject unsupported combinations before contact. If retiring the direct API, inventory callers and preserve historical readers; no indefinite silent lossy contract. |
| D05 — inquiry equivalence | Exact normalized-question/access shortcut ignores distinct focus/resolution_need before novelty review. Every assimilation/GoalGap/Next/Scientific opening uses this store. | Actual `PostgresInvestigationStore.apply_effects` with authorized IO/cursor stubs deduplicates independent Plant A/B loading-bay obligations to first-inquiry, with no new opening or focus/need update. | Align canonical equivalence with scoped uncertainty. Same question/same need must remain idempotent; independently scoped needs must survive or report conflict. Do not split inquiries merely for different phrasing. |
| P01 — advertised model capabilities | Composed `ReconciliationSemanticModel` advertises lookup/validation support from reconciliation delegate but passes none of the callbacks to its supported generic fallback. | [Typed request/direct control](../../artifacts/full-system-interaction-audit-20261025/protocol/probe_fallback_callbacks.json) reproduces callback loss, without provider/DB. | Derive support from the selected delegate and preserve permitted callback arguments. Prove both branches and asymmetric delegate capabilities; reuse the existing lookup/admission machinery. |
| D06 — canonical Goal graph rules | Ordinary graph writes canonicalize consolidation redirects before cycle validation; Scenario acceptance validates raw current relations/routes. Proposed endpoints can be active while an old endpoint remains in an existing relation. | [Actual canonical helper/validator controls](../../artifacts/full-system-interaction-audit-20261025/domain/scenario-graph-controls.json): valid `T→B` passes both; existing `A→oldS`, redirect `oldS→T` plus proposed `T→A` passes raw validation but canonical `A→T→A` fails. Injected redirect cursor, not the Scenario transaction. | Reuse existing `_canonical_graph` before existing validation in Scenario acceptance. Prove valid acceptance, concealed-cycle rejection, authority/version locking, atomic publication and replay through the actual store. |
| P02 — saved direct-answer recovery | ProductRequests resumes running rows with a staged answer but only reauthorizes when a generated release_receipt exists. Direct-State answers/clarifications have no such receipt. HTTP prefers the returned fresh_answer over normal saved authorization. | [Actual store/HTTP projection probe](../../artifacts/full-system-interaction-audit-20261025/protocol/coverage-supplement-probe.json): resumed null-receipt staged answer returns/200 without current read; ordinary saved read on the same completed row invokes that reader and denies. Six injected SQL operations, zero actual SQL. No live disclosure claim. | Reuse the existing direct/clarification current-read authorization on interrupted resume. Prove resume and ordinary saved release agree after source/current-State changes, including actual durable interruption, denial/restoration and HTTP/SSE readback. Do not regenerate or spend a new model call for this read. |

Source anchors, broader paths and smallest gates are expanded in the
[domain findings](../../artifacts/full-system-interaction-audit-20261025/domain/findings.md),
[protocol findings](../../artifacts/full-system-interaction-audit-20261025/protocol/findings.md) and
[operations findings](../../artifacts/full-system-interaction-audit-20261025/operations/findings.md).
F03 implementation anchors: `connectors/document_runtime.py:364,373,422`,
`evidence/document_store.py:62,1479`, evidence migrations004/005. O01:
`execution/worker.py:31`, `scripts/company_work_preview.py:320`. O02: `product/work.py:31,82`
and `product/ask.py:23,594`. Their exact source is bound in the census.

The source supplements extend O01 to `CompanyWorkInstallation.before_poll:746–766`, whose
maintained-condition observation query also LIMITs before configured-principal resolution. That
callback is source-inspected, not a second executed starvation probe. D06/P02 and further positive
source controls are detailed in the
[domain supplement](../../artifacts/full-system-interaction-audit-20261025/domain/coverage-supplement.md),
[Answering supplement](../../artifacts/full-system-interaction-audit-20261025/protocol/coverage-supplement.md)
and [operations supplement](../../artifacts/full-system-interaction-audit-20261025/operations/coverage-supplement.md).

## Earlier incidents are regression evidence, not the scope boundary

The [assimilation investigation](assimilation-contract-investigation-20261025.md) remains valid:
compact expansion differs between full stage and amendment; advertised nested dict schema is not
the actual nested SDK runtime type; amendment/digest conventions differ; selected correction
cannot directly withdraw an unsupported pending Goal row; latest rejected checkpoint overwrites
the explicit current draft choice; staging/context work can consume most of the contact deadline.
These have not been implemented or freshly model-qualified by this audit.

The latest trace shows stage249.347s and at least489.728s of tool intervals inside600.011s. It does
not establish dominant SQL cost, every path's latency or a cognitive-overload theory. Source
inspection finds repeated context hydration and transactional writer rehearsal, but attribution
still needs bounded instrumentation on an authorized nonpaused target. Preserving canonical
admission does not require running identical expensive work before useful shape feedback.

Participation scope/evidence acquisition and pending-Learning handoff are also earlier regression
families. The latest intake never reached v12 independent review, so that review is not shown
successful or wrong by that contact. A real model can still misinterpret source roles after every
mechanical contract is corrected. That semantic requirement needs independent source adjudication
and later improved decisions, rather than another local test-count claim.

## Unresolved concerns, deliberate feature limits and disproved candidates

**Identity-reader parity is an open gate, not a confirmed leak.**
`objects.identity_family.visible_identity_representatives` checks every correction edge's support
visibility and cutoff. Retrieval's `_object_scope.resolve_object_scope` has no principal parameter
and follows merge rows without directly checking correction_support; `_load_merge_lineage` and
State loading need parity review. Initial private-proof-to-public correction is guarded upstream.
The missing discriminating test is later revocation of formerly readable correction support,
then all Object/State/Retrieval current and snapshot reads. Source comparison alone cannot
establish an observable wrong result or disclosure.

**Typed wire variants are not implemented workflows.** Normalized access/item/project lifecycle
envelopes exist; the active Jira snapshot adapter explicitly rejects non-snapshot kinds. Do not
claim continuous-source lifecycle execution from the union's existence or a sealed import.
Physical provider-neutral function specs, dimensional unit conversion/validation, cross-tenant
composition and live inventory reservations also remain absent. Current descriptive capabilities,
exact unit strings and evidence-backed resource references cannot be promoted to those claims.

**Inferred Goal adoption is deliberately absent.** DEC-20260920-PROPOSED-GOALS defers the
authenticated inferred-to-declared command. Separate explicit declaration exists; Goal adoption
cleanup is not promotion. Do not weaken Next/Decision/Delegation standing guards to hide that gap.

**Two suspected failures were not confirmed.** Inquiry supersession does have invalidation delivery
via SQL trigger047 and its updated function091; bookkeeping-only filtering does not suppress the
material status/target change. AskResponsesProvider's missing-usage zero metadata is an interface
concern, but current preview AskCalls records and holds missing raw usage first. No current
AskResponsesProvider+BudgetedModelAdapter allowance bypass was established. These must not be
included in a confirmed defect count.

**An alternate controller still has a source-level error-preservation concern.**
`TrialLiveThinkControllerV1.run` writes a failure receipt directly inside its exception handler;
a secondary receipt failure would replace the primary exception, and KeyboardInterrupt skips that
handler. It is a separate explicitly invoked trial root, not the stopped run_current profile.
No native fault probe was executed here, so this remains a conditional source concern and is not
one of the eleven reproduced groups. Reuse the existing primary-error/accounting guardrail if
that caller is repaired; do not infer a new current-run failure.

## What the underlying system needs

The required unit is an **existing configured interaction**, with one explicit end-to-end contract,
not another proof subsystem or another repair model. The investigation supports five concrete
changes in engineering method:

1. Preserve semantic identity and context through every supported producer/adapter/codec. Use
   existing typed contracts and canonical identity rules; add roundtrip/preservation laws covering
   nondefault fields, distinct scopes and asymmetric delegate branches.
2. Define every legitimate outcome's continuation. Pending, blocked, no-change, stale, executing,
   completed and cancelled cannot be flattened to success/failure. A consumer must accept the
   producer's lawful outcome or reject before effects with a recoverable explicit disposition.
3. Make authority and history follow the full interaction. Reauthorize current use; preserve exact
   historical meaning. Knowledge, feasibility, permission, commitment, delivery and acceptance
   remain distinct even when convenient UI actions cross them.
4. Prove progress and cost as well as safety. Correct rejection and bounded polling are insufficient
   if legal work never progresses, a body cannot be delivered, or context/admission consumes the
   entire deadline. Check actual configured limits and the place at which expensive/effectful work
   starts, rather than introducing larger allowances.
5. Qualify whole cycles and changed dependencies. Select successful and expected-correction cases
   from current contracts, not only saved incidents. Then exercise publication, saved read, exact
   retry, source change/revocation, cancellation and cold recovery at the actual durable boundaries.
   Component, injected SDK, native DB, fresh-model semantic and production evidence stay separate.

A proposed implementation must first identify which path is modified, which alternative is
retained/retired, every producer/consumer, historical receipt compatibility and its smallest native
success gate. Do not create a second capability, inquiry, scheduler, memory or execution system.

## Executed proof and remaining gates

Executed with no model, company API or database contact:

- Global AST/source-hash extraction and merged owner coverage; all source hashes match.
- Twenty-three Protocol→implementation signature controls, 21 pure revision combinations,
  candidate-backend pin/fallback controls and stable scope serialization. Signatures establish
  call shape only; the revision tests below add independently expected outcomes.
- Thirty-one focused existing Evidence revision / tool dispatcher / checker / Wasm / tabular
  cases ([XML](../../artifacts/full-system-interaction-audit-20261025/foundation-tools.xml)), including
  wrong-input feedback followed by successful correction, authority rotation, withdrawal,
  mismatch/unknown, sandbox fuel/import/memory/arity/trap and changed-artifact boundaries.
- Thirty-six local native SDK outer-argument correction cases across twelve surfaces; seven
  injected transport cases through the actual Work provider/runner; twelve selected pure
  reconciliation compiler cases. These do not prove nested admission or canonical publication.
- The eleven counterexample groups above, twelve related temporal controls and actual in-memory
  session/host authority positive and rejection controls. Exact counts do not imply broad reliability.

Not executed here: full PostgreSQL source/identity/State/Memory/Goal/capability/inquiry publication
and crash recovery; all retained historical codecs; every lifecycle/currentness/revocation
interleaving; actual browser/application deployment; real source APIs or external side effects;
fresh model semantics, full-size performance attribution or production repair incidence. The
coverage ledger leaves structural-only functions and unknown dynamic bindings visible. The
whole-system map is broader; the whole system is **not yet demonstrated reliable**.

The smallest next executable sequence is source namespace + scoped inquiry preservation; actual
human-answer learning/link/retry in every admitted Request state; adapter/codec context preservation;
effective HTTP envelope + fair Work polling; and episode/time/history currentness gates. Then
compose these with the existing assimilation stage/amend/recovery gates into complete provider-free
cycles, before any separately authorized fresh model qualification. No permission or allowance for
that qualification is inferred from this audit.

## Run custody and records

Re-read the existing stop/closed-allowance receipts: both charged contacts remain charged with
unknown token usage, thirteen unused contacts remain closed, no further dispatch is authorized.
The [read-only custody check](../../artifacts/full-system-interaction-audit-20261025/custody.json)
also matches all 702 frozen-runtime file hashes and the original runtime-manifest digest; both
phase ledgers still contain one charged unknown-usage contact and zero in-flight calls.
The human-stopped unfinished OID569990264 copy and partial journals remain preserved. This audit
creates no database/copy or consumer and performs no replay/export/retirement. Original
OID564737031 data, v8 runtime, budgets and pauses are outside its write boundary. No new full-row
before/after comparison is claimed; after-stop comparison was intentionally not run.

Current-position/journey record the wider scope and eleven counterexample groups. Learnings records
the reusable interaction-contract and safety-versus-progress lesson. Decisions/TODO need no new
entry: no product policy is selected and no work is newly agreed postponed or completed. Existing
decisions/deferrals and failed evidence remain intact. This report replaces no historical proof
and promises no automatic continuation.

Audit artifact checks pass: Python AST/JSON parsing, recorded XML failure checks, local report/plan
link resolution, scoped whitespace/diff checks and root audit-script Ruff (E501 ignored only for
long evidence literals). These validate the investigation artifacts; they add no product behavior
or production-readiness claim. The final [closeout receipt](../../artifacts/full-system-interaction-audit-20261025/closeout.json)
binds the source coverage, bounded proof and custody artifacts.
