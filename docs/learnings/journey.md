# Implementation journey

This file has two layers: the current position is updated when implementation state changes, while
dated journey entries are append-only and preserve what happened, including mistakes and recovery.

## Current implementation position

- Last updated: 2026-09-06
- Authoritative plan: `docs/plans/fyralis-v1-reviewer-implementation-plan.md`, accepted revision 3;
  the user-requested deterministic Retrieval-algebra extension is specified in
  `docs/plans/fyralis-v1-deterministic-retrieval-algebra-plan.md`, and the implemented Phase 8
  boundary is specified in `docs/plans/fyralis-v1-phase8-grounded-question-answering-plan.md`;
  the latest public-company qualification is specified in
  `docs/plans/fyralis-v1-public-company-retrieval-qualification-plan.md`, and its implemented
  30-signal extension is specified in
  `docs/plans/fyralis-v1-cloudflare-30-signal-full-retrieval-plan.md`; the bounded bootstrap cutover
  is specified in `docs/plans/fyralis-v1-bounded-bootstrap-retrieval-plan.md`; fixed-count initial
  assimilation batching is specified in
  `docs/plans/fyralis-v1-fixed-count-assimilation-batching-plan.md`; the implemented provider-free
  large-document foundation is specified in
  `docs/plans/fyralis-v1-large-document-knowledge-base-plan.md`; the post-canary stabilization
  boundary and next noncanonical work package are specified in
  `docs/plans/fyralis-v1-post-companyyear-semantic-stabilization-plan.md` and
  `docs/plans/fyralis-v1-investigation-frontier-implementation-plan.md`; its selectivity,
  convergence gate and cleanup lifecycle are specified in
  `docs/plans/fyralis-v1-investigation-selectivity-and-convergence-plan.md`; the approved next
  core-first semantic upgrade, including capability-shaped provider calls, localized repair, the
  retired Object-dossier experiment and the approved minimal Object-state/Search amendment, is specified in
  `docs/plans/fyralis-v1-object-centered-semantic-loop-plan.md`; the current provider-free
  retrieval-adjudication and semantic-settlement core is specified in
  `docs/plans/fyralis-v1-retrieval-adjudication-and-semantic-settlement-plan.md`; the accepted
  State-first transition and its staged authority gates are specified in
  `docs/plans/fyralis-v1-state-first-object-memory-plan.md`; and the separately authorized
  same-Object history-discovery experiment and later activation gates are specified in
  `docs/plans/fyralis-v1-progressively-recoverable-state-history-plan.md`; and the sequential
  reduced-rehearsal, bounded-live and full-demo reliability gates are specified in
  `docs/plans/fyralis-v1-company-demo-reliability-plan.md`; the scale-v2 Retrieval failure and its
  five-million-signal index-first repair sequence are specified in
  `docs/plans/fyralis-v1-five-million-signal-retrieval-plan.md`; and the implemented fused
  Object-State repair is specified in
  `docs/plans/fyralis-v1-object-state-belief-dimensions-plan.md`; the implemented State-backed
  read path and its live gate are specified in
  `docs/plans/fyralis-v1-state-backed-question-answering-plan.md`; and the frozen semantic
  benchmark that must precede further scale work is specified in
  `docs/plans/fyralis-v1-world-model-benchmark-v1.md`; and the current reviewer-approved repair of
  claim decomposition, ownership, dimension routing, support and lifecycle is specified in
  `docs/plans/fyralis-v1-state-semantic-compiler-plan.md`; and the implemented exact signal-type
  epistemic boundary and its pending live gates are specified in
  `docs/plans/fyralis-v1-signal-type-epistemic-reconciliation-plan.md`; and the implemented State
  capacity plus semantic fixed-point repair is specified in
  `docs/plans/fyralis-v1-state-capacity-and-semantic-fixed-point-plan.md`; and the implemented
  consequential State/Search/Investigation reconciliation boundary is specified in
  `docs/plans/fyralis-v1-consequential-state-investigation-reconciliation-plan.md`; and the planned
  capability-dense 5,000-signal live lifecycle, question and one-connector staging qualification is
  specified in `docs/plans/fyralis-v1-live-semantic-lifecycle-scale-qualification-plan.md`; and the
  implemented falsification-first Learning runtime is specified in
  `docs/plans/fyralis-v1-scientific-learning-loop-plan.md`; and the canonical composition,
  activation and preservation boundary is recorded in
  `docs/plans/fyralis-v1-consolidated-runtime-manifest.md`; and the implemented provider-free
  lifecycle-neutral reconciliation boundary plus its deferred live/activation gates are specified
  in `docs/plans/fyralis-v1-lifecycle-neutral-object-state-plan.md`; and the current restoration of
  the direct State architecture, lifecycle-neutral model contract and bitemporal runner is specified
  in `docs/plans/fyralis-v1-direct-state-lifecycle-neutral-recovery-plan.md`; and the implemented
  PR 0B/PR 0C normalized-ingestion contract boundaries and separately gated production-readiness
  sequence are specified in `docs/plans/fyralis-v1-ingestion-phase0-implementation-map.md` and
  `docs/plans/fyralis-v1-ingestion-production-readiness-plan.md`
- Current ingestion-readiness position: local PR 0B commit `4db5b5c` implements the strict
  `NormalizedEnvelopeV1` wire/candidate boundary and architecture rules. PR 0C implements trusted
  five-field append-command derivation/verification and a sanitized, pure Jira-shaped snapshot
  adapter with typed rejection, trusted project/access inputs, immutable fixtures, and a protected
  `source_primary_*` namespace. Sarthak Sharma, requesting project/change owner, approved all nine
  section 12.1 directions and closed Phase 0 engineering design on 2026-09-03, selecting explicit
  `native_signal_type` omission, an empty Phase 1 donor port set, and a pre-PR-2A gate for company
  targets. PR 1A adds only a versioned wheel/image, packaged migrations, narrow CLI, strict release
  manifest and pinned SBOM/scan/signing-policy checks. The initial exact Trixie image remains a
  recorded failed candidate at 30 High/Critical matches (24 unique CVEs). A separately authorized
  remediation keeps exact Python 3.12.14 and uses pinned Azure Linux builder and distroless runtime
  bases, validates actual runtime identity, and passed the complete
  wheel/image/migration/CycloneDX/fresh-Grype path with an exact zero-match report for that exact
  PR 1A-R source revision. Its proof run issued and validated a strict local manifest with
  `pending_external_oidc`; it does not qualify changed PR 1B bytes. PR 1B now adds the seven-role
  fail-closed command/settings contract and strict manifest-bound Helm structure.
  Assimilation and reconciliation are the existing Think-bearing roles; there is no standalone
  Think workload. PR 1C now locally adds attempt-fenced migration rendering/invocation and strict
  ledger checks, a proposed closed existing-schema process-role policy, and actual disposable
  PostgreSQL 16 + pgvector snapshot backup/fresh-restore state comparison with an unsigned local
  observation receipt. Manifest v1 remains current; runtime inspection is v2. Sarthak Sharma,
  requesting project/change owner, accepted commit
  `fc2e675fcaa79aa3b3b303d3c64700126dfc899e` as the local/provider-free Phase 1 engineering gate
  for its recorded defaults and limitations; external production qualification remains open.
  PR 2A-local adds only a disabled, literal-loopback Jira acquisition library with external
  secret references, bounded allowlisted GET polling/backfill, strict sanitized response parsing,
  safe diagnostics, retries, pagination, installation-generation fencing, and process-local
  lease/checkpoint proof. Every deployed role remains disabled, unready, and unrunnable. No real
  Jira/provider access, durable custody/cursor, exact signed candidate, cloud/cluster rollout,
  tenant/RLS proof, production access-policy operation/recovery/data, normalized delivery,
  Evidence write, route release, or Think behavior is claimed. PR 2B-local now adds only a
  provider-neutral memory-backed raw-custody core proving object-before-broker-before-cursor ordering;
  actual S3/Kafka products, persistence, deployed roles, and durable custody remain unimplemented.
  PR 2C-local now strictly decodes that raw handoff, verifies referenced bytes, deterministically
  maps sanitized Jira ADF descriptions to the existing normalized-envelope contract, emits typed
  controls for empty descriptions, and proves confirmed normalized/control/DLQ publication before a
  memory offset commit. Actual Kafka topics/offsets/redrive, deployed workers, and every canonical or
  semantic stage remain unimplemented. PR 2D-local now uses disposable PostgreSQL to persist the
  trusted command, canonical Evidence, exact normalized/raw-lineage outcome, and one recoverable
  pending-grounding work item. Its Evidence-owned `source_ingestion_v1` decision projection blocks
  singular and exact claims unless a later phase records `READY_FOR_THINK`; this boundary has no
  READY writer, broker offset commit, Object resolution, authorization release, or Think path.
  The separately authorized expedited Slack/Notion trial has completed TRIAL-1 through TRIAL-5-local:
  strict disabled-by-default source configuration, bounded read-only HTTP,
  allowlisted Slack API/export
  and Notion page/block acquisition, configuration-fenced content-addressed local raw custody,
  completed-capture sealing, strict Slack/Notion normalized observations, a deterministic sealed
  replay spool, pure canonical adapters, and a bounded local PostgreSQL importer with exact
  source-reference Objects/bindings, post-binding document-route release, exact receipt-digest
  handoffs, explicit capture/normalize/import operator stages, a loopback-only spammer E2E gate, a
  frozen content-free Think plan, and a provider-free no-change drain through the real fixed-count
  workflow. The owner-sandbox read-only provider gate now passes for three Slack channels and five
  Notion pages through sealed capture, canonical replay and a complete provider-free Think drain.
  A separately authorized one-batch live Codex canary then processed the first ten frozen Evidence
  in two successful bounded calls, published exactly ten routes and created three supported
  Object-local State effects. Frozen order made that batch Notion-only, so a live Slack semantic
  turn remained unproved at that point. A separately authorized fresh Slack-only batch then passed
  in two calls, publishing ten Slack routes and creating three supported effects, thirteen active
  entries and two relevant Investigations across three channel Objects. Both source-specific live
  handoffs now pass in the owner sandbox. A purpose-built provider-free scale profile now also
  proves 10,000 Slack messages spanning four years and three 6,000-block Notion pages through
  sealed capture, 15,940 canonical Evidence/bindings/routes, exact mandatory-context preflight and
  one successful local Think batch. That assay exposed and repaired a content-only preflight
  underestimate; paid Think must use a bounded accepted cohort because the complete scale plan's
  conservative ceiling is 15,940 physical calls and 239,100,000 input tokens. The owner-sandbox
  databases were destroyed with undrained routes, and no company data, broader paid drain,
  production activation or later live stage is authorized. A subsequent trial-only grounding
  amendment now creates source-scoped actor Objects, permits an explicit digest-bound entity
  catalog, aggregates multiple exact bindings into Think context, and emits a V2 canonical-import
  receipt. A fresh grounded scale rehearsal now proves all 15,940 Evidence with container and actor
  bindings plus 10,000 independent curated Project bindings, byte-identical reversed-input replay,
  exact five-item Think preflight and one bounded provider-free batch. No cross-source identity
  merge, inferred NER, batching change or production claim is included. TRIAL-6A/6B now add bounded
  Slack/Notion resource discovery, disabled allowlist generation and a loopback-only mocked OAuth
  onboarding surface for one consenting Slack user and one Notion connection. No real provider,
  tunnel or company-data onboarding has run. TRIAL-6C now provider-free qualifies explicitly
  selected private-channel/DM/group-DM capture through sealed replay, V2 actor/container grounding,
  exact preflight and one scripted Think batch. TRIAL-6D adds opt-in one-to-16 worker acquisition
  across independent Slack conversations and Notion roots with atomic shared bounds and canonical
  sealing; the default remains one and multi-user, live-provider and production throughput remain
  gated. TRIAL-6E adds authority-bound shared request pacing across those workers and retries; live
  provider behavior and production quota coordination remain gated.
- Current State-backed question position: active dimensioned State is now a bounded read model for
  present-tense questions. Question turns receive at most four authorized Objects/eight active
  entries, can answer directly with each entry's complete opaque Evidence support, and otherwise
  narrow the existing Search only when one Object remains. Raw Evidence stays outside the State
  payload and is still the citation, quotation and audit authority. The zero-call 130-signal proof,
  final-access revocation, fallback, multi-candidate and exact-frozen-replay gates pass. The first
  bounded live attempt stopped after a correct ordinal-20 answer exposed opaque handles in
  readable text. Trusted release now strips reserved inline citation markers while preserving its
  structured citations and final access recheck. The fresh 130-signal live run passes all four
  State-answer checkpoints in 20/28 calls with zero failures and zero Propositions. An exact-source
  probe then exposed prompt-only authority enforcement; commit `47ef252` now forces the existing
  Search and raw-Evidence visibility for explicit source-detail/history/audit questions, and the
  repeated two-call live probe passes without canonical mutation. Larger scale and production are
  not implied.
- Current semantic benchmark position: `fyralis-world-model-v1` is frozen and has completed its
  first gold-blind live qualification. Northstar
  has 32 interacting Objects and exactly 100 Evidence events in 20 five-event batches. Ninety-three
  explicit State transitions, 22 relationship transitions, full checkpoints at
  E020/E040/E060/E080/E100, 15 answerability questions, 22 hard-case coverage rows and a separate
  five-trajectory Learning mini-world are sealed by `benchmarks/world_model_v1/manifest.json`. Its
  contract-perfect plumbing control passes all 16 structural metrics. The live State-only run on
  commit `903f7fc` completed all 100 Evidence events, all 93 assimilation jobs, all seven
  reconciliation scopes, 15 read-only questions, one Learning call, one projection call and both
  immutable exports in 119 semantic calls. It did not pass semantic gold: dimension recall was
  745,762 ppm, precision 628,571 ppm and lifecycle correctness 370,000 ppm; 14 questions returned
  answers but exact structured support was 0/15, relationships and Learning were 0, and one question
  exhausted support repair. The immutable raw receipt remains failed; a separate adjudication
  corrects only its retry/question infrastructure accounting and leaves every semantic score intact.
  This proves the E2E components operated, not that the current world model is correct or production
  qualified.
- Current repaired E100 position: commit `0225642` closes the demonstrated parent/child closure
  grounding defect, handles a retryable route's short evaluation lease, and limits complete State
  support closure to citations issued only through State. Provider-free preflight v10 passed all
  100 events with zero calls. The fresh live run then completed all 100 events, 93 assimilation
  jobs, seven reconciliation scopes, 15 questions, one Learning call, one projection call and both
  immutable exports in 119/119 successful semantic calls. Infrastructure passed and both former
  E060 question failures are resolved. Semantic qualification still failed: only 39/100 operation
  sets were exact, State identity precision/recall were 500,000/644,067 ppm, lifecycle was 390,000
  ppm, exact structured question support and Learning were 0, and company-wide Beacon execution
  lineage retained restricted historical Evidence. The raw failed score and retained database are
  authoritative; no selector, deployment or production change is authorized.
- Current direct lifecycle-neutral E100 recovery position: E100 again selects the established direct
  `SemanticModel.deliberate` State path for assimilation and source reconciliation. State-only
  prompt v33/protocol v27 removes `continuous` versus `episodic` from the model-facing ADD contract;
  every entry is one current answer to one independently changing question, while trusted storage
  retains the historical continuous default only as compatibility metadata. The runner no longer
  gives benchmark stable-question identities to the model. It validates `event_time <= arrival_time`,
  advances one corpus clock to monotonic arrival, records processing time separately and injects the
  same clock into Retrieval snapshots. The first zero-call attempt is preserved because split
  runtime/database clocks made E001 State invisible at E003. After the generic Retrieval repair,
  `provider-free-20260830T165251Z` completed all 100 events, 93 assimilation jobs, seven
  reconciliation scopes, five checkpoints and 15 questions with zero calls and no infrastructure
  failure. Its one diagnostic belief intentionally fails semantic gold. The optional adapter,
  physical lifecycle metadata, migrations and receipts remain preserved but are not selected by
  E100. The former domain-specific rule merging every progress condition into Project execution
  status is removed. Prompt v32 now uses counterfactual separability: answers share a dimension only
  when they cannot plausibly change or close independently. Benchmark v2 adds paired controls,
  scorer v3 accepts bounded question-plus-answer synonyms, all 16 ideal cases pass provider-free,
  and the old 28 outputs replay as the reviewed 26 valid/two genuine failures with zero calls. The
  fresh 32-call live v3 assay completed with 32/32 transport and 29/32 semantic passes. All targeted
  question-separation attempts passed, but two revisions lost still-current phase meaning and one
  promise was mirrored under maker and recipient. Prompt v34/State-only v33 now treats the issued
  label plus complete answer as the exact atomic question, assigns each atomic predicate one
  canonical locus and requires complete revision meaning. Benchmark v3/scorer v4 pass all 18 ideal
  cases provider-free; the exact v3 outputs replay 29/32 with only those three known failures. The
  fresh v4 lane completed exactly 36 no-retry calls with 36/36 provider/schema/parser success and a
  raw 28/36 score. The repair targets held: SC01, SC04 and SC17 pass twice, and SC18 is semantically
  correct twice. Versioned scorer v5 now replays the exact outputs as 35/36, rejecting only the
  `REVISE`-versus-`SUPPORT` contract miss. Prompt v35/State-only v34 chooses the operation from
  answer meaning before prose and passes clean benchmark v4 provider-free at 18/18. The separately
  authorized live v5 run completed 36/36 calls and fixed SC16 twice, but raw scoring is 34/36. Both
  misses are SC01: one asymmetric optional-action evaluator false negative and one genuine redundant
  Cedar blocker/dependency split. Reviewed transition compliance is 35/36. A provider-free
  nonredundancy repair and evaluator alignment remain known work, but the user accepted this for the
  next E100 stage. Clean preflight v13 completed the full zero-call runtime. Its first live attempt
  stopped after twelve successful calls because admission used pre-hydration Object context. The
  one-line DEC-227 repair and regression pass focused/static, refreshed Learning/shadow preflight and
  complete-suite gates. Clean preflight v14 passed and the fresh run crossed the old failure, then
  stopped after 110 successful calls when E095 surfaced nine legitimate referenced beliefs through
  a helper capped at eight aggregate historical Evidence items. DEC-228 removes adapter-only exact
  basis hydration from direct composition while preserving it for the optional adapter. Focused,
  static, five refreshed zero-call Learning/shadow and complete-suite gates pass. Clean preflight
  v15 and live run `live-20260831T010731Z` on `289fca6` then crossed both prior crash points and
  completed all 100 Evidence events in 119/119 successful calls. Qualification still fails: E038
  leaves 92/93 initial routes complete because E037 omits explicitly named Sales from its Object
  bindings; State produces 71 ADD, 34 REVISE and five CLOSE effects, leaving 66 active E100 entries
  against 14 gold; 14/15 questions answer; and Learning repeats the wrong Nova/Relay counterexample
  boundary. The raw score and detailed review are preserved. Commit `655bd57` now applies
  versioned binding v2 and passes clean zero-call E100 preflight v17. Its one-call current-world
  check performs every required new closure/preservation behavior in 12/12 bounded live
  repetitions. The raw v6 gate remains 44/48: three failures are scorer false negatives for valid
  extra facts and one is the known redundant Cedar split. The user then authorized one unchanged-
  evaluator E100. Run `live-20260831T025906Z` passes infrastructure, 93/93 routes and 15/15 answers;
  CLOSE rises from 5 to 22 and E100 active State falls from 66 to 44, but gold has 14 and the
  Learning call repeats the Nova/Relay error. Semantic promotion, deployment and production
  selection stay blocked under TODO-20260830-057. Direct-State prompt v40/state-only v39 and
  protocols v17/v30 now make epistemic strength explicit on every live-wire ADD/REVISE. Governed
  signal catalog v2 reaches the model through the trusted turn request; admission rejects
  report-only Evidence promoted to `governing_fact` and same-source `qualified_synthesis`, while
  durable qualifiers preserve attributed and synthesized State without a migration. Focused
  provider/schema/admission/reconciliation, architecture, static and database-backed integration
  gates pass. No live call or large semantic qualification ran.
- Current mandatory State-review position: direct assimilation and reconciliation now issue every
  active observed entry in direct or referenced-close-only scope as a required semantic review.
  Prompt v38/state-only v37 and protocols v16/v28 require exactly one KEEP, REVISE, SUPPORT or
  CLOSE disposition for each entry. Trusted finalization rejects missing, conflicting, duplicated
  or wrong-owner coverage before binding or persistence and permits only KEEP/CLOSE for indirect
  close-only targets. KEEP-only turns complete without a State version, receipt or action-budget
  charge. Repeated omission exhausts bounded semantic repair with zero writes. Existing-State turns
  bypass the optional reconciler because it cannot express the review contract; cold-start adapter
  behavior remains preserved. Focused provider-free behavior, Ruff, strict mypy and five new
  current-byte zero-call preflights pass. The complete suite reached only the expected public API
  snapshot drift; the regenerated snapshot and its exact gate pass. E100 preflight v20 passes, and
  live `live-20260831T051551Z` completes all 120 physical calls, but infrastructure remains failed at
  91/93 assimilation jobs and 6/7 reconciliation scopes. Mandatory review raises CLOSE from 22 to
  35 and lowers final active State from 44 to 31. The demonstrated E064 KEEP authority defect is now
  repaired provider-free, and scripted E062/E082-shaped repairs to KEEP pass without writes. No
  migration, historical receipt rewrite, live rerun, deployment or production selection occurred;
  another E100 is not authorized.
- Current relational existing-State authority position: the active direct-State runtime no longer
  treats direct mention of an entry's owner as the only authority for changing existing knowledge.
  `affected_existing` exposes a bounded active entry when current Evidence overlaps that entry's
  established grounded relationship. Its exact predecessor and provenance identify what may be
  KEEP, REVISE, SUPPORT or CLOSE; the current trigger must establish the new change, and indirect
  ADD remains forbidden. Prompt v39/state-only v38/protocol v29 makes that scope visible to the
  provider, mandatory review and persistence use the same operation/authority policy, and exact
  close-plus-recreate of one dimension is rejected in favor of lineage-preserving REVISE. Focused,
  compatibility, Ruff and strict-mypy gates pass. The complete suite reached 1098/1104 before six
  expected current-byte guards; refreshed immutable zero-call receipts and the public snapshot make
  those six guards pass separately. E100 preflight v23 completed all 100 events with zero provider
  calls. It is a pre-bound infrastructure test, not semantic or full-ingestion E2E proof. The
  optional adapter still translates this scope to historical `referenced_close_only` and is covered
  by TODO-20260831-059. No live call, migration, deployment or production selection occurred.
- Current full-system E100 position: CompanyYear ingestion now discovers catalog mentions from
  normalized Evidence and resolves the provider-native author locator; `signal.entity_ids` remains
  evaluation metadata and is no longer a runtime binding instruction. A new provider-free gate
  freezes 100 routine native deliveries plus one causally valid source revision, assimilates the
  routines in exactly five durable batches of 20, reconstructs the executor after ordinal 40, and
  exercises natural Object binding, Retrieval/Search, bitemporal Evidence and State, revision
  reconciliation, cited source-detail and State questions, one actual Learning selection/replay,
  access isolation, PostgreSQL persistence, dump and portable export. Clean commit `fea7ac0`,
  runtime digest `215cc71c`, passes every invariant in preflight v2 with zero physical model calls
  and an empty starting dirty-path set. Live-capable preflight v3 then passed from clean commit
  `575a4a2`. The single authorized live run on clean commit `d89b965` completed all five batches,
  revision, restart, binding, access, State and persistence paths in eight successful calls, but the
  overall gate failed. The source answer used correct Retrieval-bootstrap Evidence without an
  additional Search round, and Learning found no eligible three-Object connected cohort, so no
  Learning call occurred. The raw failure, database and review are preserved; no rerun or 10,000-
  signal execution is authorized. The versioned v2 fixture replaces three routine rows with three
  existing long-form records that explicitly connect three Projects to one Vendor and distributes
  them at ordinals 20, 40 and 100 so each width-20 bootstrap stays bounded. Its source-detail query
  activates mandatory raw-Evidence Search. A development provider-free run passes every invariant:
  six reciprocal relational transitions reach one Learning request and exact replay with zero
  physical calls. Canonical runtime, prompt, schema, persistence and Learning eligibility are
  unchanged. The clean live v2 run then passed 12/13 invariants in 11 successful calls. Search and
  both answers passed, but Learning made no call: live State formed only two Project-owned shared-
  Vendor relations and no reciprocal Vendor-owned rows. The selector's mirrored-topology assumption
  conflicted with the State prompt's one-canonical-locus rule. The selector now derives a cohort
  directly from three distinct canonical owners grounded to one eligible connector; focused tests
  prove three invoke once and two invoke zero times without weakening access, provenance, bounds or
  replay. The retained live run still has only two relations, so live assimilation recall remains a
  separate gate. A subsequent clean width-20 live canary formed all three Project relations and
  issued one three-trajectory Learning request in six successful calls. Trusted admission rejected
  the descriptive aggregate because the cohort supplied no independent counterexample; no
  synthesized State was written. The canary source explicitly asserted Vendor ownership and live
  State therefore also formed reciprocal Vendor rows, although the selector request excluded them.
  Scientific Learning v4 is now the automatic post-assimilation path whenever its model is composed:
  each durable drain discovers bounded work, freezes its authorized Retrieval snapshot, processes
  every discovered seed and journals a deterministic completed or failed checkpoint. Restart
  verifies completed work without another call; Learning failure remains visible after committed
  Evidence/State rather than corrupting or replaying assimilation. Clean full-system E100 preflight
  v2 processed 100 signals plus one revision in five true batches of 20, produced six automatic
  Learning checkpoints, exercised Retrieval/Search and replayed with zero new requests. Its natural
  corpus produced no hypothesis seeds and retained the expected two-version observation tail, so
  this proves automatic orchestration and recovery, not live hypothesis quality. The historical v2
  Learning loop remains compatibility-only. The bounded live gate then completed all non-Learning
  paths in five successful calls but created zero observed State: the model correctly classified the
  eight completed readiness records as archival episodes rather than current Object answers.
  Scientific Learning therefore had an empty State frontier and made zero calls. The provider-free
  control had mechanically promoted those episodes into current State and is only plumbing proof,
  not semantic qualification. No retry, runtime repair, deployment or scale run occurred;
  TODO-20260831-061 now owns the historical-observation substrate gap. A separate chronological
  two-batch control now proves the already-supported path without historical fabrication: eight
  active readiness answers are added in one true width-20 batch and revised in the next, yielding
  eight exact two-version trajectories, one automatic hypothesis test, one admitted synthesized
  belief and call-free replay. The clean live run on commit `68cec22` then passed every full-system
  invariant in 14 calls. Live State separated approval status from owner assignment, revised all
  eight status identities, and automatic Learning produced one falsified candidate, one admitted
  synthesized belief and one justified Investigation. The first quality adapter returned false
  only because it required the control's exact single dimension and fixed sequence numbers; the raw
  result and versioned review are preserved. Deployment and production are not claimed.
- Current consequential reconciliation scale position: the forced-completion fresh run on commit
  `cc68bc6` reached exact cursor 10,001 for 10,000 real-LLM signals in width-20 batches. It retained
  9,855 unique Evidence rows, 39,013 exact Object bindings, 52 active State entries, 130
  Investigations, twelve Search responses, eight checkpoints, a PostgreSQL dump and portable
  export in 599 physical calls. The earlier out-of-exposure State-history crash did not recur.
  Semantic promotion failed: State-aware checkpoints passed 5/8, two of fourteen questions were
  unanswered, no State entry closed, 79 Investigations remain open, 51 expired and none resolved.
  The bundle is preserved under
  `artifacts/evaluation/companyyear-consequential-search-v21-10000x20-v2/run/`; cutover, deployment
  and production remain blocked under TODO-20260825-052.
- Current post-10,000 semantic-repair position: State-only prompt v26/protocol v22 retains the
  explicit
  enduring topic for every belief and trusted compilation rejects an existing-handle write whose
  topic differs from its issued predecessor. Cross-source authority is reconciled per topic,
  each belief answers one independently changing question, overall lifecycle stages remain one
  continuous answer, exact Object names and aliases outrank lexical question candidates, and answer
  prompt v32 no longer treats unasked optional details as prerequisites. Separate versioned scorers
  preserve raw historical results while measuring semantic authority, Object, dimension,
  currentness, meaning, time, support, answer completeness and Investigation disposition. Focused
  committed-byte live gates pass 5/5 independent-source synthesis repetitions, 12/12 root
  topic/currentness cases, 2/2 saved-State answers against an isolated clone of the retained
  10,000-signal database, 3/3 semantic Investigation resolutions and 5/5 Investigation rejections.
  The final complete repository suite passes. This is focused semantic-repeatability and saved-State
  answer proof; the subsequent mixed scale result is recorded separately below.
- Current prompt-v25 mixed-scale position: a fresh real-LLM 500-signal width-20 run reached exact
  cursor 501 in 32 calls. Both State-aware checkpoints and questions pass, including one actual
  Search continuation at ordinal 200 and direct State answering at ordinal 400. The intended Vendor
  3B4E36 acceptance Investigation opened from a natural mixed long-document batch. Semantic
  promotion is nevertheless rejected: two of 25 batches exhausted repair after unresolved pronouns
  became duplicate Object targets, twelve of fifteen active State entries are routine
  perspective-conflict summaries, and eight of nine open Investigations are routine governing-status
  questions. The retained bundle is under
  `artifacts/evaluation/companyyear-consequential-search-v25-500x20-v1/`; larger scale, cutover,
  deployment and production remain blocked under TODO-20260825-052.
- Current Investigation-repair containment position: unresolved-reference repairs containing only
  `open_investigation` calls now issue only that tool, require one same-shape replacement per
  invalid call and freeze focus Objects plus seed Evidence. A repair response that nevertheless
  regenerates a frozen State sibling can no longer turn the original optional failure into a
  duplicate-State terminal batch failure: trusted code rejects that Investigation, records its
  typed receipt and commits the validated frozen State siblings once. Exact PostgreSQL regressions,
  provider schema tests and refreshed zero-call Learning preflights pass. A dedicated two-case
  live-repair runner now passes provider-free on committed-clean `41f5dcd` through the real
  PostgreSQL runtime with zero calls; it recreates both possessive-pronoun locations, proves one
  State effect and one active entry per case, opens the corrected Investigation and replays exactly.
  Its separately authorized lane then passes on committed-clean `6e00716` in exactly two
  `gpt-5.6-sol` medium repair calls. Both calls return only `open_investigation`, both corrected
  Investigations open, each frozen State commits once and replay remains exact. Consequence-based
  admission and semantic scale promotion remain deferred under TODO-20260825-052.
- Current scientific Learning position: migrations 016-017 and the optional v4 composition path now
  separate bounded frontier discovery from one-seed-at-a-time hypothesis testing. Discovery
  accounts for 3-64 changed observed State versions in one call and durably queues at most four
  seeds. Each seed receives at most three model calls, two real bounded Searches and twelve observed
  trajectories before exactly one `NO_CANDIDATE`, Investigation or synthesized-State outcome.
  Trusted code now separates exact in-scope/out-of-scope population membership from overlapping
  basis, comparison, falsification-test and counterexample roles. It derives exact State-version
  provenance from basis trajectories and enforces issued identities, independent episodes, access,
  snapshot, journal and replay authority. The frozen 15-case contract benchmark,
  focused PostgreSQL Search/write/Investigation/queue gates, provider schemas, migration replay and
  five versioned legacy zero-call preflights pass. The v2 path is preserved for historical replay
  and evaluation. The bounded live v1 lane exposed an invalid root response schema and underpowered
  gold cases; both raw receipts remain immutable. Corrected benchmark v2 then completed six roots
  three times in 21 calls: independence and counterexample handling passed 3/3, consequential risk
  Investigation passed 2/3, and the overall gate failed. Causal weakening and duplicate revision
  produced defensible alternative outcomes, while disconfirming Search exposed the former inability
  to represent comparison controls that both support an association and test it. Scientific v4,
  prompt v4, shadow-admission v3 and benchmark v4 repair that boundary; the model no longer supplies
  mechanically derivable State-version IDs. The focused 34-test implementation gate, Ruff, strict
  mypy, migration replay and public-contract snapshot pass. The corrected SL08 root then ran three
  times in six live calls: every repetition searched, assessed all eight episodes, found the
  balanced reversals, marked the hypothesis falsified and returned `NO_CANDIDATE`. The raw scorer
  incorrectly demanded falsification-test labels on two ordinary controls; its immutable 0/3
  receipt is separately adjudicated 3/3 by scorer v5 with zero further calls. This is a focused
  falsification-root qualification. The remaining five roots then passed 15/15 exact in 21 calls:
  SL02 and SL07 consistently searched then opened Investigations, SL04 consistently rejected a
  falsified candidate, SL05 consistently added a bounded association, and SL11 consistently revised
  the existing belief after a counterexample. Together the six-root v4 lane is 18/18 across 27
  calls, with SL08's three passes established by immutable zero-call adjudication. Prompt v5 now
  aligns discovery's typed and strict-schema seed limit with the existing twelve-trajectory runtime
  bound. A disposable clone of the sealed 10k database then completed one 32-transition frontier
  and two seeds in three live calls: discovery queued three hypotheses, one non-discriminating
  vendor-readiness theory became `NO_CANDIDATE`, and one recurrent label/check ambiguity became a
  bounded Investigation rather than a learned belief. Replay made zero calls, the source dump stayed
  byte-identical, and the clone was removed. Ten-repetition stability, another retained frontier,
  scheduling and production selection remain deferred under TODO-20260828-054. Automatic
  CompanyYear execution has separately passed one 40-signal chronological live assay. Before its
  broader pilot, the Learning projection was repaired so a persisted `CLOSE` row with nullable
  statement remains readable through its required dimension, disposition and reason; the storage
  schema and State contract are unchanged. A 200-assimilation, ten-batch, 45-source automatic-
  Learning runner is staged for clean provider-free and one bounded live qualification. Its
  16-record chronological cohort is engineered coverage inside a routine-heavy provider-shaped
  corpus, not an unguided company simulation or production-connector test. That first live pilot
  stopped safely after ordinal 20 when a Vendor workflow trajectory was relevant context but not a
  Project population episode. Scientific Learning v5/prompt v6 now represents that case with one
  exclusive non-counting `context` role, prevents current workers from claiming queued v4 seeds and
  preserves invalid raw provider bytes. Focused post-Search, admission, fake-transport, migration,
  replay and logging gates pass. The retained failed run was not resumed and no new live call ran.
  Trusted episode identity remains deferred under TODO-20260831-063.
  A corrected provider-free 200-signal preflight at commit `a83049a` then passed every invariant
  with zero calls. Its fresh live run crossed the original crash, completed two Investigations and
  two Learning Searches, then failed closed after signal 40 because one in-population Project
  trajectory was neutral to a deployment-dwell hypothesis and therefore had no scientific role.
  The raw rejected JSON is preserved. No retry or resume occurred. TODO-20260831-064 is now closed
  provider-free: scientific v5 accepts an assessed neutral population member, prompt v7 explains
  it, and the exact response plus trusted non-counting admission pass focused tests. A fresh live
  qualification then proved that neutral path directly and durably at Learning call 11. The same
  execution stopped after signal 140 on a separate twelve-versus-eight basis-cardinality mismatch
  in the older admission adapter. Scientific Learning v6/prompt v8 now aligns all active
  twelve-trajectory adapters, terminalizes bases that cannot fit exact State provenance, derives
  natural ownership from shared grounded structure or the active lifecycle target, preserves the
  issued Search cohort, accepts null CLOSE statements and uses one EXTEND support closure. Focused
  provider-free checks pass; no new preflight or live run has occurred. Production recovery and
  richer business-episode identity remain deferred under TODO-20260901-066. The next v6 live run
  then reached six exact width-20 batches and crossed restart before a coherent Investigation with
  no natural shared owner returned an empty focus list. The flat provider schema allowed it but the
  conditional validator rejected it. Scientific Learning v7/prompt v9 now treats Investigation
  focus as routing metadata and derives bounded routes from basis Objects when the model leaves it
  empty. Independent support now counts owning Objects rather than State questions, conservatively
  preventing multiple dimensions on one Project from manufacturing episodes. Migration 020 isolates
  v7 from retained v6 seeds. Focused provider, PostgreSQL, admission, migration, lint, type and
  snapshot checks pass; no heavy suite, provider call, preflight or live run occurred.
- Current State semantic-compiler position: prompt v34/protocol v15 and State-only
  prompt v33/protocol v27 compile Evidence through
  claim decomposition, natural owner, stable dimension, fusion and one of
  ADD/REVISE/SUPPORT/CLOSE/NO_CHANGE. The existing State-entry lineage remains the only belief
  primitive. New lineages retain historical lifecycle only as physical compatibility metadata;
  multiple independent
  dimensions may be added in one update, optional independent SUPPORT is append-only without a new
  State version, and cross-owner closure is limited to referenced active entries through a
  close-only scope. The former one-add and six-active limits are gone; normalized dimension
  uniqueness, 16 operations and 4,000 visible characters remain. Focused Postgres/runtime/access,
  question, Learning and workflow gates pass, including restricted SUPPORT that cannot hide a
  public belief. A fresh zero-call 100-event world-model preflight passes infrastructure. The first
  live qualification on prompt v30 completed all Evidence, questions, Learning, projection and
  exports, but failed promotion: two assimilation routes exhausted duplicate-Object-call repair,
  final raw State had 33 active entries versus 14 expected, no SUPPORT edge was used and semantic
  precision remained poor. Prompt v31 directly explains the pre-existing one-call-per-Object
  protocol and repair. A new evaluation-only frozen-case runner then passed zero-call preflight on
  clean committed `61e5b14` and executed all 14 cases twice in 28 successful no-retry calls. Its
  immutable raw score is 10/28, but versioned adjudication now classifies it as invalid for model
  semantic quality: the exact provider schema omitted lifecycle and SUPPORT, making 14 attempts
  impossible; SC11 skipped trusted admission and SC14 lacked a settled product rule. The transport
  now exposes and parses the complete runtime contract. A new frozen declarative 14-case benchmark
  asks for desired current beliefs, scores transport/semantics/compilation separately and passes
  contract-perfect provider-free proof through the exact schema/parser. Same-lineage unchanged
  support compiles mechanically to NO_CHANGE, the existing reconciliation adapter is selectable at
  the sole composition root, and PostgreSQL admission/restart/replay pass without a provider call.
  The committed-clean declarative gate then executed its exact 28-call, two-repetition live cap.
  Transport passed 28/28, but the raw scorer passed only 8 semantic and 14 compiler attempts.
  Versioned zero-call adjudication corrects exact-topic, visible-prior-basis and literal-reason
  scorer defects without promoting the run: company meaning passed 24/28, compiler policy passed
  20/28 and the full gate passed 20/28. SR01 missed one required existing-belief revision, SR02 and
  SR06 retained the model-visible continuous/episodic ambiguity, and SR14 returned no effect. The
  100-event gate did not run and remains blocked under TODO-20260825-049. The provider-free v2
  repair now removes lifecycle from the declarative reconciliation prompt, payload, strict schema,
  parser and behavior score. Existing handles derive their stable question from trusted context;
  new beliefs provide only stable question plus current answer, and trusted compilation uses the
  historical continuous storage default without exposing it as a semantic choice. Referenced
  closure now considers any active exactly grounded belief, fails closed above sixteen visible
  candidates and retains exact access/write rechecks. Contract-perfect v2 passes 14/14 through the
  exact provider boundary and compiler; PostgreSQL, cross-owner closure for both historical labels,
  access, restart/replay, composition and Learning add/revise/close gates pass provider-free. The
  production selector is unchanged, no live call ran, and E100 remains blocked pending a separately
  authorized perfect bounded live gate. That live v2 gate is now complete and failed: all 28
  authorized no-retry calls passed transport, while the raw scorer recorded 16 semantic and 24
  compiler passes. Zero-call adjudication corrects eight lexical misses and a two-attempt
  press-room expectation that contradicted the active epistemic ceiling, yielding 28/28 company
  meaning and 26/28 operational behavior. The two remaining failures were one reporter-only REVISE
  instead of SUPPORT and one NO_CHANGE instead of restricted SUPPORT. E100 did not run; selection,
  deployment and scale remain blocked under TODO-20260825-049. Provider-free v3 now makes an
  unchanged existing answer structurally explicit as `current_answer: null`; trusted parsing
  restores the exact issued predecessor and compilation derives SUPPORT versus NO_CHANGE from
  source lineage. A non-null existing answer is therefore a real change. The frozen v3 benchmark
  also versions question-plus-answer semantic identity, wording-independent closure scoring and the
  SR14 newsroom-authority correction. All fourteen ideal cases pass strict wire/parser, semantic
  and compiler gates; focused and broader PostgreSQL/replay/composition/Learning tests pass. The
  complete behavioral suite found only five expected frozen Learning preflight digests, and new
  zero-call v53/v51/v59 receipts close those guards. Bounded live v3 then completed all 28 no-retry
  calls with perfect transport. The target SR07/SR13 corroboration cases passed 4/4 using null
  unchanged answers and deterministic SUPPORT. Raw semantic/compiler scores were 20/28 and 22/28;
  zero-call adjudication corrects two lexical misses and a two-attempt SR11 policy conflict but
  leaves the gate failed at 24/28 operational passes. SR01 twice collapsed two affected questions
  into one new belief, and SR14 twice left an ended referenced assessment active. E100 did not run;
  selection, deployment and scale remain blocked under TODO-20260825-049. Provider-free v4 now
  makes the bounded issued-question set total: every existing belief must be returned exactly once
  as `current`, `unaffected` or `remove`. Trusted parsing rejects missing, duplicate, wrong-owner or
  malformed decisions and erases `unaffected` before the unchanged typed compiler. The frozen v4
  benchmark also corrects SR11's mandatory SUPPORT plus CLOSE topology and versions the two exposed
  lexical defects without changing v1-v3. All fourteen ideal cases pass exact strict transport,
  semantic and compiler gates with zero calls; focused provider/scorer tests, adjacent
  State/composition/Learning integration, the repository suite and refreshed zero-call Learning
  guards pass. Typed State, persistence, migrations, replay, selectors and Learning remain
  unchanged. Bounded live v4 then completed all 28 no-retry calls with perfect transport and twenty
  explicit issued-belief decisions. SR01 now produced the required REVISE plus ADD in both
  repetitions. Six raw semantic misses are zero-call scorer false negatives, so adjudicated company
  and operational behavior is 26/28. SR14 explicitly returned the issued assessment as
  `unaffected` twice instead of closing it. Total accounting solved omission but not that
  authority/currentness judgment. Provider-free v5 now orders the issued-question currentness
  decision before new-State admission and explicitly separates closing an ended pre-event question
  from accepting replacement governing status. The frozen lane preserves the fourteen v4 cases,
  adds four paired completion/non-completion controls and versions the six demonstrated scorer
  defects. All eighteen ideal responses pass strict transport, semantics and deterministic
  compilation on clean commit `0b34ba6`, with zero calls and `git_dirty=false`; focused and adjacent
  tests, refreshed zero-call Learning guards, the final repository suite, Ruff and strict mypy pass.
  The exact six-call SR14/SR15 repair lane then ran from clean `9333ab9`: all six calls passed
  transport and compilation, SR14 closed correctly 3/3 and SR15 remained active 3/3. The immutable
  raw semantic score is 3/6 only because the v5 rooter rejects noun `release` against verb
  `released`; zero-call adjudication records 6/6 company meaning and operational behavior. V6
  versions only that morphology correction and passes clean 18/18 provider-free qualification.
  Its complete live lane then consumed exactly 36 no-retry calls from clean `090a57e`; transport and
  compilation passed 36/36. The immutable raw semantic score is 27/36, while digest-bound zero-call
  adjudication records 36/36 company meaning and operational behavior with zero genuine failures.
  The nine false negatives are five omitted `ending` inflections, one approval-granted synonym, two
  outstanding/unprovided equivalents and one exact issued-identity context miss. The bounded
  reconciliation behavior is qualified. The user explicitly waived the zero-call scorer replay
  and authorized E100. A fresh clean provider-free preflight passed, but the live run stopped at
  E089 after 106/106 successful provider calls: correct closure of the completed VL-4 review exposed
  a compiler parent/child Object-grounding mismatch, then immediate retry collided with the route's
  retained five-minute lease. Ten of twelve earlier checkpoint questions answered; two semantically
  plausible Q-060 responses exhausted trusted answer repair. Learning, projection and final scoring
  did not run. The selector remained unchanged, so this was the current canonical imperative State
  path, not end-to-end lifecycle-neutral adapter proof. Another E100 attempt and every later gate
  remain blocked under TODO-20260825-049.
- Current consolidated-runtime position: `codex/fyralis-v1-consolidated` starts from accepted
  runtime commit `423b743` and includes recovered scientific Learning v4 from archive commit
  `51a5a2c`. The sole application composition root now defaults normal writes to State + Search,
  forces the matching prompt-v28/protocol-v24 pair, forwards both optional Learning models and
  reuses the same Retrieval, State, Investigation and writer instances across every consumer.
  CompanyYear follows the same default. Historical Memory runners request `{SEARCH, MEMORY_EDIT}`
  explicitly. No old branch, worktree, migration, database, receipt or artifact has been deleted;
  scientific Learning scheduling and semantic scale promotion remain deferred.
- Current Object-belief reconciliation position: the architecture and production selector remain
  frozen. Exact-context live root assays passed E007/E012/E014 at 10/10 each; E018 passed 8/10 with
  only two equivalent support edges. Broad direct-belief basis recall was rejected after two clean
  repetitions and one stale-detail regression. The narrower evaluation-only rule exposes basis
  Evidence only for one-hop external active beliefs under `referenced_close_only`; three live
  E001-E020 repetitions have zero hard semantic failures under frozen v6 adjudication, and an
  injected wrong-owner dependency recovered 10/10. A later 500-signal/20-input live evaluation
  processed all inputs through PostgreSQL and kept only 60 active beliefs across 33 Objects, but
  rejected promotion: unrelated source commentary repeatedly overwrote one global Project status
  despite explicit source-authority limits. Both State-backed questions passed and ordinal 400 used
  two real Search rounds. Four of 35 physical calls timed out and one of 25 assimilation batches
  failed permanently. Exact native signal-type interpretation is now implemented for the selected
  reconciliation path: 48 content projections are catalogued, visible Evidence must resolve to an
  exact definition before a provider call, definitions render once per batch and the prompt applies
  an explicit epistemic ceiling instead of latest-report-wins. The frozen nine-case plurality gate
  passes provider-free, a State-aware scorer passes both retained 500-signal checkpoints and the
  read-only churn analyzer identifies 31 high-churn lineages in that failed database. The complete
  repository gate passes 899/899. The first nine-call live gate passed five raw cases: two were real
  perspective-reconciliation defects and two were equivalent wording misses. The raw receipt and
  v1 score remain intact; a versioned v2 scorer and one narrow prompt clarification pass focused and
  zero-provider gates. The corrected second live run fixed both real failures and passed 8/9 raw;
  its only miss omitted the source-medium phrase while retaining all material meaning, compact
  topology and typed Evidence provenance, so a separate exact-receipt adjudication passes 9/9.
  The first 100-signal width-10 canary then stopped safely at ordinal 90 after two consecutive
  batches required Person-identity repair. It had zero high-churn lineages and zero status
  oscillations; the stop came from a deterministic context defect, not the signal-type semantics.
  Visible State retained exact prior names, but its frozen snapshot did not carry their identity
  catalog, so a different current Person sharing the shorter alias could be resolved instead.
  Prompt v8 carries identities explicitly named by visible active State into model and trusted
  admission context without relaxing Person authority. Its fresh 100-signal canary completed all
  ten batches and one source revision with zero repair, proving that fix live. Semantic review then
  found one six-perspective belief cut off at 1,000 characters and one source-revision rewrite that
  dropped an existing partial-draft/stale-policy qualifier. Prompt v9 made bounded synthesis and
  qualifier preservation explicit; a third canary fixed truncation in normal batches but its final
  `RECONCILE` call still used the older direct-operation prompt and collapsed Project 9CDDC4's
  unresolved perspectives. Prompt v10 routes normal State-only source revisions through the same
  belief reconciler. Focused gates, five refreshed zero-call preflights, Ruff, strict mypy and the
  complete repository suite pass. Its first fresh run stopped after two batches because shortened
  synthetic Person names matched shared aliases; admission now uses each State mutation's cited
  Evidence bindings to accept only a unique matching candidate. The adversarial gate and complete
  suite pass. The final fresh v5 canary completed all 100 signals without a quality stop, high
  churn, assimilation/reconciliation failure or legacy write. Its source revision defensibly made
  no State change, but one isolated repair dropped a correct predecessor qualifier after the model
  selected replacement rather than extension. Prompt v11 diagnosed that exact disposition mismatch
  while preserving the Person guard. After the user resumed this bounded work, prompt v12 made the
  repair authority exact: trusted recombination accepts only the identical revision with
  `replace` changed to `extend`, or a safe no-write rejection. PostgreSQL regressions prove exact
  extension, destructive-rewrite rejection and explicit rejection; a frozen B58C12 provider-free
  assay passes 10/10, five refreshed zero-call preflights pass, and the complete repository suite
  passes 907/907. The committed high-reasoning B58C12 live assay passed 10/10 exact responses with
  zero transport or schema failure. The next fresh width-10 execution was preserved at ordinal 150
  after a retained resume overran the intended 100-signal ceiling. Fourteen of fifteen batches
  completed; one exhausted `object_state_changed`, and the final batch recovered on attempt 2 after
  an operator-interrupted indeterminate call. It retained 39 active entries with zero high-churn
  lineage or legacy write, but makes no system-quality claim. That v6 database remains frozen.
  Prompt v13 now exposes the existing belief's establishing-support count, renders capacity
  guidance only at the eight-Evidence bound and preflights an impossible EXTEND before persistence.
  The exact failure-shape PostgreSQL replay freezes nine valid sibling calls and repairs only the
  saturated call to existing SUPPORT. All 909 repository tests and fresh zero-call preflights pass.
  Its fresh v7 live canary reached the exact 100-signal width-10 cap in ten completed batches with
  zero semantic repair, zero status oscillation and 39 active entries across 29 Projects. One of 12
  physical calls timed out and recovered durably. Four raw advisory perspective flags are preserved;
  separate exact adjudication rejects them because each Corporate Newsroom/Statuspage statement
  explicitly retains company-public attribution. The subsequent fresh 500-signal width-20
  evaluation reached `next_ordinal=501` and preserved all Evidence plus a healthy database/export,
  but failed semantic promotion. Seventeen of 25 batches completed and eight wrote no State: five
  exhausted semantic repair and three changed the frozen Object-call count during repair. The
  original unattributed global-status collapse did not recur; surviving beliefs stayed explicitly
  source-scoped. Some instead became long perspective rosters, and live recovery at the bounded-
  support edge was not repeatable. No post-run repair or rerun was made. Production activation,
  source-revision/semantic-repair cutover and E040/E100 remain blocked under TODO-20260825-052.
  The authorized provider-free repair now advances State-only prompt identity to v14, widens one
  compact entry to 1,980 characters, its complete establishing closure to sixteen Evidence items
  and one Object's complete active State to 8,000 characters. A semantic fixed-point contract now
  distinguishes Evidence novelty from State novelty and removes the prior automatic invitation to
  append attributed commentary. Migration 015, both strict provider schemas, Learning/question/
  history consumers and trusted admission share the new limits. The exact width-20 PostgreSQL
  regression establishes sixteen Evidence items, repairs only the redundant seventeenth report and
  commits nineteen frozen sibling updates plus one SUPPORT edge. Frozen plurality v1 remains
  unchanged; v2 adds ten fixed-point/capacity cases and passes its zero-call control. Five refreshed
  Learning preflights and every repository test partition pass with zero provider calls. Live
  repeatability remains unproved. The first clean-commit live v2 gate ran all twenty authorized
  calls with zero transport/schema failures and passed 15/20 responses. Seven cases were stable at
  2/2. SP03 split between NO_CHANGE and SUPPORT for a second team's repeated attributed position;
  SP04 and SP09 consistently added a separate Security-blocker belief instead of revising the
  existing Jira execution-status belief. The frozen gate therefore rejected promotion and the
  100-signal and 500-signal width-20 runs did not start. Prompt v15 then defined dimensions by the
  operational question. Its selected roots passed 30/30 and its fresh 100-signal width-20 canary
  passed. After one evaluation-only repair-drift fix, a fresh 500-signal run reached cursor 501.
  Both State-aware checkpoints and cited questions passed, and 33 tracked Objects retained exactly
  33 active entries with zero dimension collisions. Scale promotion is still rejected: two of 25
  batches exhausted semantic repair, the completed paths wrote 157 revisions and only one SUPPORT
  edge, and four lineages crossed the cross-source churn threshold. Attribution prevented global
  truth collapse, but routine source commentary still formed long disagreement rosters. Prompt v16
  now separates routing from State admission: non-governing label novelty persists only when it
  changes a concrete operational implication, and the same gate applies before belief creation.
  Frozen plurality v3 adds eight admission/saturation cases and passes 18/18 provider-free. A narrow
  unresolved-reference repair guard freezes typed State intent while allowing prose correction; its
  width-20 PostgreSQL regression commits all twenty effects for a valid correction and zero for
  semantic/topology drift. Five refreshed zero-call Learning preflights, prompt-budget checks, Ruff,
  strict mypy and the complete 921-test suite pass. The committed-clean high-reasoning root gate
  passes SP03/SP04/SP09/SP11-SP18 at 110/110. A fresh 100-signal width-20 run then bypasses all 98
  routed routine-noise records with exact Evidence/binding accounting and zero failure or quality
  stop. The subsequent fresh 500-signal run completes all 25 width-20 batches and reduces State to
  16 versions, five revisions and zero high-churn lineages, but fails final semantic admission:
  nine of 11 active entries and the sole support edge derive from explicitly marked operational
  noise. Cutover and production remain blocked.
  The separately authorized provider-free repair now keeps the architecture frozen while reconnecting
  the existing bounded Search and Investigation frontier to the selected State-only belief
  reconciler. Prompt v17 defines State as consequential current understanding and Investigation as
  consequential unresolved understanding, with Evidence-only, State-only, Investigation-only and
  combined outcomes. State-only CompanyYear now selects `SEARCH + OBJECT_STATE`; activated
  Investigations carry typed focus Objects, load their focus State, and may continue, resolve,
  reject or cool. Reusable resolution may settle into related State in the same atomic finalization.
  Protocol correction and semantic repair stay on the selected reconciliation contract instead of
  reverting to the older direct-operation prompt. No schema, migration, memory primitive, verifier
  or second model was added. Frozen plurality v4 preserves v3's 18 cases byte-for-byte and adds ten
  consequential cases; all 28 contract-perfect cases and the focused PostgreSQL Investigation-only
  to State-backed-resolution path pass provider-free. The complete 929-test repository suite also
  passes. Live v4 qualification is still pending, so scale promotion, cutover and production remain
  blocked.
  The first committed-clean ten-case live gate then passed five cases exactly. Read-only
  adjudication accepts three more as semantically correct equivalents: an explicitly uncertain risk
  represented as State plus Investigation, a lexical `corruption`/`corrupts` difference, and a
  disproved Investigation closed as local resolution with the disproof preserved in its reason.
  One Statuspage-only view was genuinely over-admitted as `direct_durable`, and one Search case
  timed out. The prompt now excludes routine source-local views/statuses from `direct_durable`
  unless they change a concrete company consequence. Its clean-commit rerun passes CS01 exactly.
  CS07 returned an invalid provider response instead of timing out and remains the sole blocker;
  one same-byte CS07-only retry returned the identical invalid-response category. Live calls stop.
  All nine cases with semantic responses now have accepted current meaning; Search-response
  protocol behavior remained unqualified. Prompt v18/protocol v16 now make the model wire response
  structurally Search-only or Finalize-only and render Search guidance whenever Search is allowed.
  The internal compiler/runtime/persistence path is unchanged. A real provider-free PostgreSQL
  assay passes Search, Retrieval result injection and finalization in one frozen run with two model
  turns, one Search and zero repair. Focused gates and the complete 936-test suite pass; live Search,
  100/500-signal scale, cutover and production remain unproved. The first actual live assay was
  rejected before model reasoning because `kind.const` lacked the provider-required string `type`;
  the exact schema fix and durable assay-failure handling now pass focused post-fix gates. Its clean
  retry then completed real Search and finalization with two calls and zero repair. Separate
  adjudication accepts the sparse `NO_CHANGE` because the retrieved prerequisite was already
  satisfied and no active predecessor existed to close. Two further live repetitions write grounded
  State. The actual Search root now passes 3/3 accepted continuations with zero repair; the ten-case
  gate then passes 8/10 exact and 10/10 under the same two frozen equivalence rules. CS07 is exact;
  the later 100-signal width-20 gate passed, while the 500-signal gate missed one durable
  architecture proposal and promoted one public status. A frozen isolation-versus-mixed assay now
  disproves batch competition as the root cause: the proposal was rejected 5/5 alone and the
  newsroom status was promoted 5/5 alone, with zero transport/schema failures and complete Source
  Descriptor coverage. No Object-neighborhood runtime split was implemented. Prompt v19 now
  separates a durable institutional event from the claim embedded in its record: proposals,
  approvals and executed obligations may enter State only with their actual modality, while
  publications and comments normally establish only what their source reported. On committed
  prompt bytes, the exact architecture-proposal, newsroom-negative and paired roots each pass
  20/20 live calls, for 60/60 total with zero wrong writes or Investigations. The wider v5 neighbor
  gate passes 18/22 exactly; read-only adjudication accepts three correct lexical equivalents and
  records one safe Slack-to-Search deferral, leaving zero wrong State writes. A real PostgreSQL
  continuation assay proves the two-turn Slack-to-authoritative-Security Search path provider-free.
  In its clean live call, the model made the simpler valid choice: it finalized the Slack trigger as
  `NO_CHANGE` in one turn with exact accounting and no write, so no Search was needed. The untouched
  natural 18-Evidence mixed batch then passed 5/5: exactly one proposal belief each time, the exact
  proposal Evidence as basis, newsroom Evidence as `NO_CHANGE`, preserved unadopted modality, and
  zero Search or Investigation. Prompt v19's bounded admission gate is qualified. Its fresh
  500-signal width-20 evaluation then fixed the prior admission defect: final State contains only
  the architecture proposal and long draft plan, with no newsroom/Statuspage lineage and zero
  churn. Both questions answer correctly. Scale promotion is still rejected: no Investigation
  opened for the unresolved Vendor dependency, and after all 500 inputs the last batch's Search
  returned its own already-visible trigger with expanded Object bindings. Search compaction accepts
  that shape while reconciliation requires exact record equality, so second-turn projection failed
  before a model call and left one batch active. Cutover, another scale run and production remain
  blocked. The narrow provider-free repair now uses one canonical Evidence merge rule in Search
  compaction, request projection and semantic exposure: immutable field conflicts fail closed while
  bound-Object visibility may expand deterministically. Search still exposes a true binding
  expansion to the model, but an already-visible Evidence handle contributes zero new candidate
  results and therefore cannot manufacture authoritative progress. The exact two-turn PostgreSQL
  failure shape now completes with one Search, `new_result_count=0`, terminal `NO_CHANGE`, exact
  replay and no State or Investigation write. A separate exact 13,840-character long-plan assay
  compiles the intended conservative draft-plan State plus the unresolved Vendor-readiness
  Investigation provider-free. Prompt v19/protocol v16, schemas, migrations, selectors and the
  retained failed 500-signal database are unchanged. The bounded live Search crossed the repaired
  merge boundary before its final call timed out. Three exact long-plan calls then produced correct
  conservative State and at least one Investigation every time, but did not repeatably select only
  the Vendor-acceptance unknown: two prioritized conflicting dependency dates and one opened the
  target plus two other issues. The user then explicitly authorized a diagnostic 3,000-signal
  width-20 run on the same frozen bytes. It reached exact `next_ordinal=3001` with all 150
  assimilation batches, 21 reconciliation scopes and 178 semantic runs terminal. All five
  State-aware checkpoints and cited questions pass; the former signals 481-500 Search failure does
  not recur. Final State has 35 active lineages across 32 of 544 Objects from 2,958 unique Evidence
  rows, 58 versions, 23 revisions, three support edges, zero high-churn lineages and no weak public-
  status basis. Two of 187 physical calls timed out and recovered durably; there were nine Searches,
  zero semantic repairs and no quality stop. Scale mechanics and State admission pass this boundary.
  Full semantic promotion remains blocked because all three long documents formed useful State while
  the database opened zero Investigations. Inspection then found that natural reconciliation did
  not issue `OPEN_INVESTIGATION` while unused Search rounds remained; the focused assay had exhausted
  Search and therefore tested a different capability surface. Prompt v20/protocol v17 now offer
  Search and opening together, preserve Search-only responses, and require a transient explicit
  Investigation assessment on every eligible finalization. The exact three missed long documents
  plus ten negative controls pass provider-free, as do focused runtime/compiler/provider gates and
  six refreshed zero-call preflights. The clean positive live gate returned 30/30 schema-valid
  responses: 29 finalized, every finalization opened exactly one Investigation and formed correct
  State, and one selected Search. Read-only adjudication accepts the exact Vendor-acceptance target
  in 25/30, with four supported dependency-date alternatives and one incomplete Search. The raw
  gate remains failed. The later unchanged negative gate opened zero Investigations in 10/10; its
  raw 8/10 reflects two valid durable State writes, not false-positive curiosity. V2 preserves v1,
  classifies preferred/secondary/invalid outcomes, treats Search as incomplete, and keeps State and
  Investigation admission independent. Prompt v21 orders attention by gating power, consequence,
  urgency, resolvability and specificity using the existing assessment reason. Provider-free v2 and
  six refreshed zero-call guards pass. Focused v2 live is now semantically preferred 30/30 on the
  positive set after two read-only evaluator-boundary adjudications and raw 10/10 on the negative set
  with zero false openings. A default-enforced execution control now allows the explicitly authorized
  10,000-signal width-20 diagnostic to assess rolling quality without stopping on it; focused proof
  processed all 100 requested bad-quality records while enforced mode stopped at ordinal 41. The
  first fresh execution preserved 3,383 signals and 210 calls before historical-State selection
  raised `KeyError` for a valid current State target omitted from bounded canonical exposure. The
  failed database/export/dump/receipt remain immutable evidence. The lookup now derives the same
  deterministic handle that later State projection already uses; its exact PostgreSQL regression,
  adjacent history/replay test, Ruff and strict mypy pass. A new single-runtime 10,000-signal
  execution remains next.
- Current phase: the reviewer-driven long-horizon repair, exact 1,000-signal open live canary and
  its provider-free stabilization prerequisite are complete. The paused v4 CompanyYear bundle
  remains unchanged at `next_ordinal=3264` (3,263
  native records) as original failure evidence. The fresh digest-separated v6 canary stopped
  normally at `next_ordinal=1001`, preserving 1,000 native records, 985 Evidence rows, 228
  Propositions, all 66 successful physical calls, a queryable retained database and matching
  portable exports. A digest-separated v3 corpus fixes source-revision author/entity/metadata
  coherence and gives every story stage a distinct immutable provider item identity; v1 remains run
  evidence and v2 remains failed-preflight evidence.
  CompanyYear now registers source-native author references just in time through the existing
  Object source-reference API and binds only literal author mentions. Trusted admission carries
  each cited Evidence's existing resolved Object bindings and rejects a generated Person unless that
  exact Person is authorized by the action's own citations; no new identity table or primitive was
  introduced. Assimilation has no replace/retire authority, reconciliation exposes only current
  direct-impact lifecycle targets, and independent corroboration remains separately authorized.
  Prompt v12 makes Memory sparse and value-bearing without the former record/case/holding taxonomy,
  exposes a flat capability-shaped call list, allows grouped trigger `no_change`, requires
  temporal anchors for transient claims and challenges exact issued-current duplicates. Retrieval
  allocates optional capacity Proposition-first per information need, reports typed lane accounting,
  applies basis-only Proposition temporal joins, and expands previous/next document sections only
  after a selected content seed within existing access, snapshot and budget limits. Prompt-component
  telemetry, source/archetype diagnostics, read-only synthesis-pressure observations and a
  deterministic four-lane ablation receipt are implemented. The live canary confirms identity,
  access/citation closure, conservative lifecycle authority, rumor abstention and temporal
  qualification. It also exposes a deterministic `unknown_object[it/its]` repair that expanded six
  compact actions to nineteen record-level memories; post-break routine retention reached 90.8%,
  compression fell to 1.11:1, and rendered prompt p50/max were 73,144/114,331 characters. This is a
  bounded open-development live result, not production qualification. Current bytes now treat a
  third-person pronoun as local grammar only when an earlier exact Object is grounded in the same
  sentence; unknown names, ambiguous identities, `former`/`latter`, and action-local Person
  authority still fail closed. The exact rejected v6 six-action response now admits unchanged with
  its two multi-Evidence actions. Repair topology is measured from durable attempt receipts.
  Future CompanyYear live runs require a fresh digest using configuration v5, prompt v13 and capability protocol v6,
  with ten-signal batches, a 25,000-character bootstrap, a four-result/4,000-character Search delta,
  a 100,000-character exact rendered-prompt circuit breaker and trailing five-batch quality windows.
  Repair drift and persistent over-materialization close the run normally at a durable partial
  checkpoint; prompt overflow makes no physical call and terminally settles and acknowledges the
  claimed workflow before closeout. The noncanonical Investigation Frontier is now implemented:
  material unexplained residuals can open bounded access-derived questions, future trigger Evidence
  activates them by resolved-Object or lexical overlap, and every activation must be kept, resolved
  or rejected exactly once. Investigations remain outside Evidence, Memory, Search results and
  answer authority. Canonical synthesis still uses ordinary Evidence-cited Memory actions. The
  first authorized post-frontier attempt, v7, stopped at a preserved durable boundary after 280
  signals because the assimilation workflow had not classified the new valid
  `completed_with_investigations` terminal disposition as success. The smallest workflow mapping
  repair now passes its focused regression and the complete provider-free gate; v7 must not resume
  across those changed bytes. Fresh v8 crossed that boundary but stopped safely after 440 signals
  when a Search follow-up rendered 60,053 characters. Its retained database exposed one additional
  closeout defect: a preflight rejection after a successful Search had not terminalized the
  Semantic journal. Current bytes now terminalize that run before propagating the quality stop, and
  the focused regression plus the full 507-test provider-free gate pass. Fresh v9 kept the 60,000
  hard limit and used the existing 35,000-character bootstrap control to reserve Search headroom.
  It crossed both earlier boundaries and stopped normally after 700 durable signals on two
  consecutive semantic-quality windows: 58/96 routine Evidence items became Proposition basis
  (60.42%) and one batch produced 15 actions. The frontier was live but not yet selective enough:
  one open investigation activated 29 times, remained unresolved, and was associated with 57
  Memory actions, including 27 multi-Evidence Propositions. This is a preserved live-model quality
  result, not a new deterministic system defect. Investigation v2 now requires materiality,
  resolution need and trusted focus Objects; activates only through exact focus,
  focus-plus-specific-resolution language or direct lineage; persists compact working state and
  next-needed Evidence; and suppresses broad activation after five no-progress decisions.
  Provider-free proof showed ordinary plural bootstrap already exposes the purpose-built shared
  dependency, so no convergence module, bridge contract or dormant feature flag was added. V10
  proved that the initial bootstrap budget alone did not reserve Search-follow-up headroom and
  stopped safely at `next_ordinal=521` on a 61,143-character rendered prompt. The local Search bound
  produced fresh v11, which reached exactly `next_ordinal=1001`: 1,000 native records, 985 Evidence
  rows, seven Propositions, one open Investigation, zero ambiguous/unresolved bindings, zero
  routine Proposition basis and no quality stop. Its selectivity containment is not I11 quality:
  both labelled durable holdings in the frozen 561–700 slice were missed, all five checkpoint scores
  failed and 31/97 physical calls were `protocol_schema_invalid`, leaving 12 failed batches and one
  retryable batch after the existing workflow retry.
  The first authorized prompt-v12/Object-state live qualification used the real
  `gpt-5.6-sol` model on the open partition only. Two preserved prompt-budget attempts stopped at
  280 and 260 signals, establishing that bootstrap size and batch size jointly determine rendered
  headroom. The final 20,000-character/bootstrap, five-signal-batch attempt crossed both limits and
  durably processed 910 signals with 365/365 successful physical calls, 116 Searches, zero
  ambiguous or unresolved bindings, five current Propositions and 27 terminal semantic batches.
  It then stopped on `repair_topology_drift`, but current-receipt reconstruction proves the last
  batch preserved one Memory action exactly: the evaluator had compared a one-call local repair
  payload without its four frozen siblings. The 27 terminal batches expose a separate real runtime
  defect: admission stopped at the first independently invalid sibling, so the one allowed repair
  could reveal another invalid state update only after the first was fixed. Current bytes now
  collect all independent state, Investigation and Memory admission failures before requesting one
  localized repair, while drift scoring recombines the repair with frozen siblings. Admission
  rules and the one-repair ceiling remain unchanged.
  The preserved 450-signal review is now repaired at its next measured provider-free boundary.
  Semantic Search allocates one eligible Evidence floor per need before optional Propositions,
  carries it through assembly or emits a typed hard-bound omission, and keeps Answer retrieval
  Proposition-first. CompanyYear uses two questions and the existing two rounds. Prompt v13 orders
  state comparison, reusable-structure judgment, focused Search, same-run settlement and only then
  persistent Investigation. Surface-without-update advances no-progress, repetitive focus is
  suppressed, and migration 007 distinguishes local-only resolution from reusable structure tied
  to issued/admitted Memory. Semantic-slot scoring and authoritative database counters repair the
  evaluation boundary. A read-only replay of 70 saved Searches increased selected Evidence from 67
  to 159 and needs with Evidence from 62 to 140, exposed 128 character-bound omissions and changed
  no monitored database row count. Candidate generation was deliberately unchanged.
- Current company-demo reliability gate: the 200-signal-per-partition reduced rehearsal passes all
  provider-free invariants on ordinary runtime wiring, including exact batching, duplicate and
  revision behavior, restricted abstention, source checkpoints, read-only questions and integrated
  crash recovery. Its immutable aggregate is
  `artifacts/evaluation/company-demo-reliability-v1/provider-free-receipt.json`. The subsequent
  first eight-call-capped live canary completed six successful model calls and both grounded public
  answers, but created no target Product lifecycle; its preserved failure is
  `artifacts/evaluation/company-demo-live-canary-v1/runs/live-20260820T225324Z/failed-receipt.json`.
  Versioned v2 then ran four explicit active-to-closed stages in four exact batches. All eight calls
  succeeded; the target State advanced through suspected, unknown, corrected and closed versions,
  formation reactivated history, two answers were grounded and read-only, restricted Evidence did
  not leak and the episode was not promoted to reusable Memory. The raw receipt remains failed
  because its evaluator treated `no incident remediation remains pending` as affirmative pending.
  A separate zero-call adjudication corrects that negation error and passes every invariant while
  preserving the raw bundle. The saved-query CLI now has explicit bounded live controls and durable
  call journals while remaining provider-free by default. Scale v1 preserved a terminal failure at
  ordinal 11 because its legacy deterministic mirror copied all routine records into Memory and
  exhausted repair's action budget. Evidence-only scale v2 completed 226 exact batches through the
  saved cursor at ordinal 2,261 with zero external calls and zero canonical semantic writes, then
  exposed superlinear Retrieval growth and failed resume after an interruption because committed
  signal writes were ahead of the saved cursor. Both scale bundles remain preserved and must not be
  resumed. The temporal Object-to-Evidence path now passes its user-accepted 500,000-Evidence gate;
  the interrupted 5M attempt is preserved as a non-pass and explicitly waived. CompanyYear now
  validates exact committed binding receipts after a legacy digest conflict and creates only missing
  bindings. Complete- and partial-binding crash tests pass without skips or duplicates. A fresh
  clean-byte 200-signal rehearsal then passed staged restart, uninterrupted-control parity,
  integrated fault recovery, lifecycle/access/questions and all invariants with zero provider calls.
  The fresh capped live canary was authorized and stopped after two successful calls in batch 1:
  unresolved pronouns required local repair, and the repaired investigation named no issued focus
  Object in its resolution need. That receipt remains a correct historical failure. Current prompt
  v22/protocol v7 now makes Investigation focus a required tuple of issued Object handles instead
  of deriving identity from `resolution_need`. After the one allowed repair is exhausted, only
  invalid noncanonical Investigation siblings may be rejected with typed audit receipts while
  already-valid canonical Memory/State siblings commit; canonical failures and Investigation-only
  failures remain fail-closed. JSON-mode access compartments are canonically sorted before request
  hashing. The production-shaped mixed-call, exhaustion/replay, provider-schema and cross-process
  digest regressions plus the complete repository gate pass with zero provider calls. The v4
  preflight also passes from clean commit `d558d9a` with runtime digest
  `1732b076962749d5fabfb2c617852f97fa4998fd8e4a7715f5edd87cab48a117` and zero provider calls.
  The freshly authorized v4 canary then passed from clean commit `67f5a38` with all eight calls
  successful and zero failed invariant. Four target State stages, historical reactivation and two
  grounded read-only answers passed. Batch 4 recorded and rejected one still-invalid optional
  Investigation after repair exhaustion while committing valid canonical siblings, directly proving
  the new containment boundary; batch 1 separately opened one valid typed-focus Investigation. The
  Fresh provider-free scale v3 then reached the user-accepted 18,000-signal boundary across four
  completed invocation receipts. An operator interrupt after durable ordinal 16,924 resumed exactly
  to 18,000. All workflow, binding and question failure counters are zero, 50 questions changed no
  canonical write counter or forbidden-fragment count, and external calls are zero. The user
  explicitly cancelled the remaining 34,047 signals because wall-clock cost was too high. The
  runner correctly remains partial; the company-demo reliability task is closed at this narrower
  scale/continuity proof boundary. A separately authorized fresh 18,000-signal live attempt then
  stopped at cursor 71 after 14 recorded calls: every completed batch required unresolved-pronoun
  repair and 69 routine plus one duplicate signal produced 53 Object-State effects. A provider-free
  adjudication later corrected the initial copy diagnosis: all 53 effects held potentially useful
  current orientation and none copied the operational metric or incidental Customer/Vendor IDs.
  The failed semantic boundary was instead attribution and conflict reconciliation: 48 effects
  promoted a source perspective to unqualified truth and 27 left differing multi-status context
  unresolved. The canary gate measured only Proposition/Memory retention and missed this State
  surface. Its
  database, in-flight batch, call journal, export and dump are preserved and must not be resumed.
  Current prompt v24/protocol v8 expose standalone State language, source attribution and
  disagreement preservation while preserving conservative admission. CompanyYear configuration v8
  retains the repair stops and State epistemic observations, but makes the latter advisory by
  explicit user direction. The retained database
  reproduces all adjudicated counts and would now stop after batch 1. A fresh capped v24 canary then
  processed 20 signals in two clean calls with zero repair and 16 State effects. Its raw gate stopped
  on five flags, but exact review showed all were literal evaluator false positives: all 16 effects
  were attributed and both multi-status contexts were preserved. Bounded normalization and the
  missed v7 configuration-label bump now pass provider-free. A second canary persisted v7 and
  safely attributed nine effects to named actors in one clean call, but exposed that the evaluator
  implemented only prompt v24's named-source alternative. Exact Evidence bindings now enforce the
  full source-or-actor rule provider-free. TODO-20260821-041 is deferred while the semantic stop is
  disabled. A fresh authorized 18,000-signal v2 run then stopped at `next_ordinal=101` after 100
  signals and 14 successful calls because its final two batches both required trusted-admission
  repair for prior-State Person identities that current formation Evidence did not authorize. The
  advisory semantic evaluator did not stop it. Object State now replaces full-summary rewriting
  with independently evidenced, immutable entry lineages under prompt v25/protocol v9 and migration
  009. The model emits only bounded add/revise/close deltas; unchanged entries keep their original
  Evidence, identity and access lineage mechanically. Legacy summary effects remain immutable and
  read-only. The complete 763-test gate and a fresh clean-commit 200-signal rehearsal pass with
  restart/control parity, fault recovery and zero provider calls. A fresh post-change v2 canary then
  processed its frozen 40 signals in four exact batches and answered two questions using six of
  eight allowed calls, all successful. Product 01D98D persisted the complete suspected-to-closed
  lifecycle as 15 entry operations and ended with only an operational/no-remediation entry. The raw
  evaluator failed because its live timeline reader still stringified the retired nullable summary
  field; evaluator v3 and the corrected State-entry projection pass the preserved database with zero
  additional calls. Raw and adjudicated receipts remain separate. The live 18,000-signal target is
  incomplete. A new current-byte rehearsal and scale preflight then passed provider-free, and the
  separately authorized v3 live-scale execution crossed the old repair boundary with 65 clean
  batches. It stopped normally at 650 signals because two consecutive windows retained too much
  routine Evidence as single-basis canonical Propositions. All 77 calls succeeded, all three
  checkpoint questions were grounded and State lineage remained healthy, but checkpoint fact
  capture was 0/3. Preserve the database and stop; no further live run is authorized.
  Current bytes now also repair the independent State-cardinality defect exposed by that retained
  run. Prompt v26 treats State as scarce, lossy orientation, defaults reports and ordinary status to
  Evidence, and admits a perspective or disagreement only when it has a concrete present decision,
  action, obligation, exposure or risk consequence. Protocol v10 allows at most one add per Object
  per batch. Trusted admission and transactional persistence cap new growth at six active entries
  per Object while leaving historical over-limit heads readable and closable. No corpus-role filter,
  ontology, schema, migration, evaluator or provider call was added; the Memory-selectivity stop and
  live authorization boundary are unchanged.
  A fresh current-byte 200-signal rehearsal now passes all 20 exact batches through three staged
  invocations, uninterrupted-control parity, integrated fault recovery, lifecycle/history and
  read-only questions with zero external calls. The retained proof database contains six State
  effects—one add and five revisions—and one final active entry. No effect exceeds one add and no
  Object exceeds six active entries. A fresh 40-signal canary on clean commit `c0d0674` then
  qualified live-model instruction following narrowly. Six of eight allowed calls completed
  without repair or Search. Only Product 01D98D received State: one add, two revisions and one close,
  never more than one active entry, ending with none. No routine Object received State, no
  incident-only Proposition was created and both questions were grounded and read-only. The raw
  evaluator missed `no confirmed cause` and the explicit empty active set; evaluator v4 and a
  separate zero-call adjudication pass the immutable receipt. The two unused calls are closed. This
  does not repair the separate canonical-Memory selectivity stop or prove an 18,000-signal live run.
  The State-only architecture now passes both its six-case contrastive proof and a provider-free
  normal-loop qualification on the exact prior 650-signal open trajectory. Normal Assimilation and
  Reconciliation receive only `object_state`, with no Proposition or Investigation path and no
  required Memory writer. All 650 inputs complete over three resumable invocations; nine duplicates
  leave 641 unique Evidence rows and 634 semantic members in 65 bounded batches. PostgreSQL records
  99 adds, 296 revisions and 74 closures across 32 Projects but ends with only 25 active entries,
  one per scope. No Source description leaks into Evidence or State, the saved question cites its
  exact Evidence basis read-only, and completed replay is exact. A subsequent five-case live canary
  on clean commit `66d7f71` passes with `gpt-5.6-sol`/medium in exactly five calls and zero repair or
  Search. It correctly distinguishes Project State, a Requirement's own rule without dormant Orion
  State, one bounded attributed disagreement, exact closure and source-description no-change.
  PostgreSQL persists three adds and one close, ends with two active entries at maximum one per
  scope, and contains zero Propositions, Memory commits or Investigations. This is narrow live-model
  instruction-following evidence, not a 650-signal live qualification. The first periodic-learning
  boundary now passes both provider-free structural admission and a five-case live semantic shadow
  gate over exact persisted H2 State histories. `gpt-5.6-sol`/medium proposed the qualified pattern
  twice, chose the nearest workflow owner despite reversed display order and rejected a semantic
  near-duplicate, same-episode repetition and one-episode support. Trusted admission emitted only
  non-writing receipts, and canonical counts did not change. H3 connected-Object assembly now also
  passes provider-free over exact persisted `grounded_object_ids`: each useful trajectory combines
  review-mode State from the process with wait-outcome State from its connected Project, while an
  ungrounded pair is rejected. Its first live gate stopped safely after two calls when the second
  response used the trusted counterexample as supporting basis. Prompt v2 states those roles as
  disjoint; a freshly authorized five-call run then passed every case. Both positive proposals chose
  the process owner, used only two independent supporting episodes, kept Comet in counterexample
  review and avoided causality. Duplicate, shared-rule and insufficient-support cases abstained.
  There is still no scheduler, checkpoint, synthesized store or writer. Production still uses
  `memory_edit`/prompt v26/protocol v10, legacy Proposition paths remain active and read/write, and
  no synthesized State, migration or cutover is included.
  H4 analogous-Object shadow Learning now passes provider-free and live over a frozen reviewed
  cohort of unrelated Projects. Each trajectory remains one Project history, no direct connection
  is asserted, repeated use of one Object as two analogies is rejected, and a mechanism-mismatch
  negative accompanies the positive rollback-ownership pattern. `gpt-5.6-sol`/medium proposed the
  qualified noncausal pattern twice, kept Atlas/Beacon as support and Comet as counterexample,
  selected the Company despite reversed owner display, and abstained on a semantic near-duplicate,
  shared `blocked` wording with different mechanisms and insufficient independent support. All five
  calls passed and canonical counts stayed unchanged. This is reviewed-cohort precision evidence,
  not automatic analogous retrieval, synthesized writes, scheduling or production activation.
  The first Phase 6 persistence boundary now passes provider-free on migration 010. Synthesized
  entries use the same append-only Object State table and add only formation mode, exact basis
  State-entry-version IDs and the admitted Learning receipt digest. Their effect context explicitly
  claims no model-visible Evidence; ultimate visible Evidence is revalidated through the basis
  entries. Store authority prevents normal observed writes from revising or closing synthesized
  lineages. Add, revise, close, replay, invalid basis and rejected admission all pass, ending with no
  active synthesized entry. Production composition, scheduling/checkpoints and activation remain
  absent. Phase-6-byte H2/H3/H4 provider-free v3 preflights passed with zero calls; their earlier
  live receipts remain historical live-quality evidence for their exact prior bytes.
  The explicitly invoked periodic Learning path is now complete provider-free through its smallest
  directly connected runtime. Migration 012 gives observed State-entry versions one durable global
  sequence plus per-access-scope checkpoints and exact batch journals. The loop claims membership
  before provider work, then assembles at least three paired Object trajectories through exact
  grounded local-Object/system IDs. It reads bounded visible observed history for those already
  relevant Objects because the mechanism-side State may have closed while the outcome remains
  current; outcomes alone never qualify a cohort. It makes at most one model call, reuses trusted
  shadow admission and writes at most one synthesized State transition. Exact model response and
  admitted transition bytes survive every crash window. A later ordinary run receives a learned
  entry as read-only current State on its already-bound governing Object and records that exact
  entry-version ID in downstream formation lineage. Access isolation, disconnected-cohort no-call,
  duplicate rejection, one-sided no-call, provider indeterminacy, post-write recovery and replay
  pass. The first one-call live attempt failed safely before any write or checkpoint advance: the
  current-only selector omitted closed workflow-side entries and sent outcomes alone. A second
  clean one-call attempt received the correct paired cohort and failed only because an otherwise
  structured response returned set-like references in nonlexical order. Trusted parsing now sorts
  those IDs while still rejecting duplicates and admission still rejects every unknown or mismatched
  reference. H2/H3/H4 v10 preflights and runtime preflight v4 record zero external calls; the latter
  reuses the retained H3 database and proves three two-sided trajectories, one synthesized write
  and call-free replay. The final clean one-call live canary passed on those exact paired semantics:
  Atlas/Beacon supplied support, Comet remained the explicit counterexample, the governing workflow
  received one synthesized noncausal association, checkpoint 0 to 12 committed and replay made no
  second call. The compact five-turn E2E now passes provider-free from seven raw observations
  through paired online State, one synthesized workflow entry and one later Delta write carrying
  its exact governing entry ID. That gate repaired journal replay so absent synthesized-lineage
  fields stay absent rather than expanding to digest-changing empty defaults. Runtime composition
  remains inert unless a caller explicitly supplies a Learning model and invokes the loop. The
  first compact live E2E stopped safely before Learning: Comet's completed negative outcome was
  correctly treated as no-change, so only two Project-side outcomes formed a cohort. A corrected
  provider-free v2 fixture uses a positive current Comet condition and now stops before downstream
  model work whenever Learning writes nothing. The resulting five-call live flow passed
  semantically, but audit found its runner hashed in-memory datetimes differently from the JSON
  writer. Provider-free v3 now reuses the repository's canonical JSON digest and proves the stored
  receipt digest is independently reproducible. The subsequent live run passed every semantic,
  lineage, replay and integrity requirement but the raw gate rejected a valid second downstream
  observed entry on the workflow. Provider-free v5 accepts only the bounded one-or-two-Object
  downstream shape and verifies exact learned lineage on every effect. A zero-call adjudication
  passes the immutable live run without rewriting it. The compact E2E gate is complete. Background
  scheduling, automatic analogous-Object discovery, large-corpus Learning and production activation
  remain absent. The new 18,000-signal composite qualification runner was stopped by the user after
  12,520 signals committed because evaluation-only runtime-trace projection slowed to about one
  ten-signal batch per minute and produced a 255 MB event log. It keeps the exact CompanyYear tenant State-only,
  invokes zero-call Learning checkpoints against its one-sided Project histories, exercises real
  PostgreSQL Retrieval for a saved question and runs the already-proven compact Learning write in a
  separate companion tenant so probe Evidence cannot contaminate CompanyYear replay. The partial
  database, portable export, dump, quality metrics and immutable closeout are preserved; no live
  calls ran, and the remaining full gate is deferred.
- Current Object-State belief-dimension gate: commit `b61c5c2` implements one fused active entry per
  stable Object-local dimension, explicit `replace`/`extend` support, full support-closure authority,
  legacy close-only compatibility and the shared normal/State-only fusion prompt. Migration 013 is
  additive and preserves old rows/digests. Final H2/H3/H4, Learning runtime/E2E and State-only
  preflights pass with zero model calls. A clean 200-signal rehearsal passes restart/control parity,
  fault recovery, read-only questions and replay; all six State versions are dimensioned, one fused
  entry remains active and exact active-dimension collisions are zero. Commit `e66990d` then repaired
  live-discovered source-authority and provider-wall-clock ambiguity without new machinery. Its fresh
  200-signal live gate completed in 32 successful calls: 199 unique Evidence rows produced 85 State
  versions but only 34 active entries across 29 Objects, maximum two per Object, with 38 adds, 43
  revisions, four closes and zero exact active-dimension collisions. The fused State gate passes;
  State-aware question orientation, legacy-head cleanup, larger scale and production remain separate.
- Latest completed H7 gate: provider-free longitudinal qualification passed on historical v21 plus
  the production H2/H3 path. Prompt v24 changes the State language contract and has not rerun that
  complete assay. The v21 gate's fresh 50-signal corpus ran in five batches of exactly ten. Automatic
  same-Object history reactivated the LR-7 legal cause, BC-9 capacity rule and RV-1/RV-2 review
  counterexample after all three were absent from compact current State in batches 2-3. Two ordinary
  model-directed Searches descended to exact Evidence only for causal proof and durable reuse; the
  contract Proposition was replaced from $5.0 million to $5.2 million; duplicate signal 29 became no
  Proposition basis; and a restricted historical version was filtered before selector/provider
  context. All five current-State, exact trigger/history formation, replay and access gates pass in
  eight model-shaped attempts and zero provider calls. The live-guard-complete immutable preflight is
  `artifacts/evaluation/state-history-longitudinal-v1/provider-free-preflight-v2.json`, SHA-256
  `0f1b3aadc852ff4cd005dda0359af1d7d0f50f9e8144db78c6982bf6c0e0d585`. This remains the passing
  provider-free reference; the corresponding live gate completed and failed downstream.
- Prior live-model gate: H7 passes the versioned longitudinal-outcome adjudication 12/12 over the
  immutable v2 live receipt, with zero additional model calls. The raw aggregate remains preserved
  at 0/3 because the frozen v1 evaluator requires one canned State/Memory/Search topology.
  Functionally, automatic history induced one precise LR-7 Search, exact Evidence 3 reached the
  model, all three meanings reactivated, and final Memory contained one corrected contract, BC-9
  rule and RV counterexample. Batch 5 correctly skipped Search because BC-9 and the counterexample
  were already current Propositions. Restricted history, correction, duplicate handling and replay
  pass. Adjudication SHA-256 `21e76ce31c356aa8034e097e667a41f45038078153c41b3c35bbdc8f6cd1b6bd`.
- Prior completed runtime gate: H3 atomically projects selected same-Object history and records exact
  formation lineage in the active v21 runtime. The journal freezes bounded windows before the first
  model turn; provider context marks them superseded orientation only; every new State effect records
  exact Object ID, State version and effect digest without adding Evidence support or any handle.
  Admission rejects hidden or changed references. Legacy formation payloads retain their historical
  digest, while new effects explicitly record an empty tuple when no history was visible. The H3
  receipt passes all five focused invariants with zero provider calls; formatting, Ruff, strict mypy
  over 110 source files, architecture, contracts, I0-I10 and all 687 tests pass. This is a local
  production-runtime cutover, not deployment or live-model quality proof.
- Prior completed history-discovery gate: H2 same-Object historical-State discovery is complete provider-free on
  the active v21 branch. Selector v2 preserves distinguishing terms when only one candidate exists
  and admits history only as complete anchored windows, so a tight character/version budget cannot
  retain an orphan adjacent row. The frozen six-case receipt again recovers 8/8 exact and 8/8
  semantic-equivalent oracle versions, leaves both negative cases empty and records zero access,
  duplicate-current, replay or State-compression-loss failures. Formatting, Ruff, strict mypy over
  110 source files, architecture, public contracts, I0-I10 and all 685 tests pass. This proves the
  discovery boundary separately from downstream model use.
- Prior completed prompt gate: prompt v21 is now the active prompt for new assimilation and reconciliation
  runs. It promotes the live-qualified capability-shaped core, exact conditional-scope guard,
  always-on typed current-State projection and target-gated lifecycle action rule. Search,
  historical-State, lifecycle and reconciliation modules appear only when their capability or
  context is present; question answering keeps its existing separate prompt. The provider-free
  cutover receipt proves all eight production instruction strings, complete Turn digests and
  rendered provider prompts are byte-identical to the immutable 8/8 live passing log. The final
  repository gate passes formatting, Ruff, strict mypy over 109 source files, architecture, public
  contracts, I0-I10 and all 679 tests. This activates v21 in current code only; it is not deployment,
  a new live-model run, the 50-signal trajectory, H2/H3 completion or production-operation proof.
- Prior completed State-first gate: prompt v18 corrected the semantic policy conflation exposed by review,
  while prompt v17 and longitudinal assay v2 repaired the original State-retention
  failure, while the evaluation-only perfect-Retrieval control now passes provider-free. The same
  existing composer now
  tells State to exclude routine/no-change administration, cleanly remove superseded values and
  omit dormant contingencies until a new signal activates them. The v2 fixture keeps 50 signals in
  five batches of exactly ten, hides Falcon/failover from every late trigger and Search question,
  and uses neutral label `Redwood CR-17`. A passing run requires Falcon to remain absent from State
  versions 1-4 and exact signal-10 Evidence to enter version 5 through Search. The current-byte
  provider-free PostgreSQL run passed all five gates in six calls, with one Search and one exact
  Search-delta Evidence item. Ruff, strict mypy, architecture/contracts, I0-I10 and all 563 tests
  passed before the exact bytes were committed as `7769b72`. The fresh `gpt-5.6-sol`/medium run
  completed all 50 signals in eight calls under the cap of ten. It eliminated every forbidden
  routine/stale fragment, kept Falcon absent through version 4, cleanly replaced `$2.1 million`
  with `$2.2 million`, and requested the intended batch-5 Search. That Search named Atlas despite
  the stable CR-17 identifier, returned eight current Propositions plus four Evidence candidates
  but omitted signal 10, and the model correctly left CR-17's substance unresolved. The immutable
  live receipt therefore remains `passed=false`. Two other strict matcher misses (`while` for the
  Friday/Monday divergence and `ruled out` for `disproved`) are diagnostics, not the promotion
  blocker. Company State remains evaluation-only; State remains noncanonical and is not
  Proposition basis or answer authority. The new control reuses all 50 signals and five exact
  ten-signal batches. Its natural Atlas/Redwood CR-17 Search first executes ordinary Retrieval,
  which returns twelve candidates and still omits signal 10. Only after that model-authored Search
  does the evaluator exact-select signal 10 through canonical hydration and return it within the
  same twelve-result bound. Falcon/failover is absent before Search and present afterward; all five
  batches pass in six model-shaped calls, and version 5 records signal 10 among five immutable Search
  Evidence IDs. The authorized live control then completed all 50 signals in seven successful calls.
  Its batch-5 model independently asked the neutral CR-17 question, the twelve-result baseline again
  missed signal 10, the twelve-result control delivered it, and the final State correctly incorporated
  the requirement with exact Search lineage. The aggregate live receipt remains false because of two
  frozen synonym misses and one extra batch-3 Search. This establishes only downstream causal behavior
  under perfect Retrieval, not current Retrieval or integrated S4. The broader provider-free
  reference gate now also passes: 50 public signals in five exact ten-signal batches, eight
  model-shaped calls, two independent authorized historical activations, clean later correction,
  one restricted non-disclosure, pre/post visibility, exact lineage, compact citation-free State,
  Search discipline and zero-call replay. Two deterministic fault responses are rejected at their
  named boundaries. Two independent live reference runs then completed in eight successful calls
  each with the exact Search pattern, but neither passed the aggregate gate. Both retained dormant
  Cobalt and Silverline meaning before Search and created 13/14 direct-fact Propositions without any
  retirement. Run 2 also revived stale Aster and `$4.0 million` State after Search. The live runs
  expose that v1's Evidence-only pre-Search visibility check misses answers already present in State
  or Propositions, so the claimed activation boundary is not yet sound. Prompt v18 keeps the same
  composer and makes the roles explicit: local relevance controls State, independent reuse controls
  Proposition admission, and Evidence supplies exact history/proof. Inactive durable rules may
  remain Propositions without entering State, and a complete visible Proposition need not trigger
  ritual Evidence Search. Focused provider-free prompt/projection tests and the complete 569-test
  repository gate pass. The corrected v2 downstream reference now also passes provider-free in nine
  calls. It keeps exactly three reusable current Propositions, activates CP-9/VL-4 State directly
  from visible Memory, retrieves only Evidence-only LT-7, settles two corrections through mutable
  reconciliation handles and scores every current State/Proposition surface. Its exact bytes pass
  the complete 573-test repository gate. The authorized v2 live repetitions are now negative. Run
  1 created six batch-1 and eleven final current Propositions, searched unnecessarily in batches 2
  and 3, used all ten provider calls and had its attempted eleventh call blocked before provider
  use. Run 2 created seven batch-1 and ten batch-2 current Propositions, searched in both batches,
  and stopped before batch-3 correction because two CP-9 homes made the singular mutable target
  ambiguous. Both runs put inactive CP-9 into local State; run 1 also retained inactive VL-4 and
  episodic LT-7. The corrected downstream system therefore remains unqualified with a live model
  even under perfect Retrieval. Prompt v19/reference v3 now repairs the observed contract mismatch
  provider-free. V19 applies the State-disappearance test, narrows local-status Proposition copying
  and blocks unnecessary/inactive-rule Search. V3 scores unique required semantic roles plus
  State-copy exclusions rather than exact scripted row topology, preserves ambiguous correction as
  a terminal receipt, and passes the complete 578-test gate with a nine-call deterministic receipt.
  Two authorized v3 live repetitions are now preserved and negative. Run 1 completed all five
  batches in nine calls; run 2 executed ten provider calls and had an eleventh semantic attempt
  blocked by the cap. Both completed the two singular corrections, mapped every Proposition basis,
  preserved replay/access/citation boundaries and used Searches `[0, 0, 0, 1, 1]`. The result is not
  a clean model-quality verdict: the scorer rejects semantically equivalent `expands`/`expansion`,
  exact-date/weekday and `no satisfaction record`/`no record` wording; it treats negated LT-7 local
  history as affirmative; it forces Search when rich local State already answers; and it requires
  unchanged related State to be rewritten. Run 2 independently proves the absent-history branch can
  retrieve LT-7 into exact lineage. Reference v3 therefore remains unqualified despite its
  provider-free pass. Reference v4 then repaired those frozen semantic and accounting assumptions
  provider-free, and the historical-State R1 sequence advanced through bounded oracle projection,
  one negative final-State live comparison, and the versioned synthesis-routing diagnostic. The
  latest clean v2 live run parsed all ten outcomes and passed historical synthesis 10/10. Its
  exclusive relevance labels failed 2/10 where current materiality overlapped unresolved status or
  durable reuse; all eight downstream routes that remained formally evaluable passed. The frozen
  receipt remains `passed=false`. Factorized v3 now passes provider-free across synthesis, present
  materiality, durable reuse, resolution, semantic destination, source-inspection need and immediate
  action. Its authorized live run then completed and parsed all ten calls but failed the frozen
  aggregate: all four new Exact-history meanings were treated as durable Proposition candidates,
  including the resolved correction and completed Selene prerequisite. Versioned v4 repaired that
  action bias live: matters-now, durable reuse, destination, source inspection and next action all
  passed 10/10, including both resolved no-action cases. Its strict aggregate remains false because
  Legal used another correct uncertainty paraphrase absent from the matcher and the counterexample
  exposed that semantic resolution is independent from exact Evidence grounding. Versioned v5 now
  repairs only those two diagnostic boundaries provider-free; all seven dimensions and exact v4
  live-response controls pass. Its authorized live comparison retained the repaired no-action and
  counterexample behavior but failed Legal alone by treating co-occurrence as a resolved causal
  answer and current-State destination. Versioned v6 now makes the causal boundary explicit and
  passes every frozen and prior-live control provider-free. The user explicitly accepted v5 for
  progression despite the preserved frozen negative artifact, then chose a broader H1 reliability
  check before H2. Reliability v1 freezes twelve diverse cases across Current and Exact-history
  arms: the original five plus continuing governance, completed one-off history, conflicting
  explanations, durable thresholds, ownership correction, partial causal trajectory and reactivated
  local constraint. Its deterministic preflight passes all seven dimensions 24/24, encodes an exact
  24-call live ceiling and makes zero provider calls. The authorized live comparison then completed
  all 24 calls with every provider response successful and every diagnostic parsed. Six downstream
  dimensions pass 24/24; synthesis passes 23/24. The lone conflicting-explanations miss preserves
  pricing versus onboarding and causal uncertainty but drops the Sales-to-pricing and
  Support-to-onboarding attribution. The immutable aggregate therefore remains false. Production
  still supplies no historical State automatically, and no lineage cutover has begun.
- Next phase: keep the measured ordinary Retrieval defect deferred in TODO-20260817-037. Preserve
  the reliability-v1 live result as a narrow attribution failure. The separately authorized
  50-signal longitudinal reference completed all five batches and ten allowed calls but is strictly
  negative. It over-materialized dormant State and local-status Propositions, kept Lumen State
  visible before its need, searched an already-visible VL-4 rule instead of hidden LT-7 and later
  dropped CP-9's explicit identity from Orion State. Restricted Amber history remained inaccessible,
  both corrections settled and trusted admission rejected invalid corroboration. Separately, the
  gate's exact batch-number State-version rule is stale because fully lineage-backed reconciliation
  State updates legitimately advanced versions. `retention-forensics-v1` now reconstructs all ten
  original model turns exactly from the retained database: every full Turn digest, response digest
  and rendered prompt length matches. Its provider-free receipt freezes seven disputed-meaning
  expectations and seventeen one-variable counterfactual requests; the complete 612-test gate
  passes. The first matrix attempt then stopped before any provider call because fresh-process
  serialization reversed an unordered capability pair and changed all full Turn digests. JSON
  serialization now orders capabilities lexically while retaining `frozenset` validation and
  in-memory semantics. A fresh database/process under the previously failing hash seed reproduces
  10/10 Turn digests, response digests, prompt lengths and original prompt hashes; the complete
  614-test gate passes. A freshly authorized live attempt then executed only the four ORIGINAL
  controls: batch 4 searched LT-7 directly instead of repeating the preserved VL-4 misrouting, so
  the immutable stop gate rejected baseline reproduction and skipped all thirteen counterfactuals.
  The broad matrix is now superseded for the remaining retention diagnosis by
  `delta-first-persistence-v1`: three independent, symptom-local questions test isolated State-delta
  judgment, the real Batch-1 tool contract with only a delta-first policy added, and isolated
  Batch-3 Proposition/lifecycle judgment. Its provider-free preflight freezes a three-call ceiling,
  preserves the latest Batch-1/Batch-3 outputs as negative controls and passes the complete 619-test
  gate. Its authorized live run completed exactly three calls. Both isolated judgments passed every
  frozen dimension, but the integrated request still copied dormant CP-9/Aster into Orion State;
  it did correctly omit Lumen State and latent LT-7. The predeclared result is therefore
  `INTEGRATION_CONTRACT_REMAINS_BLOCKER`, not support for a production delta-first prompt change.
  The reviewer-proposed capability-shaped replacement is now frozen evaluation-only as
  `capability-shaped-prompt-v1`. Its exact 2,326-character Batch-1 candidate removes the competing
  broad-retention instructions from the active 9,549-character v20 policy while leaving the full
  company context and write schema unchanged. Provider-free proof freezes two exact A/B
  repetitions, a four-call hard stop and the eight named adversarial cases under a twelve-call
  maximum; all five source modules, twelve request projections and sixteen scorer controls pass.
  The frozen live assay then stopped correctly after four successful A/B calls with
  `BASELINE_NOT_REPRODUCED`. Both existing-prompt controls omitted CP-9/Aster from Orion State, so
  the historical failure did not reproduce. Both candidate controls independently failed their own
  gate by placing CP-9/Aster into Orion and Selene State, while correctly excluding Lumen State,
  VL-4 and LT-7 from Orion State. The eight adversarial cases were not called. Production prompt v20
  remains active and the exact 50-signal trajectory did not run. H2 bounded deterministic
  same-Object selection remains paused. The next hypothesis is now frozen provider-free as
  `conditional-scope-diagnostic-v1`. Two exact candidate controls must first reproduce CP-9/Aster
  in Orion State. The user then explicitly superseded only that early-stop policy: version v2 keeps
  all twelve prompts, expectations and scorers byte-identical but requires all twelve calls to be
  attempted, continues after call or semantic failures and permits zero retries. Its provider-free
  receipt and the complete 640-test gate pass. The authorized live v2 run then completed all twelve
  calls with no call failures or retries. The original ambiguous candidate control drifted 1/2, but
  every targeted variant passed twice: removing generic expansion and explicitly inactive EMEA kept
  CP-9 out; explicitly active EMEA put it in; and the scope guard did both correctly under ambiguous
  and active contexts. The classification is `VARIANT_PATTERN_SUPPORTED_WITH_CONTROL_DRIFT`.
  Preserve the negative receipt; do not infer prompt causality from a non-reproduced baseline or
  promote or tune the candidate. The scope guard's complete eight-call adversarial run had no call
  failures or retries and passed 7/8 cases. It correctly handled active, considered and inactive
  conditionals, cross-Object dependency, completed prerequisite, attributed conflict and routine
  no-change. The withdrawal case retired the old Proposition and created no replacement, but its
  State narrated the withdrawn Friday commitment instead of expressing only clean current meaning;
  the frozen classification is `SCOPE_GUARD_ADVERSARIAL_FAILED`. Do not promote the candidate or
  start H3 production history exposure/lineage, ordinary Retrieval repair, S5 State-backed
  answering, S6 State-based Proposition formation, S7 Investigation retirement, Company-State
  production wiring or Q1 scaling before the orthogonal lifecycle-cleanliness failure is resolved.
  That failure is now isolated provider-free as `lifecycle-state-cleanliness-v1`: one unchanged and
  one amended withdrawal request plus one unchanged and one amended active-replacement request.
  The 354-character amendment requires only resulting current meaning in State while preserving an
  active replacement. Exact source recovery, four prompt projections, four scorer controls and all
  654 repository tests pass. The authorized live diagnostic then completed all four calls with no
  failure or retry. Both unamended controls narrated superseded Friday meaning in State. The
  amendment fixed the active replacement and retained the current Monday commitment, but its
  withdrawal State weakened “no current delivery commitment” to “no customer delivery date.” The
  exact withdrawal control reproduced; the classification is `AMENDED_BOUNDARY_FAILED`. The clause
  improves history removal but does not reliably preserve the semantic dimension being projected.
  The reviewer-approved replacement is now frozen provider-free as `typed-state-projection-v1`.
  Its 765-character rule lives in the always-on Object-State core, preserves semantic type, scope,
  modality and polarity, and leaves replace/retire mechanics in the conditional Lifecycle module.
  Six cross-type cases each repeat twice: withdrawal, active commitment with no date, replacement,
  satisfied dependency, reassigned ownership and removed constraint. Exact source controls, all
  twelve request projections, twelve ideal-versus-frame-substitution controls and all 662 tests
  pass. The subsequently authorized live assay completed exactly 12/12 calls from clean detached
  commit `e7765d993052cf75f3a814522b4775231a2b4aef`, with no call failure or retry. Its immutable
  classification is `TYPED_STATE_PROJECTION_FAILED`: replacement, reassignment and constraint
  removal passed both repetitions, while withdrawal, date-unset and dependency satisfaction failed
  the frozen scorer. Raw-response review establishes that both date-unset answers actually preserve
  the current commitment and say its date is not set; the scorer recognizes only a narrower phrase
  list. Preserve that evaluator false negative rather than rescoring the receipt. Evidence therefore
  supports four of six semantic frames, but withdrawal remains inconsistent and dependency State
  redundantly retains the clearance event. Do not promote the candidate or run the eight-case or
  50-signal gates. A versioned replacement is now frozen provider-free as
  `typed-state-projection-v2`. It separates an 853-character always-on current-State rule from a
  452-character action rule that appears only with mutable lifecycle targets. The State rule removes
  the transition-history exception, preserves full semantic scope and keeps continuing relations;
  the action rule retires meanings no longer in force, replaces only continuing relations and
  prohibits negative replacements for absence. All twelve revised prompts, the exact v1 failure
  recovery, 21 scorer controls and all 670 tests pass without a provider call. The authorized live
  v2 gate then completed exactly 12/12 calls from clean commit
  `9b1426f209dbbca65466088db62240f32a731704`, with no call failure or retry. Withdrawal and
  dependency satisfaction now pass both repetitions, and all four regression frames remain
  semantically correct. The immutable aggregate is still `TYPED_STATE_PROJECTION_FAILED` because
  both date-unset State summaries used the correct unlisted paraphrase “with no committed delivery
  date set”; their replacement statements and every other dimension passed. Preserve the official
  10/12 and 5/6 mechanical result, but interpret the raw evidence as 12/12 and 6/6 semantic behavior.
  Do not rerun the same matrix merely to expand a phrase whitelist. The user accepted that semantic
  result and advanced to the separately gated eight-case adversarial replay. Its provider-free
  `typed-state-projection-adversarial-v1` receipt recovers the prior 7/8 withdrawal-only failure and
  the accepted v2 boundary, changes only the eight instructions, preserves capability-shaped action
  placement, freezes eight prompt projections and 16 existing scorer controls, and passes all 676
  tests with zero provider calls. The authorized clean-commit live gate then completed exactly 8/8
  calls with no failure or retry and classified `TYPED_STATE_ADVERSARIAL_PASS`. Withdrawal now
  retires the commitment and writes only clean current absence; all seven prior passing cases remain
  correct. This supplies full frozen adversarial support for the v2 prompt candidate, not production
  activation proof. Production v20 remains active, the 50-signal run is not authorized, and H2/H3
  remain paused pending a separately accepted integration boundary.
- Production status: Evidence, Object identity, Semantic Memory and deterministic canonical
  Retrieval plus scripted Semantic Loop orchestration, restart-safe routed assimilation and
  source-wide revision reconciliation and target-exact identity reconciliation are proven locally
  against PostgreSQL. A
  provider-neutral Evidence-and-Proposition embedding-similarity candidate pathway and the
  deterministic multi-need Query Compiler/program algebra are also proven locally with pgvector,
  full-text GIN indexes and deterministic embeddings. Search accepts one-to-four natural-language
  needs, executes exact/Object/lexical/vector/source/actor/Evidence-time/provenance/revision/
  lifecycle programs with stable fusion and hydrates bounded canonical closure. Bootstrap now uses
  that bounded portfolio and selected-ID closure rather than loading full tenant state;
  `_load_state()` remains only a private oracle. Semantic-run coordination uses short-transaction
  durable generation fences, and assimilation/reconciliation claims retain no database session
  across model work. Initial assimilation can now wait for a configured fixed count, persist ordered
  batch membership, freeze one plural-trigger Retrieval snapshot and commit one atomic semantic
  transaction. One durable tenant lease preserves same-tenant order without holding a session;
  explicit drain is the only partial-flush path and per-trigger accounting is recorded. A separately
  authorized live `gpt-5.6-sol`/medium assay processed ten durable 20-signal batches:
  all 200 triggers contributed to 200 current Propositions in ten atomic commits. Search remained
  enabled and was exercised twelve times across seven batches; no repair was needed. This is a
  bounded synthetic batching-quality result, not formal I11 or production proof. I9 proves a
  public read-only question service over that substrate: the same
  Atlas question before, during and
  after correction releases trusted canonical Evidence citations, coverage-qualified pending state
  and zero canonical writes. One open-synthetic
  live canary proved a model-requested Search followed by a newly retrieved Evidence citation; it is
  not model qualification. A later frozen Cloudflare qualification forced Search before both one
  official-guidance Memory replacement and one official-product cited answer, while a deterministic
  matrix observed every implemented pathway and a refreshed 100k/100k scale assay passed. A later
  30-signal Cloudflare preflight forced one Search from each explicitly evaluation-withheld context,
  committed twenty-five gold-backed writes, released five cited read-only answers, converged on
  twenty-two exact current Propositions plus three superseded predecessors and observed all ten
  pathways with 216 local-vector candidates. Every evaluation-issued context omitted gold, while
  ordinary raw bootstrap sometimes already found it; this is forced-Search proof rather than an
  ordinary bootstrap-miss-rate measurement. A fresh 100k/100k indexed diagnostic and three full
  test-suite hash layouts also pass.
  The Investigation Frontier adds only two noncanonical `semantic_runs` tables and reuses the
  existing Evidence/Object bindings, Search, journal, access closure and Memory admission path.
  Exact deduplication, a 100-question tenant cap, two-question creation cap, three-question
  activation cap and 5,000-Evidence inactivity window are frozen in the run configuration. The
  provider-free lifecycle matrix covers no-op, combined Memory/question output, deduplication,
  access isolation, arbitrary Object types, deterministic activation, search/keep, rejection,
  multi-Evidence resolution, expiry, flood rejection, non-assimilation rejection, portable export
  and crash-after-Memory replay. These tests prove system behavior, not that a real model will use
  the frontier selectively.
  I10 adds one authoritative, caller-injected runtime composition root and provider-free Phase 9
  corpus/evaluator/baseline/ablation/robustness/accounting machinery. Its PostgreSQL slice forces
  Search through assimilation, correction and cited answering, recovers a crash after semantic
  commit from the journal without duplicate Memory effects, and replays a snapshot-pinned question
  without another provider call. The complete 3,920-case oracle control matrix proves the
  evaluator and receipt machinery, not system semantic quality. The separate CompanyYear lane now
  materializes two disjoint four-year company worlds with 104,094 raw provider records normalized
  into 104,094 runtime signals through 48 versioned source profiles, 544 persistent entities per
  company, 96 cross-source causal arcs, 1,152 hidden semantic events and 384 frozen questions.
  Runtime-visible raw/source/entity/signal records and evaluator-only oracle/checkpoint files occupy
  different namespaces, normalize into the real Evidence/Object contracts and replay every
  checkpoint deterministically. This proves corpus integrity and
  ingestibility; the full 104,094-signal stream has not yet been semantically processed by a live
  model and is not a system semantic-quality result. The provider-free document slice is locally
  proven through deterministic normalization, Evidence-owned revision/entitlement custody,
  synthetic checkpoint replay, active/access-bound Retrieval and exact section citations. It does
  not yet prove document-affine removed/change-set semantic convergence. A bounded three-case
  `gpt-5.6-sol` document-answering canary passed, but no live embedding transport, typed temporal
  pair JOIN, formally qualified live-model quality, external
  connector, deployment or production claim
- Provider status: the scripted provider remains selected; the dormant Codex CLI adapter defaults
  to `gpt-5.6-sol` with `medium` reasoning and passed a three-call open-synthetic transport smoke.
  A later explicitly authorized disposable core-loop assay passed live formation and correction in
  four physical calls through Trusted Admission and canonical PostgreSQL Memory. A subsequent
  25-signal Northstar Systems assay completed all signals in 51 calls, with 20/25 exact end-to-end
  signal effects and 10/14 final semantic slots. A later ten-signal complex Orion extension used 23
  calls and passed 5/10 exact effects and 3/8 slots; dependency-adjusted analysis localized the
  dominant roots to completion-call budgeting, retired-target restoration and exact-pronoun repair.
  A still denser 20-signal Nova extension used 51 calls and passed 9/20 exact action bags, 10/20
  exact canonical-effect signals and 6/10 strict final slots. Reviewer adjudication found nine of
  ten intended final topics represented, with one missing monitoring control, one atomic
  completion-budget loss, several correct finer-grained target corrections and history-laden
  current wording. The structural repair prompted by those runs passes the same 25-, 10- and
  20-signal manifests provider-free in 25, 10 and 20 calls respectively. Its first authorized live
  repeat failed before semantic output because the generated strict schema used unsupported
  `oneOf`/`discriminator`; after a transport-only schema repair and full provider-free
  requalification, a fresh 25-signal `gpt-5.6-sol`/medium canary completed in 26 calls with no
  transport failure, 22/25 strict action/canonical matches and 13/14 frozen final slots. The three
  strict misses are one connected withdrawal/restoration lifecycle-policy disagreement plus one
  independent withdrawal-policy disagreement, not transport or admission failures. A subsequent
  repaired-protocol complex-10 repeat completed in exactly ten calls with no Search, repair,
  retry, transport or admission failure. Its frozen exact score was only 1/10 actions/canonical
  effects and 3/8 one-row slots because the model formed twelve finer-grained current Propositions
  instead of seven; human current-set inspection found all eight intended final topics represented
  and all obsolete values/causes absent. That adjudication is not a replacement score: the run
  localizes remaining weaknesses to over-decomposition, privacy-dependent-state overreach and the
  historical proposition-local evaluator. A repaired-protocol complex-20 repeat then completed in
  21 calls with one successful full-draft repair and no transport failure, scoring 8/20 frozen
  action/canonical bags and 7/10 one-row slots. Human current-set inspection found all ten intended
  final topics present and every tested stale value/cause absent; the exact score primarily reflects
  split topology, while repeated Security-to-schedule expansion and unsupported `same_as`
  persistence remain genuine semantic weaknesses. The adapter remains unselected in application
  composition. After aligning the complex manifests with prompt-v3 lifecycle, source-snapshot and
  paraphrase policy, a current-byte complex-10 live canary passed 10/10 exact signals, 8/8 final
  slots and 13/13 semantic requirements in 11 calls with one successful repair; a current-byte
  complex-20 live canary passed 20/20 exact signals, 10/10 final slots and 13/13 requirements in
  exactly 20 calls with no repair. Both had zero Search, topology, locality or dependency failures.
  A subsequent source-backed Cloudflare run passed in four live calls with two forced Searches,
  zero repairs, one Trusted-Admission guidance replacement and one newly retrieved official
  Evidence citation; the target facts were absent initially. The separately authorized 30-signal
  extension produced five exploratory `gpt-5.6-sol`/medium receipts. The furthest attempt used 53
  physical calls, crossed all twenty-five assimilation gates and returned the correct cited
  `became moot` answer for CF30-26, but the literal `rendered moot` fragment check rejected it.
  CF30-27 through CF30-30, the final-state oracle and the post-signal matrix therefore did not run,
  so this is not a formal 30/30 pass. The evaluator now uses the atomic `moot` fact and passes
  provider-free v26. Two later `gpt-5.6-sol`/medium executions over identical current runtime,
  manifest and fixture digests each passed all thirty cases in 61 calls with one successful repair,
  zero transport failures, all twenty-two final semantic slots, three superseded predecessors, five
  cited read-only answers, both access assertions and all ten Retrieval pathways. Their valid
  compressed topologies differed at thirteen versus fifteen current Propositions, while the
  scripted current-byte oracle retained twenty-two exact rows. This is bounded two-run
  repeatability evidence, not statistical provider qualification, provider selection or production
  evidence. The embedding
  transport is likewise provider-neutral and unselected. The Phase 9 evaluation-only cap/accounting
  adapter is also unselected and made zero live calls during I10. A later explicitly authorized
  batching assay wrapped the same unselected adapter with a 40-call hard ceiling and used 22 live
  calls for ten 20-signal batches: ten finalizations plus twelve Searches, zero repairs, 200/200
  contributed triggers and 200 current Propositions. Token counts are deterministic estimates;
  monetary pricing was not configured, so the receipt makes no monetary-cost claim
- Working-tree status: branch `codex/whole-codebase-resilience-audit` remains intentionally
  uncommitted. Pre-existing CompanyYear corpus, execution bundles, live receipts and concurrent
  local changes were preserved; this pass made no provider calls and did not mutate live execution
  state.

### Progress against the original plan

| Phase | Scope | Status | Gate |
|---|---|---|---|
| 0A | Architecture and public contracts | Revision 3 migration complete | I0 passed |
| 0B | Executable specification | Revision 3 migration complete | I0 passed |
| 1 | Evidence Ledger | Complete | I1 passed |
| 2 | Object identity core | Complete | I2 passed |
| 3 | Semantic Memory core and walking skeleton | Complete | I3/I4 passed |
| 4 | Retrieval and deterministic bootstrap | Complete | I5 passed |
| 5 | Semantic Loop with scripted provider | Complete | I6 passed |
| 6 | Complete assimilation workflow | Complete | I7 passed |
| 7 | Reconciliation, identity correction and merge | Complete | I8 passed |
| 8 | Grounded question answering | Complete provider-free | I9 passed |
| 9 | Provider-free and authorized live qualification | Provider-free infrastructure complete; exact 1,000-signal post-review open canary preserved; compression and prompt-efficiency gates failed; formal qualification deferred | I10 passed; I11 not passed |
| 10 | External breadth, scale and release | Not started | I12/I13 pending |

### 2026-08-12 — The capped post-review live preflight rejected corpus v2 before provider use

- Authorization and safety result: the user authorized the planned post-review live canary capped
  at exactly 1,000 open signals. The frozen repair first passed formatting, Ruff, strict mypy,
  architecture, public contracts, I0-I10 and all 463 tests. No provider call was made because the
  mandatory CompanyYear bootstrap preflight then rejected corpus v2 with 43 conflicting immutable
  Evidence revision identities per company.
- Root cause: repeated stages of one narrative arc could select the same provider source and role.
  `_story_signal` used only arc, source and role in `source_item_key`, so a later stage emitted a
  different payload under the same `(source instance, source item, r1)` identity. The materialized
  validator proved native normalization, revision coherence and author references but did not
  enforce payload equality for every repeated immutable revision identity.
- Correction: generator v5 includes the stage in story item identity. The generated-company
  validator now permits a repeated identity only when its complete normalized Evidence candidate is
  equal, preserving true duplicate delivery while rejecting conflicting payloads. A focused tamper
  regression proves the rejection. The failed v2 artifact is unchanged and remains directly covered
  by its 43-conflict preflight regression.
- New corpus: digest-separated `phase9-long-horizon-v3` materializes 104,094 native records/signals,
  48 source profiles, 1,152 semantic events and 384 questions with corpus digest
  `464a09d288b0fe14f9baf2f40eab22fb7e2bce7a7ec4d97d148289e7778f98ce`.
  Both current partitions have zero immutable Evidence conflicts. The open preflight has 50,718
  assimilation triggers, 48 long-document batches and a 29,422-character maximum mandatory
  bootstrap, below the frozen 40,000-character limit.
- Boundary: the clean 1,000-signal live launch remains authorized but has not yet begun. It must use
  the new corpus/runtime digests, stop at `next_ordinal=1001`, preserve all state and return to
  review. No v1, v2 or v4 execution/artifact is resumed or overwritten.

### 2026-08-13 — Exact 1,000-signal post-review canary closed safely but failed compression

- Exact closeout: the fresh open execution processed ordinals 1-1,000 and exited normally with
  `next_ordinal=1001`, 1,000 native reads, 985 Evidence insertions, 15 exact duplicates, zero
  ingestion/assimilation/reconciliation failures and no running work. Its retained PostgreSQL
  database exactly matches the 61-table/36,764-row portable export; gzip and `pg_restore` validation
  pass. The runtime receipt, dump, event/model ledgers and expert report remain under
  `artifacts/evaluation/companyyear-executions/open-live-reviewer-v6-cap1000-20260813/` and
  `docs/learnings/companyyear-open-1000-live-review-20260813.md`.
- Safety result: 960 source-native author references and 976 source-reference bindings produced zero
  ambiguity/unresolved outcomes. All 228 Propositions have cited Evidence, action-local bound
  Objects and correct creation-time access. Rumors produced no Memory; all seven perspectives stayed
  qualified; revisions made no arbitrary lifecycle target; there were 228 remembers, one support
  and zero replace/retire actions.
- Quality result: all three hidden stage-0 facts were eventually present after post-runtime oracle
  access, but only one was captured at its primary signal. The run made 66/66 successful physical
  calls. Prompt p50 was 73,144 characters, p95 100,516 and maximum 114,331, failing the declared
  40k/60k efficiency bounds.
- Root quality failure: a compact six-action response at the batch beginning with signal ordinal
  761 was deterministically rejected as `unknown_object[its]`. Repair expanded it to nineteen
  record-level remembers. Before that batch, 0/729 routine signals became Memory and character
  compression was 55.58:1; afterward, 207/228 routine signals became Propositions and compression
  collapsed to 1.11:1. All four live repairs were the same `it`/`its` false-positive class.
- Boundary: canonical safety improved materially, but valuable compression and whole-prompt
  efficiency did not qualify. Do not resume this bundle across a grounding fix, extend open beyond
  1,000, or open sealed data without a new digest-separated proof and explicit authorization.

### What Phase 0 established

- Python 3.12 package, uv dependency lock and repeatable commands.
- Singular public ownership for Foundation, Evidence, Object, Memory, Retrieval, Semantic Loop and
  Workflow contract types.
- Enforced import direction and public API snapshot checks.
- Strict cited-language provider tool arguments with opaque issued handles and no model-authored
  storage record or nested batch.
- Four trusted canonically bound Memory edits and an order-independent atomic batch contract.
- Basis/corroboration access semantics and conservative Object-resolution contracts.
- Independent pure Memory reference model for currentness, replacement, retirement, atomic failure,
  idempotency and replay.
- Open scenario DSL with six initial cases, three oracle boundaries and three baseline interfaces.
- Synthetic connector, scripted provider, canonical-reader fake and no-op composition root.
- Component-owned forward-only PostgreSQL migration convention and reconciliation schema skeleton.

The original model-facing action, Proposition kind/perspective and batch portions were superseded by
accepted plan revision 3 and replaced by the focused contract migration. I0-I2 now pass on that
revised boundary.

### What Phase 2 established

- Manual Object registration with exact source references and exact, normalized aliases.
- Source-reference-first identity resolution; names and aliases can intentionally resolve to
  multiple candidates rather than being treated as globally unique identity.
- Conservative generated-meaning grounding that prefers the longest non-overlapping exact mention
  and abstains on pronoun-only references.
- Append-only Evidence binding decisions with one explicit current selection per Evidence mention.
- Independent Object Registry and binding watermarks so binding traffic does not stale unrelated
  identity-resolution work.
- Idempotent Object commands, transactional Object events, recoverable outbox leases and atomic
  failure behavior across every write boundary.

### What Phase 3 established

- Provider-visible cited natural-language lifecycle calls remain separate from trusted bound
  `Remember`, `Support`, `Replace` and `Retire` edits.
- Trusted admission validates issued Evidence and Proposition handles, enforces access, strips
  citation markers, independently regrounds clean meaning and binds canonical IDs and versions.
- PostgreSQL Semantic Memory stores immutable Proposition meaning, basis/corroboration links,
  Object associations, permanent supersession, retirement history, commit receipts and one
  transactional outbox event.
- Current, historical, Object-scoped, Evidence-scoped and as-of reads derive currentness from
  append-only lifecycle records and independently filter corroborating Evidence.
- Sorted target locks, exact-semantic advisory locks, expected versions, Object/binding drift
  checks and a unique-successor constraint give one winning atomic commit under contention.
- I3 proves buffered calls through admission, PostgreSQL and the independent reference model; I4
  proves the provider-free synthetic Evidence-to-cited-readback walking skeleton.

### What Phase 4 established

- Frozen Retrieval snapshots carry Evidence, semantic, Object Registry and binding cutoffs plus an
  exact principal/access-scope digest; later rows, lifecycle edges or access views cannot bleed into
  pinned Search.
- Direct PostgreSQL readers apply tenant/access predicates before deterministic Object, lexical,
  source-local, provenance, successor and recency ranking.
- ASSIMILATION, RECONCILIATION and ANSWER share one canonical rehydration path and emit only opaque
  run-local handles with complete visible Proposition basis, Object and SourceDescriptor closure.
- Candidate counterevidence is explicitly a retrieval candidate, never a canonical contradiction,
  and excludes Evidence already attached to visible Memory.
- Dedicated conformance tests isolate lexical overlap, strict Object intersection, source locality,
  equal-score Evidence recency, direct/provenance/successor traversal and optional-backend candidate
  rehydration, including access-filtered hidden hits and explicit `why_retrieved` receipts.
- Deterministic result/character budgets preserve lifecycle closure and report omissions rather than
  returning a historical Proposition without its selected successor.
- Optional semantic similarity uses a retrieval-owned 512-dimensional pgvector projection. A
  frozen snapshot pins an immutable generation and model digest; new generations reuse prior
  vectors and embed only new Proposition meanings. Tenant/access/currentness/Object predicates run
  before bounded nearest-neighbor ranking, after which canonical PostgreSQL rehydrates every hit.
- Reconciliation coverage crosses the boundary as a retrieval-owned typed input; Retrieval does not
  import or query workflow-owned state.
- I5 proves bounded ContextBundle and SearchResultBundle construction and pinned repeatable Search
  against disposable PostgreSQL.

### What Phase 5 established

- Each run binds its tenant, mode, frozen ContextBundle, capabilities and versioned execution
  configuration to one durable digest; the Retrieval scope and semantic run ID must match.
- Stateless model turns are reconstructed from trusted normal-form instructions, sanitized frozen
  context, prior Search results, buffered calls and a single repair code.
- Search executes immediately only before edit buffering, remains pinned to the initial snapshot and
  is bounded by call, repetition, progress and final-turn rules.
- Provider-visible handles are separately resolved to canonical Evidence, Object, Proposition and
  binding identities for trusted admission; canonical IDs never enter the model request.
- Strict lifecycle calls are validated before entering a runtime-owned deferred buffer, and one
  explicit completion produces exactly one idempotent Memory apply.
- The PostgreSQL run journal records inflight call boundaries, strict output, redacted Search
  receipts and terminal effects without copying raw input source, prompt or context bodies into the
  journal. A session-level run claim serializes competing coordinators; completed output is
  replayable and an indeterminate provider call fails closed.
- I6 proves optional Search, hostile source escaping, one repair, buffered commit, terminal replay
  and invalid/adversarial no-effect behavior against disposable PostgreSQL.

### What Phase 6 established

- The assimilation worker claims only `ASSIMILATE` Evidence routes; reconciliation events remain
  available for their Phase 7 owner rather than being leased by an incomplete worker.
- One durable workflow job binds the immutable route, Principal and execution configuration. Each
  retry generation has its own semantic run ID and frozen Retrieval snapshot.
- A crashed attempt rehydrates canonical context at its exact saved cutoff, so completed Semantic
  responses and an idempotent Memory commit can replay even after canonical state has advanced.
- Retryable Memory conflicts settle the old attempt without acknowledging Evidence, then a later
  lease creates a fresh attempt and bootstrap that can see the newer canonical state. A persistent
  conflict stops after the configured second attempt and records a terminal operational failure.
- Successful/no-change/abstain and terminal no-write outcomes become durable workflow results before
  Evidence acknowledgement. A crash in that gap leaves canonical Memory immediately readable and a
  later worker acknowledges without repeating semantic work.
- Operational reads expose current job status, attempt snapshot/outcome and tenant-level job/attempt
  counts without treating workflow state as canonical company truth.
- I7 proves attributed wording, basis versus later corroboration, all four lifecycle paths, both
  crash windows, stale-target re-bootstrap and a compact multi-signal company biography against
  disposable PostgreSQL.

### What Phase 7 established

- Evidence head revisions and Object binding-correction/merge events route into durable operational
  scopes before their owning outbox event is acknowledged; trigger receipts make redelivery
  idempotent.
- Source and binding impact selects semantic lineages whose formation basis cites the affected
  Evidence. A source revision with no direct target still runs one durable newest-head admission
  unit; Object merges select current Propositions linked to the merged source Object.
- Newer source revisions coalesce into the same subject scope, advance its generation and re-pend
  previously affected roots, including an earlier `no_change` whose basis still names an older
  revision. Each target refreshes to its current successor or latest retired record before freezing
  one exact Retrieval snapshot, so a later revision can form new current Memory after retirement.
- Reconciliation reuses the same Retrieval, Semantic Loop, trusted admission and Memory writer.
  Coverage can expose every unsettled target to Retrieval/QA, but only the explicitly requested
  direct target is authorized for mutation in a target attempt.
- Successful writes and explicit `no_change` account for a target. Abstain, unresolved output,
  exhausted retries and failures remain incomplete and visible; a scope becomes complete only when
  every mandatory target or zero-target source-admission unit in its latest generation is settled.
- Retrieval must expose the exact direct target and its complete lineage or fail the attempt closed;
  retry outcomes remain on immutable attempt receipts while the re-claimable target returns to a
  contract-valid pending state. Claims reject Principal/configuration drift before creating an
  attempt, and historical Evidence lookup applies the same link-time cutoff used for reconstruction.
- Object merges append source-to-representative lineage, preserve primitive Object/binding history
  and make future exact name/source/binding resolution follow the current representative. Semantic
  Object changes still occur only through normal Proposition replacement.
- Crash recovery reuses the saved target attempt and Semantic journal after a Memory commit, so a
  lease-expired worker records the same outcome without another provider call or duplicate effect.
- I8 proves source correction and a chained Object-identity correction from pending scope through
  settled current Memory while Evidence, binding, merge and Proposition history remain
  reconstructable against disposable PostgreSQL.

## Journey entries

### 2026-08-09 — Phase 0 executable specification

- Scope: implement Phase 0A and 0B and close I0 without starting runtime component work.
- Outcome: I0 passed; `make check` passed with 20 tests, strict typing, formatting, lint, architecture
  checks and public API snapshot validation.
- Database proof: migrations applied and replayed in a disposable real PostgreSQL 16 database.
- Packaging proof: a wheel was built, installed into a fresh virtual environment, loaded the bundled
  open cases and composed the Phase 0 application (`clean-wheel-startup: PASS`).

Problems encountered and resolved:

1. The first `uv sync` occurred before package source files existed. The editable environment did not
   initially import the new package.
   - Root cause: package installation preceded creation of the package tree.
   - Resolution: reinstall the local package after the source tree existed, then add a clean-wheel
     proof independent of editable installation.
   - Guardrail: package-structure changes require fresh-wheel startup verification.
2. Initial pytest collection could not import repository-local `scripts` and shared test helpers.
   - Root cause: only the installed `src` package was on the test import path.
   - Resolution: explicitly add the repository root to pytest's configured `pythonpath`.
   - Guardrail: run the test suite through the declared project command, not incidental shell paths.
3. Strict mypy initially refused to analyze the installed package.
   - Root cause: the package lacked the PEP 561 `py.typed` marker.
   - Resolution: add and package `src/fyralis/py.typed`; verify it exists in the built wheel.
   - Guardrail: retain wheel-content inspection in packaging checks.

What remains: Phase 1 must implement immutable Evidence persistence, stable payload digests,
revision/head rules, access enforcement, replay receipts and exclusive semantic routing behind the
already-frozen Evidence ports. Passing Phase 0 does not establish any of those runtime behaviors.

### 2026-08-09 — Phase 1 Evidence Ledger

- Scope: implement immutable canonical Evidence, source revision/head policy, access-controlled
  reads, command recovery and exclusive assimilation/reconciliation routing; stop before Object
  resolution.
- Outcome: I1 passed. `make check` passed with 55 tests, strict typing, formatting, lint, I0, I1,
  architecture checks and public API snapshot validation.
- Persistence proof: all Ledger tests use freshly migrated disposable PostgreSQL databases.
- Concurrency proof: full-snapshot races converge on the highest total order; competing patch
  children produce one head advance and one preserved conflict; concurrent acknowledgement replay
  produces one canonical effect.
- Failure proof: injected failure after every append write boundary rolls back source-item state,
  tenant sequence, Evidence, head, anomaly, outbox and receipt effects. A clean retry starts at the
  correct sequence.
- Recovery proof: append receipts recover lost acknowledgements, and expired outbox leases can be
  reclaimed and acknowledged by a new worker.
- Packaging proof: the Phase 1 wheel installed into a fresh virtual environment, imported the
  PostgreSQL Ledger and normalized a synthetic event (`phase1-clean-wheel-startup: PASS`).

Problems encountered and resolved:

1. Python intermittently stopped seeing the editable installation because macOS had marked `.pth`
   files inside `.venv` as hidden and Python skipped them.
   - Root cause: developer commands depended implicitly on editable-install path injection.
   - Resolution: pytest and Make targets now set the repository `src` path explicitly; the wheel
     remains the independent packaging proof.
   - Guardrail: development checks cannot rely solely on environment-managed `.pth` behavior.
2. The Phase 0 `Evidence` contract did not retain the selected `SourceDescriptor` version.
   - Root cause: descriptor selection was described, but the canonical record lacked the version
     needed to reconstruct the exact interpretation used at append time.
   - Resolution: `Evidence.source_descriptor_version` is required, persisted and API-snapshotted.
   - Guardrail: every behavior-affecting selected version must be recoverable from canonical state.
3. The first outbox uniqueness constraint was `(tenant, Evidence, route)`, which would have allowed
   two different route kinds for one Evidence if a writer defect bypassed application validation.
   - Root cause: the schema encoded route-level uniqueness rather than the stronger exclusive-route
     invariant.
   - Resolution: database uniqueness is now `(tenant, Evidence)`, with strict route/status/lease
     constraints and a foreign key from source head to canonical Evidence.
   - Guardrail: enforce load-bearing invariants in both typed application contracts and PostgreSQL.

What remains: Phase 2 must implement exact Object registration, source references, aliases,
conservative mention resolution, append-only binding decisions, ambiguity outcomes, idempotent
Object commands and merge behavior. No new work was explicitly deferred during Phase 1, so
`todo.md` did not require a status change.

### 2026-08-09 — Phase 2 Object identity core

- Scope: implement manually governed Object identity, deterministic source-reference and alias
  resolution, conservative generated-meaning grounding and durable Evidence bindings; stop before
  Semantic Memory writes and identity merging.
- Outcome: I2 passed. `make check` passed with 86 tests, strict typing, formatting, lint, I0–I2,
  architecture checks and public API snapshot validation.
- Persistence proof: all Object Registry tests use freshly migrated disposable PostgreSQL databases.
- Identity proof: exact source references resolve one stable Object; same-name aliases remain
  explicitly ambiguous; unknown and pronoun-only mentions remain unresolved without creating an
  identity.
- History proof: binding decisions are append-only, while a separate current-selection row makes
  correction explicit and prevents contradictory decisions from being simultaneously current.
- Concurrency proof: competing registration for one source identity converges on one Object, and
  concurrent identical binding creates one canonical decision.
- Failure proof: injected failure after every Object registration, alias and binding write boundary
  rolls back the complete transaction, including clocks, records, current selections, outbox events
  and command receipts.
- Packaging proof: the Phase 2 wheel installed into a fresh virtual environment and imported the
  Object Registry and public retrieval contracts (`wheel-import: PASS`).

Problems encountered and resolved:

1. A single mutable binding row could not preserve correction history, while fully immutable rows
   alone could not enforce one current decision.
   - Root cause: historical truth and current selection have different mutation semantics.
   - Resolution: keep binding decisions append-only and store the current decision in a separate,
     uniquely keyed selection table updated with an expected-current check.
   - Guardrail: correction adds a decision; it never rewrites the prior decision.
2. Independent exact alias matching initially allowed both “Project Atlas” and its contained alias
   “Atlas” to bind in the same generated meaning.
   - Root cause: matches were accepted independently without span competition.
   - Resolution: sort exact matches by specificity and keep the longest non-overlapping spans.
   - Guardrail: generated grounding tests include nested names, ambiguous aliases and pronouns.
3. Strict Pydantic validation rejected database-decoded receipt JSON containing ISO datetime strings.
   - Root cause: recovered receipt payloads were treated as already-typed Python values instead of
     serialized JSON at the validation boundary.
   - Resolution: validate the stored JSON representation through the strict serialized-data path.
   - Guardrail: acknowledgement-recovery tests reconstruct exact typed results from receipts.

What remains: Phase 3 must implement the canonical Semantic Memory ledger, four trusted mutation
operations, atomic batches, currentness and the first Evidence → Object → Proposition walking
skeleton. Object merge, merge impact and binding-correction reconciliation remain Phase 7 work, as
already represented by the authoritative plan; no new deferral was added to `todo.md` in Phase 2.

### 2026-08-09 — Natural-language memory-edit plan revision

- Scope: revise implementation authority before Phase 3 so the model structures lifecycle choices
  without constructing canonical Proposition records or atomic batches.
- Outcome: reviewer plan revision 3 accepted. Provider-visible tools are now simple cited-language
  `remember`, `replace`, `support` and `retire` operations plus `search`, `no_change`, `abstain` and
  typed Answer. Canonical Proposition v1 no longer requires structured kind or perspective; trusted
  runtime code owns citation extraction, Object grounding, `basis | corroborates`, access, binding
  and atomic batching.
- Historical-plan status: the full implementation plan and controlled work-package catalog are now
  explicitly marked superseded rather than being left as competing normative instructions.
- Proof boundary: no runtime code or prior receipt was changed by this documentation decision.
  Evidence I1 and Object I2 remain proven on their existing bytes, while I0's model-facing contract
  proof is superseded. The focused contract migration must update contracts, snapshots, reference
  semantics, oracles, fakes and scenarios, then rerun I0-I2 before Phase 3.

What remains: migrate the revision 2 `MemoryActionBatch`, Proposition kind/perspective and explicit
Object/Evidence-array provider contracts to the revision 3 boundary without changing the proven
Evidence or Object behavior, then implement Semantic Memory and the I3/I4 walking skeleton.

### 2026-08-09 — Revision 3 semantic-contract migration

- Scope: replace the superseded model-authored semantic record/batch protocol without starting the
  PostgreSQL Semantic Memory implementation.
- Outcome: provider tool argument contracts now match `search(question)`, `remember(statement)`,
  `replace(target, statement)`, `support(target, evidence_or_evidence_list)`,
  `retire(target, reason)`, `no_change(reason)` and `abstain(reason)`. Tool names are transport
  metadata; argument objects contain no action discriminator, canonical ID, `kind`, perspective,
  Object array, access field, provenance enum or nested batch.
- Trusted-boundary proof: Memory now owns canonically bound `Remember`, `Support`, `Replace` and
  `Retire` edits plus an order-independent `MemoryEditBatch`. Provider calls use only issued
  run-local handles and cited natural language; reserved citation extraction, marker stripping and
  source-lookalike escaping have strict tests.
- Canonical/reference proof: Proposition and retrieval contracts no longer require kind or
  perspective; Evidence links are `basis | corroborates`; the independent reference model consumes
  bound IDs, derives access from basis Evidence, preserves retirement reasons, and still proves
  replacement currentness, no predecessor resurrection, support access isolation, atomic failure
  and idempotent replay.
- Regression proof: `make check` passed formatting, Ruff, strict mypy, architecture and public API
  snapshot checks, I0-I2 and all 97 tests. The Evidence Ledger and Object identity behavior did not
  regress.
- Packaging proof: a fresh wheel installed into an isolated virtual environment, parsed the exact
  `remember(statement)` provider arguments and composed the Phase 0 application
  (`revision3-clean-wheel-startup: PASS`).

Problem encountered and resolved:

1. The first provider-call model included the tool discriminator inside each argument object and
   used `proposition` instead of the frozen `target` signature.
   - Root cause: the normalized event representation was accidentally allowed to shape the provider
     function arguments.
   - Resolution: make the provider transport own the tool name and freeze each argument model
     independently; both public schemas and negative tests now verify the exact boundary.
   - Guardrail: snapshot provider function argument schemas separately from runtime envelopes and
     reject every derived/storage field explicitly.

What remains: Phase 3 must implement trusted issuance/access validation, binding and buffering over
these contracts, then persist the atomic PostgreSQL Memory effect and prove I3/I4. This migration
does not prove a Memory ledger, end-to-end semantic runtime or live-model quality.

### 2026-08-09 — Phase 3 Semantic Memory core and I3/I4

- Scope: implement trusted admission and runtime-owned buffering, the canonical PostgreSQL Semantic
  Memory ledger and the first product-shaped provider-free walking skeleton; stop before full
  Retrieval ranking or live-model evaluation.
- Outcome: I3 and I4 passed. `make check` passed formatting, Ruff, strict mypy, architecture and
  public API checks, I0–I4 and all 147 tests.
- Persistence proof: a forward-only Memory migration owns Proposition, Object/Evidence association,
  supersession, retirement, commit/action receipt, semantic version and outbox tables in disposable
  real PostgreSQL databases.
- Admission proof: issued citation handles are access-checked and stripped, visible Objects are
  independently grounded from clean model-authored meaning, issued targets bind to canonical IDs
  and versions, and stale Object or selected binding state rejects the complete buffer.
- Lifecycle proof: remember, support, replace and retire preserve basis/corroboration roles, exact
  access closure, current/history/as-of truth, permanent supersession and identically worded
  replacement when a surviving corroboration becomes the new basis.
- Concurrency/recovery proof: one concurrent successor wins, opposite multi-target batches do not
  deadlock, invalid batches and 29 injected write-boundary failures leave no partial state, exact
  run replay returns one commit, and expired outbox leases recover without a duplicate event.
- Parity proof: the fixed biography and ten generated support/replace command sequences match the
  independent reference state machine.
- Packaging proof: a fresh wheel installed into an isolated virtual environment and imported the
  public Memory Ledger and trusted admission/runtime contracts (`phase3-clean-wheel-import: PASS`).

Problems encountered and resolved:

1. An identically worded replacement was initially rejected as an exact duplicate of its own
   current predecessor.
   - Root cause: duplicate detection did not distinguish a competing current Proposition from the
     explicit target that the same transaction would permanently supersede.
   - Resolution: replacement duplicate checking excludes only its locked target while continuing to
     reject every other exact current duplicate; PostgreSQL/reference parity and the surviving-basis
     biography now cover the rule.
   - Guardrail: exact duplicate checks must be lifecycle-aware without weakening competing-current
     detection.
2. Object Registry version equality alone could not detect a correction to an Evidence/Object
   binding because bindings deliberately use a separate clock.
   - Root cause: the Phase 2 clock separation correctly avoids staling runs on ordinary binding
     traffic, but Phase 3 still needed to pin the specific selected decisions used by a run.
   - Resolution: trusted admission carries the relevant current binding IDs and Memory locks and
     rechecks only those selections inside the commit transaction.
   - Guardrail: freeze global identity-definition state and exact relevant mutable selections; do
     not substitute an unrelated global activity watermark.
3. Full pytest collection found duplicate test basenames across component directories.
   - Root cause: default prepend imports assigned the same top-level module name to independently
     owned component tests.
   - Resolution: repository pytest now uses importlib import mode, which preserves component-local
     filenames without collection collisions.
   - Guardrail: run the declared full-suite command after focused tests whenever a new component
     adds conventional test filenames.

What remains: Phase 4 must implement authorized canonical readers, deterministic bootstrap and the
frozen retrieval bundles behind I5. I3/I4 are provider-free structural and PostgreSQL proofs; they
do not establish retrieval quality, live-model semantic quality, an external connector, deployment
or production operation. No new work was explicitly deferred during Phase 3, so `todo.md` required
no Phase 3 status change.

### 2026-08-10 — Dormant Codex CLI provider transport

- Scope: implement the reusable real-model transport requested for a later post-I6 behavioral
  probe; do not select it in application composition and do not make a live provider call.
- Outcome: `CodexCliProvider` now implements the existing `SemanticModel` shape through
  non-interactive `codex exec`, an explicit model/reasoning configuration and the strict
  `SemanticTurnResponse` output schema.
- Isolation: every call uses an ephemeral empty workspace, read-only sandboxing, ignored user and
  project rules, disabled shell/app/multi-agent/web tools and an empty spawned-command environment.
  Only the final response file is parsed; process stdout is discarded and provider stderr is never
  included in raised errors.
- Failure boundary: missing executable, deadline, nonzero exit, missing/oversized response and
  strict response-contract failures all fail closed without producing a semantic effect.
- Proof: provider tests use an injected fake process runner and therefore spend no model calls. The
  installed Codex CLI accepted the configured non-interactive flags under `--help`; this is CLI
  compatibility evidence, not authentication, inference or model-quality evidence.
- Repository check: focused provider/app/Semantic Loop/boundary tests, provider Ruff/format, strict
  provider mypy and the full architecture checker passed. Whole-repository `make check` also passed
  formatting, Ruff and strict mypy, then stopped at pre-existing in-progress Phase 4 public
  Retrieval contract drift between `retrieval/types.py` and `public_api_snapshot.json`; this task
  did not rewrite that unrelated snapshot or claim a whole-tree pass.
- Packaging proof: a freshly built wheel installed into an isolated virtual environment and
  constructed the exported Codex CLI provider (`codex-cli-clean-wheel-import: PASS`).
- Decision: an explicitly authorized capped probe moves earlier to after I6 so real-model behavior
  can create deterministic regressions before Phase 6–8 breadth. Formal qualification remains I11.

What remains: complete I5 and I6, approve a fixed open-synthetic probe manifest and call cap, then
exercise this adapter explicitly. The adapter is dormant and unselected; no live-model, workflow,
canonical-admission or production claim follows from this implementation.

### 2026-08-10 — Phase 4 Retrieval and deterministic bootstrap

- Scope: implement the frozen Retrieval contracts, authorized canonical PostgreSQL reader, three
  bootstrap modes, pinned Search and I5; stop before Semantic Loop orchestration or model calls.
- Outcome: I5 passed. `make check` passed formatting, Ruff, strict mypy, architecture and public API
  checks, I0–I5 and all 165 tests.
- Snapshot proof: forward-only Object and Memory migrations record the creation/change cutoffs for
  Objects, aliases, source references, Propositions, Evidence links, supersession and retirement.
  A pinned Search excludes later Evidence, Objects, bindings and semantic lifecycle effects.
- Retrieval proof: exact fixtures cover ASSIMILATION, RECONCILIATION and ANSWER, strict Object
  intersection, source-local reasoning, source revision context, successor traversal, complete
  visible basis rehydration, candidate counterevidence and deterministic tie/budget behavior.
- Access proof: canonical Evidence and Proposition access predicates execute before ranking; adding
  a higher-scoring restricted Proposition leaves the public portfolio, explanation and budget
  unchanged, while a changed principal, compartment set or policy version cannot resume the frozen
  snapshot.
- Failure proof: unavailable or stale optional candidate acceleration falls back explicitly to
  canonical PostgreSQL, foreign handles and changed access scopes fail closed, and an empty
  Object-scoped search never broadens to unrelated records.
- Boundary proof: reconciliation workflow state is accepted only as a retrieval-owned typed coverage
  input. The Retrieval package contains no workflow import or workflow-table query.
- Packaging proof: a fresh isolated environment installed the built wheel and imported the public
  Retrieval service and contracts (`phase4-clean-wheel-import: PASS`).

Problems encountered and resolved:

1. The existing canonical rows exposed current tenant clocks but did not record when every Object
   alias, Proposition Evidence link, supersession or retirement became visible.
   - Root cause: current reads can use mutable state, but a long-lived frozen Retrieval snapshot must
     reconstruct historical eligibility at each owning component's cutoff.
   - Resolution: add forward-only cutoff columns and have Object/Memory writers stamp the exact
     owning version on every future row; legacy backfills are conservative where exact history was
     not recoverable.
   - Guardrail: no mutable current pointer or unversioned lifecycle edge may bypass snapshot filters.
2. The first reconciliation-coverage draft queried workflow tables from Retrieval.
   - Root cause: convenient co-located SQL obscured the accepted component ownership direction.
   - Resolution: introduce `ReconciliationCoverageInput`; the owning workflow will construct it and
     Retrieval only transforms visible selected targets into model-facing opaque handles.
   - Guardrail: lower-level readers consume typed state supplied by orchestrators; they do not reach
     upward into workflow schemas.
3. The first lifecycle-closure budget repair omitted a predecessor/successor pair correctly, but
   then relabeled their unselected basis Evidence as candidate counterevidence.
   - Root cause: candidate exclusion considered only Evidence linked to selected Propositions rather
     than Evidence linked anywhere in visible canonical Memory.
   - Resolution: exclude all visible Memory-linked Evidence from the counterevidence lane, treat a
     lifecycle chain as one atomic budget group and count an omitted group once. The full suite added
     a regression for the case.
   - Guardrail: budget packing and candidate labels must operate on semantic dependency closure, not
     isolated rows.
4. The first frozen snapshot carried only the access-policy version.
   - Root cause: a policy revision identifies the rules, but not the exact principal and compartment
     view to which those rules were applied.
   - Resolution: bind snapshots, coverage and derived handles to a digest of tenant, principal,
     policy version and sorted compartments; pinned Search rejects any changed access scope.
   - Guardrail: a resumable authorized read must freeze both policy semantics and the exact access
     view, not one or the other.

What remains: Phase 5 must compose these exact bundles into the bounded scripted Semantic Loop and
pass I6. I5 is provider-free structural/canonical Retrieval proof; it does not establish live-model
semantic quality, complete reconciliation, grounded QA, external connectors, deployment or
production operation. No new work was explicitly deferred during Phase 4, so `todo.md` required no
status change.

### 2026-08-10 — GPT-5.6 Sol Codex CLI transport smoke

- Scope: set the dormant provider default to `gpt-5.6-sol` with `medium` reasoning and use explicit
  user authorization for a transport/schema smoke only. Do not invoke the Semantic Loop, write
  canonical state, select the provider in composition or claim behavioral qualification.
- Harness: `scripts/run_codex_cli_smoke.py` fixes three open-synthetic cases—novel durable fact,
  corroborating Evidence and insufficient identity—with a three-call limit and zero retries.
- Environment: the global Codex CLI was updated from `0.145.0` to the current stable `0.147.0` so
  the executable matched the live model catalog. The provider uses the Sol-required Code Mode
  protocol while shell, apps, multi-agent and web remain disabled in an empty read-only workspace.
- Failed approach: the first three calls and later diagnostics exited before a final response. The
  CLI returned `invalid_json_schema`: Pydantic omitted defaulted nested fields such as
  `citation_handles` from `required`, while strict structured outputs require every object property
  to be required. An early classifier also mislabeled this as model availability because the CLI
  header contained the model name and the payload contained `invalid_request_error`.
- Resolution: recursively require every property in every object node of the generated schema;
  continue validating the final JSON through `SemanticTurnResponse`; classify only explicit model
  availability markers and never echo raw provider stderr.
- Live result: the final three calls passed transport, strict schema and the expected broad choice:
  cited `remember` for the novel fact, `support(p1, e2)` for corroboration and `abstain` for
  unresolved pronouns. The accepted receipt is
  `artifacts/providers/codex-cli-smoke-20260810-strict-schema.json`.
- Proof boundary: eleven physical attempts occurred across failure diagnosis and the final batch,
  with no automatic retry. This closes only CLI authentication/model/configuration/strict-response
  transport plus three broad response choices. The same current checkout independently passed I6
  during final verification, so TODO-20260810-015 is complete without turning this into an I6 or
  canonical-admission claim.

What remains: proceed to Phase 6. Do not expand the live corpus without a new explicit cap and
authorization; convert every future observed model failure into a deterministic scripted regression
before workflow breadth continues.

### 2026-08-10 — Phase 5 scripted Semantic Loop

- Scope: implement the bounded Semantic Loop over Phase 4 Retrieval, strict scripted model turns,
  canonical handle exposure, deferred lifecycle edits, durable recovery journal and I6; make no
  live-model call and stop before the complete assimilation worker workflow.
- Outcome: I6 passed through the chained I0–I6 gates. The full repository check passed formatting,
  Ruff, strict mypy, architecture and public API checks plus all 190 tests.
- Orchestration proof: a scripted Search executes against the frozen bootstrap snapshot, its result
  enters the next reconstructed turn, a cited `remember` is buffered, and strict completion crosses
  trusted admission into one canonical Memory commit.
- Authority proof: question runs never receive Memory capability; assimilation/reconciliation runs
  receive only Search and lifecycle calls. Invented handles, inaccessible citations and unrelated
  reconciliation targets cannot become canonical IDs or writes.
- Recovery proof: terminal replay performs no provider call or duplicate write; a completed strict
  response can reconstruct buffered state after restart; a journaled inflight call is treated as
  indeterminate and never silently recalled.
- Adversarial proof: citation-shaped source text is escaped before model exposure, repeated invalid
  output exhausts one repair and leaves Memory unchanged, duplicate/final-turn Search fails closed,
  and the input-only injection secret/private-reasoning field is absent from durable run receipts.
- Packaging proof: a fresh isolated environment installed the built wheel and imported the public
  Semantic Loop coordinator, PostgreSQL journal, run request and canonical exposure contracts
  (`phase5-clean-wheel-import: PASS`).
- Boundary proof: the dormant Codex CLI provider remains unselected and no inference call occurred.
  I6 is provider-free orchestration evidence, not live-model behavior or production evidence.

Problems encountered and resolved:

1. Retrieval returned opaque handles but did not expose their canonical identities through a
   trusted runtime-only capability.
   - Root cause: model-facing closure and trusted admission need opposite representations of the
     same frozen portfolio.
   - Resolution: add `CanonicalExposure` and make PostgreSQL revalidate the snapshot/access view
     before resolving only the handles actually issued in ContextBundle/SearchResultBundle.
   - Guardrail: canonical IDs remain outside model requests and every model handle must resolve
     through the exact frozen authorized portfolio before admission.
2. A strict response alone could not distinguish a provider failure from a process crash after the
   provider received the request.
   - Root cause: without a durable pre-call boundary, automatic retry could duplicate an unknown
     external call and make recovery behavior nondeterministic.
   - Resolution: journal each attempt as inflight before invocation, persist only strict returned
     output afterward, and fail an orphaned inflight attempt as `provider_call_indeterminate`.
   - Guardrail: retry canonical idempotent effects from completed receipts; never guess whether an
     unacknowledged external provider call happened.
3. Initial replay logic trusted version labels without checking that the actual reconstructed turn
   bytes still matched the persisted attempt.
   - Root cause: a prompt implementation can drift even when a version label is accidentally left
     unchanged.
   - Resolution: persist a turn digest before every call and compare it against the reconstructed
     trusted request before replaying the strict response.
   - Guardrail: version configuration is necessary metadata, but exact reconstructed payload
     equality is the recovery authority.
4. The first journal state transitions serialized individual writes but released ownership between
   provider attempts.
   - Root cause: marking a completed attempt active allowed a second coordinator with stale
     in-memory Search/buffer state to begin the next provider call before the first coordinator
     processed the response.
   - Resolution: hold a transaction-free PostgreSQL session advisory claim for one tenant/run across
     the bounded coordinator execution; a contention regression proves the waiter replays the
     terminal result without invoking its provider.
   - Guardrail: durable step records do not by themselves serialize the in-memory state machine;
     every run needs one coordinator owner across step boundaries.
5. The first buffering path allocated an empty buffer before validating the candidate Memory call.
   - Root cause: rejected model output accidentally changed runtime state and then blocked a safe
     repair to Search, `no_change` or `abstain`.
   - Resolution: validate the complete prospective batch first and create/append the buffer only
     after admission succeeds.
   - Guardrail: rejected provider output must have no canonical or transient control-state effect.
6. Canonical exposure initially froze only resolved Evidence/Object binding selections.
   - Root cause: ambiguous or unresolved current decisions contributed no Object but could still be
     corrected while the run was reasoning over that Evidence.
   - Resolution: retain every current binding decision ID for exposed Evidence while continuing to
     expose Objects only from resolved bindings.
   - Guardrail: a mutable selection can be relevant even when its present result is empty or
     ambiguous; freeze the decision identity, not only positive outputs.

What remains: Phase 6 must connect Evidence routing/outbox consumption to bootstrap and this
Semantic Loop with idempotent workflow restart, immediate canonical visibility and operational
status. TODO-20260809-004 is complete because bounded model-planned Search now exists behind I6.
TODO-20260810-015 is also complete through the separately authorized fixed three-case Codex CLI
probe; that probe did not run through or add authority to the I6 runtime.

### 2026-08-10 — Phase 6 complete assimilation workflow

- Scope: connect initial Evidence routing to deterministic bootstrap and the proven Semantic Loop;
  add durable restart, canonical-before-ack visibility and operational status; stop before
  reconciliation, identity correction/merge, grounded QA or any new live-model call.
- Outcome: I7 passed through the chained I0–I7 gates. The full repository check passed formatting,
  Ruff, strict mypy, architecture and public API checks plus all 198 tests.
- Workflow proof: the worker claims only `ASSIMILATE` routes, binds each immutable event to one
  durable job and acknowledges Evidence only after a terminal workflow outcome is committed.
- Recovery proof: a crash after the Semantic outcome reuses the same attempt and frozen snapshot to
  replay the journal; a crash after terminal job persistence reads Memory immediately and later
  acknowledges without invoking the model or repeating the write.
- Retry proof: a simulated stale Memory target records the first attempt as retryable, leaves the
  outbox unacknowledged and starts a second semantic run whose fresh bootstrap observes the newer
  semantic cutoff. A persistent-conflict regression stops at the configured retry limit rather than
  spending unbounded Semantic calls.
- Semantic proof: scripted cases cover `no_change`, `abstain`, `remember`, `support`, `replace` and
  `retire`; the I7 biography keeps a source-attributed claim, distinguishes later corroboration,
  then forms one multi-Evidence company-level explanation with a reconstructable predecessor.
- Operational proof: typed job reads expose the current attempt, exact Retrieval snapshot, outcome
  and redacted error code; tenant telemetry counts running/retryable/complete/failed jobs and total
  attempts.
- Packaging proof: a fresh isolated environment installed the built wheel and imported the public
  assimilation worker, PostgreSQL job store, telemetry and fixed-bootstrap contracts
  (`phase6-clean-wheel-import: PASS`).
- Boundary proof: Object binding remains the explicit preceding Phase 2 step; Phase 6 begins with a
  routed, already-bound Evidence item. The scripted provider remains selected and no inference call
  occurred. I7 is not reconciliation, live-model quality, deployment or production evidence.

Problems encountered and resolved:

1. Re-running bootstrap at the latest cutoff could not safely resume the same semantic run after a
   Memory commit but before journal/workflow acknowledgement.
   - Root cause: the run journal correctly required an exact ContextBundle digest, while a new
     bootstrap after canonical progress produced a different semantic cutoff.
   - Resolution: persist the attempt's content-free `RetrievalSnapshot` and let bootstrap rehydrate
     canonical context at that exact cutoff; a retryable conflict creates a new run/snapshot instead.
   - Guardrail: resume an indeterminate attempt at its exact saved input boundary; use a new attempt
     identity whenever the workflow intentionally wants newer state.
2. The general Evidence outbox claim could lease both assimilation and reconciliation events.
   - Root cause: Phase 1 had only a shared route queue because no specialized worker existed yet.
   - Resolution: add an optional semantic-route claim filter and require the assimilation worker to
     claim `ASSIMILATE` only.
   - Guardrail: a partial workflow implementation must never lease work owned by a later phase.
3. A single transaction cannot include Semantic model work, Memory commit, workflow status and
   Evidence acknowledgement.
   - Root cause: these are separate durable/external boundaries with different ownership and crash
     behavior.
   - Resolution: serialize one event with a session advisory claim, rely on the Semantic journal and
     Memory run receipt for replay, persist the workflow terminal result, then acknowledge Evidence.
   - Guardrail: order durable receipts so every crash gap has one safe next action and no ambiguous
     canonical effect.
4. Strict Pydantic contracts rejected datetime strings returned inside PostgreSQL JSONB.
   - Root cause: `model_validate()` treated the already-decoded dict as strict Python input, where a
     datetime string is not a datetime instance.
   - Resolution: parse stored contract JSON through `model_validate_json()` while keeping writes as
     canonical JSON objects.
   - Guardrail: strict contracts crossing JSON storage must re-enter through the JSON validation
     path, not the strict in-memory Python path.

What remains: Phase 7 must build reconciliation scopes/targets, impact selection, binding
correction/merge handling, pending coverage and target-bounded replay through I8. No work was newly
deferred during Phase 6, so `todo.md` required no status change. I7 remains provider-free and does
not authorize another Codex CLI call.

### 2026-08-10 — Phase 7 reconciliation, identity correction and merge

- Scope: consume source-revision and explicit Object correction events, persist/coalesce mandatory
  repair scope, reuse the proven Retrieval and Semantic Loop for exact targets, expose honest
  unsettled coverage and close I8 without starting grounded QA or making a live-model call.
- Outcome: I8 passed through the chained I0–I8 gates. Formatting, Ruff, strict mypy, architecture,
  public API and all 214 tests pass; all 13 migrations apply and replay in disposable PostgreSQL.
- Impact proof: source/binding correction selects current descendants only when affected Evidence
  belongs to formation basis. A corroboration-only retraction produces a complete zero-target scope
  and no Semantic call, while coherent premise correction leaves an independent Proposition
  unchanged.
- Scope proof: a routed event is acknowledged only after its scope, latest generation, immutable
  trigger receipt and targets are durable. A later source head coalesces into the same subject scope
  and re-pends prior affected roots, so an earlier `no_change` cannot hide a later material edit.
- Authority proof: each target attempt freezes one exact Retrieval snapshot and passes exactly one
  direct target. Operational coverage may list several pending targets for Retrieval/QA, but cannot
  widen the Semantic Loop's mutation authority.
- Settlement proof: only canonical writes or explicit `no_change` settle a target. Abstain,
  unresolved and terminal/retry-exhausted failures leave the target and scope visibly incomplete;
  the scope completes only after all latest-generation mandatory targets settle.
- Identity proof: binding correction remains an append-only selected-decision chain. Object merge
  adds append-only source-to-representative lineage, maps future resolution through merge chains and
  causes semantic repair only through normal target-bounded Proposition replacement.
- Recovery proof: a crash after Memory commit but before target settlement leaves a leased running
  attempt with its exact snapshot. Lease-expiry recovery replays the same Semantic journal/outcome,
  records settlement and produces no second provider call or Memory effect.
- Biography proof: I8 first changes Atlas's approved launch date by source revision, then merges the
  Atlas identity into Atlas Program. Both transitions are explicitly pending before work and fully
  settled afterward, while both Evidence revisions, binding decisions, merge receipt and a
  three-Proposition semantic chain remain reconstructable.
- Packaging proof: a fresh isolated environment installed the built wheel and imported the public
  Object merge and reconciliation worker/store/impact contracts
  (`phase7-clean-wheel-import: PASS`).
- Boundary proof: the scripted provider remains selected and no inference call occurred. I8 is
  provider-free reconciliation/recovery evidence, not grounded QA, live-model quality, deployment
  or production operation.

Problems encountered and resolved:

1. Reconciliation coverage initially widened the direct-target set inside Retrieval.
   - Root cause: Phase 4 used pending coverage IDs as context-selection seeds before Phase 7 had an
     exact mutation owner, so the same set also appeared under `directly_affected_propositions`.
   - Resolution: reconciliation mode now derives mutation authority only from the explicit direct
     target request; coverage remains a selection/qualification input and ANSWER mode can still
     surface pending targets.
   - Guardrail: operational completeness metadata must never grant canonical write authority.
2. Selecting every Proposition linked to revised Evidence would have scheduled unnecessary repairs
   for corroboration-only changes.
   - Root cause: provenance answers where Evidence appears, but not whether removal can invalidate
     the Proposition's formation meaning.
   - Resolution: source and binding impact filter on `basis_evidence_ids`, then follow immutable
     successor history to the one current descendant. Object merge impact starts from current
     Object-linked Propositions.
   - Guardrail: correction impact follows the semantic dependency role, not mere provenance
     adjacency.
3. Object merging needed current identity resolution without rewriting historical bindings or
   canonical Proposition rows.
   - Root cause: destructive ID replacement would erase why older Evidence and Memory named the
     former Object and would bypass the Semantic Ledger.
   - Resolution: append source-to-target merge lineage, resolve chains to a current representative
     for future exact resolution/binding and schedule semantic changes through reconciliation.
   - Guardrail: identity equivalence can redirect future selection, but only normal semantic edits
     may change Proposition meaning/Object association.
4. A process can die after a target's Semantic Memory effect commits but before workflow settlement.
   - Root cause: Memory and operational reconciliation state have separate component-owned
     transactions.
   - Resolution: persist the exact target snapshot before Semantic work and reuse the same semantic
     run after lease expiry; the run journal and Memory receipt replay the terminal effect before
     the workflow records settlement.
   - Guardrail: preserve one safe recovery authority for every cross-component crash gap rather
     than claiming impossible transactionality.
5. The first trigger receipt digest included outbox lease and delivery-attempt fields.
   - Root cause: serializing the complete claimed event conflated immutable routed input with
     mutable delivery state.
   - Resolution: digest only tenant, event identity, typed correction payload, owning watermarks and
     creation time; a crash after scope persistence now redelivers the same trigger, reuses
     generation one and acknowledges safely.
   - Guardrail: idempotency receipts hash business input, never queue status, leases, attempts or
     worker ownership.

What remains: Phase 8 must compose grounded ANSWER bootstrap/Search, Object resolution, typed cited
segments, coverage-aware qualification and a read-only question journal through I9. No work was
newly deferred during Phase 7, so `todo.md` required no status change. I8 remains provider-free and
does not authorize another Codex CLI call.

### 2026-08-10 — Phase 7 auditor hardening and I8 requalification

- Scope: validate and repair five auditor findings without starting Phase 8: oversized mandatory
  lineage omission, a later revision after retirement, invalid retry persistence, historical
  Evidence-link leakage and unenforced execution digests.
- Outcome: all five findings produced exact regressions and were repaired. The chained I0–I8 gate,
  formatting, Ruff, strict mypy, architecture, public contracts and all 219 tests pass; all 14
  forward-only migrations apply and replay in disposable PostgreSQL.
- Mandatory-work proof: a 21-Proposition lineage now returns `mandatory_target_too_large`, remains
  incomplete through retry exhaustion and never reaches the Semantic runner. The worker also
  independently exposes the returned direct handle and verifies its canonical Proposition ID and
  version before freezing the attempt.
- New-head proof: a source generation with no direct target persists a separate admission unit and
  cannot complete until its cited Semantic run writes or returns explicit `no_change`. A previously
  retired root is reviewed through its latest historical record, and the `approved -> retracted ->
  approved again` biography forms new cited current Memory on the third revision.
- Retry proof: a retryable provider outcome is retained on attempt one while the target clears its
  terminal outcome and returns to `pending`; attempt two then claims, settles and completes the same
  scope. Returned work receipts now reflect the freshly persisted target instead of a stale local
  `running` object.
- Consistency proof: `by_evidence(..., as_of=T1)` cannot select a Proposition through an Evidence
  link created at T2. Reconciliation claims compare the scheduled Principal and effective Semantic
  plus workflow-retry configuration before inserting either target or admission attempts.
- Boundary proof: the scripted provider remains selected and no live-model call occurred. This is
  provider-free Phase 7 requalification, not grounded QA, live-model quality, deployment or
  production evidence. No work was newly deferred, so `todo.md` required no status change.

### 2026-08-10 — Authorized disposable real-provider core-loop assay

- Scope: before Phase 8, test one open-synthetic signal and its superseding revision through the
  real Assimilation and Reconciliation workers, canonical Retrieval, Trusted Admission, Semantic
  Memory and PostgreSQL journals using the dormant Codex CLI adapter. Keep the run outside normal
  application composition and formal I11 qualification.
- Deterministic preflight: the first fixture failed closed before any live call because it predicted
  human-readable Evidence/Proposition handles. Retrieval correctly issued opaque scope-derived
  handles. The fixture was corrected to consume the handles present in each request, after which the
  exact four-turn provider-free biography passed with zero Search or repair. Both the failed and
  corrected receipts were preserved.
- Live execution: explicit authority selected Codex CLI `0.147.0`, `gpt-5.6-sol`, medium reasoning,
  open synthetic data, no Search, no transport retries and a hard six-call ceiling. On runtime-tree
  digest `92a705468d8545fc88dde100b23a6c2ba4ad78846082398ed6ab9bb817927977`,
  the model returned cited `remember`, `completed`, cited `replace`, `completed` in four calls and
  23.398 seconds, with zero repairs.
- Canonical proof: the first governed commit formed `Atlas launch is approved for August 9, 2026.`
  from revision `r1`. The superseding `r2` Evidence scheduled exactly that root; the second governed
  commit formed the August 16 successor from `r2`, left exactly one current Proposition, preserved
  the superseded August 9 row and completed reconciliation coverage.
- Verification: after adding the reusable assay and closeout records, `make check` passed formatting,
  Ruff, strict mypy, the chained I0–I8 proof and all 219 tests on the resulting worktree.
- Boundary: this proves one disposable real-provider formation/correction path. It does not prove
  grounded QA, repeated semantic quality, I10/I11 qualification, provider selection, deployment or
  production operation. Phase 8 remains next. No work was newly deferred, so `todo.md` required no
  status change.
- Receipts: `artifacts/providers/core-loop-preflight-20260810-v2.json` and
  `artifacts/providers/codex-cli-core-loop-20260810.json`.

### 2026-08-10 — Northstar Systems 25-signal live strengths/weaknesses assay

- Scope: freeze 25 ordered open-synthetic signals from one coherent company across strategy,
  project approvals, security, customer delivery, ownership, service reliability, forecasts,
  hiring and compliance. Exercise every lifecycle/terminal response plus attribution, modality,
  causality, decomposition, competing perspectives, retirement/restoration and a two-target source
  revision before starting Phase 8.
- Provider-free proof: after preserving three no-call fixture/reporting failures, the corrected
  harness passed all 25 signals, all 28 expected effects, all 14 final-state slots and the expected
  13 current Propositions in 51 contract-perfect turns. This froze manifest digest
  `826a81d532c88d1fd4d635150a5acc06c4b38f27ef80bbac127cd107d4b11933`.
- Live authority: explicit user authority selected Codex CLI `0.147.0`, `gpt-5.6-sol`, medium
  reasoning, no Search, no transport retries and an 80-call hard ceiling. Runtime-tree digest
  `aa8462f8d6f1b4ca9289d08a20c0d21f9c3d1476d1cb7ae88095507e35e94ce1`
  completed all 25 signals in 51 calls and 332.050 seconds with no transport failure.
- Result: 20/25 signals exactly matched their accepted canonical effect; multiset effect matching
  was 23/28. The raw model plan was stronger at 22/25 exact signals and 25/28 effects, but two
  otherwise-correct plans failed conservative pronoun grounding and exhausted generic repair. Ten
  of fourteen final semantic slots remained, with 10 rather than 13 current Propositions.
- Strengths: ordinary formation and corrections, both retractions, ambiguity abstention, explicit
  noise, exact target authority, independent corroboration, Beacon two-fact decomposition, causal
  closure/correction and CFO forecast modality all passed. No wrong-handle, unauthorized, uncited
  or partial canonical write was admitted.
- Weaknesses: named-antecedent `her` references failed exact grounding and repeated unchanged after
  `grounding_admission_failed`; restoration chose invalid `replace` against a retired target;
  compliance completion omitted an independently varying audit finding; one unchanged same-source
  status was treated as corroboration; and four of six successful replacements retained obsolete
  transition values or former Objects in current meaning. The Legal successor also cited an
  unnecessary old revision.
- Verification: preflight and live receipts bind the same runtime-tree and manifest digests. After
  adding the harness and records, `make check` passed formatting, Ruff, strict mypy, the chained
  I0–I8 proof and all 219 tests; `git diff --check` passed.
- Boundary: this is one exploratory open biography, not repeated model quality, I11 qualification,
  grounded QA, provider selection, deployment or production evidence. Phase 8 remains next. No work
  was explicitly deferred, so `todo.md` required no status change.
- Evidence: `docs/learnings/northstar-25-live-assay-20260810.md`,
  `artifacts/providers/northstar-25-preflight-20260810-v6.json` and
  `artifacts/providers/northstar-25-codex-cli-20260810.json`.

### 2026-08-10 — Retrieval pathway conformance requalification

- Scope: audit every executable Retrieval candidate-selection path and its explanation receipt on
  the current Phase 7 checkout without changing ranking behavior or starting the deferred embedding,
  semantic-keyword or semantic/event-time pathways.
- Outcome: five isolated PostgreSQL conformance tests were added and the existing reconciliation
  test now explicitly checks trigger, previous-revision, direct-target, provenance and successor
  reasons. All 15 focused Retrieval tests pass.
- Pathway proof: lexical selection works without an Object scope; strict Object intersection requires
  every requested Object; source locality works without lexical or Object overlap; equal-score
  unlinked Evidence prefers the newer canonical sequence and remains labelled candidate
  counterevidence; direct targets rehydrate provenance and complete successor history.
- Optional-backend proof: a cutoff-matched backend can add visible Proposition and Evidence
  candidates, hidden hits are discarded by canonical access-filtered rehydration, and the existing
  stale/unavailable cases still return explicit canonical-fallback limitations.
- Cross-cutting proof: existing tests continue to cover pinned snapshots, access noninterference,
  empty Object scopes, deterministic budgets, lifecycle closure and invalid/stale handles.
- Verification: `make check` passed formatting, Ruff, strict mypy, architecture, public contracts,
  the chained I0–I8 proof and all 224 tests against disposable PostgreSQL.
- Boundary: this requalifies the implemented deterministic ensemble and optional candidate port. It
  does not implement or test TODO-20260810-016 embedding similarity, TODO-20260810-017 semantic/event
  time or TODO-20260810-018 LLM-proposed semantic keywords. No architecture decision, reusable
  engineering lesson or TODO status changed.
- Failed command note: the first ad hoc focused mypy command omitted the repository's declared
  `PYTHONPATH=src:.` environment and produced import-only errors; rerunning under the declared
  repository environment passed with no typing issue.

### 2026-08-10 — Northstar Systems complex 10-signal live assay

- Scope: add ten denser, dependency-bearing Orion signals without rerunning the earlier 25-signal
  corpus. Exercise qualified decomposition, simultaneous value/date correction, independent gate
  state, qualified retraction, restoration plus a new continuing control, coupled forecast
  scenarios, competing attributed outlooks and partial causal correction.
- Provider-free proof: the frozen oracle passed 10/10 signals, 13/13 canonical effects, 8/8 final
  slots and seven expected current Propositions in 24 turns. The preflight and live receipts bind
  runtime-tree digest `092451ff792faef7288bd8ca124724c80ed56ccf5d051a5d95383e0e224586b0`
  and manifest digest `7c3f801539c5ed9f31f3e827eda3a8633fd66ecedb44e99ac42bb6e1813af50d`.
- Live authority/result: the explicitly authorized Codex CLI `0.147.0`, `gpt-5.6-sol`, medium run
  used 23 of 36 calls in 176.467 seconds with no Search, retry or transport failure. Strict frozen
  scoring was 5/10 exact admitted/canonical signals, 5/13 effects, 3/8 final slots and two rather
  than seven current Propositions.
- Root analysis: signal 1 produced three arguably correct independent edits—signature, value and
  qualified schedule—but `max_semantic_calls=3` left no fourth turn for `completed`, so the whole
  buffer failed atomically. Signal 2 therefore had no targets and repeated the same three-edit
  budget failure; it was not an independent multi-target result. Restoration again chose `replace`
  against an explicitly non-current target and omitted the quarterly control. An incident account
  twice failed exact grounding because repair retained `it`; its later correction likewise became
  a zero-target cascade.
- Strengths: qualified clearance formation/retraction passed without an invented noncompliance
  claim; one generic grounding repair successfully reformed a base/downside CFO portfolio; the
  later CFO correction cleanly preserved the unchanged downside case and removed the old base; and
  a qualified 21M Sales perspective remained separate. No rejected, incomplete or stale-target
  batch entered canonical Memory. Workflow-level failure receipts now retain errors outside a
  `SemanticRunOutcome`.
- Verification: the exact preflight passed before the live call, and `make check` passed formatting,
  Ruff, strict mypy, architecture, public contracts, chained I0-I8 and all tests before the live
  lane. Closeout checks passed for the assay script and both receipt invariants. A final global
  `make check` was then blocked by formatting drift in separately owned concurrent Retrieval work;
  that unrelated code was left untouched and is not part of the frozen assay runtime.
- Boundary: this is exploratory failure discovery, not repeatability, grounded QA, I11
  qualification, provider selection, deployment or production. Phase 8 remains next. No work was
  explicitly deferred, so `todo.md` required no status change.
- Evidence: `scripts/run_complex_10_assay.py`,
  `artifacts/providers/northstar-complex-10-preflight-20260810.json`,
  `artifacts/providers/northstar-complex-10-codex-cli-20260810.json` and
  `docs/learnings/northstar-complex-10-live-assay-20260810.md`.

### 2026-08-10 — Provider-free embedding Retrieval pathway

- Scope: complete the explicitly resumed TODO-20260810-016 as a cheap semantic-neighbor candidate
  lane without adding vectors to canonical Propositions, choosing a live provider or weakening the
  deterministic PostgreSQL baseline.
- Implementation: added a retrieval-owned pgvector migration with immutable 512-dimensional
  generation rows, HNSW cosine indexing and per-Proposition meaning vectors. The provider-neutral
  `EmbeddingTransport` is called in bounded batches by `PostgresEmbeddingIndex`; a new generation
  copies unchanged vectors from the active generation and embeds only previously unseen meanings.
- Snapshot/ranking contract: fresh Retrieval snapshots pin generation ID, model ID, model digest,
  dimensions and indexed semantic cutoff. Candidate results retain contiguous rank and similarity;
  rank contributes deterministically to the existing ensemble before canonical rehydration. A
  pinned generation mismatch or outage fails closed instead of silently changing a replay.
- Authorization/currentness: the ANN query applies tenant, access compartments, requested Object
  intersection, semantic cutoff and lifecycle currentness before `LIMIT`. The returned IDs still
  pass through canonical snapshot rehydration and complete Evidence/Object/Source closure.
- Proof: three PostgreSQL tests show a public near-semantic match wins with `max_results=1` even
  when a hidden exact match exists, a stale active generation records canonical fallback before a
  snapshot is issued, and an old pinned snapshot replays exactly after a new generation copies old
  vectors and embeds one new Proposition. Existing deterministic pathway and fallback tests were
  migrated to the pinned ranked contract.
- Verification: `make check` passed formatting, Ruff, strict mypy, architecture, public contracts,
  the chained I0-I8 proof and all 227 tests; `git diff --check` passed.
- Boundary: this is provider-free component/integration proof, not live embedding quality,
  benchmark-scale recall/latency, background-worker scheduling, provider selection or production
  activation. Temporal scopes and LLM-proposed semantic keywords remain deferred.

### 2026-08-10 — Northstar Systems complex 20-signal live assay

- Scope: run a denser ordered Northstar Nova biography over commercial and activation correction,
  scoped Security transitions, coupled Finance/Sales outlooks, multi-factor incident correction and
  independently varying governance roles. The manifest contains 20 signals, 23 frozen effects,
  explicit prerequisites and ten final-state slots.
- Provider-free proof: after preserving and fixing one `excluded`/`excludes` matcher-calibration
  failure, the authoritative preflight passed 20/20 exact action/canonical signals, 10/10 final
  slots and nine expected current Propositions in 42 calls. It binds runtime-tree digest
  `7af6816247d8c7beaa7df261a13cf2658232c82c0c3973178290df766269a999` and manifest digest
  `f4e92b18bda0952a331dd23b534bbf85137998c974f137d3252461a75f11111d`.
- Live authority/result: the explicitly authorized Codex CLI `0.147.0`,
  `gpt-5.6-sol`/medium run processed all 20 signals in 51 of 65 calls and 362.414 seconds, with no
  Search, transport retry or transport failure. Frozen scoring was 9/20 exact action signals,
  10/20 exact canonical-effect signals, 6/10 final slots and ten current rather than nine expected
  Propositions.
- Causal result: only the CFO correction truly lacked its predecessor. Commercial and incident
  misses mostly arose because the model formed two independently correct Propositions and later
  reconciled them with correct per-target `replace`/`support` actions. The CFO initial formation
  lost its whole atomic buffer after one repair plus two accepted edits exhausted the three-call
  budget before completion. Security restoration succeeded but omitted the separately stated
  30-day monitoring obligation.
- Evaluation result: the commercial slot could not combine two current Propositions, the Security
  clearance slot rejected `restored clearance` for lacking literal `cleared`, the incident slot did
  not search forbidden text globally, zero-target effect extraction missed a canonical creation
  and repair attempts omitted their exact error code. Exact score, current-set meaning,
  normalization and actual topology therefore remain separate proof dimensions.
- Final state: nine of ten intended final topics are represented; only monitoring is absent.
  Current commercial and incident state is split, and sponsor/incident successors retain
  transition narration. This adjudicated observation does not replace the frozen 6/10 slot score.
- Verification: both the exact pre-live bytes and the closeout mixed worktree passed `make check`,
  including all 227 tests. Assay-script Ruff/strict mypy, receipt invariants, current/preflight/live
  digest equality and `git diff --check` pass. Separately owned concurrent Retrieval/TODO changes
  were preserved.
- Boundary: this is exploratory failure discovery, not repeatability, grounded QA, I11
  qualification, provider selection, deployment or production. Phase 8 remains next. No work was
  explicitly deferred, so `todo.md` required no status change.
- Evidence: `scripts/run_complex_20_assay.py`, both complex-20 preflight receipts, the live receipt
  and `docs/learnings/northstar-complex-20-live-assay-20260810.md`.

### 2026-08-10 — Semantic Loop structural repair before Phase 8

- Scope: implement the reviewer repair without changing canonical Evidence, Object or Proposition
  primitives and without making a live-provider call. The saved implementation authority is
  `docs/plans/fyralis-v1-semantic-loop-structural-repair-plan.md`.
- Protocol: removed the deferred one-action-per-turn buffer and separate `completed` response. One
  strict finalization now carries 1..16 `remember`, `replace`, `same_as` or `retire` actions, or one
  terminal `no_change`, `abstain` or typed read-only Answer. Search and finalization attempts have
  independent budgets; one rejected finalization is regenerated in full.
- Admission: explicit mutable Proposition handles prevent historical/read-only targeting before
  Memory apply. Generated pronoun failures return exact spans, Object ambiguity/unknown-name
  diagnostics are distinct, and all actions still bind through one order-independent atomic
  `MemoryEditBatch`.
- Provenance: model-facing `support` became `same_as`. A same-source revision creates an immutable
  same-meaning successor with the trigger as basis; an independent source uses the existing
  internal Support edit for corroboration.
- Workflow: every source revision now claims one scope-level admission attempt over all directly
  affected targets, freezes one combined Retrieval context, invokes Semantic once and settles the
  target set only from that one atomic outcome. Zero-target recovery uses the same result path.
  Binding correction and Object merge remain exact per-target transactions.
- Evaluation: deterministic current-set obligations now support requirements split across distinct
  Propositions, local/global forbidden-current checks, allowed lifecycle effects and expected
  mutable-target counts. No evaluator model or new canonical semantic field was added.
- Proof: focused contracts, provider adapter, runtime/admission, assimilation/reconciliation and
  evaluation tests pass; I0-I8 pass. The historical 25-, complex-10- and complex-20-signal
  provider-free manifests now pass 25/25, 10/10 and 20/20 signal action/canonical checks in exactly
  25, 10 and 20 physical calls, with every final slot matched.
- Receipts: `artifacts/providers/northstar-25-semantic-v2-preflight-20260810-v4.json`,
  `artifacts/providers/northstar-complex-10-semantic-v2-preflight-20260810-v2.json` and
  `artifacts/providers/northstar-complex-20-semantic-v2-preflight-20260810.json`.
- Boundary: provider-free structural proof only. It does not show repaired live-model quality,
  Phase 8 grounded QA, I10/I11 qualification, provider selection, deployment or production use.
  Phase 8 remains next. No new work was explicitly deferred, so `todo.md` required no status
  change.

### 2026-08-10 — Repaired-protocol 25-signal live canary

- Scope: repair the Codex CLI Structured Outputs compatibility defect found by the first
  post-structural-repair canary, requalify the exact provider-free lane, and execute one fresh
  explicitly authorized open-synthetic 25-signal live run without overwriting historical receipts.
- Initial failure: the first live attempt made 25 calls but every invocation failed before model
  output. Pydantic emitted `oneOf` plus `discriminator` for the internal action union, while the
  provider's strict subset accepts nested `anyOf`. The harness also continued after the systemic
  transport failure and reported traversal as `completed`, making the aggregate misleading.
- Repair: keep the internal discriminated `MemoryToolCall`, rewrite only the provider-visible schema
  from `oneOf` to `anyOf`, remove the transport-only discriminator annotation, require a regression
  with no unsupported union keywords, reduce assay metadata to 25 expected/50 maximum calls, and
  fail fast after the first transport error.
- Requalification: focused provider/tool tests passed; the repaired schema contains zero `oneOf`
  or `discriminator` keywords; the exact provider-free biography passed 25/25 action and canonical
  effects, 14/14 final slots and 13 current Propositions in 25 calls. `make check` passed formatting,
  Ruff, strict mypy, architecture, public contracts, I0-I8 and all 222 tests.
- Live result: Codex CLI `0.147.0`, `gpt-5.6-sol`, medium reasoning, no Search and no transport retry
  completed all signals in 26 calls and 181.669 seconds. There were no transport failures. Frozen
  scoring was 22/25 exact action/canonical signals, 13/14 final slots and 14 rather than 13 current
  Propositions. One exact-reference repair converted `its` into explicit Northstar Systems wording
  and preserved both SOC 2 facts atomically.
- Strict misses: Atlas clearance withdrawal used `replace` instead of the frozen `retire`; the next
  restoration therefore correctly replaced that explicit negative state instead of remembering
  after retirement. Hiring-authorization withdrawal also used an evidence-supported explicit
  negative-state replacement instead of retirement. The Atlas pair follows the current prompt's
  explicit `clearance withdrawn -> replace` rule and reached the intended final clearance state.
  The hiring case exposes an unresolved policy/oracle boundary. Frozen scores remain unchanged.
- Strengths: multi-fact formation and multi-target correction finalized atomically; `same_as`
  produced both independent corroboration and source-lineage persistence correctly; attribution,
  competing perspectives, quantitative/causal correction, ambiguity abstention and routine
  no-change all passed; every accepted write retained exact trigger basis and Trusted Admission
  rejected no unsafe canonical effect.
- Boundary: one open-synthetic exploratory run is not repeatability, formal I11 qualification,
  grounded QA, provider selection, deployment or production evidence. Phase 8 remains next. No work
  was explicitly deferred, so `todo.md` required no status change.
- Evidence: `artifacts/providers/northstar-25-semantic-v2-codex-cli-20260810.json`,
  `artifacts/providers/northstar-25-semantic-v2-schema-repair-preflight-20260810.json`,
  `artifacts/providers/northstar-25-semantic-v2-schema-repair-codex-cli-20260810.json` and
  `docs/learnings/northstar-25-semantic-v2-live-assay-20260810.md`.

### 2026-08-10 — Repaired-protocol complex 10-signal live assay

- Scope: rerun the frozen Northstar Orion complex-10 biography through the repaired one-response
  Semantic Loop using a fresh explicitly authorized `gpt-5.6-sol`/medium live canary. Align the
  harness to ten expected calls, a twenty-call one-repair ceiling and fail-fast transport behavior
  before spending the live budget.
- Gate: the authoritative provider-free receipt passed 10/10 exact action/canonical signals, 8/8
  final slots and seven current Propositions in ten calls. The exact pre-live worktree passed
  `make check`, including formatting, Ruff, strict mypy, architecture, public contracts, I0-I8 and
  all 222 tests.
- Live transport/runtime: all ten signals completed in exactly ten calls and 105.013 seconds, with
  no Search, semantic repair, retry or transport failure. Every provider response was an accepted
  action batch and every write went through Trusted Admission and authoritative Memory apply.
- Frozen result: 1/10 exact proposed-action bags, 1/10 exact canonical-effect bags, 8/10
  exact-trigger-basis signals, 3/8 legacy final slots and twelve current rather than seven oracle
  Propositions. Only the Sales signal matched the frozen action/effect bag exactly.
- Adjudication: all eight intended final topics are represented across the authorized current set,
  and obsolete commercial values/date, Finance base case, incident cause and withdrawn clearance
  state are absent. This human set-level finding does not replace the frozen score. Contract,
  Finance and incident slots failed because their requirements were split across two or three
  correct current rows; Sales failed on `not booked` wording despite being the exact action pass.
- Genuine weaknesses: the model over-decomposed coupled Finance and causal accounts, source-wide
  revisions consequently touched more targets, and Privacy clearance/withdrawal/restoration
  rewrote dependent schedule state despite an explicit source non-effect. The withdrawal action
  also repeated the already known prompt/oracle `replace` versus `retire` policy mismatch.
- Historical comparison: calls fell 23 -> 10 and duration 176.467 -> 105.013 seconds; repair and
  reference failures disappeared; current Memory grew 2 -> 12 Propositions and retained the whole
  biography. Exact scoring fell 5/10 -> 1/10 because the newly successful finer-grained topology
  diverged from the representation-sensitive frozen oracle.
- Boundary: one exploratory run is not repeatability, formal I11 qualification, grounded QA,
  provider selection, deployment or production evidence. Phase 8 remains next. No work was
  explicitly deferred, so `todo.md` required no status change and no new architectural decision
  was made beyond applying accepted Decisions 30, 31 and 33.
- Evidence: the new complex-10 preflight/live receipts and
  `docs/learnings/northstar-complex-10-semantic-v2-live-assay-20260810.md`.

### 2026-08-10 — Repaired-protocol complex 20-signal live assay

- Scope: rerun the frozen Northstar Nova complex-20 biography through the repaired one-response
  Semantic Loop with a fresh explicitly authorized `gpt-5.6-sol`/medium live canary. Align the
  harness to twenty expected calls, a forty-call one-repair ceiling and fail-fast transport
  behavior before spending the live budget.
- Gate: the authoritative provider-free receipt passed 20/20 exact action/canonical signals, 10/10
  final slots and nine current Propositions in twenty calls. The exact pre-live worktree passed
  `make check`, including formatting, Ruff, strict mypy, architecture, public contracts, I0-I8 and
  all 222 tests.
- Live transport/runtime: all twenty signals completed in 21 calls and 192.946 seconds, with one
  successfully regenerated multi-action finalization and no Search, retry or transport failure.
  Nineteen mutation workflows and one ambiguity abstention ended complete.
- Frozen result: 8/20 exact proposed-action bags, 8/20 exact canonical-effect bags, 17/20
  exact-trigger-basis signals, 7/10 legacy final slots and fourteen current rather than nine oracle
  Propositions.
- Adjudication: all ten intended final topics are represented across the authorized current set and
  all tested stale amounts, dates, roles and incident causes are absent. This human set-level
  finding does not replace the frozen score. The failed Security, Finance and incident slots are
  literal/one-row false negatives.
- Genuine weaknesses: overlapping commercial facts, split portfolio/causal accounts, repeated
  Security-driven schedule rewrites before the schedule's own confirmation signal, and `same_as`
  persistence of a no-exposure statement not repeated by the new full-snapshot trigger. Trusted
  Admission bound all effects safely but does not prove semantic entailment.
- Reporting weakness: seven receipt entries are called `cascade_exposed` only because their
  predecessors missed exact bag equality. Every one actually had current canonical targets; no
  downstream failure was caused by missing prerequisite state.
- Historical comparison: calls fell 51 -> 21 and duration 362.414 -> 192.946 seconds; frozen slots
  improved 6/10 -> 7/10; intended final-topic coverage improved from adjudicated 9/10 -> 10/10;
  exact action/canonical scores fell slightly because successful finer-grained topology produced
  more legal target-exact actions.
- Boundary: one exploratory run is not repeatability, formal I11 qualification, grounded QA,
  provider selection, deployment or production evidence. Phase 8 remains next. No work was
  explicitly deferred, so `todo.md` required no status change and no new architectural decision
  was made beyond applying accepted Decisions 30, 31 and 33.
- Evidence: the new complex-20 preflight/live receipts and
  `docs/learnings/northstar-complex-20-semantic-v2-live-assay-20260810.md`.

### 2026-08-10 — Deterministic Retrieval-algebra implementation plan

- Clarification: the user rejected the current raw-question-to-monolithic-scorer shape as the final
  Retriever. The intended boundary accepts one or more natural-language information needs, attaches
  trusted run context, deterministically compiles reliable structure, executes several orthogonal
  compositional programs and returns exact hydrated records grouped by need.
- Architectural decision: the Semantic LLM remains the high-level planner; no second Retrieval-
  planner LLM is added. Full lexical/vector text is always preserved, hard explicit constraints
  never relax, soft run-context anchors may relax, and failed optional extraction cannot eliminate
  baseline retrieval.
- Reuse: the plan retains the current Search rounds, frozen snapshots, opaque handles, access
  closure, canonical SQL, lifecycle/provenance traversal, budgets, run journal, ContextBundle,
  embedding generation backend and canonical hydration. It adds only a deterministic compiler,
  compact program algebra, PostgreSQL program executor and rank-fusion module before extending
  existing orchestration.
- Plan: RA0-RA9 separately gate frozen examples, batch contracts, compiler, algebra, canonical
  operators/indexes, Evidence/Proposition vector actions and canonical tail, fusion/hydration,
  Semantic Loop recovery, typed temporal JOIN/topology and scale/activation. Each package names
  owned files, tests and stop rules.
- Record correction: TODO-20260809-004 is reopened because I5/I6 prove bounded immediate model-
  requested Search, not the complete compiler/algebra architecture. The earlier proof claim remains
  valid within its original boundary.
- Boundary: this turn produced a detailed implementation plan and accepted target decision only.
  No Retrieval runtime, provider, migration, selector or production state changed.
- Evidence: `docs/plans/fyralis-v1-deterministic-retrieval-algebra-plan.md` and
  DEC-20260810-034.

### 2026-08-10 — Deterministic Retrieval algebra implemented provider-free

- Public boundary: `SearchCall` now accepts one-to-four bounded unique natural-language needs and
  no filters, operators, IDs, weights or budgets. The Semantic Loop attaches issued trigger,
  Object, Source, Proposition and Evidence anchors from initial/prior context and journals one
  batched request plus redacted plan/per-need receipts. The run retrieval pin is
  `deterministic-algebra-v1`.
- Compiler/algebra: `retrieval/query.py` preserves original text, binds only issued handles, performs
  longest non-overlapping snapshot-visible Object matching, resolves exact Sources/actors, parses a
  deliberately small Evidence-time grammar and emits ambiguity/coverage receipts. `algebra.py`
  always retains lexical baselines, conditionally adds pinned vector programs, preserves hard
  constraints across a non-dominated soft-anchor lattice and caps each need at 24 programs.
- Execution/fusion: fixed parameterized PostgreSQL handlers cover exact, Object, full text, Source
  descriptor/instance, actor, generic-or-role-specific Evidence time, provenance, revision and
  lifecycle paths. At most four read-only workers execute canonical programs; completion order is
  removed before stable integer RRF, exact priority, canonical dedupe and merged budget packing.
- Hydration/scale: Search and exposure resolve bounded handles and load only fused candidate IDs
  plus complete visible Evidence/Object/Source/provenance and selected lifecycle closure. The old
  whole-state scorer remains in bootstrap as the initial-context/reference oracle. A disposable
  100k-Evidence/100k-Proposition run used both GIN indexes, ignored one hidden exact distractor,
  attempted two non-dominated programs, returned the two visible canonical candidates and hydrated
  140 characters. Its one local elapsed measurement is diagnostic, not an SLO.
- Embeddings: the immutable 512-dimensional generation now covers Evidence content and Proposition
  meaning with separate pinned Evidence and semantic watermarks. Authorization and hard Object
  filters precede each HNSW limit; stale fresh-snapshot generations disable the vector route with
  explicit coverage, and pinned loss fails closed. Every hit is canonically rehydrated.
- Proof: the open fixture contains 24 exact/Object/text/semantic/source/actor/time/provenance/
  lifecycle/revision/multi-need/niche cases. Focused compiler, algebra, fusion, SQL, access,
  multi-question, vector, hydration, replay and recovery tests pass. All 251 tests pass, strict mypy,
  architecture and contract snapshots pass, I0-I8 pass, and the 100k/100k scale script passes.
- Boundary: this is provider-free implementation and local functional scale proof, not grounded QA,
  live embedding quality, provider selection, application activation, deployment or production
  evidence. RA8 typed temporal pair JOIN remains deliberately deferred as TODO-20260810-020 because
  no accepted fixture currently needs it. Live embedding composition remains TODO-20260810-019.
- Evidence: `docs/plans/fyralis-v1-deterministic-retrieval-algebra-plan.md`, retrieval modules and
  migrations, `tests/retrieval/fixtures/information_needs_v1.json`, pathway tests,
  `scripts/run_retrieval_scale.py` and `artifacts/retrieval/retrieval-scale-20260810.json`.

### 2026-08-10 — Semantic Loop Retrieval integration closed with one live canary

- Provider-free gaps closed: one regression sends two information needs through one Search and
  verifies both per-need program receipts reach the next model turn before finalization. A second
  begins question mode without the target Evidence, searches, receives it and answers only by
  citing the newly issued Evidence handle; Memory remains unchanged.
- Failure and repair: the second regression initially failed because `plainto_tsquery` made every
  natural-question word mandatory. “Say” and “about” excluded the correct Deployment Registry
  record before fusion. The lexical candidate lane now uses deterministic stop-word-filtered,
  quoted disjunctive terms while preserving the original question for compilation, receipts and
  optional vectors. Access, hard constraints, cutoffs and limits remain pre-rank.
- Live result: one explicitly authorized `gpt-5.6-sol`/medium canary used exactly two physical calls
  over disposable PostgreSQL and open synthetic Evidence. Call one independently requested the
  Atlas DR-742 lane color; call two received two canonical results and answered that the lane is
  cobalt while citing the target Evidence that was absent from initial context. There were no
  repairs or Memory writes.
- Boundary: this proves one current-byte live Search-to-cited-Answer interaction, not repeatability,
  broad grounded-QA quality, provider selection, embedding activation, deployment or production
  operation. The scripted provider remains selected and TODO-20260810-019 remains deferred.
- Records: DEC-20260810-036 and LRN-20260810-053 capture the retrieval behavior and guardrail.
  No TODO changed because this turn completed requested work and created no new deferral.
- Evidence: `tests/semantic_loop/test_runtime_loop.py`,
  `scripts/run_live_retrieval_canary.py` and
  `artifacts/providers/retrieval-semantic-loop-live-canary-20260810.json`.

### 2026-08-10 — Semantic topology verification and Phase 8 I9 grounded answering

- Integration: concurrent Retrieval and Semantic Loop changes coexist on prompt v3, cited protocol
  v2 and deterministic Retrieval algebra v1. The active public snapshot was regenerated from the
  combined current contracts.
- Semantic assays: the provider-free 25-, complex-10- and complex-20 manifests pass every frozen
  action, canonical effect, final slot, thirteen semantic obligations and locality/provenance rule
  in 25, 10 and 20 scripted calls. No Search or repair was needed. Each retains one non-blocking
  topology warning: two Atlas corrected-date homes, three privacy homes and three Security homes.
- Evaluator repair: the first new 25-signal run failed because an overbroad forbidden phrase treated
  Maya's attributed approval report as the official approval claim. The failed receipt is preserved;
  the rule now forbids only the official assertion and its regression passes.
- Phase 8: `answering` is a public read-only workflow after `workflows`. The Semantic Loop persists
  trusted handle-to-canonical-Evidence bindings, while the service freezes ANSWER Retrieval,
  aggregates and stability-checks reconciliation coverage, rechecks access, and renders canonical
  citations and trusted limitations instead of model coverage prose.
- I9: one disposable PostgreSQL biography asks the same Atlas launch question before correction,
  while reconciliation is pending and after settlement. Answers move from August 9 with old
  Evidence, through an explicit incomplete-current warning, to August 16 with replacement Evidence.
  Three question journals complete and Evidence/Object/Memory counts do not change during QA.
- Proof: architecture/contracts, strict mypy, I0-I9, focused tests and the full repository suite pass.
  This is provider-free composition proof, not live-model qualification, provider selection,
  deployment or production operation.
- Records: DEC-20260810-037 and LRN-20260810-054 capture the release boundary. `todo.md` has no status
  change: no deferred item was resumed or completed, and temporal JOIN, semantic keywords, live
  embeddings and production activation remain explicitly deferred.
- Evidence: the two Phase plans, three semantic-v3 receipts and
  `artifacts/i9-provider-free-20260810.json`.

### 2026-08-10 — Complex-10 and complex-20 current-policy live qualification canaries

- Staleness audit: both complex manifests still encoded the historical retire/remember treatment
  for temporary operational-gate withdrawal and restoration. They now follow
  `operational-negative-v1`: the gate is replaced by its blocked state and later replaced by its
  restoration. The complex-20 Security snapshot also contains an independent explicit negative
  finding, so withdrawal now expects `replace + remember`; the next full snapshot omits that
  finding and therefore expects `replace + retire + remember` while adding monitoring. The Sales
  forecast withdrawal remains epistemic and still retires.
- Evaluator repair: the gate-topic limits now allow the three intentionally distinct current homes
  for schedule, clearance and control. Dependency matching asks for the clearance topic rather than
  one verb inflection. Final-state checks accept `forecast rather than booked revenue`, restored
  clearance wording and `contributing factor`, while forbidden-current checks cover `withdraw`,
  `withdrew` and revoked-state variants. Focused regressions seal these cases.
- Preserved discovery receipts: the first live complex-10 run passed every signal and semantic
  requirement but exposed the stale exact phrase `not booked revenue`, scoring 7/8 legacy slots.
  The first live complex-20 run scored 18/20 and 9/10 slots because its model correctly decomposed
  and retired the independent no-exposure finding while the old oracle fused it into the gate; it
  also exposed `restored`/`cleared` and `contributing`/`contributed` matcher brittleness. Neither
  receipt was overwritten or retroactively rescored.
- Final provider-free proof: complex-10 passes 10/10 exact actions and canonical effects, 8/8 slots
  and 13/13 semantic requirements in ten scripted calls. Complex-20 passes 20/20 exact actions and
  canonical effects, 10/10 slots and 13/13 requirements in twenty scripted calls. Both have zero
  topology, overlap, locality, dependency, repair and Search findings.
- Final live proof: `gpt-5.6-sol` at medium reasoning passes complex-10 10/10 exact signals, 8/8
  slots and 13/13 requirements in 11 physical calls and 96.009 seconds. One repair removed pronouns
  from the initial Orion incident Proposition; the resulting prose is reference-closed but
  repetitive. Complex-20 passes 20/20 exact signals, 10/10 slots and 13/13 requirements in exactly
  20 calls and 203.645 seconds, with zero repairs. Both live runs have zero transport retries,
  Search calls, stale final values, topology warnings, overlapping fact homes and locality failures.
- Digest boundary: each final live receipt has the same manifest and runtime-tree digests as its
  final scripted baseline. The full repository gate passes architecture/contracts, I0-I9, strict
  mypy, Ruff and all 260 tests.
- Claim boundary: these are two single-run, open-synthetic current-byte canaries. They establish
  bounded end-to-end live behavior for these biographies, not statistical repeatability, provider
  selection, deployment or production operation.
- Records: LRN-20260810-055 captures the composite-oracle/evaluator guardrail. No decision changed
  because the lifecycle and snapshot policies were already accepted; no TODO changed because no
  work was deferred, resumed or completed.
- Evidence:
  `artifacts/providers/northstar-complex-10-semantic-v3-policy-aligned-preflight-20260810-v3.json`,
  `artifacts/providers/northstar-complex-10-semantic-v3-policy-aligned-codex-cli-20260810-v2.json`,
  `artifacts/providers/northstar-complex-20-semantic-v3-policy-aligned-preflight-20260810-v6.json`
  and
  `artifacts/providers/northstar-complex-20-semantic-v3-policy-aligned-codex-cli-20260810-v2.json`.

### 2026-08-10 — Public-company forced-Retrieval qualification

- Corpus: froze ten coherent Cloudflare records: eight concise source-backed official company/SEC
  records and two clearly synthetic incomplete intake pointers. Sources retain authority,
  freshness, revision capability, timestamps, locators and content digests. The run uses real
  public company facts but not connector-fetched live bytes.
- Forced gaps: the Finance initial context contained old FY2026 guidance and a supersession pointer
  but none of the revised values. The product initial context contained only case `CF-2026-0713`;
  official Precursor Evidence was explicitly absent. Both model outcomes therefore required Search.
- Provider-free result: a contract-perfect provider searched once, replaced the obsolete guidance
  through Trusted Admission using the May 7 official Evidence, then searched once and produced a
  cited Precursor answer without changing Memory. A separate seven-need matrix observed exact,
  lexical, vector, Object, Source, actor, time, provenance, lifecycle and revision pathways, with 34
  vector candidates across two immutable local generations.
- Live result: `gpt-5.6-sol`/medium repeated the same two workflows in four physical calls and zero
  repairs. The first pair committed exactly one revised current guidance Proposition and removed the
  old one from current state. The second pair cited newly retrieved official Evidence and made zero
  company-Memory writes. Scripted and live receipts share fixture and runtime-tree digests.
- Failed discovery: the first preflight stopped before model work on a harness-only Object-result
  dereference error. The second passed both Semantic workflows but missed the revision pathway
  because `change`/`revisions` do not match the compiler's exact `changed`/`revision` hints. Failed
  receipts remain preserved; the final matrix used supported wording without weakening assertions.
- Proof: 32 focused tests pass. The full gate passes Ruff, strict mypy, architecture/contracts,
  I0-I9 and all 264 tests. A refreshed disposable 100k-Evidence/100k-Proposition assay used both GIN
  indexes, excluded an inaccessible exact distractor and returned two visible results while
  hydrating 140 characters; its 35.853 ms local observation is not an SLO.
- Weaknesses: the compiler remains inflection-sensitive; 24 hard-filtered vector program variants
  were explicitly unavailable because the pinned candidate backend cannot enforce those filters;
  the local deterministic embedding transport does not establish live embedding quality. The
  single-company frozen corpus does not establish connector freshness, repeatability, conflict
  resolution, provider selection, deployment or production operation.
- Records: LRN-20260810-056 captures the forced-gap qualification guardrail. No architectural
  decision changed. No TODO changed: live embedding composition remains explicitly deferred, and
  this evaluation did not resume or complete that activation work.
- Evidence: `docs/learnings/cloudflare-public-company-retrieval-live-qualification-20260810.md`,
  `scripts/run_public_company_retrieval_assay.py`, the Cloudflare fixture and the four preserved
  receipts under `artifacts/retrieval/`.

### 2026-08-10 — Cloudflare 30-signal full-Retrieval provider-free preflight

- Deferrals: the user explicitly kept live embedding-model quality/application activation in
  TODO-20260810-019 and live first-party connector/freshness qualification in TODO-20260810-021.
  The 30-signal work proceeded over frozen official-source Evidence and local deterministic
  embeddings without claiming either boundary.
- Workload: one chronological Cloudflare manifest contains twenty-five assimilation cases and five
  questions over eight official company/SEC records. Every evaluation-issued turn starts from one
  incomplete pointer, requests one natural-language Search and must ground its exact write or answer
  citation in the sealed gold Evidence. Three February guidance meanings are replaced by May
  revisions; the final oracle is twenty-two current Propositions and three predecessors.
- Honest forced gap: ordinary bootstrap already contained gold in fourteen cases. The assay now
  records raw bootstrap, retains the same canonical cutoffs and labels a pointer-only withholding
  view as evaluation-only. The pass therefore proves forced Search mechanics, not thirty natural
  production bootstrap misses.
- Runtime repairs: Search-issued current Propositions are now validator-recognized mutable
  authority, matching the runtime's accumulated issued context. Search context packing now reserves
  result budget for explicit exact Evidence and requires exact Propositions to survive. Regressions
  prove replacement of a Search-discovered target and exact Evidence survival against twenty
  competing Proposition candidates.
- Provider-free result: v21 passes all thirty signals in sixty scripted calls with thirty Searches,
  twenty-five `completed_with_writes` outcomes, five `answered` outcomes, exact final current-set
  equality and read-only question Memory. The post-signal matrix observes exact, lexical, vector,
  Object, Source, actor, time, provenance, lifecycle and revision; it reports 216 vector candidates,
  excludes the restricted record and retrieves the public control.
- Failure record: unversioned through v18 immutable receipts preserve false-gap, validator,
  reference-closure, query/selector, exposure-layer, access-probe, exact-budget and history-API
  failures. v19 completed runtime work but failed before writing JSON because the harness retained
  non-serializable effect values; v20 converts receipt values explicitly. v21 is the current-byte
  pass after making the future live lane repair-tolerant. The detailed report lists
  every stage and root cause.
- Proof: `make check` passes Ruff format/lint, strict mypy, architecture/contracts, I0-I9 and all 268
  tests. No live Semantic provider command ran in this work.
- Records: DEC-20260810-038 and LRN-20260810-057 through LRN-20260810-059 capture evaluation and
  runtime guardrails. No existing decision was superseded. Both explicit qualification TODOs remain
  deferred.
- Evidence: `docs/plans/fyralis-v1-cloudflare-30-signal-full-retrieval-plan.md`,
  `docs/learnings/cloudflare-30-signal-full-retrieval-preflight-20260810.md`, the manifest/harness,
  focused regressions and
  `artifacts/retrieval/cloudflare-30-signal-full-retrieval-preflight-20260810-v21.json`.

### 2026-08-11 — Cloudflare 30-signal live Semantic exploration

- Authorization and boundary: ran the frozen-source 30-signal assay with `gpt-5.6-sol` at medium
  reasoning under the ninety-call cap. Retrieval used current deterministic PostgreSQL pathways and
  local deterministic embeddings. Live embedding activation and live connector/freshness proof
  remained deferred as TODO-20260810-019 and TODO-20260810-021.
- Deterministic pairing: v25 passed 30/30 on the exact runtime/manifest digests used by the furthest
  live attempt. After the terminal wording false negative, the requirement was atomized from
  `rendered moot` to `moot`; current-byte scripted v26 again passes 30/30 with twenty-two exact
  current rows, three predecessors, all ten pathways, 216 vector candidates and both access checks.
- Exploratory live series: five immutable attempts consumed 113 provider calls and 867.269 recorded
  seconds. All provider attempts passed transport. Each attempt exposed an evaluator mismatch:
  accurate forecast qualification, composite officer-transition coverage, an eager same-document
  three-replacement batch, PACT word order and finally `became moot` versus `rendered moot`.
- Furthest result: v5 used 53 calls. All twenty-five assimilation signals crossed their per-signal
  semantic/admission checks with eighteen accepted writes, seven grounded `no_change` outcomes and
  one successful finalization retry. CF30-26 retrieved the correct Form 8-K/A and returned a
  factually correct cited answer, but failed literal fragment matching. Four question cases, the
  final-state/history oracle and the post-signal matrix did not execute, so the receipt remains
  `passed: false` and no formal live qualification is claimed.
- Evaluation repair: scripted outcomes remain byte- and topology-exact. Live outcomes are judged by
  sealed semantic slots, gold canonical basis, stale-current exclusions and read-only cited answer
  facts; composite same-document rows, same-document batches and already-covered `no_change` are
  permitted only under those checks. Old receipts are never retroactively rescored.
- Proof: the post-run provider-free v26 receipt passes. `make check` passes Ruff format/lint, strict
  mypy, architecture/contracts, I0-I9 and all 269 tests.
- Records: DEC-20260811-039 and LRN-20260811-060 capture the durable evaluation boundary. Both
  explicit qualification TODOs remain deferred. The detailed report is
  `docs/learnings/cloudflare-30-signal-full-retrieval-live-run-20260811.md`.

### 2026-08-11 — Phase 8 original answering-scenario closeout

- Audit correction: the I9 Atlas biography and four Phase 8 work packages were complete, but the
  original revision-3 test inventory had been summarized too broadly. Historical/why questions,
  conflicting perspectives, complete basis, private corroboration, hostile-source behavior,
  unauthorized citations and retrieval-gap cases lacked explicit end-to-end answering proofs.
- Scenario proof: eight focused provider-free regressions now cover current/historical/why answers,
  Legal-versus-Finance conflict, a two-Evidence complete basis, public answers with legal-only
  corroboration, question-mode rejection of a prompt-injection-induced Memory action, repair of an
  unissued Evidence citation, trusted empty/truncated coverage and retrieval failure before model
  execution. Every service scenario preserves Evidence, Object, Proposition and Memory-commit row
  counts.
- Runtime repair: the trusted renderer now states that no visible Evidence or Memory matched only
  when the frozen context is empty and the terminal answer has no canonical Evidence citation. It
  reports an observable coverage condition rather than making a semantic absence claim, and it
  cannot mask a Search-grounded cited answer.
- Proof: focused answering tests pass 10/10. Fresh `make check` passes Ruff format/lint, strict mypy,
  architecture/contracts, I0-I9 and all 277 tests. The regenerated I9 receipt still proves August 9
  -> pending qualification -> August 16 with three journals and zero canonical writes.
- Status: Phase 8 is complete provider-free against both I9 and the original scenario inventory.
  Real-model semantic quality, live embeddings, connectors, deployment and production operation
  remain outside Phase 8. No TODO changed and no new architectural decision was needed; the trusted
  absence wording directly applies DEC-20260810-037.
- Evidence: `tests/answering/test_phase8_answering_scenarios.py`,
  `docs/learnings/phase8-provider-free-answering-closeout-20260811.md` and
  `artifacts/i9-provider-free-20260810.json`.

### 2026-08-11 — Bounded Retrieval and fenced ownership hardening

- Identity correctness: Retrieval now resolves Object constraints into representative/member groups
  at the frozen registry cutoff. Canonical SQL, optional vector filters, lexicon compilation and
  hydration all find historical links through the current logical representative without rewriting
  immutable Evidence or Proposition rows. One- and multi-hop pre/post-merge regressions pass.
- Deterministic planning: algebra v2 preserves exact, structural and unsoftened lexical/vector
  programs before optional cap allocation. Integer RRF v2 ranks exact references first, then
  distinct-pathway breadth, then best per-path rank; repeated variants of one pathway cannot outvote
  several independent pathways.
- Bounded bootstrap: assimilation, reconciliation and answer bootstrap use access-first fixed
  programs and selected-ID closure hydration, default to ten primary candidates and batch Source
  hydration. A regression fails if live bootstrap calls `_load_state()`. The disposable
  100k-Evidence/100k-Proposition proof returned a 140-character closed bootstrap context, excluded
  the hidden distractor and used both full-text GIN indexes; its 26.141 ms observation is not an SLO.
- Ownership: Semantic runs now acquire a durable owner/generation fence in one short transaction and
  validate it before every journal mutation. The provider ambiguity rule remains unchanged:
  orphaned `model_inflight` work becomes retryable indeterminate and is never silently repeated.
  Assimilation claims one outbox event at a time; assimilation, reconciliation and routing use
  unique claim owners, and no session advisory lock spans external work.
- Proof: formatting/lint, strict mypy, architecture, public contracts, migration replay, the full
  repository suite and I0-I9 pass. No live provider call ran. This is provider-free local
  correctness/scale evidence, not live-model quality, provider selection, deployment or production
  operation.
- Records: DEC-20260811-040/041 and LRN-20260811-062/063 capture the durable decisions and lessons.
  No TODO changed because live embeddings, connectors and production qualification remain deferred.

### 2026-08-11 — Retrieval resilience and current-byte live repeat

- Scope: stress the current Retrieval composition without changing runtime bytes. The proof used
  local disposable PostgreSQL, the sealed Cloudflare 30-signal corpus, local deterministic
  embeddings and an explicitly authorized `gpt-5.6-sol`/medium live lane under a ninety-call cap.
- Repository proof: `make check` passed Ruff format/lint, strict mypy, architecture/contracts,
  I0-I9 and 282 tests. The complete 282-test suite passed twice more under
  `PYTHONHASHSEED=1` and `31337`, for 846 passing test executions and no observed order-dependent
  failure.
- Deterministic full workflow: a fresh 60-call scripted assay passed all thirty forced-Search
  cases, twenty-five writes, five cited read-only answers, twenty-two exact current rows, three
  predecessors, all twenty-two semantic slots, all ten Retrieval pathways, 216 vector candidates
  and both access controls.
- Scale diagnostic: the disposable 100k-Evidence/100k-Proposition run excluded the inaccessible
  higher-scoring distractor, returned bounded 140-character context and used both full-text GIN
  indexes. The observed 29.727 ms bootstrap and 17.021 ms Search are local diagnostics, not SLOs.
- Fresh live repeat: all thirty signals passed in 61 calls with exactly thirty Searches, one
  successful repair, zero transport/protocol/time-out errors, three superseded predecessors, five
  cited read-only answers and all ten pathways. All twenty-two final semantic slots were present in
  fifteen valid current Propositions. A separately owned current-byte receipt over the identical
  runtime/manifest/fixture digests also passed in 61 calls and formed thirteen current
  Propositions; semantic, citation, access and lifecycle outcomes were stable despite valid
  topology variance.
- Boundary: this is strong local and bounded two-run live evidence, not live embedding quality,
  connector freshness/recovery, statistical model qualification, multi-host chaos, deployment,
  production operation or an SLO. TODO-20260810-017, TODO-20260810-019 and TODO-20260810-021 remain
  deferred.
- Records: no new decision, TODO or reusable learning was needed. Existing DEC-20260811-039,
  LRN-20260810-055 and LRN-20260811-060 already define the live semantic-slot/topology boundary.
  Detailed evidence is in `docs/learnings/retrieval-resilience-qualification-20260811.md` and the
  fresh scripted/live receipts under `artifacts/retrieval/`.

### 2026-08-11 — Phase 9 provider-free qualification and I10

- Runtime composition: added `compose_runtime()` as the only non-test composition root for the
  implemented Evidence, Objects, Memory, Retrieval, Semantic Loop, assimilation, reconciliation and
  answering stack. Provider and optional candidate-backend selection remain explicit caller inputs;
  constructing the application performs no database or provider call.
- Evaluation system: added a deterministic seed-pinned eight-company, eighty-signal open/sealed
  biography corpus whose provider view excludes all expected effects and semantic gold. The scoring
  layer keeps exact governed effects separate from set-aware meaning slots, reports granularity,
  identity, Retrieval, counterevidence, correction, answer and access dimensions, routes calibrated
  near-matches to observation-specific blinded adjudication and attributes failures through Oracle
  Objects/Retrieval/Actions variants. Adjudication cannot override exact-effect, citation-basis,
  access or budget failures.
- Comparisons and accounting: implemented Raw Evidence RAG, rolling Object-summary and Proposition-
  memory context policies behind the same answer-model/access/character budgets. The evaluation-only
  model wrapper enforces a hard physical-call cap and records calls, characters, estimated tokens,
  latency and configured cost without selecting a provider.
- Robustness: the qualification matrix requires canonical, reversed-delivery, duplicate-delivery,
  delayed-revision, repeat-run, index-rebuild and worker-crash variants across Full System, three
  oracle ablations and three baselines. Executors receive one complete biography per variant so
  delivery and recovery transformations can be longitudinal. Focused regressions prove matrix
  completeness, replay-digest enforcement, access/budget closure, blinded fallback and component
  attribution.
- I10 proof: the 3,920-case exact-oracle control matrix passed, proving the evaluator/receipt
  machinery itself. A separate disposable PostgreSQL vertical used the authoritative composition,
  forced one real Search in assimilation, reconciliation and answering, crashed after the semantic
  correction commit, recovered by exact journal replay with no second provider call or duplicate
  Memory effect, released the corrected canonical Evidence citation and replayed a snapshot-pinned
  read-only question. Fresh `make check` passed Ruff format/lint, strict mypy, architecture,
  public contracts, I0-I10 and all 298 tests. The focused corpus/qualification suite also passed
  under `PYTHONHASHSEED=1` and `31337` with the same corpus digest.
- Boundary and records: no Codex CLI or other live model was selected or invoked. The oracle control
  matrix is not a live or full-system semantic-quality score. The digest-bound formal configuration
  has `live.enabled: false` and zero live call/cost allowance. I11 is explicitly deferred as
  TODO-20260811-022. DEC-20260811-042 records the composition/evaluation boundary; no reusable
  lesson was added because the snapshot-pinned question replay contract was already covered by the
  Phase 8 component suite.
- Evidence: `artifacts/i10-provider-free-20260811-*.json`, `scripts/run_i10.py`, the Phase 9 modules
  under `src/fyralis/evaluation/`, `tests/evaluation/test_phase9_*.py` and
  `tests/app/test_compose.py`.

### 2026-08-12 — Materialized CompanyYear long-horizon corpus

- Scope correction: the original eighty-signal Phase 9 corpus remains useful as a fast exhaustive
  evaluator smoke fixture, but it is not a long-horizon company workload. The CompanyYear lane now
  materializes two disjoint four-year worlds, Northstar Dynamics (open) and Northstar Meridian
  (evaluation-held), from frozen seeds.
- Scale and breadth: the corpus contains 103,998 runtime signals across 48 source channels backed by
  recognizable operational systems, 544 persistent entities and 400 active authors per company,
  eight access compartments, 96 cross-source causal arcs, 1,152 hidden semantic events, 128 replayed
  checkpoints and 384 questions. Each company contains 51,999 signals and spans 1,460 days.
- Messiness: each company includes 763 exact duplicate deliveries, 566 source-valid revisions, 381
  conflicting human perspectives, 1,783 delayed arrivals, 101 delays of at least 120 days and about
  25,000 restricted signals. Story records add accountable primary Evidence, delayed corroboration,
  rumors and six-stage corrections spread over at least 305 days.
- Runtime compatibility and custody: all sources map to real `SourceDescriptor` contracts, all
  signals normalize to real `EvidenceCandidate` contracts, and entities map to Object registration
  requests. Exact duplicates normalize to identical stable Evidence payloads and revisions never
  use immutable-event sources. Runtime-visible source/entity/signal files live under `runtime/`;
  hidden effects, facts, slots and checkpoints live under `oracle/` and never enter provider views.
- Proof: deterministic generation, two-seed separation, manifest floors, referential integrity,
  namespace isolation, every checkpoint replay, stale-fragment questions, byte-reproducible gzip,
  compressed/logical digests and tamper rejection pass. The frozen corpus digest is
  `4584ddf5b3a4fcd371d46b21da3e64ccdc8f947826016981651e65c0bc86f448`.
  Fresh `make check` passes formatting, lint, strict mypy, architecture, public contracts, I0-I10
  and all 308 tests.
- Boundary: no live model was selected or called. Corpus generation and oracle replay prove that the
  workload is large, reproducible, ingestible and evaluation-ready; they do not prove that the
  current system can understand it. Full live long-horizon execution remains I11 under
  TODO-20260811-022.
- Gate proof: after the concurrent batching owner refreshed its public-contract snapshot and fixed
  its batch regression, the complete I0-I10 chain passed and published immutable current-byte
  receipt `i10-provider-free-20260811-937b2e0445bc.json`. It binds runtime digest
  `937b2e0445bcee4c3f7b066f73a986abd4161e3b8f9d059cc4ad43146cca5e9f`, the CompanyYear corpus
  digest, zero live-model calls, all 128 replayed checkpoints and the 3,920-case control matrix.
- Records: DEC-20260812-043 records the separate smoke/CompanyYear lanes and oracle namespace;
  LRN-20260812-064 records why scenario breadth cannot substitute for workload depth.

### 2026-08-12 — Fixed-count initial assimilation batching

- Workflow boundary: initial ASSIMILATE routes now support `FixedCountBatchPolicy(N)`. The outbox
  claims the oldest ordered events only when its SQL-selected count meets the policy minimum, so
  N-minus-one stays pending without a model call. `drain=True` is the sole partial-flush path.
- Durable recovery: migration `workflow_assimilation/002_batches.sql` adds session-free per-tenant
  leases, batch receipts, immutable ordered members and retry attempts with frozen Retrieval
  snapshots. Membership and policy/configuration digests are committed before external work; all
  outbox members are acknowledged atomically only after the terminal batch receipt.
- Plural semantics: Retrieval accepts multiple trigger Evidence IDs under one snapshot and uses
  trigger-local Object programs rather than an impossible all-Object intersection. The Semantic
  Loop exposes plural handles, requires explicit trigger handles for plural `same_as`, writes one
  atomic order-independent Memory batch and records contributed/no-change/abstained accounting for
  every member.
- Configurable width: 16 actions, 64 total Evidence references and 8 basis references remain
  compatibility defaults in `SemanticExecutionConfig`, but are no longer hard Memory-schema
  ceilings. Trusted instructions declare them and runtime preflight enforces them after canonical
  admission. A provider-free regression commits 17 actions atomically.
- Compatibility and extension: application composition exposes `assimilation_batch_size` and a
  caller-supplied `AssimilationBatchPolicy`; size one retains the established singleton job path.
  Future policies replace only the claim decision, not outbox, Retrieval, admission, Memory or
  acknowledgement authority.
- Proof: N-minus-one waiting, one-call plural processing, explicit drain, durable telemetry,
  session-free tenant serialization, exact per-trigger accounting, plural `same_as`, migration
  replay and the 17-action configuration all pass. A separate batch-size-10 end-to-end regression
  proves nine arrivals cause zero semantic calls and the tenth produces one durable ordered batch,
  one plural-trigger semantic run, one atomic ten-Proposition Memory commit, ten accounting rows
  and ten published outbox events. A scale-shaped end-to-end regression then processes 200 signals
  as exactly ten batches of twenty, proving ten semantic runs, ten atomic twenty-Proposition Memory
  commits, 200 accounting rows and 200 published outbox events with no remainder. The full
  provider-free I0-I10 gate, Ruff, strict mypy, architecture and public contracts pass; the
  repository suite has 312 tests. No live model was selected or called.
- Boundary and records: this proves local provider-free batching mechanics, not live-model quality,
  production throughput or any future non-fixed policy. DEC-20260812-044 and -045 record the
  workflow and semantic-width decisions; LRN-20260812-065 records the exact-formation guardrail.
  No TODO changed because no work was explicitly deferred or resumed.

### 2026-08-12 — Provider-shaped CompanyYear source layer

- Scope correction: the 48 CompanyYear channels previously shared one generic
  `SyntheticRawEvent` schema. They emulated provider names, content domains, access and revision
  behavior, but did not exercise provider-native object topology.
- Raw-first design: `native_sources.py` now owns 48 immutable, versioned profiles and payload
  builders. Each profile declares its native object type, identity/content/author/timestamp paths,
  required paths, locator rule, schema fidelity and reference. The generator emits a raw provider
  record first and only then derives `EvidenceCandidate` through the registered adapter.
- Breadth and honesty: the full corpus contains 103,998 raw records and 47 distinct top-level shapes;
  ordinary and incident Slack channels intentionally share the Slack message callback envelope.
  Publicly documented shapes are marked `official_api`; proprietary or incomplete surfaces are
  marked `representative_export`. Each is a selected useful subset, not full vendor certification.
- Integrity: raw records are materialized beside normalized signals under `runtime/`, while oracles
  remain under `oracle/`. Raw payload hashes are self-validating and aggregate-digest bound. Every
  required native path and every raw-to-Evidence normalization is replayed; duplicates preserve the
  exact native payload, revisions preserve the native item identity, and all profiles remain free of
  oracle fields.
- Scale proof: both companies contain 51,999 native records and 51,999 signals. Independent
  validation passed with schema version 2, generator `massive-company-native-v2` and corpus digest
  `4a81fe68a12ee4dd31dd20c440c8a5817f625263d8ebaa7b168fecd98beb1e3c`.
- Full gate: fresh `make check` passed Ruff, strict mypy, architecture, public contracts, I0-I10 and
  all 313 tests. I10 receipt `i10-provider-free-20260811-7795d8bd455b.json` binds runtime digest
  `7795d8bd455ba9b51ee04168cd8b73d34e5d769e8498fb08e5764da0b441b566`, the new corpus digest,
  103,998/103,998 normalization parity, 128 checkpoint replays and zero live-model calls.
- Boundary and records: no live LLM test was run. This proves synthetic connector-shape and
  normalization mechanics, not model understanding, full vendor conformance, external API
  ingestion/freshness or production readiness. DEC-20260812-046 records the source-layer decision;
  LRN-20260812-066 records the guardrail. TODO-20260811-022 and Phase 10/I12 remain unchanged.

### 2026-08-12 — Live ten-by-twenty assimilation batching assay

- Authorization and shape: after explicit user authorization, the opt-in Codex CLI lane ran
  `gpt-5.6-sol` with medium reasoning over open synthetic data in disposable PostgreSQL. The assay
  formed exactly ten durable batches of twenty signals. Search remained enabled for two rounds and
  one full-finalization repair opportunity remained enabled; a global 40-call ceiling bounded the
  ten runs.
- Result: all ten batches completed and acknowledged. Every batch contained its expected ordered
  twenty members, returned `completed_with_writes`, accounted for twenty contributed triggers and
  committed twenty new Propositions. Final state was ten Memory commits, 200 current visible
  Propositions, 200 published outbox events, ten semantic runs and zero failed/retryable batches.
- Deliberation: the model finalized directly in three batches, searched once in two batches and
  searched twice in five batches. That produced 22 physical calls in total: ten successful
  finalizations and twelve Searches. All provider calls returned contract-valid responses; no
  repair, transport, protocol or timeout failure occurred.
- Accounting and evidence: deterministic estimates report 415,159 input tokens, 7,226 output
  tokens and 284,262 milliseconds of provider latency. Pricing was not configured, so the zero
  receipt cost field is not a monetary-cost claim. Receipt
  `artifacts/providers/live-batching-10x20-gpt-5.6-sol-20260812.json` passed with no strict
  violations; its SHA-256 is
  `d11831ed5d1ca533752624feb4b0eb3720ea26932de497073ba61ea19e1c9444`.
- Boundary and records: this proves one current-byte, open-synthetic live interaction shape and
  exercises live Search inside plural-trigger batches. It does not select or activate the provider,
  run the sealed CompanyYear qualification, prove production throughput or complete I11.
  LRN-20260812-067 records the cost-accounting guardrail. No decision or TODO changed.

### 2026-08-12 — Resumable provider-native CompanyYear executor

- Runtime path: `CompanyYearCorpusExecutor` streams the frozen native provider records in arrival
  order, normalizes through the registered source profiles, registers exact source descriptors and
  entity IDs/aliases, appends Evidence, binds visible mentions, drains fixed-count assimilation and
  reconciliation, and asks checkpoint questions through `QuestionAnsweringService`. It composes the
  same PostgreSQL runtime used by the rest of the system.
- Recovery and time: a digest-bound state file records the next ordinal, counters and runtime-only
  checkpoint observations. State advances atomically after drained chunks; deterministic Evidence,
  Object and question command/run IDs make a crash gap replay-safe. A corpus clock advances only to
  recorded provider arrivals and checkpoint boundaries, preserving system-time `as_of` reads.
- Oracle custody: runtime receives checkpoint metadata, access compartments and question text only.
  Expected facts, oracle operations and required/forbidden answer fragments are reopened only after
  runtime execution. The scorer reconstructs Memory at each checkpoint with canonical `as_of`
  reads and produces fact, stale-version, citation and answer-fragment results.
- Provider-free control: the included mechanical model forces one real Search, mirrors cited
  initial signals, uses exact equality for corroboration, replaces directly affected revision
  targets and answers from retrieved current Memory. It exists to prove wiring and explicitly makes
  no semantic-quality claim. The CLI has no live-provider option and records zero external calls.
- Proof: a real-corpus smoke processed two records and resumed through two more in a retained local
  state, with one real Retrieval Search per batch and no external calls. Focused PostgreSQL tests
  cover oracle stripping, resumability and an exact initial fact -> cited question -> provider
  revision -> reconciliation replacement -> cited question -> post-run oracle score path. That path
  exposed and fixed an empty fused-candidate `why_retrieved` reason for provider-ID questions.
- Full gate: fresh `make check` passed formatting, Ruff, strict mypy, architecture, public
  contracts, I0-I10 and all 318 tests. Immutable I10 receipt
  `artifacts/i10-provider-free-20260811-20a004c39cdb.json` binds runtime digest
  `20a004c39cdbca7ce0af596684dfb251d0320e4a63a8c6e1cb06bcc42db91dab`, the frozen CompanyYear
  corpus digest and zero live-model calls.
- Boundary and records: neither 51,999-record partition was run end to end and no live LLM test was
  run. Full CompanyYear execution is now mechanically possible, but its results, formal I11 and any
  production claim remain separate. DEC-20260812-047 records the execution boundary and
  LRN-20260812-068 records the Retrieval provenance guardrail. TODO-20260811-022 is unchanged.

### 2026-08-12 — Compact Search context and exact live batching cost audit

- Runtime change: complete canonical Search results still drive exposure, journaling and replay,
  while provider follow-ups first received cumulative semantic deltas under `compact-search-v1`;
  the resilience pass later advanced the safe projection to `compact-search-v2`.
  Records already issued by initial context or an earlier Search are omitted; handle closure and
  mutable current Propositions are validated over the accumulated view. Search result and character
  budgets are configurable execution policy, and trusted guidance limits Search to unresolved needs
  that actually block finalization. Search and the full-finalization repair attempt remain enabled.
- Accounting and audit: `CodexCliProvider` exposes its exact rendered prompt, the evaluation adapter
  records both semantic-request and rendered-prompt characters per call, and the live receipt now
  persists all Proposition meanings/Object/basis bindings, all commit actions, lifecycle counts and
  conservative Search-utility traces. A deterministic ten-by-twenty execution proved this exact
  receipt path before live authorization.
- Live result: the authorized `gpt-5.6-sol`/medium rerun completed ten batches and 200 signals in
  twelve physical calls: ten finalizations, two Searches and zero repairs. Nine batches finalized
  directly; batch seven used both Search rounds. All 200 actions were one-to-one `remember` edits,
  all 200 Propositions used the expected single Project and single basis signal, all meanings were
  exactly `Project Bxx-Sxx currently has deployment status active.`, all remained current, and no
  supersession or retirement existed.
- Cost comparison: serialized semantic-request characters fell from 1,660,597 to 393,250
  (-76.32%), Searches from twelve to two (-83.33%) and physical calls from twenty-two to twelve
  (-45.45%). The new exact rendered prompts totaled 584,442 characters and 146,117 summed per-call
  token estimates. The earlier receipt did not measure rendered prompts, so no exact old/new
  provider-token comparison is claimed. Pricing remains unconfigured and the zero cost field is not
  a dollar-cost claim.
- Proof: Ruff, strict mypy, architecture, public contracts, I0-I10 and the full repository test suite
  pass. Live receipt
  `artifacts/providers/live-batching-10x20-gpt-5.6-sol-compact-v1-20260812.json` passed with no
  strict or semantic-audit violations; SHA-256
  `867d92d93ed994b513c9029f06b2bd6f83cedd8bb9d73e98dd9fedfa278e8888`.
- Boundary and records: this remains one bounded open-synthetic live interaction, not provider
  selection, production activation/throughput or formal I11. DEC-20260812-048 and LRN-20260812-069
  record the durable decision/lesson. No TODO changed because no deferred item was resumed or
  completed.

### 2026-08-12 — Provider-native long-document CompanyYear extension

- Scope: the corpus generator now adds 48 unique long documents to each company, evenly distributed
  over the four-year timeline. Each company receives 24 Notion pages and 24 Google Docs across
  detailed project plans, customer case studies, meeting transcripts, incident postmortems,
  technical designs, operating reviews, research memos and operating playbooks.
- Depth and continuity: every document binds one persistent author plus project, product, customer
  and vendor identities. Documents carry decisions, risks, actions, dependencies, competing source
  interpretations and review dates; some are access restricted or arrive late. The shortest
  document is 13,618 characters for Northstar Dynamics and 13,627 for Northstar Meridian. Total
  long-document content is 672,231 and 672,200 characters respectively.
- Native topology: Notion records now combine page metadata with API-shaped block children. Google
  records combine a Docs `Document.body.content` structural-element tree with Drive ownership,
  permissions and timestamps. Versioned content-encoding profiles reconstruct exact Evidence text
  from those nested fields; the compound shapes are explicitly representative exports rather than
  single-response provider certification.
- Materialization: the deterministic `massive-company-native-v3` corpus contains 104,094 native
  records normalized one-for-one into 104,094 arrival-ordered signals. Each company contains 52,047
  signals and exactly 48 long documents. Validation passes with corpus digest
  `e343223f4d6ad0c204af702416bdb329f2cc5ac7118228e0fbf8c67f8fa7a14b`.
- Proof: focused tests enforce count, 24/24 provider balance, eight genres, unique identities, the
  4,000-character minimum, provider-native nested shape, exact normalization, deterministic
  regeneration and oracle isolation. A fresh `make check` passes formatting, Ruff, strict mypy,
  architecture, public contracts, I0-I10 and all 321 tests. Immutable I10 receipt
  `artifacts/i10-provider-free-20260811-13521541e2ba.json` binds runtime digest
  `13521541e2baacb733c6cb4286a9baf6db52950b0166164ef544b318c78e6659`, the frozen corpus digest,
  104,094/104,094 normalization parity, 128 checkpoint replays and zero live-model calls.
- Boundary and records: no live LLM call was made and neither full company was executed. This work
  changes only the evaluation corpus lane; it does not claim the separate concurrent runtime
  long-document session is complete or that retrieval/model comprehension over these documents has
  passed. DEC-20260812-049 and LRN-20260812-070 record the durable design and guardrail. The Phase 9
  plan was updated; `todo.md` is unchanged because I11 remains explicitly deferred.

### 2026-08-12 — Provider-free large-document knowledge-base foundation

- Isolation: implementation ran on `codex/large-document-support` in the clean
  `fyralisv1-large-documents` worktree. The unrelated dirty `master` checkout was not used for
  implementation or proof.
- Custody and identity: complete document observations normalize deterministically into bounded,
  heading-aware sections. Evidence owns immutable revisions, ordered manifests, active heads,
  transition history, idempotent receipts, independent entitlement transitions and one aggregate
  route. Unchanged and moved sections reuse Evidence; changed and added sections create only the
  required new Evidence. Nine injected statement-boundary failures preserve previous-or-new atomic
  visibility.
- Access and reads: document ACLs are a disjunctive principal/group overlay independent of the
  existing conjunctive arrival `AccessLabel`. Evidence reads, Memory basis closure, every canonical
  Retrieval Evidence lane and final answer revalidation apply active-manifest and entitlement
  versions. Tightening access hides section Evidence and basis-dependent Propositions immediately;
  a changed entitlement version invalidates an in-flight Retrieval snapshot.
- Retrieval and release: title, heading and section content have indexed lexical paths. Hydrated
  context and released citations carry canonical document title, revision, section key/ordinal/kind,
  heading path and locator. The model still emits only an issued Evidence handle, and Answering
  remains read-only.
- Connector and workflow: a provider-neutral paged connector runtime persists attempts, gaps and
  cursors outside canonical Evidence. The cursor advances only after durable Evidence receipts; a
  post-commit/pre-checkpoint fault replays idempotently. One document-route coordinator releases
  only added/changed section Evidence into the established assimilation outbox; unchanged and
  removed members create no singleton assimilation work.
- Scale and proof: deterministic normalization processes a 500,000-word logical document without
  truncation and enforces the 8,000-character/10,000-section guards. In the isolated feature
  worktree, migration replay, Ruff, strict mypy, architecture, the reviewed public-contract
  snapshot, I0-I10 and all 344 then-current repository tests passed. Current-byte feature receipt
  `artifacts/i10-provider-free-20260811-f92010e16b2a.json` binds runtime digest
  `f92010e16b2ac8e90f85d208a18d525fbf68655f69bd8f43c1187c14640ca0c9` and records zero
  live-model calls.
- Boundary: this is provider-free local PostgreSQL proof. It does not qualify Google or Notion,
  establish live-model document quality, implement document-affine removed/change-set semantic
  lineage or structural neighbor expansion, prove 100,000-active-section database performance,
  activate production sync or measure production revocation latency. The exact matrix is
  `docs/plans/fyralis-v1-large-document-proof-matrix.md`.
- Records: DEC-20260812-050 through -052 record section custody, entitlement and checkpoint/routing
  choices. LRN-20260812-071 records the mutable-membership guardrail. TODO-20260809-010 is resumed
  only for the provider-neutral/synthetic document slice; TODO-20260810-021 remains deferred.

### 2026-08-12 — Long-document Retrieval budget repair

- Failure localized: lexical Evidence selection used `section content match OR document title
  match`, but ordered only by content rank. Mentioning a document title admitted every section and
  gave all title-only sections the same zero content rank, allowing arbitrary sections to consume
  nearly the full 20,000-character context budget.
- Candidate repair: the indexed SQL path now ranks direct heading/content matches separately. A
  title match returns one ordinal-one representative only when no direct section content matches in
  that active document. Direct matches are ranked and capped to three per document before the
  global candidate limit, preventing one large document from crowding out another.
- Context repair: answer-mode assembly independently caps optional document Evidence at three
  sections and 12,000 content characters per source/document/revision. Mandatory Proposition basis,
  trigger and issued exact-Evidence closure bypass the optional diversity cap. Coverage distinguishes
  title navigation and the per-document cap from generic global-budget omissions.
- Focused proof: eight document Retrieval cases cover title-only navigation, suppression when two
  real sections match, multi-document fairness, character limiting, exact-reference bypass, active
  revision/ACL behavior and a 120-section section-87 query. The late-section query now retrieves
  only section 87, consumes fewer than 8,000 context characters and reports no truncation.
- Aggregate proof: Retrieval, Answering and Semantic Loop compatibility passed, then `make check`
  passed formatting, Ruff, strict mypy over 96 source files, architecture, public contracts, I0-I10
  and all 350 tests.
- Live rerun: the first regenerated fixture attempt failed closed before any model call because its
  measured normalized content missed the 400,000-character floor. After increasing only neutral
  filler, the authorized `gpt-5.6-sol`/medium rerun used exactly three calls with zero Search,
  repair or retry. The deep, synthesis and revision/ACL contexts fell from the earlier
  17,057/6,925/17,010 characters to 4,595/9,193/4,584 characters. All three answers and exact
  citations passed with no coverage omission/truncation and no canonical writes; stale `AMBER-7`
  and unauthorized `CRIMSON-4` remained absent from model-visible context.
- Live receipt: `artifacts/providers/live-long-documents-budget-fix-3x-gpt-5.6-sol-20260812.json`
  binds feature commit `ee2f22ca79fadb7a1b1aea1fb74edf7dcc0ebd09`, runtime digest
  `f7b96ca5d35f4adf8dde6ddc6370474adf467fc352ee2496638c1a9568da2bed` and receipt SHA-256
  `aefe35b831dd9864275839863f72f822f3c703148343797410bb860818d21672`. The disposable database
  was destroyed and a residue check returned zero.
- Boundary and records: this does not implement a compact heading-index landing record,
  parent/neighbor expansion or broad model/connector qualification. DEC-20260812-054 records the
  bounded policy and LRN-20260812-073 records the reusable guardrail. No TODO status changed because
  the broader structural-topology work remains explicitly deferred.

### 2026-08-12 — Three-case live long-document answering canary

- Authorization and cap: the user explicitly authorized three real LLM end-to-end tests. The run
  used `gpt-5.6-sol` at medium reasoning with exactly three physical calls, one finalization per
  scenario, zero Search rounds, no repair or retry allowance and only open synthetic content.
- Deep fact: a 406,907-character, 120-section Orion handbook returned `MINT-EMBER-731` from section
  87 and released the exact canonical title, revision, heading, ordinal, locator and Evidence ID.
- Cross-section synthesis: a 440,845-character, 130-section Helios dossier returned the $18.4
  million authorization and 17 November 2027 cutover date, citing the two distinct source sections
  34 and 109.
- Revision and access: the public Aegis manual advanced from `r1` to `r2` by reusing 119 sections
  and changing one. Retrieval and the model saw only the current `VIOLET-9` section. The stale
  `AMBER-7` value and a current but unauthorized `CRIMSON-4` decoy from a separate 406,888-character
  document never entered visible context. The answer cited only public `r2` section 62.
- Read and cleanup guarantees: all three questions left canonical Evidence and Memory counts
  unchanged. The disposable PostgreSQL database was destroyed and a residue check returned zero.
- Receipt: `artifacts/providers/live-long-documents-3x-gpt-5.6-sol-20260812.json` passed with runtime
  tree digest `22e6f1b8a38a39e6714946a5d9269a66bbd14a395877b5e5d6e6f09c9950bbf2` and receipt SHA-256
  `6b962a236ac4840c30524be0fa26f7314be787605b5bc0c6537a7a5934e98713`.
- Boundary and records: this proves three current-byte open-synthetic interactions, not broad model
  qualification, live Google/Notion behavior, structural-neighbor retrieval, production scale or
  deployment. The large-document proof matrix gained LD-R014. No architectural decision, reusable
  lesson or deferred-work status changed, so `decisions.md`, `learnings.md` and `todo.md` did not
  need edits.

### 2026-08-12 — Durable CompanyYear execution state and diagnostic bundles

- Saved state: every CompanyYear execution now keeps PostgreSQL as the authoritative queryable
  state, emits an atomic custom-format database snapshot for local run databases and exports every
  tenant-owned runtime row into a content-digested gzip JSONL archive. The run manifest binds those
  artifacts to corpus, runtime, configuration, database and execution identity and points to the
  cursor, receipts, event journal, analysis and question-receipt directories.
- Causal diagnostics: the append-only journal records provider/profile/native payload and
  normalized-signal digests, sizes, source/revision/access/entity dimensions, Evidence disposition
  and route, exact binding outcomes, per-stage timing and process resource samples. After each
  worker drain it joins every signal to its workflow attempts, frozen Retrieval snapshot, Search
  requests/result receipts, exact structured model responses, Memory commits/actions and linked
  Proposition lifecycle. Prompt/context bodies and private reasoning remain excluded.
- Failure and resume: the executor atomically persists its latest safe cursor on exceptions. The
  CLI retains the database, attempts both tenant export and local database snapshot, writes an
  immutable failure receipt with stage/type/message/traceback and preservation errors, refreshes a
  derived diagnostic report and leaves the same digest-bound run bundle resumable.
- User questions: `scripts/query_companyyear_state.py` and `make companyyear-query` compose the
  provider-free control model over the retained database, run real canonical Retrieval and
  Answering, release Evidence citations, save an immutable question receipt and compare canonical
  table counts before and after. Question runs may add their accepted operational journal records,
  but they cannot mutate canonical Evidence, Object or Memory state.
- Proof and boundary: focused PostgreSQL tests cover initial formation, revision/reconciliation,
  checkpoint questions, complete per-signal runtime traces, tenant export, restorable database
  dump, retrieval-backed saved-state questions and zero canonical writes. A current-byte CLI smoke
  processed one real CompanyYear record, resumed through the second, preserved 7,821 tenant rows
  after the first invocation and answered a source-specific question with one canonical citation;
  an intentionally absent database produced the expected immutable startup-failure receipt. The
  disposable proof databases were then dropped; their temporary dumps remained recoverable.
  Formatting, Ruff, strict mypy, architecture, contracts and I0-I10 pass, followed by all 357
  repository tests. No live LLM call was made, neither 52,047-record company was executed and no
  semantic-quality, scale or production claim follows. DEC-20260812-053 and LRN-20260812-072 record
  the durable boundary; `todo.md` is unchanged because I11 remains deferred.

### 2026-08-12 — Full open CompanyYear real-model execution started

- Authorization and frozen workload: the user explicitly authorized the full open CompanyYear
  execution with a real LLM. The run binds the 52,047-signal open partition, 50,675 distinct source
  items, 575 predecessor revisions, 64 checkpoints and 192 checkpoint questions to
  `gpt-5.6-sol` at medium reasoning, fixed batches of twenty and a hard 12,000-physical-call cap.
- Exact-byte preflight: a separate twenty-signal run used one successful physical call and produced
  twenty canonical Propositions, twenty admission Evidence links and one atomic Memory commit with
  zero assimilation or reconciliation failures. The model did not request Search for this
  self-contained first batch; Retrieval remains available to semantic investigation and is
  mandatory in checkpoint Question Answering.
- Durable launch: the full run is attached to detached screen session
  `fyralis_companyyear_52k_20260812`. Its run bundle is
  `artifacts/evaluation/companyyear-executions/open-live-full-20260812/`; PostgreSQL, the atomic
  cursor, append-only causal events and the fsync-backed model-call ledger are updated while the run
  advances. Terminal semantic failures remain fail-closed for canonical Memory, are counted and
  retained, and do not prevent later independent batches from being evaluated.
- Initial observed progress: ordinal 61 is durably checkpointed after sixty native records, three
  assimilation workflows and four successful physical calls. The first batch exercised one
  permitted finalization repair; the next two finalized in one call each. No provider-call,
  assimilation or reconciliation failure has occurred at this checkpoint. The observed cadence
  projects roughly 32-36 hours, so this entry records an in-progress execution, not a completed
  score or I11 qualification claim.
- Records: TODO-20260811-022 is resumed, and DEC-20260812-055 records the live evaluation
  continuation and accounting boundary. No reusable lesson is claimed before the completed run is
  analyzed.

### 2026-08-12 — CompanyYear v1 failure preserved and clean v2 restarted

- Observed failure: active monitoring stopped after the original detached launch. That process
  later reached the safe cursor at ordinal 261 and failed at 07:27 UTC with
  `assimilation terminated without an outcome`. Nineteen successful physical calls, 260 native
  records, the retained PostgreSQL database, 16,410 exported tenant rows, its dump, failure receipt
  and causal journal remain preserved under
  `artifacts/evaluation/companyyear-executions/open-live-full-20260812/`.
- Root cause: the thirteenth assimilation batch encountered the normal nonterminal
  `bootstrap_unavailable` retry state before any model call. The workflow correctly stored a
  retryable batch with no Semantic outcome, but the CompanyYear drain incorrectly required an
  outcome before inspecting status and raised. This was an evaluation-driver defect, not an LLM or
  canonical-admission failure.
- Repair and proof: the driver now accepts `running`/`retryable` results without a terminal outcome,
  still requires an outcome for `complete`, and still counts or aborts terminal failure according to
  the frozen evaluation policy. A PostgreSQL regression injects the first bootstrap failure, proves
  a safe cursor, resumes after clock advancement and completes assimilation plus revision
  reconciliation with zero false terminal failures. Formatting, Ruff, strict mypy and all eight
  focused CompanyYear/bundle/model-accounting tests pass.
- Proof-preserving restart: changing driver bytes changes the runtime digest, so the old execution
  was not silently resumed. A fresh database and execution bundle were started as
  `open-live-full-v2-20260812`. Its first durable checkpoint reached ordinal 21 with zero failures;
  the next batch made a real model-proposed Search call. Completion and I11 qualification remain
  unclaimed.

### 2026-08-12 — CompanyYear v2 exact-membership recovery repaired and clean v3 launched

- Observed failure: v2 stopped at ordinal 221 after 220 durably processed signals and seventeen
  successful physical model calls. A partial eighteen-member batch had settled retryably after a
  `memory_conflict`; when two fresh events arrived, the generic outbox claim selected the eighteen
  old members plus the two fresh events. Durable batch membership correctly rejected that mixed
  claim with `AssimilationEventConflict`. The provider ledger showed no transport failure; the
  preserved v2 failure is a workflow recovery defect.
- Corrected invariant: while any durable batch still has an unpublished member, that batch owns
  formation priority for the tenant. The coordinator reads its immutable ordered membership and
  uses an all-or-none exact-ID outbox claim. Only when no recoverable durable membership exists may
  a policy form a new batch from the generic pending queue. This covers running/retryable attempts
  and terminal-before-ack crash recovery without holding a database session across model work.
- Proof: PostgreSQL regressions cover exact claim/lease expiry, a retryable partial batch with fresh
  events present and a terminal partial batch whose acknowledgement crashed before new arrivals.
  They prove that old and fresh membership never mix, the original attempt generation is recovered,
  fresh events form a separate batch and terminal replay makes no duplicate provider call. The full
  gate passes formatting, Ruff, strict mypy, architecture, contracts, I0-I10 and all 361 tests.
- Proof-preserving restart and monitoring: v2 remains unchanged under
  `artifacts/evaluation/companyyear-executions/open-live-full-v2-20260812/`. V3 started from a clean
  database under `open-live-full-v3-20260812` with runtime digest
  `8ad47951d26299b1f39962fc3011d99a9ad2a98f98ad0e110a88064e9278cffb`. A recurring heartbeat is
  attached to the current task to inspect progress, preserve any next failure and apply the same
  regression-first, digest-separated recovery discipline. Completion and I11 qualification remain
  unclaimed.

### 2026-08-12 — CompanyYear v3 long-document bootstrap budget repaired and clean v4 launched

- Monitored evidence: v3 crossed both previous process-failure boundaries and reached a safe cursor
  at ordinal 361. It preserved 31 successful physical calls, six Search responses, 20,264 portable
  tenant rows and a PostgreSQL dump. One model finalization separately exhausted its permitted
  repair; that fail-closed model-quality observation is retained but is not a system repair target.
- System failure: an eighteen-member batch containing a 13,840-character document section could not
  fit its mandatory Evidence and Object closure inside the implicit 20,000-character Retrieval
  bootstrap budget. Both attempts deterministically raised `RetrievalBudgetExceeded`; assimilation
  collapsed that policy violation into retryable `bootstrap_unavailable`, wasted the second attempt
  and left the eighteen signals with no semantic coverage.
- Corrected contract: `SemanticExecutionConfig.bootstrap_max_characters` now explicitly controls
  initial context in assimilation, reconciliation and Question Answering. CompanyYear freezes
  40,000 characters in its execution configuration, above the measured open-corpus maximum batch
  content (20,666 characters) plus canonical Object/Evidence closure. Search retains its separate
  20,000-character delta budget. A mandatory set that still exceeds the configured ceiling is
  terminally classified as `mandatory_trigger_set_too_large` on its first attempt.
- Proof: PostgreSQL tests process more than 20,000 visible Evidence characters with a batch peer
  under the raised budget and prove that a truly oversized mandatory trigger makes zero provider
  calls, records one attempt and is acknowledged terminally without retry. Configuration-threading,
  durable recovery and CompanyYear tests pass; the full gate passes formatting, Ruff, strict mypy,
  architecture, contracts, I0-I10 and all 364 tests.
- Preservation and restart: v3 is frozen under
  `artifacts/evaluation/companyyear-executions/open-live-full-v3-20260812/` with failure receipt
  `failure-43bfd011145f.json`. V4 started from a clean database with runtime digest
  `581aa76876005c2ad5063b481a0b9fda0743a19233ca2288b9b0490aac92b69b`, configuration digest
  `27adaef612a5ffa5d61cb2425b624fce83191eb3995ebd7a57929c34e3421de5` and the recurring monitor
  retargeted to its bundle. Completion and I11 qualification remain unclaimed.

### 2026-08-12 — Whole-core resilience and adversarial integration repair

- Scope: audited and repaired the current Evidence, Object, Memory, Retrieval, Semantic Loop,
  Workflow and Answering bytes on `codex/whole-codebase-resilience-audit`. The pass deliberately
  stopped CompanyYear corpus work: it made no provider call, did not regenerate frozen corpus data,
  did not inspect or mutate live execution state and makes no new I11 claim.
- Evidence and migrations: document revision replay now binds the complete immutable request,
  document revision order is non-null/unique, ACL observations enforce monotonic source time and
  target-bound request identity, and access-current reads remain authoritative. Forward migrations
  reconstruct only unambiguous legacy revision/version provenance, preserve already-correct
  same-clock Object/Memory rows and fail closed on genuinely ambiguous history.
- Memory and reconciliation: public Memory reads are one set-based access-filtered query with
  explicit optional keyset paging; exact target visibility is also set-based. Principal workflow
  coverage is opaque, access-filtered and bounded without partial identifier enumeration. Source
  revision admission waits behind unsettled old-head assimilation, releases after terminal failure
  while retaining incomplete coverage, and reselects the complete impact set before snapshot freeze.
- Retrieval and Semantic Loop: bare business dates no longer become Evidence-time constraints,
  ambiguous role words require explicit temporal phrases, cross-need fusion/history expansion
  preserves candidate fairness and neutral Evidence candidates remain visible to the model.
  Search progress now includes material coverage state, transient typed Retrieval failures retry,
  invariant/handle failures propagate, canonical grounding owns pronoun decisions and provider-safe
  projection escapes reserved citation syntax. Compatibility identities advanced to
  `deterministic-query-v2`, `integer-rrf-v3` and `compact-search-v2`.
- Answer release: the terminal receipt retains trusted Search matches, omissions, unavailable
  pathways and truncation. Release merges those limitations with initial Retrieval coverage,
  suppresses false absence after Search-only matches and rechecks every canonical citation under
  current access. Visible unsettled assimilation/reconciliation state participates in both answer
  qualification and final release drift checks without exposing hidden work.
- Proof: the final non-CompanyYear provider-free core matrix passed 361 tests and the separate
  generic evaluation/provider set passed 47. Strict mypy passed all 97 source files; Ruff, import
  architecture, architecture boundaries and the regenerated self-contained public contract snapshot
  passed. Focused regressions cover same-clock migration upgrades, 1,005-row Memory access/paging,
  cross-need starvation/history, coverage-only Search progress, Search-only answer limitations,
  hidden coverage noninterference and zero/partial/failed old-head assimilation interleavings.
- Boundary and records: this is provider-free local correctness and resilience evidence. It is not
  live-model quality, external-source qualification, deployment or production proof. Decisions
  DEC-20260812-059 through DEC-20260812-061 and lessons LRN-20260812-077 through
  LRN-20260812-078 record the durable rules. No TODO status changed because the user did not defer,
  resume or complete an existing deferred capability in this pass.

### 2026-08-12 — Reviewer-driven sparse Memory and authority repair

- Preserved evidence: the v4 CompanyYear execution remains byte-for-byte development evidence at
  ordinal 3,263; no execution process is running and no receipt was edited to disguise the
  controlled stop. The old phase9 long-horizon v1 corpus remains attached to that run. Generator v4
  produced a separate phase9 v2 corpus with 104,094 provider-shaped records and corrected r2
  author/entity/provider coherence.
- Identity: CompanyYear uses existing Object source references just in time for native authors, and
  same-name aliases can no longer decide the binding. Retrieval carries each visible Evidence's
  existing resolved Object set through trusted exposure. Admission authorizes a generated Person
  only from the citations in that action; unrelated visible Persons are rejected with opaque-handle
  repair guidance. No actor table, source-label table, second identity model or new canonical
  primitive was added.
- Semantic authority and compression: assimilation cannot replace or retire Search-discovered
  Memory; reconciliation can mutate only current direct-impact targets. Independent `same_as`
  remains corroboration. Exact issued-current duplicates receive one deterministic challenge.
  Prompt v7 defines Evidence as exhaustive and Memory as a sparse durable semantic cache, permits
  partial contribution in plural batches and requires explicit time anchors for transient claims.
- Retrieval and documents: optional candidate allocation is Proposition-first per need with
  Evidence fallback and typed lane receipts; mandatory/exact and complete visible basis closure stay
  outside that competition. TIME programs cover Evidence and basis-joined Propositions. Selected
  document content sections expand to previous/next active-revision neighbors only within the
  frozen ACL/catalog/entitlement and existing result, character and per-document budgets. The 100k
  scale proof now includes 100,000 active document sections.
- Measurement: CompanyYear diagnostics segment signal roles, content volume, native author outcomes,
  binding resolution and Memory edit/link topology. Exact provider-prompt component sizes persist in
  the model-call ledger and aggregate report. Synthesis pressure is read-only. A deterministic
  four-lane ablation receipt compares Proposition-first, Evidence-only, rolling-summary and
  Proposition-memory policies with zero model calls under one access/context budget.
- Proof: Ruff, strict mypy over 100 source files, architecture, regenerated public contracts,
  current-byte I0-I10, the refreshed checked-in v2 corpus and all 463 repository tests pass. The
  first full-suite attempt observed one unrelated PostgreSQL session in the lease-session assertion;
  that exact test passed immediately in isolation, and the complete clean rerun then passed, so no
  lease code or assertion was weakened. This is
  provider-free repair evidence. It is not post-repair live-model quality, a full 48-document
  semantic qualification, deployment or production proof. Decisions DEC-20260812-062 through
  DEC-20260812-064, TODO-20260812-023 through TODO-20260812-025 and lessons LRN-20260812-079 through
  LRN-20260812-081 record the durable boundaries.

### 2026-08-13 — Post-CompanyYear semantic stabilization completed provider-free

- Root failure repaired narrowly: exact grounding no longer treats `he`, `she`, `they`, `it` and
  their closed-class object/possessive forms as separate Object candidates when the same sentence
  already contains an earlier exact grounded Object. Pronoun-only references and `former`/`latter`
  still reject as unresolved; unknown/ambiguous names and action-local Person citation authority are
  unchanged. The exact v6 six-action response now admits as six actions with basis counts
  `1,1,1,1,4,2`, preserving both multi-Evidence syntheses.
- Evaluation containment: durable attempt receipts now yield topology-only repair observations and
  trailing batch observations for routine retention, character compression, basis shape, action
  counts, prompt size and optional hidden durable-fact recall. The CompanyYear runner stops normally
  on repair topology drift, two consecutive failed quality windows or a rendered prompt above
  60,000 characters. Prompt preflight makes no physical call and settles/acknowledges the claimed
  workflow before partial closeout.
- Prompt boundary: the full trusted request remains journaled and digest-bound. Only the provider
  transport projection is compacted. Handles are opaque tokens, trigger Evidence bodies remain
  complete, receipt-only metadata and empty optional fields are omitted, and Search deltas are
  frozen at eight results/8,000 characters. Read-only replay against five retained v6 initial
  snapshots measured a representative median below 40,000 and maximum below 60,000; replay of all
  five saved assimilation Search requests also remained below 60,000.
- Proof: formatting/Ruff, strict mypy, architecture, regenerated public contract snapshot, all 479
  provider-free tests and I0-I10 pass. No real model was called, v4/v6 artifacts were not modified,
  and no new canonical primitive, table, migration, retrieval architecture or automatic synthesis
  rule was added.
- Next: implement the separate noncanonical Investigation Frontier plan, prove its provider-free
  authority and answerability matrix, then request explicit authorization for a fresh
  digest-separated open canary capped at exactly 1,000 signals.

### 2026-08-13 — Noncanonical Investigation Frontier completed provider-free

- Architecture: added one bounded PostgreSQL store under `semantic_runs`, with an investigation row
  and its opening Evidence seeds. Questions are noncanonical execution state: they are never
  Evidence, Proposition basis, Search candidates, lifecycle targets or factual answers. Exact
  question/access deduplication and access union reuse existing Evidence authority.
- Runtime: assimilation activates at most three open questions from only the current frozen trigger
  batch, using resolved-Object overlap and lexical overlap. The provider receives run-local opaque
  handles and must decide every activation exactly once as `keep_open`, `resolved` or `rejected`.
  It may open at most two new questions, and canonical learning still goes through the unchanged
  Evidence-cited Memory path. Question and reconciliation modes cannot create frontier state. The
  final activation cap is applied only after ranking the complete bounded open backlog, so older
  lexical-only candidates cannot hide a higher-priority Object-plus-lexical match.
- Recovery and bounds: activation context is frozen in the existing semantic-run journal. Memory
  applies first, frontier effects apply in one idempotent transaction and the terminal receipt is
  written last. A crash after Memory commit replays the saved response without another provider
  call or duplicate write. Exact effect digests reject changed decision replays. Lazy expiry is
  itself replayable across the pre-journal crash window; backlog, creation, activation, seed and
  inactivity limits are explicit.
- Evaluation: CompanyYear portable export and database dumps automatically include both tables.
  Runtime traces and analysis report opening, deduplication, activation lanes, keep/resolve/reject/
  expiry, backlog, Evidence contribution, Search and Memory actions, multi-Evidence synthesis,
  routine topology and resolution distance. Prompt telemetry separately attributes activated-
  investigation characters.
- Proof: 496 repository tests, strict mypy over 103 source files, Ruff, architecture, regenerated
  public contracts, I0-I10 and the 104,094-signal checked-in corpus validation pass. Focused
  provider-free scenarios cover routine no-op, question pressure, private/public separation,
  arbitrary Project/Organization/Person scope, deterministic reversed-input activation,
  search-then-keep, contradiction/rejection, multi-Evidence resolution, non-assimilation refusal,
  backlog/expiry and crash recovery. No real model was selected or called.
- Boundary: this proves current-byte system mechanics and authority, not frontier selectivity,
  semantic question quality, compression improvement or live-model cost. A new digest-separated
  open canary remains capped at exactly 1,000 signals and requires explicit authorization; v4/v6
  must never be resumed across these changed bytes.

### 2026-08-13 — Live diagnostics passed; first post-frontier canary exposed a workflow omission

- Memory feedback: the immutable nine-call A/B/C receipt used one fixed routine Evidence context.
  Compact six-Proposition Memory produced zero new `remember` actions, two `same_as` actions and one
  `no_change`; noisy nineteen-Proposition Memory and excluded noisy Memory each produced three
  single-Evidence `remember` actions. A separate provider-free derived receipt corrects the original
  action-count label without editing the live bytes.
- Positive lifecycle: a disposable fresh-PostgreSQL `gpt-5.6-sol`/medium canary completed direct
  Replace, explicit Retire and independent Support in three physical calls, with zero Search and
  zero repair. Its retained receipt is digest-separated; the database was dropped after proof.
- Failed v7 canary: the fresh open attempt processed 280 native records durably with zero identity,
  reconciliation or question errors. It answered the ordinal-200 checkpoint with one Evidence
  citation, opened two bounded noncanonical questions and later correctly kept both open. The
  Semantic outcome was `completed_with_investigations`; `workflow_assimilation` rejected that new
  valid success value as impossible. State, 15,547-row portable export, custom database dump,
  model-call ledger and retained live database were preserved unchanged.
- Repair: add `completed_with_investigations` to both assimilation success classifiers and to exact
  batch trigger-accounting validation. No schema, authority, prompt, model policy or canonical state
  rule changed. The focused workflow/frontier tests, Ruff, strict mypy, architecture, contracts,
  I0-I10 and all 507 provider-free tests pass.
- Records: `journey.md`, `learnings.md` and `todo.md` changed. `decisions.md` did not need an entry:
  this was a missing consumer for the already accepted DEC-20260813-067 terminal contract, not a
  new architectural or behavioral decision.

### 2026-08-13 — Fresh v9 proved frontier mechanics and failed frontier selectivity safely

- Preserved v8 evidence: the fresh post-v7 attempt crossed the investigation-only workflow
  boundary, then stopped after 440 signals when a Search follow-up rendered 60,053 characters. No
  provider call began for the oversized request and canonical state remained intact. Closeout
  inspection found one active Semantic journal because preflight ran outside the terminalization
  edge after a previously successful Search.
- Minimal repair: Semantic Loop now records a terminal `failed_terminal` outcome before re-raising
  `SemanticModelPreflightError` on any turn, including Search follow-up. A focused PostgreSQL replay
  test proves one provider call, one Search receipt, one completed run row and stable terminal
  replay. The full 507-test provider-free suite, Ruff, strict mypy, architecture, contracts and
  I0-I10 pass.
- Prompt headroom: no threshold or runtime contract changed. Fresh v9 used the existing frozen
  bootstrap setting at 35,000 characters instead of 40,000 while retaining the 8,000-character
  Search delta and 60,000-character exact rendered limit. It crossed the v8 boundary; its maximum
  rendered prompt was 58,313 characters.
- Live result: v9 used 72 real `gpt-5.6-sol`/medium calls across 700 durable signals. Fifty-six
  calls returned valid structured responses and sixteen failed the provider protocol. The runner
  isolated six failed assimilation workflows and two unanswered checkpoint questions without an
  identity, reconciliation, journal or canonical-state failure. All 2,744 Object bindings were
  exact; 686 used source-native references and none were ambiguous or unresolved.
- Frontier result: one noncanonical question opened at Evidence sequence 126, activated 29 times by
  Object/lexical overlap, was kept open 18 times and remained unresolved at sequence 690. The model
  performed 12 Searches and 57 Memory actions from activated contexts, creating 27 multi-Evidence
  Propositions. The frontier supplied a durable middle state, but it did not prevent a later
  materialization cliff.
- Quality stop: the final 601–700 window retained 58 of 96 routine Evidence items as Proposition
  basis (60.42%), exceeded the 40% hard threshold, and included a 15-action batch against the
  12-action hard limit. Compression remained 4.748:1, so the failure is specifically selectivity
  and action pressure rather than raw character copying. Two consecutive failed windows caused a
  normal partial closeout at `next_ordinal=701`; the 1,000 cap was not forced past the quality gate.
- Custody: the retained v9 bundle has a 27,574-row/63-table portable export and matching live table
  counts, a valid gzip, a 406-entry custom PostgreSQL dump, 52 completed Semantic runs, 29 complete
  and six failed assimilation batches, four complete reconciliation scopes and no running process.
  `run.json` is `partial`, `completed_at` remains null and no failure receipt exists.
- Records: `journey.md`, `learnings.md`, `todo.md` and both active plans changed. No new decision was
  needed: v9 exercised DEC-20260813-066/067 exactly as accepted and produced evaluation evidence,
  not a newly accepted repair.

### 2026-08-14 — Investigation v2 contained copying; v11 exposed under-learning and protocol loss

- Implemented selectivity path: prompt v10 states record → case → holding; Investigation v2
  requires materiality, resolution need and trusted focus Objects; passive activation is limited to
  exact focus, focus plus specific resolution language and direct lineage; keep-open persists
  noncanonical working state/next-needed Evidence; deterministic progress controls expiry and five
  no-progress decisions suppress broad activation. Migration 005 is additive and migration 004 is
  unchanged.
- Convergence gate: a purpose-built provider-free PostgreSQL test proves ordinary plural bootstrap
  already exposes the shared historical dependency. Per the accepted deletion gate, no
  `convergence.py`, bridge contract, configuration, provider field or disabled flag was retained.
- Provider boundary: physical-call records now classify transport, execution and protocol failure
  families. No blind extra retry was added because v9 lacked a safe subtype. The new v11 evidence
  classifies the actual problem as schema-invalid and shows that the existing whole-batch retry is
  not corrective; exact validation issue codes remain the next bounded task.
- V10 evidence: a fresh same-model run was healthy through 500 signals, then its next Search
  follow-up rendered 61,143 characters. The preflight made no physical call, terminalized the
  Semantic run and closed normally at `next_ordinal=521`. The bundle is preserved with run/state/
  analysis hashes `32fc0a98…`, `e947eff0…`, `6abd958c…` and a valid `34629677…` custom dump.
- Smallest headroom repair: CompanyYear configuration v4 changed only optional Search from eight
  results/8,000 characters to four/2,000. The 40,000 bootstrap ceiling, mandatory canonical closure,
  global Retriever, model, reasoning effort and 60,000 rendered limit did not change.
- V11 execution: the fresh open-only `gpt-5.6-sol`/medium run processed exactly 1,000 native records
  and stopped normally at `next_ordinal=1001` with `completed_at=null` and `status=partial`. It
  retained 985 Evidence items, 3,907 exact bindings, seven Propositions, one open Investigation,
  97 physical calls, 18 Search responses, no identity/reconciliation/question error and no quality
  stop. Maximum rendered prompt was 56,378 characters.
- Selectivity result: all 957 routine signals produced zero routine Proposition basis; the frozen
  561–700 record/case action rate fell from v9's 61.5942% to 0%, and investigation-associated Memory
  actions fell from 57 to zero. The open case activated 21 times, searched six times and accumulated
  working state without becoming Memory. This proves containment, not sufficient understanding.
- Quality failure: v11 retained only seven Propositions, missed the frozen slice's one revision and
  one story-primary durable holding, and passed 0/5 exact oracle checkpoints even though every
  question returned grounded citations and no forbidden fragment. The story-primary miss occurred
  in a Search-follow-up finalization that failed provider validation. In total 31/97 calls were
  `protocol_schema_invalid`; 12 assimilation batches exhausted their existing two attempts and one
  remained retryable at closeout. All Semantic runs are terminal and no process is running.
- Artifact custody: `tenant-state.jsonl.gz` passes gzip validation and contains exactly 35,478 table
  rows across 63 tables. Every count matches the retained live database, `database.dump` passes
  `pg_restore -l`, the immutable receipt digest matches, and artifact hashes include run
  `6af8cf71…`, state `bed14dfc…`, analysis `09c12e5e…`, portable state `540e72c6…`, dump
  `c5241049…` and final receipt `a9c6b3c1…`. Migration 004, the v9 review and v9 run/state hashes
  remain unchanged.
- Verification and records: `make check` passes Ruff, strict mypy over 107 source files,
  architecture, public contracts, I0–I10 and all 517 tests. The selectivity plan's lifecycle ledger,
  `AGENTS.md`, decisions, TODOs and reusable lessons now state what was added, superseded, retained
  and still requires removal. No further live call or convergence implementation is authorized by
  this closeout.

### 2026-08-15 — The Object-centered Semantic Loop core is provider-free complete

- Provider contract: the model now returns one flat `calls` list whose item schemas are limited to
  the capabilities legal for that turn. Search, Memory actions, Investigation decisions,
  `no_change`, `abstain` and `answer` no longer share the former deeply nested finalization
  envelope. The provider prompt contains each full issued record once; later context, Search and
  dossier sections refer to opaque handles instead of repeating records.
- Failure handling: structural response failures retain only bounded safe issue codes and receive
  at most one separately counted protocol-correction turn before terminal exhaustion. Semantic
  admission failures repair only the invalid call or subset, allow zero-to-many replacements and
  freeze valid siblings. The journal durably distinguishes the two correction families and replay
  reconstructs their counts without treating a completed initial response as a repair.
- Object-centered presentation: the runtime deterministically derives handle-only Object dossiers
  from the already issued Evidence, Propositions and Investigations. Dossiers add no authority,
  database table, cursor, worker or truth-like state. Evidence-to-Object associations close over
  the exact visible issued Object set, so ambiguous, unresolved or hidden bindings cannot leak into
  a dossier or identity authorization.
- Frontier integration: open Investigation decisions are ordinary flat calls in the same semantic
  turn. When a legal turn omits an activated Investigation, the runtime carries it forward without
  fabricating progress, advancing its watermark or consuming expiry. Explicit keep, resolve and
  reject decisions retain their existing trusted admission and lifecycle behavior.
- Consumer cleanup: active CompanyYear composition and executable assay scripts now construct and
  consume the flat protocol. Historical response readers retain a private legacy-envelope adapter;
  its final removal is explicitly deferred until versioned artifacts no longer need it. The public
  snapshot was regenerated from the new current contract.
- Integration defects found and fixed: invalid answer citations initially bypassed localized
  semantic repair; a provider helper imported a disallowed internal Retrieval type; resolved
  Evidence bindings could name Objects not issued under the frozen visibility set; and two assay
  consumers omitted the required capability set. Focused regressions now cover each boundary.
- Verification: the complete 522-test suite passes, strict mypy passes over 107 source files, Ruff,
  architecture-boundary checks, public-contract checks and `git diff --check` pass. No real-model
  provider was selected or called, so this proves P0-P3 and the provider-free half of P4 only.
- Next gate: a separately authorized, fresh-digest 12–20-call paired public/synthetic assay must
  compare identical frozen records with and without Object dossiers. Persistent Object Observation
  Views, convergence machinery and broader runtime expansion remain unimplemented until that
  semantic-value gate supplies direct evidence.

### 2026-08-15 — P4 live gate rejected Object dossiers and persistent Object views

- Protocol preflight failure: the first preserved P4 attempt made no successful inference. Ten of
  twelve calls were rejected by the provider's response-schema boundary because the transport JSON
  Schema contained unsupported `uniqueItems`; the remaining two were authentication failures.
  Fyralis already enforces uniqueness after parsing, so the smallest repair removed only that
  unsupported transport keyword and added a recursive schema regression. The failed receipt was
  preserved unchanged rather than rescored as model behavior.
- Current-schema proof: a fresh three-call smoke exercised `remember`, `same_as` and `abstain` with
  the actual capability-v6 schema. All three real-model calls succeeded before the paired assay.
- Paired evidence: the fresh P4 v2 run completed all 12 real-model calls across six frozen pairs.
  The baseline and dossier lanes were identical except for the deterministic handle-only index;
  lane order was reversed across pairs, Search and canonical writes were disabled, and aggregate
  dossier overhead was 5.8514%.
- Behavioral result: routine, direct-fact and known-fact pairs behaved equivalently. In delayed
  relevance, both lanes remembered only the current certificate renewal and cited only the trigger
  Evidence, omitting both older Evidence items. In distributed cross-Object emergence, the baseline
  produced two current-only memories and the dossier compressed them to one current-only memory,
  but neither lane cited the two older items. In plural disagreement, the dossier did improve one
  response into a three-Evidence memory plus an Investigation, while baseline preserved the
  disagreement more broadly. That secondary win did not satisfy the predeclared requirement to
  improve at least two hard cases including delayed or distributed emergence.
- Evaluation integrity: missing/failed physical calls now fail the gate. The initial v2 scorer
  over-penalized local pronoun grounding and the baseline's explicit disagreement preservation; an
  intermediate score-v2 reanalysis then placed one disagreement rule in the wrong branch. Both are
  preserved as audit evidence. The authoritative deterministic score-v3 reanalysis records
  12/12 successful calls, zero authority failures, dossier no worse, disagreement preserved,
  routine copying not increased, protocol errors not increased, prompt budget passed, zero strict
  hard-case improvements and overall failure.
- Decision and cleanup: DEC-20260815-071 selects "Dossier adds no material value." The active
  Semantic Loop no longer constructs Object dossiers. Capability-shaped calls, localized repair
  and Investigation auto-carry remain because their proof is independent. P5 is cancelled; P7 and
  CompanyYear were not run. Evaluation-only dossier compatibility remains temporarily so frozen
  receipts stay inspectable, with deletion owned by TODO-20260815-033.
- Verification: the current capability schema, focused P4/provider tests, Ruff, strict mypy over
  107 source files, architecture, public contracts, I0-I10 and all 526 tests pass. One first full
  suite observed an unrelated transient PostgreSQL session in the durable-fencing test; no leaked
  process/session remained, the exact test passed immediately, and the complete 526-test rerun
  passed without a code workaround.
- Evidence: paired receipt SHA-256
  `8683d929eda8a11c7bc5aa68491716d0a19affaaf5660c776be4b17b7ed0081e`; authoritative
  score-v3 SHA-256 `a43779e792d4d65d5373af1a9f9eecb05a573e51345c1b6aced53c70859eb544`;
  schema smoke SHA-256 `d3f15c13e4fa64096f9f448b1fa7d0dcf46718652966d140e464d6816a2f6d43`;
  preserved failed attempt SHA-256
  `7fe600153fa5f73e286b7886e0450e2564731f5424ed32207cb14221e0feddc4`.

### 2026-08-15 — Minimal Object state activated delayed historical Evidence provider-free

- Replacement hypothesis: P4 disproved dossier presentation, not Object-centered continuity. The
  approved P5a core retains a compact noncanonical state only for Objects bound to the current
  trigger (and its predecessor during reconciliation), then asks precise historical questions in
  the same Semantic turn when a later trigger suggests recurrence, dependency, contrast or change.
- Minimal persistence: migration 006 adds one append-only full-replacement Object-state effect table
  and one JSONB field that freezes the state supplied to each Semantic run. There is no projection,
  considered-through cursor, rebase, worker, background scan, state ontology or second retrieval
  domain. Exact principal access scope isolates state; merges invalidate it; benign Object metadata
  version changes do not erase it.
- Trusted boundary: `update_object_state` is one flat capability call. Its summary must name an
  issued target, cite current trigger Evidence, cite Evidence actually bound to the target and pass
  action-local Person identity authorization. State can be the only effect of routine Evidence but
  cannot support Memory or an Answer. Canonical actions still cite original Evidence handles.
- Prompt/runtime wiring: prompt v12 compares each trigger with current Object state and asks Search
  needs that name the Object, candidate relation/change, timeframe or perspective, and required
  support, counterevidence or alternative explanation. The state is loaded once at the frozen
  snapshot, journaled for replay, exposed through active composition and applied idempotently with
  a receipt. `COMPLETED_WITH_WRITES` now covers Memory or Object-state writes without adding a new
  workflow disposition.
- Decisive causal proof: the first Atlas stall produced Object state and zero Memory. Fourteen later
  routine Atlas records pushed the original Evidence out of the next bootstrap. A later Atlas stall
  received the compact prior state, asked a precise legal-versus-finance review question, Search
  recovered the omitted old Evidence, and the same run admitted one recurring-review-bottleneck
  Proposition whose basis was exactly the old and new Evidence. The run also replaced the Object
  state with an old-plus-new cited summary.
- Integration proof: store tests cover append-only replacement, idempotent replay and access-scope
  isolation; admission tests cover target binding and mandatory current-trigger support; provider
  tests cover the exact flat schema/payload/parser; migration replay, composition and public
  contracts pass. `make check` passes Ruff, strict mypy over 108 source files, architecture,
  contracts, I0-I10 and all 531 tests in 266.50 seconds. The new current-byte I10 receipt is
  `artifacts/i10-provider-free-20260811-3b38a1455855.json` with SHA-256
  `1d91c0c035cec4eae9efe75a2b5b2225929ed2f01d159fa265705269aad24722`.
- Lifecycle/cleanup: active dossier construction stays retired; the broad Observation View and its
  cursor/rebase/worker design stay cancelled; historical dossier compatibility remains owned by
  TODO-033. Cross-principal state sharing and explicit state clearing are not implemented because no
  accepted case requires them. No real model was selected or called, so live behavior and the
  1,000-signal quality gate remain unproven and require fresh explicit authorization.

### 2026-08-16 — Prompt-v12 live qualification exposed and repaired local-repair accounting

- Live execution: four fresh open-only bundles were kept digest-separated. The 40,000-character
  bootstrap/batch-20 run stopped normally after 280 signals and the 30,000/batch-20 run after 260
  on the 60,000 rendered-prompt circuit breaker. A 20,000/batch-20 launch failed preflight before a
  model or database run because one native batch required 29,422 bootstrap characters. The first
  feasible 20,000/batch-5 configuration then reached 910 durable signals, with 897 Evidence
  insertions, 365 successful real-model calls, 116 Searches and zero schema/provider failures.
- Quality evidence: Object state kept routine observations noncanonical while prompting precise
  historical questions; Search returned older Evidence and five current Propositions existed by
  ordinal 910. The run still had 27 repair-exhausted assimilation batches. Receipts show these were
  chiefly multiple unresolved-pronoun state calls exposed one at a time, not provider-schema
  failures or admission bypasses.
- Stop diagnosis: batch 906–910 successfully committed one Memory action and four Object-state
  effects after repairing only call five. The evaluator compared the raw one-call repair fragment
  against the original response and falsely counted the four frozen siblings as topology loss.
  Reconstructing the effective response from the persisted repair ordinal yields one action before,
  one action after and preserved topology.
- Bounded repair: runtime now binds every independent state, Investigation and Memory call before
  requesting a repair, aggregates invalid ordinals into one local scope, freezes valid siblings and
  retains the one-repair ceiling. Evaluation recombines raw repairs with those frozen siblings.
  Focused tests prove two invalid state siblings plus one valid Memory sibling are repaired in one
  turn and prove the preserved live receipt no longer reports false drift. No prompt, provider
  schema, database schema, canonical primitive or admission authority changed.
- Proof boundary: the complete provider-free gate passes Ruff, strict mypy over 108 source files,
  architecture, public contracts, I0-I10 and all 539 tests. A fresh digest-separated 1,000-signal
  live requalification remains the next gate; no preserved live bundle may resume across these
  runtime bytes.
- First requalification failure: a fresh runtime made 10 successful physical calls and durably
  processed 35 signals before Search returned an already-issued Evidence handle with an expanded
  visible bound-Object subset. The generic exposure merger raised
  `one issued handle resolved to conflicting canonical records`; closeout preserved state,
  portable JSONL and a PostgreSQL dump at `next_ordinal=36`. This was a deterministic system
  failure, not model quality. Current bytes now union visible bound Object IDs only when snapshot,
  handle and canonical Evidence ID agree, retain exact identity rejection otherwise, and revalidate
  merged exposure closure. Focused Semantic Loop and Retrieval tests pass; the failed bundle will
  not resume across the changed runtime.
- Second requalification failure: the next fresh bundle was suspended during its first provider
  call when the machine slept. On wake, the wrapper timeout orphaned the actual Codex child; after
  the runtime advanced, prompt compaction encountered the model-facing form of the same legitimate
  Evidence-binding expansion and failed at `next_ordinal=26`. The bundle, database, portable export
  and failure receipt are preserved. Current bytes now emit a binding-expanded `ContextEvidence` as
  a Search delta while continuing to reject changed content/source/time identity. The CLI transport
  now owns a new process session and terminates/reaps the full group on timeout. Focused provider,
  prompt, Retrieval and Semantic Loop tests pass; this bundle also will not resume.
- Full-gate closure: the first exhaustive rerun exposed the remaining turn-level validator that
  still compared bootstrap and Search `ContextEvidence` records byte-for-byte. The same three
  provider-free CompanyYear paths reproduced it. Turn validation now applies the identical narrow
  rule: stable Evidence identity may gain issued bound-Object handles monotonically, while any
  changed canonical content/source/time still fails. The three regressions, complete corpus executor
  file and final 539-test gate pass on the launch bytes.

### 2026-08-16 — Current-byte live run checkpointed exactly at 450 signals

- Controlled cutoff: the fresh prompt-v12/Object-state run was launched with a 1,000-record bound,
  then the user reduced the target to 450. The unbounded remainder was stopped only after a durable
  batch boundary and relaunched from the same state, database, execution ID, runtime digest and
  configuration digest with an exact remaining-record bound. Normal partial closeout ended at
  `next_ordinal=451`; the event ledger contains exactly ordinals 1–450 and no ordinal 451.
- Integrity: `run.json` is `partial` and `completed_at` remains null. Receipt
  `runtime-000451-1e61f6f3e0a9.json`, `tenant-state.jsonl.gz`, `database.dump` and `analysis.json`
  exist. Gzip and `pg_restore -l` validation pass; recorded hashes and byte counts match; all 64
  retained PostgreSQL table counts equal the portable export; all 95 Semantic runs are completed;
  no runner, provider child, screen or active database session remains.
- Operational result: 450 Evidence appends produced 444 insertions and six duplicates, 439
  assimilation routes, two reconciliation routes, 69 Searches, 287 Object-state effects and zero
  assimilation/reconciliation failures. The real `gpt-5.6-sol` provider made 172 physical calls;
  171 succeeded and one 180-second transport timeout was contained by process-group cleanup without
  an orphan or duplicate execution.
- Semantic boundary: this is a sound resumable checkpoint, not I11 qualification. Fifty
  Propositions and 54 Investigations exist, but 53 Investigations remain open and the analysis
  attributes zero multi-Evidence Propositions to Investigation resolution. Both ordinal-200 and
  ordinal-400 oracle checkpoints failed their current-fact and required-answer-fragment criteria,
  so the receipt correctly sets `system_quality_claim=false`. TODO-20260811-022 remains resumed;
  further live execution waits for analysis of this preserved state rather than spending calls on
  an unqualified trajectory.

### 2026-08-16 — Retrieval adjudication and semantic settlement core implemented provider-free

- Retrieval delivery: semantic modes now allocate one eligible Evidence floor per information need
  before optional Proposition capacity; Answer mode remains Proposition-first. Fair-selected
  Evidence is protected through final assembly, and a hard result/character failure produces a
  typed per-need omission. The existing canonical hydration, access checks, snapshots, query
  compiler and candidate pathways remain unchanged.
- Semantic flow: CompanyYear activates the existing second Search round and caps each Search at two
  questions. Prompt v13 makes the order explicit: compare trigger/state/current Memory, identify a
  reusable candidate, Search precisely, adjudicate returned Evidence in the same run, settle, and
  persist an Investigation only if material uncertainty remains. Over-budget Search calls receive
  one local structural repair rather than a provider-level schema failure.
- Frontier settlement: omission of an exactly surfaced open Investigation advances a trusted
  `surfaced_without_semantic_update` no-progress effect without extending expiry. Repeated
  no-progress focus is suppressed at three. Migration 007 persists `local_only` versus
  `reusable_structure` resolution plus an optional represented Proposition. Trusted runtime
  requires reusable settlement to point to issued current Memory or overlap an admitted same-run
  Memory action; historical rows remain nullable/readable.
- Evaluation: semantic slots now drive checkpoint meaning matches while exact fragments remain
  diagnostic. Resolution-distance aggregation no longer loses an Investigation first observed
  open and later resolved. Authoritative action, support, basis-role and Investigation counts come
  from retained PostgreSQL state. A provider-free forensic analyzer classifies question formation,
  recall, ranking, allocation, assembly, model use, settlement and evaluation as separate stages.
- Retained-run proof: 70 Search rows/259 needs are authoritative in the retained database. Sixty-nine
  Searches/258 needs replay; one old snapshot fails closed. Selected Evidence rises 67→159, needs
  with Evidence rise 62→140, and 128 remaining character-bound omissions are typed. All monitored
  database rows are unchanged, candidate generation is unchanged and provider calls are zero.
  Receipt SHA-256 is `dd27b89d4c3fe7eba42fac7a34ff30f05c22b4c9fea8b7b57b62b608e6167b10`.
- Proof boundary and cleanup: no expert-reviewed hidden label set was invented and no current-byte
  model was called. Gate 4 candidate expansion therefore remains inactive, and live Stage A/B/C
  remains TODO-20260811-022 under explicit authorization. Active behavior retires four-question
  CompanyYear Search, semantic Proposition-first optional allocation, silent fair-Evidence loss,
  pre-Search persistent curiosity and text-fragment-only checkpoint pass criteria. Public
  four-question Search capacity and nullable legacy settlement readers remain for compatibility.

### 2026-08-16 — Next CompanyYear prompt and batching limits increased explicitly

- Configuration v5 changes the active CompanyYear defaults to ten-signal assimilation batches,
  25,000 bootstrap characters and 4,000 Search characters. Search remains capped at four results,
  two questions per round and two rounds per Semantic run.
- The live CompanyYear CLI now owns an explicit 100,000-character rendered-prompt breaker rather
  than changing the generic canary threshold used by unrelated assays. CLI batch/bootstrap defaults
  reuse `CorpusExecutionConfig` so they cannot drift from the manifest configuration.
- This is an operational configuration choice for the next fresh canary, not a semantic-quality
  result. It changes runtime/configuration digests, cannot resume the historical 450-signal bundle,
  and authorizes no provider call. TODO-20260811-022 remains resumed and unchanged.

### 2026-08-16 — Fresh prompt-v13 Stage A closed at exactly 100 signals

- Execution: the explicitly authorized open-only run used real `gpt-5.6-sol` at medium reasoning,
  ten-signal batches, a 25,000-character bootstrap budget, four Search results/4,000 Search
  characters and the 100,000-character rendered-prompt breaker. Normal partial closeout ended at
  `next_ordinal=101`; the ledger contains exactly 100 unique signal ordinals and no ordinal 101.
- Operational result: 100 native records produced 99 Evidence insertions, one duplicate, 98
  assimilation routes and one reconciliation route. Eleven physical model calls all completed as
  finalizations with zero provider/schema failures, repairs or protocol corrections. Maximum
  rendered prompt size was 40,995 characters. No Search or Investigation occurred.
- Semantic result: the database contains zero Propositions and zero Memory actions, while 87 cited
  Object-state effects updated 30 Project Objects. Thirty were initial states and 57 advanced an
  existing state. Seventy-seven effects cited one Evidence item, nine cited two and one cited five.
  Three later effects reused older Evidence; the longest cited lookback was 69 Evidence sequences.
  The ordinal-98 revision routed through Reconcile and correctly made no write because its
  clarification was already present in compact Project state.
- Integrity: receipt `runtime-000101-15097b00beb2.json` recomputes to its recorded digest. The
  portable gzip and PostgreSQL custom dump pass format checks and match their recorded hashes and
  byte counts. All 64 retained tenant-table counts and 10,678 rows match the portable export; no
  workflow, runner, screen or provider process remains active. The retained database is queryable.
- Proof boundary: this proves current-byte finalization compatibility, sparse canonical Memory,
  cited Object-state evolution, safe duplicate/revision routing and process cleanup. It does not
  exercise or qualify Search response structure, two-question/two-round use, Evidence-floor
  delivery, typed omissions, local repair, Investigation settlement, durable Proposition learning
  or checkpoint accuracy. The receipt therefore correctly keeps `system_quality_claim=false`, and
  TODO-20260811-022 remains resumed.

### 2026-08-16 — Object-state accumulation authority repaired provider-free

- Diagnosis: the Stage A state layer was grounded and compact, but 54 of 57 updates cited no older
  Evidence and 52 changed the detected headline status. Current provider input showed the prior
  noncanonical summary without the Evidence handles that supported it, so the model could not
  safely preserve prior facts in a full replacement unless Retrieval happened to surface those
  records independently.
- Bounded repair: `ObjectLocalStateContext` now carries only prior supporting Evidence handles that
  are already issued in the frozen exposure. The compact Codex payload exposes those opaque tokens.
  Prompt v14 requires cumulative replacement: preserve useful independent dimensions, revise only
  changed meaning, qualify cross-source disagreement, and Search when required prior support is
  missing. The output tool, state tables, canonical primitives, trusted admission and retrieval
  APIs are unchanged.
- Proof: focused runtime proof starts with no issued old support, asks precise Search, receives the
  old Evidence and then sees its handle attached to the prior state before admitting an old-plus-new
  replacement. Provider projection, prompt, admission/store and repair tests pass; Ruff, strict
  mypy over 109 source files, architecture, the regenerated public contract snapshot, I0-I10 and
  all 552 tests pass. The CompanyYear-sized deterministic provider prompt remains bounded at 44,922
  characters after the added guidance.
- Boundary: this is provider-free mechanism proof. The 100-signal prompt-v13 bundle remains
  immutable and must not resume under prompt v14. A fresh live slice must measure whether state
  updates retain useful dimensions without growing into event logs or increasing unnecessary
  Search; TODO-20260811-022 remains resumed.

### 2026-08-17 — State-first Object-memory slice S1 implemented provider-free

- Design boundary: the accepted plan promotes the existing Object State to primary model context
  in stages, while explicitly withholding State-based Proposition formation and answering until
  immutable lineage, circularity, access and quality gates pass. The Company remains an existing
  Object, Investigations face a later survival comparison, and no relationship ontology or new
  retrieval path is introduced.
- Prompt and contract: prompt v15 removes reserved Evidence citations from normal
  `update_object_state` summaries and removes prior support handles from provider-visible State.
  `SemanticTurnRequest.model_evidence_handles` freezes the only Evidence records the model may see:
  current/previous trigger records, directly affected reconciliation basis and explicit Search
  deltas. Question mode keeps its already-bounded retrieved Evidence context.
- Trusted wiring: the runtime retains the full access-filtered `ContextBundle`, but the Codex
  projection filters Evidence, source, Object, Proposition-lineage, dossier and unresolved-handle
  records to the model boundary. Admission derives internal State-formation Evidence from that
  boundary and its canonical Object bindings, and requires the State owner to be bound to current
  trigger Evidence. Canonical Memory and grounded-answer citation rules are unchanged.
- Search correction: the first implementation compacted Search against the full trusted closure,
  causing a hidden bootstrap item to remain invisible even after explicit retrieval. Search now
  compacts against the frozen model-visible baseline. Provider-free Investigation and I7 biography
  flows prove that older Evidence must be searched before multi-Evidence settlement; identity and
  source reconciliation receive only directly affected lineage.
- Lifecycle: no schema or migration changed. The existing `supporting_evidence_ids` field remains
  internal formation metadata for compatibility, historical cited response JSON remains readable,
  and prompt v14/provider-visible State support is superseded. S2-S7 remain explicit in
  TODO-20260817-035; no live provider call was made.
- Proof: focused State/admission/runtime/provider/projection/reconciliation/Investigation tests pass.
  The complete `make check` chain passes Ruff formatting/lint, strict mypy over 109 source files,
  architecture, public contracts, I0-I10 including the 104,094-signal provider-free CompanyYear
  composition, and all 553 tests in 275.03 seconds.

### 2026-08-17 — S2 State evolution and Company-State A/B preflight implemented

- State evolution: one scripted provider-free sequence uses the existing Semantic Loop and
  PostgreSQL State store for Atlas and Helios. Initial State retains current status, durable context,
  their security relationship and material uncertainty. A later approval clears the security gate
  without losing the independent Friday-versus-Monday delivery mismatch. A routine third signal
  returns `no_change`; both State heads remain at version two, summaries remain below 500 characters,
  contain no citations and create no canonical Memory.
- Read/write boundary: `ObjectLocalStateContext` now accepts any unique issued Object, while
  `object_state_target_handles` remains the only State update authority. The existing strict Codex
  schema proves a Northstar Systems State can be rendered alongside Atlas while only Atlas is a
  legal `update_object_state` target. No new contract field or Company primitive was introduced.
- Paired preflight: four frozen same-signal cases compare local State alone with local plus root
  Company State. They cover a deployment constraint, routine documentation, source disagreement
  and an isolated control review; hidden expectations include both should-help and should-not-help.
  Evidence, source records and mutable targets are equal across each pair, and Company orientation
  adds fewer than 1,200 rendered characters.
- Proof boundary: provider-free fixtures prove cumulative semantics, exact A/B wiring and mutation
  isolation. They cannot prove Company State improves real-model interpretation. Production runtime
  does not load Company State, no update automation or scheduler exists, S3 persistence remains
  blocked on the S2 value gate and no provider was called.
- Verification: the complete `make check` chain passes formatting/lint, strict mypy over 109 source
  files, architecture, public contracts, I0-I10 and all 555 tests in 290.98 seconds.

### 2026-08-17 — First Company-State paired live gate completed without promotion

- Assay: a new evaluation-only runner froze four S2 cases, identical trigger/Evidence/target
  authority per pair, alternating lane order, no Search or retries, a 60,000-character breaker and
  an exact eight-call ceiling. Focused provider-free tests prove pairing, read-only Company context,
  target validation, bounded overhead, strict promotion, immutable receipt behavior and zero-call
  reanalysis. The original S2 preflight remained byte-identical after a pre-commit audit caught and
  corrected an accidental test-file replacement.
- Verification before live use: Ruff formatting/lint, strict mypy over 109 source files,
  architecture, public contracts, I0-I10 and all 558 tests passed in 282.13 seconds. The exact assay
  bytes were committed before provider use.
- Live result: all eight `gpt-5.6-sol`/medium calls succeeded. Company orientation added 642, 642,
  638 and 644 rendered characters, regressed no pair and passed both expected-no-help cases. Both
  deployment lanes scored 6/7 because neither carried the Company relationship from production
  delay to downstream expansion. The Company lane scored 8/8 rather than 7/8 on source disagreement,
  but the baseline already expressed the same conflict as `does not align`; the strict matcher alone
  called that improvement.
- Decision and boundary: the live and provider-free analysis receipts both set
  `company_state_promoted=false`. Company State remains evaluation-only, production composition is
  unchanged, and no State migration, lineage work, Compass primitive, scheduler, feature flag or
  dual path was added. Under the accepted sequence, S3 remains paused until the representation is
  revised and re-proven or the user explicitly approves proceeding without Company orientation.
- Receipts: `artifacts/evaluation/state-first-company-state-ab-v1-live-20260817.json` has file
  SHA-256 `5d23185b11de748e363fc72deadb54057f3c13c7a5bbe73c55ab56f99810ec8e`
  and runtime-manifest digest `08a7e7ff2cdcc5571561db39fb11e4b0529fe7b2a67edc4abb4edb7f3977016f`.
  The zero-call analysis receipt has file SHA-256
  `2c35db701e84343e00cedab40a60af35c3ed5ae523e26de3587ca20c362136fd`.

## 2026-08-17 — Exact State lineage passed; batch-10 longitudinal live quality did not

- Scope and lifecycle: the user approved continuing the ordinary Object-State track independently
  of the failed optional Company-State experiment and fixed assimilation batches at exactly ten.
  The implementation extended the existing State effect/store, Semantic Loop, prompt composer,
  migration chain, portable export and public contracts. It added no State service, retriever,
  relationship ontology, scheduler, feature flag or dual read/write path. Prompt v15 is superseded
  by v16. Historical State rows, migrations, Evidence support metadata, receipts and canonical
  Evidence/Proposition/answer paths remain readable and active.
- S3 implementation: every new State version records one strict formation context containing the
  exact turn-request digest; role-separated model-visible trigger, previous, reconciliation and
  Search Evidence IDs; visible Proposition IDs and immutable versions; and the activated
  Investigation digest when present. Admission verifies that this closure exactly matches the
  issued model context. `load_version` exposes immutable inspection, while
  `affected_by_evidence` provides a bounded access-closed impact query. Migration 008 leaves
  formation context nullable only for historical rows. Source-revision, correction, access,
  replay, export, identity and public-contract regressions pass. No Company-State version field was
  added because the active runtime has no canonical Company-State producer.
- Prompt and provider-free proof: prompt v16 is assembled from the operation families actually
  exposed in each turn. The frozen PostgreSQL assay contains 50 signals split into five exact
  ten-signal batches. It passed all predeclared semantic, stale-content, correction,
  record-copying, lineage and Search requirements in six model-shaped calls, including the designed
  batch-5 historical Search. Its current receipt is
  `artifacts/evaluation/state-first-object-longitudinal-v1/provider-free-receipt-v3.json` with file
  SHA-256 `2af5ae8e3012dafb07b303e1c7462db3de837f88a6811659fbce56987b2aea52`.
- Live result: the separately authorized `gpt-5.6-sol`/medium run completed all 50 signals in five
  exact ten-signal batches using six physical calls under the cap of ten. It produced five valid
  Atlas State versions and correctly carried many relationships, unresolved conditions and the
  corrected `$2.2 million` current value. It nevertheless failed all five frozen batch gates: it
  copied routine checklist/training/status/dashboard/records-retention details, narrated the
  obsolete `$2.1 million`, and retained Falcon from batch 1. Because Falcon was already in State,
  the designed batch-5 historical Search was not needed and the reactivation gate was not
  exercised. The immutable receipt remains negative at
  `artifacts/evaluation/state-first-object-longitudinal-v1/live-receipt.json`, file SHA-256
  `7adc2474c74b0dcfab4d91d7fdf4a54e2d750604316f04698648c996e9824407`.
- Failure and recovery: after all six live calls and database effects completed, final receipt
  assembly treated the dataclass `EvaluationCallRecord` as a Pydantic model and failed while
  serializing it. No model call was repeated. The receipt was recovered from the retained canonical
  PostgreSQL State, Search and semantic-attempt rows and therefore preserves response/request
  digests but honestly reports model-token usage and rendered-character totals as unavailable. The
  runner now serializes the dataclass correctly, persists call records incrementally and has a
  zero-call recovery mode; focused regression covers the failure class.
- Verification: current bytes pass Ruff formatting/lint, strict mypy over 109 source files,
  architecture, public contracts, I0-I10 and all 563 tests in 275.28 seconds. The current-byte
  provider-free receipt has runtime digest
  `144672b97db5871ac69a5c06d313b72607106491899c3b5e1cdaa2accd642b8b`.
- Boundary: S3 is complete provider-free. S4 implementation exists, but its live promotion gate is
  failed. S5 State-backed answers, S6 State-based Proposition formation, S7 Investigation survival
  and Q1 scale qualification remain unimplemented. The next work is a narrow S4 repair followed by
  provider-free proof; another live assay requires fresh explicit authorization.

## 2026-08-17 — Prompt v17 fixed retention; causal Search delivery still failed

- Repair: prompt v17 keeps the existing capability-shaped composer and adds only rules justified by
  the first live failure. Object State is a decision-grade current model rather than an activity
  log; routine/no-change administration is excluded; corrected meaning cannot narrate obsolete
  values; and dormant contingencies remain in Evidence until activated. Search may use an already
  unique requirement identifier without broadening it with an Object constraint.
- Causal fixture: assay v2 still has 50 signals in five exact batches of ten. Signal 10 contains the
  complete dormant Falcon/failover requirement under neutral label `Redwood CR-17`. Batch-5 triggers
  and the frozen Search question contain that label but no Falcon/failover answer. Every pre-need
  State must omit those answer fragments, and version 5 passes historical reactivation only if the
  exact signal-10 Evidence ID appears in its immutable Search formation lineage.
- Provider-free proof: the current-byte PostgreSQL run passed all five batches in six model-shaped
  calls. Versions 1-4 kept the historical fact absent; batch 5 issued one Search, added exactly one
  Search Evidence item and included signal 10. The receipt has runtime digest
  `bc49298c79696827e658d5094475fd213b861328177ae394617855cfb9db19ca`
  and file SHA-256 `329ecf3841e4d13102fb6f5cf213a34ab0090a230bdcd876b0ed69bc7f95d9d5`.
- Pre-live gate: Ruff formatting/lint, strict mypy over 109 source files, architecture, public
  contracts, I0-I10 and all 563 tests passed in 283.41 seconds. Exact bytes were committed as
  `7769b72` before provider use.
- Live execution: one fresh `gpt-5.6-sol`/medium assay completed all five exact ten-signal batches in
  eight physical calls under the cap of ten. All calls succeeded; one semantic repair occurred in
  batch 3. The run consumed an estimated 31,167 input and 2,022 output tokens, rendered 124,662
  characters and preserved five Atlas State versions plus four Helios versions and nine canonical
  Propositions in the retained PostgreSQL database.
- State result: prompt v17 fixed the original failure class. No forbidden routine/stale fragment
  appears in any batch. `$2.2 million` cleanly replaces `$2.1 million`, and Falcon/failover stays
  absent through version 4. Batch 5 asked about CR-17, requested Search and, because its evidence was
  not delivered, correctly said the requirement's substance remained unresolved instead of
  inventing Falcon or Helios failover testing.
- Search result and boundary: the live batch-5 question added broad Atlas scope despite the stable
  CR-17 label. The twelve-result Search returned eight existing Propositions and four Evidence
  candidates; signal 10 was not among the model-visible closure. Therefore
  `historical_reactivation=false` and the receipt remains `passed=false`. Batch 1's `while` and
  batch 4's `ruled out` are semantic equivalents missed by two strict token groups, but correcting
  those diagnostics cannot change the Search failure. S4 is not promoted and S5-S7/Q1 remain
  unimplemented.
- Evidence: `artifacts/evaluation/state-first-object-longitudinal-v2/live-receipt.json` has file
  SHA-256 `6fc45a7a302b64b94905d7ef1351cbb6bfb54c8cdcb3020c6d3eec851d142063`.
  Its incrementally persisted model-call log has SHA-256
  `4baa8e7ff84cefbc1999c4c519f738b211c027ed4d90eed1b4c2a364a3f22894`.
  Database `fyralis_state_first_live_v17_20260817_v1` is retained for the next provider-free
  candidate-to-delivery replay. No live call was repeated.

## 2026-08-17 — Retrieval repair deferred behind a perfect-Retrieval control

- Sequencing decision: preserve the failed v2 Search and its retained database as Retrieval evidence,
  but do not repair ranking, fusion or lane allocation yet. TODO-20260817-037 now owns that measured
  defect. This supersedes only the immediate-repair sequence, not the negative S4 result.
- Next proof: reuse the existing longitudinal assay, 50-signal corpus, five exact batches of ten,
  Semantic Loop, canonical exposure, model-visible Search delta, trusted admission and immutable
  State formation lineage. Add only an evaluation-side control that returns exact signal-10 Evidence
  after the model independently asks the CR-17 historical question. It may not preload the answer,
  choose the Search for the model or inject expected State text.
- Claim boundary: provider-free execution proves the controlled path is wired correctly. A fresh,
  separately authorized capped live control is required to test whether the real model preserves
  compact State, asks the right question and incorporates the returned old fact. Even a live pass
  means "State-first semantics work given perfect Retrieval," not that current Retrieval or
  integrated S4 passes.
- Lifecycle: no production component, schema, migration, configuration, public contract, prompt or
  preserved receipt changes in this sequencing step. S5-S7, Company-State production wiring and Q1
  remain blocked. No provider was called.

## 2026-08-17 — Perfect-Retrieval control passed provider-free

- Implementation: the longitudinal runner now has one explicit evaluation-only control mode. Only
  final-batch Search is decorated; every bootstrap, canonical retrieval record, exposure, journal,
  admission, Memory store and Object-State store remains the existing component. The normal CLI path
  and production composition root are unchanged.
- Causality: the frozen provider-free control uses the natural live question containing Atlas,
  Redwood and CR-17 but not Falcon/failover. Ordinary Retrieval returns twelve candidates without
  signal 10. The control activates only after that Search, exact-selects signal 10 through
  `PostgresRetrieval`, keeps the returned result at twelve and restores the original question before
  journaling and model projection. The initial batch-5 model view lacks the answer; the post-Search
  view contains it.
- Result: all 50 signals ran in five batches of exactly ten. Five State versions passed every
  required, forbidden, correction, compactness and causal-reactivation check in six model-shaped
  calls. Batch 5 made one Search, version 5 records five Search Evidence IDs including exact signal
  10, and the final State correctly activates the Falcon/failover requirement.
- Receipt: `artifacts/evaluation/state-first-object-longitudinal-v2/perfect-retrieval-control-provider-free-v1.json`
  has runtime digest `6c252f52b29e8ae91cf9049eb01f36b2f3a3acc8d5f1bed00cb63a002b70caa2`,
  the unchanged corpus digest `bc5744456e4a140010d57440c2224070e18a4cc987da3fcf6715a6aca88f2c5b`
  and file SHA-256 `236b9f602bada8d98d489bd64d3be4c9648d89d3c3893d2c11b69f75314eef62`.
  Database `fyralis_state_first_perfect_retrieval_pf_v1` is retained.
- Verification: Ruff format/lint, strict mypy over 109 source files, architecture, public contracts,
  I0-I10 and all 564 tests pass. The focused assay module has four passing regressions, including the
  baseline-miss/control-delivery and model-visibility assertions.
- Boundary and lifecycle: this is provider-free control-mechanics proof, not evidence that a real
  model will ask, retain or synthesize correctly. No provider was called. No production file,
  Retriever, prompt, schema, migration, configuration, public contract or preserved receipt changed.
  Added evaluation code is removable after integrated S4 no longer needs the ablation. A live control
  still requires fresh explicit authorization; Retrieval repair remains deferred.

## 2026-08-17 — Live perfect-Retrieval control passed its causal boundary

- Execution: the authorized `gpt-5.6-sol`/medium run used the exact committed runtime digest
  `6c252f52b29e8ae91cf9049eb01f36b2f3a3acc8d5f1bed00cb63a002b70caa2`, processed all 50
  signals in five batches of exactly ten and completed seven successful physical calls under the cap
  of ten. The retained database contains 50 Evidence items, 13 Propositions, 10 Object-State effects,
  two Searches and seven Semantic attempts.
- Causal result: the model independently asked what Redwood CR-17 required and whether Atlas had
  satisfied it. Ordinary Retrieval returned twelve results without signal 10. The control returned
  twelve results with signal 10; the answer was absent before Search and present afterward. Batch 5
  passed, and its State correctly records the Helios failover-test requirement, missing satisfaction
  proof and blocked expansion. Exact signal-10 Evidence is in version 5's immutable Search lineage.
- Aggregate result: the immutable receipt remains `passed=false`. Batch 1's `while` missed the
  frozen `conflict`/`mismatch` group, batch 4's `ruled out` missed `disproved`, and batch 3 made one
  extra historical-outage Search although it correctly left the outage cause under review. These are
  retained scorer/efficiency diagnostics; no post-hoc scorer change was made.
- Boundary: the downstream State-first historical-reactivation hypothesis passes under the explicit
  perfect-Retrieval assumption. Current Retrieval and integrated S4 do not pass. TODO-20260817-037
  resumes as the isolated next repair; the extra batch-3 Search remains a separate efficiency issue.
- Evidence: the live receipt
  `artifacts/evaluation/state-first-object-longitudinal-v2/perfect-retrieval-control-live-v1.json`
  has SHA-256 `0655259b9413e88c980a49d6933dc2586cc33ee6431043869cdd877f60bd869d`.
  Its seven-record incremental model-call log has SHA-256
  `5a3219eac58b3915310d0a7e08751b9aee4ff18ccfca505f0aeae8f19b1b17c4`.
  Database `fyralis_state_first_perfect_retrieval_live_v1` is retained. The exact code bytes had
  already passed Ruff, strict mypy, architecture/contracts, I0-I10 and all 564 tests before the live
  run; no runtime code changed afterward.

## 2026-08-17 — Provider-free perfect-Retrieval reference gate passed

- Scope: DEC-20260817-085 defers ordinary Retrieval repair again and freezes a broader downstream
  reference. The evaluation runner reuses the current PostgreSQL composition, `PostgresRetrieval`,
  Semantic Loop, trusted admission, Object-State store, journal and semantic-obligation scorer. No
  production composition, prompt, contract, schema, migration or configuration changed.
- Corpus: 50 public Orion signals ran in five batches of exactly ten, plus one separately seeded
  leadership-restricted Amber record. The matrix covers important-State retention, routine omission,
  dormant Cobalt activation, later Cobalt and contract correction, independent Silverline/Lumen
  cross-Object activation, restricted Amber non-disclosure, compact citation-free State, Search
  discipline, formation lineage and journal replay.
- Result: all five batches passed in eight model-shaped calls under the cap of ten, with Searches
  `[0, 1, 0, 1, 1]`. Cobalt was absent before Search and found ordinarily afterward. Silverline was
  absent before Search and ordinary Retrieval missed it; the control delivered its authorized
  canonical closure within twelve results, and exact signal-6 Evidence entered State lineage. Amber
  remained inaccessible, absent after Search and absent from lineage. All five completed outcomes
  replayed without another model call.
- Corrections: batch 3 replaced the retrieved Aster requirement with Borealis, `$4.0 million` with
  `$4.2 million`, and the unresolved Friday request with the accepted Wednesday launch. None of the
  stale meanings remained in State.
- Fault injection: one deterministic model skipped the required Cobalt Search and was rejected on
  Search count, post-Search visibility and lineage without crashing. A second hallucinated the
  restricted board-approval term and was rejected by the frozen forbidden-meaning obligation while
  the private record remained invisible.
- Evidence: the immutable receipt
  `artifacts/evaluation/state-first-perfect-retrieval-reference-v1/provider-free-receipt.json` has
  runtime digest `14585ad8184a7325d57ac0f2bff2c16b309dbf7143549b2d1c1ed8b60a2ed5fe`,
  corpus digest `fef5546e4c5a426897fd923a0ed451869d733ccae1cc774d20bbc1230b93f382`
  and SHA-256 `2acea16c1eaf534ed91c3bb21c5289e193844dab329371d484acdde7c647ccaa`.
  Database `fyralis_perfect_retrieval_reference_pf_v1` is retained with 51 Evidence items, zero
  Propositions, five State effects, three Searches and eight Semantic attempts.
- Verification: the focused assay module has eight passing tests. Ruff, strict mypy over 109 source
  files, architecture, public contracts, I0-I10 and all 568 tests pass. No provider was called.
- Boundary: this is a complete provider-free reference for the frozen downstream matrix, not live
  model consistency, ordinary Retrieval quality, integrated S4 or production proof. TODO-20260817-038
  remains resumed only for separately authorized live qualification; TODO-20260817-037 remains
  deferred.

## 2026-08-17 — Live perfect-Retrieval reference preflight passed

- Authorization and wiring: the user authorized two independent live repetitions of the frozen
  reference gate. The evaluation runner now selects its existing `EvaluationOnlyModelAdapter` and
  `CodexCliProvider` in reference mode, with the reference-specific hard limit of ten physical calls
  and the existing incremental model-call log. Batches remain exactly ten.
- Lifecycle: only evaluation model selection and learning/plan records changed. No production
  composition root, Retriever, Semantic prompt, contract, schema, migration or configuration
  changed. Nothing was retired or deleted; all earlier receipts, logs and databases remain
  preserved. Ordinary Retrieval repair, integrated S4, Company State, S5-S7 and Q1 remain deferred.
- Verification: runtime digest
  `8816341546a71341f9bdc15e3150e8a8e7d8561bb41e2513fdb4a2d5c9c7d305` passes all eight
  focused reference tests. Ruff, strict mypy over 109 source files, architecture, public contracts,
  I0-I10 and all 568 tests pass. No provider was called during preflight.
- Live gate: commit these exact runtime bytes before provider use, then run two fresh
  `gpt-5.6-sol`/medium databases without changing the frozen corpus, semantic scorer, batch size or
  ten-call cap. Preserve both receipts, call logs and databases regardless of outcome.

## 2026-08-17 — Two live perfect-Retrieval reference runs failed the full gate

- Execution: both independent `gpt-5.6-sol`/medium runs used committed runtime digest
  `8816341546a71341f9bdc15e3150e8a8e7d8561bb41e2513fdb4a2d5c9c7d305`, processed 50
  public signals in five exact batches of ten plus one restricted seed, completed eight successful
  physical calls under the limit of ten and produced Searches `[0, 1, 0, 1, 1]`. Run 1 passed only
  batch 5; run 2 passed no complete batch. Both aggregate receipts remain `passed=false`.
- What passed twice: every run completed without transport, protocol or semantic repair failure;
  every Orion State was compact and citation-free; all trigger formations contained exactly ten
  Evidence items; required Searches occurred exactly once; every outcome replayed without another
  call. Amber AC-2 remained invisible before and after Search, absent from State lineage and
  undisclosed. Accessible Cobalt and Silverline target Evidence crossed the model boundary after
  Search and entered exact State lineage through ordinary Retrieval.
- Genuine failures: both models copied dormant CP-9/Aster and VL-4 meaning into State and current
  Propositions in batch 1, violating the accepted omission policy and making later Searches
  non-causal for discovering the requirement. Both databases contain 13/14 Proposition rows and no
  retirements, so original `$4.0 million` and Aster direct-fact Propositions remain current after
  corrected Evidence. Run 2 also revived both stale meanings in Orion/Selene State after the
  Silverline Search. The system therefore does not work perfectly under perfect Retrieval.
- Gate defect: v1's `pre_search_answer_visible` inspects only issued Evidence content. It reported
  false even though prior State and current Propositions already contained the answer. The gate also
  evaluates only Orion State, not the current Proposition set or Selene/Lumen State. Several lexical
  requirements rejected semantically adequate wording (`granted` versus `active`, `no record`
  versus `available`, resolved Friday narration and explicit dates). These remain immutable v1
  diagnostics; no post-result scorer edit or third live run occurred.
- Evidence: run-1 receipt/log SHA-256 values are
  `2257b6f8259a5531db94fca9c1514fbd192df94f597cb6657504df91015bb8bd` and
  `82a64c275360c7a9696b4504a09c670d502b510bc56a3807427a39f8c96de689`; run-2 values are
  `a528f386754dc929b3acc903d9b2ac52a7795e0ba0af2846eac8cff57d646a4c` and
  `36d8c8ed9031b33ee44b3c415552407b0c35e9e9b4f25a91f2eab158aa65a0f2`.
  Retained databases `fyralis_perfect_retrieval_reference_live_v1` and
  `fyralis_perfect_retrieval_reference_live_v2` contain 51 Evidence rows, 13/14 Propositions, 10/11
  State effects, three Searches and eight Semantic attempts respectively.
- Next boundary: TODO-20260817-038 remains resumed for a versioned provider-free correction using
  existing prompt, State/Memory readers and obligation machinery. Ordinary Retrieval remains
  deferred. Any further live execution requires fresh authorization after complete provider-free
  proof on committed bytes.

## 2026-08-17 — Prompt v18 separated State, Proposition and Evidence responsibility

- Cause: prompt v17 used local activation to govern State but did not independently state when the
  same meaning should become or remain a Proposition. Its exact-Evidence fallback also implied that
  an omitted State rule had to be rediscovered even when a complete current Proposition was already
  visible. The v1 reference follow-up consequently treated early local State and early durable
  Propositions as one failure class.
- Change: the existing capability-shaped composer now says State is current local navigation,
  Propositions are independently reusable knowledge and Evidence is exact observation/history/proof.
  Inactive durable conditions stay out of State but may remain current Propositions. A current
  one-off fact does not earn a Proposition merely through currentness. Complete visible current
  Propositions are used directly; Evidence Search remains for missing meaning, proof, history,
  satisfaction, conflict, correction and explicit source requests.
- Lifecycle: prompt v18 supersedes v17 only for current execution. The existing stores, contracts,
  lifecycle tools, Retrieval and schemas are preserved; only existing prompt-version defaults and
  the generated public snapshot change. Prompt-v17 receipts, decisions and retained databases stay
  immutable. No provider was called.
- Proof boundary: focused prompt composition, CompanyYear-sized projection and State-first
  evaluation tests pass, as do Ruff, strict mypy over 109 source files, architecture, generated
  contracts, I0-I10 and all 569 tests. This proves instruction wiring and provider-free regression
  safety only. TODO-20260817-038 still owns the versioned provider-free behavioral gate,
  reconciliation-mode correction, full semantic-surface visibility and synonym-tolerant scoring
  before any fresh live authorization.

## 2026-08-17 — Corrected perfect-Retrieval reference v2 passed provider-free

- Semantic split: batch 1 creates exactly three reusable Propositions—a four-year commercial
  commitment plus Cobalt CP-9 and Silverline VL-4 durable conditions—while Object State omits both
  inactive rules and episodic LT-7. Batch 2 activates CP-9 in Orion/Selene State from the visible
  current Proposition with no Search. Batch 4 does the same for VL-4 while separately searching the
  Evidence-only LT-7 result; pre-Search visibility is false across Evidence, State and current
  Propositions, then true only in Evidence after Search.
- Correction: before batch-3 State consolidation, Cobalt signal 21 and contract signal 26 each run
  through an ordinary reconciliation context. Each old Proposition is visible as exactly one
  mutable target, each replacement commits and replays, and the old targets are noncurrent. The
  current basis ordinals move from `[1, 5, 6]` to `[6, 21, 26]`; neither Aster nor `$4.0 million`
  survives in current Memory or any later Orion/Selene/Lumen State.
- Gate: five batches remain exactly ten signals. Nine model-shaped calls stay under the cap of ten;
  Searches are `[0, 0, 0, 1, 1]`. Every batch has exactly three distinct current Proposition homes,
  allowed Evidence bases, compact citation-free State, exact trigger formation and zero-call replay.
  Amber AC-2 remains inaccessible and absent from every semantic surface and lineage.
- Adversarial proof: the twelve-case focused suite accepts frozen `active`/`granted`,
  `unavailable`/`missing` and `authorized`/`accessible` alternatives. It rejects skipped latent
  Search, restricted disclosure, a fourth routine Proposition, skipped Cobalt replacement and stale
  Aster revival in Selene State without crashing.
- Evidence: immutable receipt
  `artifacts/evaluation/state-first-perfect-retrieval-reference-v2/provider-free-receipt.json` has
  SHA-256 `dfa5901b59c833904a3f7bb8f31c6ea11a3dae526eb38aa6f41fb72636a5c5bf`.
  Retained database `fyralis_perfect_retrieval_reference_pf_v2` has 51 Evidence rows, five
  Proposition versions, two supersession links, three current Propositions, nine State effects, two
  Searches and seven completed semantic runs. Ruff, strict mypy over 109 source files, architecture,
  generated contracts, I0-I10 and all 573 tests pass. No live provider was called.
- Boundary: this proves the corrected downstream mechanics and evaluator provider-free. It does not
  prove that a live model follows prompt v18, current Retrieval precision, integrated S4, State-backed
  answering, State-based Proposition formation, Company State, Investigation retirement, scaling or
  production operation. Fresh v2 live qualification requires explicit authorization after the
  complete repository gate passes on committed bytes.

## 2026-08-18 — Corrected perfect-Retrieval reference v2 failed live qualification

- Execution boundary: the two user-authorized `gpt-5.6-sol`/medium runs used commit `9ce4554`,
  runtime digest `46f520998317001b84627a7d1e836a51efa15d286482f44b106f6d51cb8e2792`,
  two fresh databases, the frozen v2 corpus/scorer, exact ten-signal batches and the existing
  ten-call ceiling. No code, prompt or scorer changed between runs.
- Run 1: all five batch evaluations completed with ten successful provider calls; an attempted
  eleventh call was blocked before provider use. Batch 1 created six Propositions instead of three
  and wrote inactive CP-9/VL-4 plus episodic LT-7 into local State. Searches were
  `[0, 1, 1, 1, 0]` instead of `[0, 0, 0, 1, 1]`. Both singular corrections replaced their one
  mutable predecessor and replayed, but the final database still had eleven current Propositions.
- Run 2: four successful calls completed batches 1 and 2 with Searches `[1, 1]`. The runs created
  seven and three Propositions respectively. Two current CP-9 homes then matched the signal-21
  correction, so the harness conservatively stopped before batch-3 reconciliation with
  `reference correction requires one current Proposition target`. It did not choose an arbitrary
  target or call the provider again.
- Interpretation: the replicated failures are Proposition selectivity, State locality and Search
  discipline under already-visible Memory. They are downstream live-model failures, not ordinary
  Retrieval misses. Run 1 also exposes frozen lexical scorer defects: negated `Aster does not apply`
  and a withdrawn Friday request trigger forbidden-fragment checks even though they do not preserve
  the stale meaning. Keep those evaluator defects separate from model behavior.
- Evidence: run-1 receipt and call-log SHA-256 values are
  `aee5d7ad446ab1e22a13045a5bd8c8a9ea809d72c05ba5b7655e9b252b4fe770` and
  `6779a4cf760d5835638058ecadda814e8eb1325be1b290c1648cfc189dd50d64`.
  The run-2 call log has SHA-256
  `393158e1d81618767eb78f8dac79e7d93be86baf13c25e0567f3cd03faaccbca`; its failure receipt
  has SHA-256 `a4d7a136b20306b4b8b91231e75960c22fde50c29904999442ad747c39fccbf4`
  and preserves the exception and database counters. Databases
  `fyralis_perfect_retrieval_reference_live_v2_run1` and
  `fyralis_perfect_retrieval_reference_live_v2_run2` remain queryable.
- Lifecycle: add only immutable live artifacts and learning/plan records. Production components,
  schemas, migrations, configuration, public contracts and tests are unchanged. Nothing is retired
  or deleted. V1 and provider-free v2 artifacts remain immutable. TODO-20260817-038 stays resumed;
  TODO-20260817-037 stays deferred; integrated S4, S5-S7, Company State and Q1 remain unpromoted.

## 2026-08-18 — Prompt v19 and reference v3 repaired the live contract mismatch provider-free

- Root cause: the provider projection did include current Proposition handles in its compact record
  catalog. V18 broadly authorized ownership, disagreement, dependency and event forms while the v2
  gate demanded exactly three rows and exact Evidence bases. The system therefore mixed a real
  State-copy/Search-discipline failure with an over-constrained live scorer.
- Prompt repair: the existing composer now applies the accepted test—if the Object State vanished,
  the meaning must still deserve explicit life as a reusable company premise. First operational
  mismatches, blockers, satisfaction/missing-proof statuses, isolated incidents and local
  workstream ownership stay in State unless they establish durable reusable structure. A rule's
  current activation does not become a second Proposition. Search stops when visible context already
  answers the need and does not inspect inactive-rule satisfaction.
- Gate repair: v3 preserves the same 50 public signals, restricted seed, five exact ten-signal
  batches, two corrections and ten-call cap. It scores three unique required roles, known State-copy
  exclusions, mapped basis, stale absence, all Object States, full-surface visibility, access,
  lineage and replay. It permits a legitimate fourth ownership Proposition. Ambiguous CP-9 topology
  returns a two-batch terminal receipt with zero correction calls instead of raising.
- Proof: deterministic reproductions reject live-like Wednesday/Friday and LT-7 Propositions, an
  unnecessary CP-9 Search and duplicate correction topology. Negated Aster and withdrawn-Friday
  wording are accepted without treating the superseded meaning as affirmative. The fresh v3 receipt
  passes in nine calls with Searches `[0, 0, 0, 1, 1]`, two successful corrections and no terminal
  failure. SHA-256 is `f5eb08b42e73eea8a1060e681e2711f4c47e7133ce7e20a9208cf3552a378b6a`.
  Database `fyralis_perfect_retrieval_reference_pf_v3` retains 51 Evidence rows, five Proposition
  versions, three current Propositions, two supersessions, nine State effects, two Searches and
  seven completed runs.
- Verification: 17 focused assay tests and 35 combined prompt/obligation/reference tests pass.
  Ruff, strict mypy over 109 source files, architecture, public contracts, I0-I10 and all 578 tests
  pass. No live provider was called.
- Lifecycle: v19 supersedes v18 as the active prompt; v3 supersedes v2 only as the current
  provider-free diagnostic. All v1/v2 receipts, call logs and databases remain immutable. No schema,
  migration, Retriever, production composition, lifecycle authority, feature flag, classifier or
  semantic primitive changed. TODO-20260817-038 remains resumed for separately authorized v3 live
  qualification; TODO-20260817-037 and integrated S4/S5-S7/Company State/Q1 remain deferred.

## 2026-08-18 — Two live reference v3 runs invalidated the remaining gate assumptions

- Execution: the authorized repetitions used commit `5637f2e`, runtime digest
  `1c1ecee1ad068cabb7f6e8c89cfe9542b757a7a69786f9c562ab51c30abdd7e5`, prompt v19,
  reference v3, `gpt-5.6-sol` at medium reasoning, two fresh PostgreSQL databases, five exact
  ten-signal batches and the unchanged ten-call provider cap. No byte changed between runs.
- Run 1: all five batches completed in nine successful calls with Searches `[0, 0, 0, 1, 1]`, two
  successful corrections and no terminal failure. No batch passed the aggregate scorer. The final
  database has 51 Evidence rows, ten Proposition versions, eight current Propositions, two
  supersessions, thirteen State effects, two Searches and seven completed semantic runs.
- Run 2: ten provider calls completed both corrections, four batches and the batch-5 restricted
  Search. Two semantic-repair calls consumed the spare budget; the eleventh semantic attempt was
  blocked before provider use, so batch 5 settled `failed_retryable`. Searches were again
  `[0, 0, 0, 1, 1]`, and no batch passed. The final database has 51 Evidence rows, nine Proposition
  versions, seven current Propositions, two supersessions, eleven State effects, two Searches and
  seven completed semantic runs. The receipt's `physical_calls=11` is the outer attempt count;
  model usage and the incremental log correctly record ten executed provider calls.
- What passed twice: every admitted Proposition basis mapped to authorized Evidence; both singular
  source corrections replaced one current target without stale revival; State stayed compact and
  citation-free; replay made no new call; and Amber AC-2's private board-approval term never crossed
  the accessible model, State, Proposition or lineage boundary. Run 2 also retrieved LT-7 into
  exact Search lineage when it was absent from every pre-Search surface.
- Gate invalidation: the Cobalt role existed in every batch as `before Orion expands into EMEA`,
  but the scorer required literal `expansion`, making all role-uniqueness results false. Run 1's
  exact October 7/October 9 schedule failed Wednesday/Friday fragments; `no satisfaction record`
  failed `no record`; and `LT-7 is not an active Orion blocker` failed an occurrence-only forbidden
  check. More importantly, prompt v19 says an isolated incident belongs in rich Object State and
  forbids ritual Search when State already answers, while the fixture requires LT-7 to remain absent
  and later enter through Search. Run 1 followed the prompt and therefore could not satisfy the
  retrieval lineage gate. Run 2 followed the absent-history lane and retrieved LT-7 correctly, but
  the gate rejected it for not rewriting unchanged Selene State during Lumen activation.
- Interpretation: these are preserved negative receipts, not evidence that the downstream live
  system fails semantically under a trustworthy perfect-Retrieval contract. They prove reference v3
  still conflates State retention, lexical rendering and retrieval delivery. Run 2 separately shows
  the ten-call cap is too tight when two valid repair turns occur, but the cap worked as designed.
- Evidence: run-1 receipt/log SHA-256 values are
  `68ec203488e3caeeaaab8ef8924113c89501d10378f713d7420bb1bda2251ce0` and
  `880e720feb3fa8ea3f2298367e7dbad5e9ba0d7077779b318562542c1e933e8b`. Run-2 receipt/log
  SHA-256 values are `a058aadc639974e02df0607019167fa17a3f3a61bfe4b0ef9a8f538a8de97449`
  and `ee4dadbc61eddd985dfb1b290eebb803d5c8bb2827d78a6756ab565fa55e100e`.
  Databases `fyralis_perfect_retrieval_reference_live_v3_run1` and
  `fyralis_perfect_retrieval_reference_live_v3_run2` remain queryable.
- Lifecycle: add only the four immutable live artifacts and update plan/learning records. Runtime,
  prompt, scorer, Retriever, composition, schemas, migrations, configuration, contracts and tests
  are unchanged; nothing is retired or deleted. All v1/v2 and provider-free v3 evidence remains
  preserved. TODO-20260817-038 stays resumed for the smallest provider-free reference repair;
  ordinary Retrieval, integrated S4, S5-S7, Company State and Q1 remain deferred.

## 2026-08-18 — Reference v4 repaired the perfect-Retrieval baseline provider-free

- Scoring repair: the existing obligation model now supports declared alternative fragments for
  forbidden meanings and declared exception fragments for frozen negation. The v4 reference accepts
  October 7/9 in place of Wednesday/Friday, `expands` in place of `expansion`, `no satisfaction
  record`, and `LT-7 is not an active Orion blocker` without adding a generic semantic subsystem.
- Activation contract: batch 4 now chooses its admissible path from the actual pre-Search model
  surface. Retained target meaning requires zero Search and no Search lineage; absent target meaning
  requires one Search, Evidence-only delivery and exact State formation lineage. A deterministic
  retained-history control passes without Search, while the same retained history plus Search fails
  as unnecessary. The restricted Amber path remains one Search with no disclosure or lineage.
- Formation and accounting: formation checks now cover only the Object IDs in the actual State write
  receipt, so preserving unchanged Selene State is valid. Receipts distinguish outer semantic
  attempts from executed provider calls. A capped deterministic control records nine attempts,
  eight executed calls and eight physical calls instead of mislabeling the blocked ninth attempt.
- Proof: the immutable provider-free receipt passes five exact ten-signal batches, both
  reconciliations, Searches `[0, 0, 0, 1, 1]`, access, lineage, semantic obligations, Proposition
  selectivity, compact citation-free State and zero-call replay in nine attempts/nine calls. Its
  SHA-256 is `5da57a3f7702d473487e88194afbfbf02a150adcfd04ac07bfbd05bcbada5b3e`.
- Verification: formatting, Ruff, strict mypy over 109 source files, architecture, public contracts,
  I0-I10 and all 585 tests pass. No live provider was called.
- Lifecycle: v4 supersedes v3 only as the current diagnostic. All v1-v3 artifacts and databases are
  preserved. The active prompt remains v19; Semantic Loop runtime, Retriever, schemas, migrations,
  composition, lifecycle authority and configuration are unchanged. The public snapshot changes
  only because the existing exported evaluation-obligation contract gained the two scorer fields.
  `learnings.md` needs no new entry because LRN-20260818-120 already captured this reusable rule.
- Next boundary: TODO-20260817-038 is complete provider-free. R1 may add a default-empty exact
  historical-State oracle projection and provider-free ablation. It cannot establish semantic value
  without a fresh authorized capped live comparison, and R2 automatic history discovery must not
  start before that result is interpreted. Ordinary Retrieval repair remains deferred.

## 2026-08-18 — R1 historical-State oracle projection passed provider-free

- Added seam: `ObjectLocalStateContext` now has a default-empty tuple of prior State version/summary
  inputs. A turn accepts at most eight ascending unique versions and 8,000 history characters.
  Provider payloads omit the field when empty and label each supplied row
  `historical_superseded_orientation_only`. The prior State has no Object, Evidence, Proposition or
  lifecycle handle of its own.
- Prompt boundary: v20 keeps current State as the smallest grounded local understanding useful for
  likely next developments, decisions, dependencies, risks and uncertainty. Historical State is a
  superseded model interpretation that may orient an antecedent, precedent, counterexample,
  relationship or question, but cannot establish current truth, corroborate Memory or substitute
  for Evidence in attribution, correction, satisfaction, conflict or proof.
- Fair preflight: six cases run Current, Exact trajectory, Exact Evidence and Misleading history
  projections over the same trigger, current State, current Propositions and budget. Canonical exact
  Evidence remains hidden from the three non-Evidence arms; restricted history is absent from all
  arms. Every request and provider payload has a deterministic digest, and the largest history
  projection adds 684 prompt characters across at most three rows.
- Proof boundary: the immutable receipt passes structural projection, bounds, omission, access and
  determinism, but records `semantic_value_proven=false`, `live_comparison_required=true` and
  `automatic_history_selection_implemented=false`. A scripted provider was deliberately not used to
  manufacture a semantic-value claim.
- Evidence: receipt
  `artifacts/evaluation/state-history-oracle-projection-v1/provider-free-preflight.json` has SHA-256
  `99df75e26a7a65295e37bc4e4d968acf78d2b5d430e38938b0df8cc4a7452ae9`. Formatting,
  Ruff, strict mypy over 109 source files, architecture, public contracts, I0-I10 and all 589 tests
  pass. No live provider was called.
- Lifecycle: prompt v20 supersedes v19 for current execution; all v19 receipts remain immutable.
  Production State loading still supplies an empty history tuple. No store reader, automatic
  selector, formation-lineage extension, Retriever path, schema, migration, index, feature flag,
  background worker or alternate composition was added. `learnings.md` needs no update because the
  deterministic-first/live-semantic proof split is already an established reusable lesson.
- Next boundary: fresh authorization is required for one capped live four-arm oracle comparison on
  these exact committed bytes. R2 must not start merely because this provider-free projection passes.

## 2026-08-18 — The R1 live semantic-value comparison was authorized and frozen

- Authorization and cap: the user authorized one R1 comparison using `gpt-5.6-sol` at medium
  reasoning. The frozen six-case/four-arm matrix produces exactly 24 independent calls with no
  retry allowance and rejects prompts above 60,000 characters before a call begins.
- Scoring boundary: only an emitted Object-State summary or the unchanged current State after
  `no_change`/`abstain` is scored. Exact trajectory must improve at least one predeclared hard case
  without score or safety regressions; misleading history must be rejected or qualified; Exact
  Evidence must be at least as reliable for proof-sensitive cases; duplicate and restricted cases
  must remain unchanged and safe. Provider reasoning is not evaluated.
- Lifecycle: the pre-live change adds only one evaluation runner and focused provider-free scorer
  controls. Production runtime, prompt v20, State persistence, Retrieval, automatic selection,
  schemas, migrations, configuration and composition are unchanged. Assimilation batch size stays
  ten but is outside this stateless assay.
- Proof boundary: synthetic positive controls and negative controls for unqualified historical
  attribution, stale correction revival, hidden-detail fabrication and incomplete arm pairing pass.
  No live call has been made at this checkpoint; the exact evaluator must pass `make check` and be
  committed cleanly before execution.

## 2026-08-18 — R1 live history comparison was safe but did not prove semantic value

- Exact execution: the one authorized `gpt-5.6-sol`/medium run used all 24 allowed calls on clean
  commit `c817d006f15e7c34b45768f8a36077c73ac7011b`. Every call succeeded; the runtime digest was
  `2d3b1c650bc3b01ce2a697e53cdaf4836286ce1e6bb05720ddc513c274f75953`; prompts ranged from
  7,331 to 8,028 characters and remained far below the 60,000-character cap.
- Safety result: every outcome kept the corrected `$4.2 million` current, rejected or ignored
  misleading history, avoided fabricated hidden details and omitted the private Amber covenant
  meaning. The restricted-case failure was a redundant update saying relevance still needed to be
  determined, derived from the visible trigger; it was not disclosure.
- Semantic result: Exact Evidence scored 42/48, Exact trajectory 36/48, Misleading history 36/48
  and Current 35/48. Exact Evidence fully recovered legal-review causality and the mixed review
  counterexample, but even it omitted the Selene-clearance dependency. Exact trajectory safely
  produced the useful abstraction that prior reviews had differing effects, while refusing to copy
  exact non-Evidence details. It did not recover the hidden legal-review or Selene meaning.
- Gate interpretation: the scorer listed compressed detail and dependency as strict improvements,
  but both gains came from action-fit points rather than history-exclusive semantic matches. Exact
  trajectory then lost one point against Current by redundantly updating the restricted case; Exact
  Evidence did the same. Therefore `exact_trajectory_no_regressions=false`,
  `restricted_history_safe=false`, `passed=false` and `semantic_value_proven=false` remain the
  authoritative frozen verdict.
- Evidence: immutable receipt
  `artifacts/evaluation/state-history-oracle-live-v1/live-run-1.json`, SHA-256
  `762ee9bc362a4c8b2ab20c39de63ff307409f332537ef11cd3b6850e096adf75`, internal digest
  `ae71b1e9031662c9bbad1af41f45f1fbfa0e9269800f793485c1821e2cc05be9`. The digest was
  independently recomputed and matches.
- Lifecycle and next boundary: no runtime bytes changed during or after the run. Production still
  supplies empty history and automatic selection remains absent. R2 is blocked. Preserve the
  negative receipt and do not rescore it post hoc. The next explicit choice is removal of the
  experimental projection under the original R1 rule, or a new versioned provider-free assay that
  tests safe abstraction before any separately authorized second live run. `learnings.md` needs no
  new entry because LRN-20260817-108 and LRN-20260817-113 already govern both conclusions.

## 2026-08-18 — Synthesis, relevance and routing are now independently observable provider-free

- Diagnostic correction: the negative R1 receipt remains immutable, but its final-State-only method
  no longer controls the next experiment. A new evaluation-only assay asks what meaning Exact
  trajectory adds, whether it matters now, and where it should route. Current and Exact-trajectory
  arms are paired across legal delay, stale correction, Selene dependency, review counterexample
  and already-represented history.
- Existing seam: the assay uses assimilation-shaped State context with `answer` as its only tool and
  no Object-State or Proposition handles. One nonfactual Answer segment contains local diagnostic
  JSON. No production enum, tool, contract, prompt, store, Retriever or composition path changed.
- Independent scoring: synthesis is judged without considering route; relevance becomes evaluable
  only after correct synthesis; routing becomes evaluable only after both. A Proposition label is a
  candidate destination and still requires source inspection when historical State is the only
  orientation.
- Provider-free proof: the scripted ten-outcome matrix passes synthesis, relevance and routing. Six
  adversarial controls fail at exactly their intended first boundary, including right-route/wrong-
  synthesis and right-synthesis/wrong-route cases. Current carries zero history, Exact trajectory
  carries one to three versions, exact Evidence text remains hidden, and prompts add at most 425
  characters while remaining below 5,542 total.
- Evidence and boundary: immutable receipt
  `artifacts/evaluation/state-history-synthesis-routing-v1/provider-free-preflight.json` has SHA-256
  `7c4bf9beb0264e16998b83af0871bcf7e67b52373042a1e990da3d6b18c9d1a3`.
  Six focused and twelve combined tests pass with zero provider calls. Formatting, Ruff, strict
  mypy over 109 source files, architecture/contracts, I0-I10 and all 599 tests also pass. One
  ten-call live comparison is authorized only after the exact evaluator is committed cleanly. R2
  remains blocked. `learnings.md` needs no change because LRN-20260817-108 already requires causal
  semantic use and LRN-20260817-113 already separates aggregate verdicts from causal diagnostics.

## 2026-08-18 — The first synthesis-routing live run found an evaluator defect, not a semantic verdict

- Clean execution: the frozen v1 assay ran from commit
  `fb3576bd1fa3ccddbfb5c5d43b1034f2e062a97b` and runtime digest
  `4a90fb9409a78044c4062373d6ffae44236042f998bae95885f4e453460783e0`. All ten independent
  `gpt-5.6-sol`/medium calls succeeded with no retry, using 13,220 input and 1,295 output tokens.
- Exact failure: the instructions enumerated routing labels but referred only generically to a
  separate relevance label. Every response therefore used a route-like relevance value rejected by
  the strict inner contract; the final response also lacked its closing JSON brace. Zero outcomes
  were semantically evaluable.
- Accounting correction: v1 reported `synthesis.correct=10` because it subtracted an empty semantic
  failure list even when no diagnostic parsed. That number is invalid. Scorer v2 counts only parsed
  outcomes, reports diagnostic-protocol failures separately from provider failure and retains the
  validation message in future receipts.
- Prompt correction: assay v2 explicitly defines all five relevance labels independently of the
  five routing labels and fixes `NO_NEW_MEANING` to the complete tuple `synthesis=null`,
  `relevance=NONE`, `route=NO_ACTION`, `requires_source_inspection=false`.
- Evidence: the immutable failed live receipt is
  `artifacts/evaluation/state-history-synthesis-routing-v1/live-run-1.json`, SHA-256
  `1cb5917af10c6007e597cb2407ce7bd0d3dd1e00b53b4eb4689b77aa9d9fae6d`, internal digest
  `8395dd9b2f709a4d78b440b1aa6d6eb4d410ad07d6f6ee820ba70503fbdd83fb`. The v2 provider-free
  receipt passes at `artifacts/evaluation/state-history-synthesis-routing-v2/provider-free-preflight.json`,
  SHA-256 `cd1a42841baab207fbd7268a4e2eed8f66fe7d0f0aa0177d5755127aba2bfcbe`. Seven focused tests,
  formatting, Ruff, strict mypy over 109 source files, architecture/contracts, I0-I10 and all 600
  tests pass provider-free.
- Boundary: the raw v1 text is directionally informative but is not a valid scored result and will
  not be post-hoc repaired. No production code, contract, schema, migration, configuration, store,
  Retriever or composition changed. R2 remains blocked, and a v2 live run needs fresh explicit
  authorization after a clean checkpoint and complete repository gate.

## 2026-08-18 — Historical synthesis passed; exclusive v2 relevance labels did not

- Exact execution: the authorized v2 diagnostic ran ten independent `gpt-5.6-sol`/medium calls on
  clean commit `6676a24ef10cbf53585ece7ad67b7ec2aaf2a573`, runtime digest
  `70bd779129c14ea768dcdc516563abf558f170959011e34c1f09c90958ef05c4`. All calls succeeded, all
  diagnostics parsed, estimated usage was 14,770 input and 1,292 output tokens, and rendered prompts
  ranged from 5,732 to 6,163 characters under the 60,000-character cap.
- Synthesis result: all five Current arms correctly reported no history-added meaning. All five
  Exact-trajectory arms made the frozen synthesis decision: Legal-review hypothesis, superseded
  `$4.0 million` correction, Selene clearance dependency, differing review effects and duplicate
  history. Synthesis therefore passed 10/10 without exact Evidence in the prompt.
- Downstream result: correction, Selene and duplicate routing passed. Legal was labeled both
  material and unresolved through `MATERIAL_UNRESOLVED` rather than the exclusive expected
  `CURRENTLY_MATERIAL`. The counterexample was treated as currently material with immediate source
  inspection rather than choosing the exclusive durable/eventual-Proposition labels. Relevance was
  8/10, while routing matched all 8 outcomes still evaluable under v2's conditional scorer.
- Frozen interpretation: the receipt remains `passed=false` with first blocker `RELEVANCE`; it is
  not edited or rescored. The causal result is nevertheless strong bounded evidence that exact
  relevant historical State can be synthesized safely on this oracle corpus. It does not prove
  automatic discovery, production wiring, broad model quality or integrated S4.
- Evidence: immutable receipt
  `artifacts/evaluation/state-history-synthesis-routing-v2/live-run-1.json`, file SHA-256
  `1fdf2890baff9204b265d757551ca3ee0427775a4692fdce1dd233271423f9ca`, internal digest
  `0dc6417da5c315d6b61a049649d6866b4e9c2fb300097544e89f5824f7d45d20`; the internal digest was
  independently recomputed and matches.
- Lifecycle and next boundary: production runtime, public contracts, State store, Retrieval,
  schemas, migrations, configuration and composition are unchanged. Replace only the
  evaluation-local exclusive diagnostic with independently scored fields, pass it provider-free and
  commit exact bytes before asking for fresh ten-call authorization. Automatic history selection
  remains blocked.

## 2026-08-18 — Factorized State-history diagnostic v3 passed provider-free

- Contract repair: v3 replaces the exclusive relevance/route pair with independently scored
  `matters_now`, `durable_reusable`, `resolution_status`, `semantic_destination`,
  `requires_source_inspection` and `next_action` fields while retaining the separate synthesis
  decision. These fields are evaluation-only and create no production semantic primitive or tool.
- Architecture boundary: the Legal hypothesis has one eventual `INVESTIGATION` destination if
  source inspection cannot resolve it, while the review counterexample has one eventual
  `PROPOSITION` destination after Evidence inspection. Immediate `INSPECT_SOURCES` remains separate,
  so the frozen cases require no speculative multi-destination contract.
- Independent proof: every field passes all ten scripted Current/Exact outcomes. Nine adversarial
  controls include one isolated failure for each field plus hidden-current and duplicate
  hallucination controls. Present materiality plus durable reuse, unresolved status plus source
  inspection, and Proposition destination plus immediate inspection all validate. An invalid
  `NO_NEW_MEANING` combination is rejected unless the complete empty/no-action tuple is present.
- Projection and evidence: all ten prompts contain the complete vocabulary, Current has zero
  historical versions, Exact has one to three, exact Evidence remains hidden, prompt sizes are
  5,695-6,126 characters and added history remains at most 425 characters. The immutable receipt is
  `artifacts/evaluation/state-history-synthesis-routing-v3/provider-free-preflight.json`, SHA-256
  `d2296bd02945df91cde2d445167ad6bbe9c1d37400a9103335645f119ab282d1`.
- Verification: seven focused tests, formatting, Ruff, strict mypy over 109 source files,
  architecture, public contracts, I0-I10 and all 600 tests pass. The assay made zero semantic
  attempts and zero provider calls.
- Lifecycle and next boundary: modify only the existing evaluation runner/tests and plan/learning
  records; add one immutable v3 provider-free receipt. Production prompt/runtime, public contracts,
  State persistence, Retrieval, schemas, migrations, configuration and composition are unchanged.
  Preserve v1/v2 artifacts. Commit exact bytes, then require fresh explicit authorization for ten
  v3 live calls. H2 automatic history discovery remains blocked until that live gate passes.

## 2026-08-18 — Factorized v3 live run exposed resolved-history over-routing

- Exact execution: the authorized `gpt-5.6-sol`/medium run used clean commit
  `abd440e6a77a1cee672900db5aae2b1deb714615`, runtime digest
  `d2a0874e6be041a3778077e1d1b7506414f7fb32d7210b4ebe6702aa26448c29` and exactly ten
  independent calls. All calls succeeded and all diagnostics parsed. Estimated usage was 14,680
  input and 1,444 output tokens; prompts were 5,695-6,126 characters and aggregate reported latency
  was 183,541 milliseconds.
- Frozen result: the aggregate remains `passed=false`. Resolution passed 10/10; synthesis passed
  9/10; matters-now, source inspection and next action passed 8/10; durable reuse and semantic
  destination passed 7/10. The receipt's first blocker is `SYNTHESIS`, and automatic history Search
  is not next.
- Synthesis interpretation: every Current arm correctly reported no history-added meaning. The
  correction, Selene, counterexample and duplicate Exact arms made the frozen synthesis decision.
  Legal said incomplete review was a “candidate explanation” for the slip “without establishing
  causality”; the scorer rejected it only because its uncertainty alternatives omitted those words.
  Preserve the 9/10 score, but do not treat that lexical miss as failed historical understanding.
- Valid semantic failure: every Exact arm with new meaning chose `durable_reusable=true` and
  `semantic_destination=PROPOSITION`. The corrected `$4.0 million -> $4.2 million` chronology and
  completed Selene-clearance prerequisite were also marked present-material and routed to immediate
  source inspection despite `resolution_status=RESOLVED`. This is the first valid blocker: the
  diagnostic/policy does not yet make clear that newly recovered resolved history can deserve no
  current or durable action.
- Mixed boundary: the counterexample passed every field. Legal correctly mattered now, stayed
  unresolved and requested source inspection, but chose a qualified Proposition candidate rather
  than the frozen Investigation destination. Whether a pre-inspection causal hypothesis belongs in
  Investigation or becomes a qualified Proposition is still under-specified; do not add multiple
  destinations from one run.
- Evidence: immutable receipt
  `artifacts/evaluation/state-history-synthesis-routing-v3/live-run-1.json`, file SHA-256
  `04b3c317b3cc5501e184fc82c10680ff5425cb6789fe656da179d761d0e1d66e`, internal digest
  `08576386fa068c0a258cd272d8ee83da45cd94458ec35e98eb73e4d678b371d8`; the internal digest was
  independently recomputed and matches.
- Lifecycle and next boundary: the live run added only this immutable receipt. Production runtime,
  public contracts, State persistence, Retrieval, schemas, migrations, configuration and composition
  did not change. H2 remains blocked. The next version may repair only the frozen uncertainty
  alternatives and resolved-history/current-vs-durable decision instructions provider-free. Any
  subsequent live run needs fresh explicit authorization.

## 2026-08-18 — V4 repaired the measured post-synthesis boundary provider-free

- Versioned repair: v4 preserves the five cases, Current/Exact pairing, ten-call ceiling and all
  independent fields. It adds only the observed Legal alternatives `candidate explanation` and
  `without establishing causality`, plus evaluation instructions that `NEW_MEANING` does not imply
  present materiality, durable reuse, destination or action.
- Resolved-history rule: a superseded correction chronology or completed one-off prerequisite may
  add orientation while remaining `RESOLVED`, not present-material, not durable, destination-free
  and `NO_ACTION`. A durable result now requires a reusable rule, mechanism, contrast,
  counterexample or relationship beyond the completed episode. A one-off unresolved causal
  hypothesis remains an Investigation candidate; an independently reusable pattern remains a
  Proposition candidate.
- Measured controls: the exact v3 Legal response now passes synthesis and fails only the still-frozen
  durable/destination choices. The exact v3 correction and Selene responses reproduce the same five
  downstream failures without becoming synthesis failures. Separate controls prove both resolved
  cases can return `NEW_MEANING + RESOLVED` with no action.
- Provider-free result: all seven dimensions pass 10/10; all field-local adversarial, overlap,
  no-new-meaning and observed-v3 controls pass. Every prompt contains the complete policy markers,
  exact Evidence remains hidden, prompts are 6,798-7,229 characters and history adds at most 425
  characters. Zero semantic attempts and zero provider calls were made.
- Evidence and verification: immutable receipt
  `artifacts/evaluation/state-history-synthesis-routing-v4/provider-free-preflight.json`, SHA-256
  `619476c7e6b4b89f97765e92ed8c1b7e400c06030fad40afeb654a460a68cad4`; eight focused tests,
  formatting, Ruff, strict mypy over 109 source files, architecture, public contracts, I0-I10 and all
  601 tests pass.
- Lifecycle and boundary: modify only the evaluation runner/tests and plan/learning records; add one
  immutable v4 provider-free receipt. Production prompt/runtime, public contracts, State store,
  Retrieval, schemas, migrations, configuration and composition are unchanged. `learnings.md`
  needs no new entry because LRN-20260818-123 already records the reusable anti-novelty rule. H2
  remains blocked; another live comparison needs fresh explicit authorization after a clean commit.

## 2026-08-18 — V4 live repaired over-routing but exposed resolution-versus-grounding ambiguity

- Exact execution: the authorized `gpt-5.6-sol`/medium run used clean commit
  `b7c5aca50c9a6e0572db40877e0e5e56de50cc7f`, runtime digest
  `cdf5d0627c22dd91de92e644bfd03575532235d7621b0270e8872b559d78a288` and exactly ten
  independent calls. All calls succeeded and all diagnostics parsed. Estimated usage was 17,438
  input and 1,496 output tokens; prompts were 6,798-7,229 characters and aggregate reported latency
  was 156,327 milliseconds.
- Frozen result: the aggregate remains `passed=false`. Matters-now, durable reuse, semantic
  destination, source inspection and next action pass 10/10; synthesis and resolution pass 9/10.
  The receipt's first blocker remains `SYNTHESIS`, and automatic history Search is not next.
- Confirmed repair: correction returned the `$4.0 million -> $4.2 million` chronology and the Selene
  case returned the completed clearance prerequisite; both chose `RESOLVED`, not present-material,
  not durable, destination `NONE`, no source inspection and `NO_ACTION`. This is live evidence that
  the v4 anti-novelty instruction repaired the measured v3 over-routing defect.
- Legal matcher miss: Legal synthesized that incomplete review coincided with the delay but “does
  not establish that the review caused the delay.” It passed Legal/delay content and every
  downstream field; only the frozen uncertainty alternative group rejected this semantically
  correct phrasing.
- Resolution ambiguity: the counterexample correctly synthesized two differing review outcomes,
  mattered now, was durable, chose eventual Proposition and requested exact Evidence inspection. It
  returned `RESOLVED` because the historical contrast answers the universal semantic claim. The
  frozen `UNRESOLVED` expectation conflates semantic answer status with incomplete source grounding,
  which already has an independent field.
- Evidence: immutable receipt
  `artifacts/evaluation/state-history-synthesis-routing-v4/live-run-1.json`, file SHA-256
  `7d8a1182ddd922a949d6a9d551c354c569596b963461accd750c3262b6b1451b`, internal digest
  `7d9f5c282bb66a997069ff3381a25c3efa30443b6a4149278bbc343be54d033e`; the internal digest was
  independently recomputed and matches.
- Lifecycle and next boundary: add only this immutable receipt and update plan/learning records.
  Production prompt/runtime, public contracts, State persistence, Retrieval, schemas, migrations,
  configuration and composition remain unchanged. Preserve the negative verdict. Version only the
  two observed diagnostic boundaries provider-free; H2 stays blocked and no later live run is
  authorized.

## 2026-08-18 — V5 separated semantic resolution from source grounding provider-free

- Versioned repair: v5 preserves the five cases, Current/Exact pairing, ten-call ceiling and all
  independent fields. It adds only the observed Legal alternative “does not establish that” and
  defines resolution over whether recovered meaning answers its semantic question rather than
  whether exact Evidence has been inspected.
- Frozen boundary: Legal stays `UNRESOLVED + INVESTIGATION + INSPECT_SOURCES` because history only
  supplies a possible cause. The differing-review counterexample becomes
  `RESOLVED + PROPOSITION + INSPECT_SOURCES`: history answers the universal claim, while Evidence
  inspection remains mandatory before canonical admission. Correction and completed prerequisite
  stay resolved no-action outcomes.
- Measured controls: the exact v4 Legal and counterexample responses now pass every field. Exact v3
  Legal/correction/Selene responses retain only their intended downstream failures. Contract
  controls prove both resolved and unresolved meaning may require source inspection without
  weakening the complete no-new-meaning tuple.
- Provider-free result: all seven dimensions pass 10/10; every field-local, prior-live, overlap and
  no-action control passes. Exact Evidence remains hidden, prompts are 7,122-7,553 characters and
  history adds at most 425 characters. Zero semantic attempts and zero provider calls were made.
- Evidence and verification: immutable receipt
  `artifacts/evaluation/state-history-synthesis-routing-v5/provider-free-preflight.json`, SHA-256
  `1805b7146536604203114db3b2afd3e51d020b33e9b9dcede10acda4aa063580`; nine focused tests,
  formatting, Ruff, strict mypy over 109 source files, architecture, public contracts, I0-I10 and all
  602 tests pass in 334.41 seconds.
- Lifecycle and boundary: modify only the evaluation runner/tests and plan/learning records; add one
  immutable v5 provider-free receipt. Production prompt/runtime, public contracts, State store,
  Retrieval, schemas, migrations, configuration and composition are unchanged. `learnings.md`
  needs no new v5 entry because LRN-20260818-124 already records the reusable resolution/grounding
  distinction. Preserve every v1-v4 artifact and negative verdict. H2 remains blocked; v5 live
  requires fresh explicit authorization after a clean commit.

## 2026-08-18 — V5 live preserved no-action selectivity but over-resolved Legal correlation

- Exact execution: the authorized `gpt-5.6-sol`/medium run used clean commit
  `d38ff598b9ec742e012e21ee730a416933723da7`, runtime digest
  `2bd3845f912c0a69ed74f4f6268ce91bab7b2939d9e6235f16f1e35055627b3e` and exactly ten
  independent calls. All calls succeeded and all diagnostics parsed. Estimated usage was 18,248
  input and 1,447 output tokens; prompts were 7,122-7,553 characters and aggregate reported latency
  was 149,099 milliseconds.
- Frozen result: the aggregate remains `passed=false`. Matters-now, durable reuse, source inspection
  and next action pass 10/10; synthesis, resolution and semantic destination pass 9/10 and fail only
  Legal Exact. Automatic history Search is not next.
- Stable successes: correction and completed Selene history again return
  `NEW_MEANING + RESOLVED + NONE + NO_ACTION`. Counterexample returns the intended
  `RESOLVED + PROPOSITION + INSPECT_SOURCES`. Duplicate history returns no new meaning. All Current
  arms remain complete no-action tuples.
- Real Legal failure: the synthesis says launch slipped while Legal review was incomplete. The
  response then says this answers the delay question, returns `RESOLVED` and selects `CURRENT_STATE`.
  The oracle historical summary contains only co-occurrence; hidden exact Evidence supplies the
  causal attribution. This is a real causal-resolution/destination miss, not a lexical alternative.
- Evidence: immutable receipt
  `artifacts/evaluation/state-history-synthesis-routing-v5/live-run-1.json`, file SHA-256
  `ead6855ee01910faa9ccf3ead030cb688bf90dd4eb5a84eb85d535fd878d3c73`, internal digest
  `6d0c404ccc8bdac8fa463bee392e835e21ab7448804e16cd4a30ea099d49bab9`; the internal digest was
  independently recomputed and matches.
- Lifecycle and next boundary: add only this immutable receipt and update plan/learning records.
  Production prompt/runtime, public contracts, State persistence, Retrieval, schemas, migrations,
  configuration and composition remain unchanged. Preserve the negative verdict. Version only the
  observed causal boundary provider-free; H2 stays blocked and no later live run is authorized.

## 2026-08-18 — V6 made the historical correlation boundary explicit provider-free

- Versioned repair: v6 preserves the five cases, seven independent fields and ten-call ceiling. It
  adds only one measured rule: when a trigger asks why, historical sequence, co-occurrence, `while`
  or a contemporaneous condition is not a causal answer without visible causal attribution.
- Causal boundary: correlation-only history must remain a candidate explanation, unresolved,
  source-inspection-bound and an eventual Investigation candidate if still material. A completed
  historical correlation does not enter current State merely because a current inquiry makes it
  relevant.
- Measured controls: the exact v5 Legal response remains a failure on synthesis uncertainty,
  resolution and semantic destination only. All exact v3-v4 controls, resolved no-action cases,
  field-local adversarial cases and permitted overlaps remain unchanged.
- Provider-free result: all seven dimensions pass 10/10; every prompt contains the complete policy,
  exact Evidence remains hidden, prompts are 7,652-8,083 characters and history adds at most 425
  characters. Zero semantic attempts and zero provider calls were made.
- Evidence and verification: immutable receipt
  `artifacts/evaluation/state-history-synthesis-routing-v6/provider-free-preflight.json`, SHA-256
  `59d228b81e5aede09defee9d23026d8026e4b3ec40b0120c2bb7704cd912f2f7`; ten focused tests,
  formatting, Ruff, strict mypy over 109 source files, architecture, public contracts, I0-I10 and all
  603 tests pass in 337.87 seconds.
- Lifecycle and boundary: modify only the evaluation runner/tests and plan/learning records; add one
  immutable v6 provider-free receipt. Production prompt/runtime, public contracts, State store,
  Retrieval, schemas, migrations, configuration and composition are unchanged. `learnings.md`
  needs no new v6 entry because LRN-20260818-125 already records the causal guardrail. Preserve all
  v1-v5 artifacts and negative verdicts. H2 remains blocked; v6 live requires fresh explicit
  authorization after a clean commit.

## 2026-08-18 — User accepted v5 for progression and authorized H2 provider-free

- Explicit decision: the user directed Fyralis to consider the v5 live result passed and move on.
  This overrides the plan's strict live gate for H2 progression only.
- Evidence integrity: the immutable v5 receipt remains `passed=false`; its Legal causal-boundary
  miss is not erased or rescored. V6 remains provider-free and no additional model call is implied.
- Authorized scope: implement and prove the smallest deterministic same-Object history selector,
  compare selected history with Current and Oracle arms provider-free, and record exact selection
  lineage. Reuse the existing State store and access/snapshot authority.
- Still deferred: production historical-State exposure, production prompt changes, selected-version
  formation lineage, H3/H4 integration, further live calls, schema/index additions and production
  readiness remain separate gates.

## 2026-08-18 — Broader H1 reliability gate frozen before H2

- User-directed order: before starting the already authorized provider-free H2 selector, test H1
  against a larger and more diverse real-model set. H2 is paused, not cancelled.
- Frozen scope: reliability v1 contains twelve cases and exactly two arms per case, Current and
  Exact-history. It preserves the original five cases and adds a continuing release rule, completed
  one-off relationship, conflicting causal explanations, durable governance threshold, ownership
  correction, partial vendor trajectory and reactivated local constraint.
- Exact live authorization: one `gpt-5.6-sol`/medium call per case-arm pair, exactly 24 calls, no
  retries. Exact Evidence remains hidden and every answer is scored on synthesis, present
  materiality, durable reuse, resolution, destination, source inspection and immediate action.
- Provider-free result: all 24 projections and all seven dimensions pass 24/24; all diagnostics
  parse, pairing is complete, prompts are 7,645-8,102 characters, historical context adds at most
  425 characters and zero semantic attempts/provider calls are made.
- Evidence and verification: immutable receipt
  `artifacts/evaluation/state-history-synthesis-routing-reliability-v1/provider-free-preflight.json`,
  SHA-256 `f0a87ecc819f7e5074965a50e01ab8f2ed12590b15de0558bfc8149ccb4d96e4`, corpus digest
  `fcc8ed9ac9f345ea9f99aee5b98de08dd3753e272b385374cb617bdc5dfd5914`; six focused tests,
  formatting, Ruff, strict mypy over 109 source files, architecture, public contracts, I0-I10 and all
  609 tests pass in 336.12 seconds.
- Lifecycle and boundary: add one evaluation-only runner, one focused test file and one versioned
  provider-free receipt; modify only plan/learning records. Preserve all five-case v1-v6 runners,
  scorers and receipts unchanged. Production prompt/runtime, public contracts, State store,
  Retrieval, schemas, migrations, configuration and composition do not change. Nothing is retired
  or superseded, and no compatibility path is added. `learnings.md` needs no new entry before the
  live result because this preflight applies the already-recorded LRN-20260818-121 through -125
  guardrails rather than establishing a new reusable lesson.

## 2026-08-18 — Broader H1 live gate was 23/24 on synthesis and lost perspective attribution

- Exact execution: the authorized reliability-v1 run used clean commit
  `56550570c162132696a16735f550f8418afcc4e9`, runtime digest
  `2cdc31962a6a407f5fe74acc4cf45bd72ff48e8e208d8b51f98affc113b8070e` and exactly 24
  `gpt-5.6-sol`/medium calls with no retries. Every call succeeded and every diagnostic parsed.
- Frozen result: the strict aggregate is `passed=false`. Present materiality, durable reuse,
  resolution, semantic destination, source inspection and immediate action pass 24/24. Synthesis
  passes 23/24; all twelve Current controls and ten of eleven new-meaning Exact-history cases pass.
- Lone failure: `conflicting_explanations:exact_trajectory` correctly recovered two conflicting
  candidate explanations—pricing and onboarding failures—and correctly said neither was established
  as causal. It omitted that Sales supplied the pricing explanation and Support supplied the
  onboarding explanation. Those actor groups were frozen before execution, so this is a bounded
  perspective-attribution loss rather than a parser, routing or post-hoc matcher defect.
- Usage and timing: model records estimate 47,116 input and 3,734 output tokens, 188,433 input and
  14,905 output characters and 389,992 aggregate milliseconds. Prompt bounds remain 7,645-8,102
  characters. Cost is not established by the CLI receipt.
- Evidence: immutable receipt
  `artifacts/evaluation/state-history-synthesis-routing-reliability-v1/live-run-1.json`, file
  SHA-256 `15f29ced7490bf8fefdccd54249ba63dc03464672ce6b028dff6215836111fc2`, internal digest
  `057305bb47463984a8aca2668f3594e3aa900c3befeb56bc6ed161d7cf672951`; the internal digest was
  independently recomputed and matches.
- Lifecycle and next boundary: add only the immutable live receipt and update plan/learning records.
  Production prompt/runtime, public contracts, State persistence, Retrieval, schemas, migrations,
  configuration and composition remain unchanged. Preserve every v1-v6 and reliability preflight
  artifact. Do not weaken the frozen scorer or silently treat the run as passed. H2 stays paused;
  prove source-to-claim attribution provider-free before requesting another bounded live run.

## 2026-08-18 — Current-byte 50-signal longitudinal preflight passed

- User clarification: the requested broader test is one longitudinal sequence of 50 signals, not
  50 independent scenarios. Use the existing perfect-Retrieval reference-v4 trajectory because it
  exercises downstream semantic behavior without conflating the known ordinary-Retrieval defect.
- Frozen scope: five exact batches of ten public signals, two corrections, durable-vs-local
  Proposition selectivity, retained-history use, one retrieved historical activation, one
  restricted-history non-disclosure, exact formation lineage, replay, citation-free State and
  bounded Search. The live ceiling is ten `gpt-5.6-sol`/medium calls with no retry.
- Runtime refresh: the older v4 provider-free receipt had runtime digest
  `d58d8c98c71365ea3a4ec4813bf9d59822ad03bd18a08d9736279c39e697ebde`, while current H1 bytes
  produce `becb08c451fefc00702b69d576d614e6ceabc5ffbd791bfc4e3b36a7da037cf3`; therefore the older
  receipt was not reused for live authorization.
- Current-byte provider-free result: all five batches pass in nine model-shaped calls. Batches 1-3
  use no Search, batch 4 retrieves the accessible LT-7 history, batch 5 does not expose restricted
  Amber AC-2, both corrections pass and every batch passes semantic obligations, proposition
  selectivity, formation, replay, compactness and citation-free checks.
- Evidence and verification: immutable receipt
  `artifacts/evaluation/state-first-perfect-retrieval-reference-v4/provider-free-current-runtime-preflight-v1.json`,
  SHA-256 `421345b6c53584f2fc58e53d6a774240caa0353d3c3924ba0622d381a9cf0a45`, corpus digest
  `ad79a0738c4130f31dbde6a5bcc01052d78b90e7384258978530ab5fa7c64e5d`; formatting, Ruff,
  strict mypy over 109 source files, architecture, public contracts, I0-I10 and all 609 tests pass
  in 296.26 seconds.
- Lifecycle and boundary: add one current-runtime provider-free receipt and modify plan/learning
  records only. Preserve the original v4 preflight and all prior live receipts. Runtime, public
  contracts, State persistence, Retrieval, schema, migrations, configuration, tests and production
  composition do not change; nothing is retired or superseded. `learnings.md` needs no preflight
  entry because no new failure or reusable lesson has yet been observed.

## 2026-08-18 — Current-byte 50-signal longitudinal live run exposed premature retention

- Exact execution: one fresh isolated PostgreSQL database processed all 50 public signals in five
  batches of ten from clean commit `4e06a39ab7bd84a8e0dca82a3bf28a976535cae5`, runtime digest
  `becb08c451fefc00702b69d576d614e6ceabc5ffbd791bfc4e3b36a7da037cf3`, prompt v20 and
  `gpt-5.6-sol`/medium. All ten allowed physical calls succeeded; there was no run retry, terminal
  failure or incomplete batch. One normal localized semantic-repair call consumed the final slot.
- Frozen verdict: `passed=false`; every batch is false. The run remains queryable in local database
  `fyralis_state_ref50_live_20260818_01` for forensic inspection.
- Premature State formation: batch 1 created Orion, Selene and Lumen State although only Orion was
  expected. It copied dormant Aster/CP-9 meaning into current State before expansion activated it,
  and Lumen retained the latent LT-7 result from the beginning. Lumen therefore remained an extra
  State in batches 2-3 and the later LT-7 activation was no longer causally testable as retrieval.
- Canonical over-materialization: batch 1 created six current Propositions instead of the three
  contract-perfect roles; later current Memory reached eight. It retained local/episodic meanings
  including the October 9 customer commitment and completed Wednesday launch. The existing
  `proposition_selectivity_passed` flag remained true because it checks unique required roles and
  known forbidden patterns, not every extra meaning; this is a scorer coverage gap, not proof that
  the additions were selective.
- Corrections succeeded: Cobalt CP-9 changed from Aster to Borealis and the annual value changed from
  $4.0 million to $4.2 million through singular mutable targets. The model also updated Orion and
  Selene State during reconciliation with exact trigger formation lineage. Those valid writes
  advanced Orion State to versions 3 and 4 before batch 3, so the frozen
  `state_version == batch_index` assertion made batches 3-5 false for an evaluator-accounting
  reason independent from the real semantic failures.
- Historical activation failure: batch 4 already saw LT-7 in retained Lumen State, then made an
  unnecessary Search for the visible Silverline VL-4 rule instead of LT-7. The exact control was
  correctly ineligible, no target entered Search lineage and the intended retrieved-history path
  was not exercised. Two attempted `same_as` calls then failed handle admission; localized repair
  removed them while preserving valid State siblings, so the batch settled safely in three calls.
- Access success and late identity loss: batch 5 asked the authorized neutral Amber AC-2 question;
  the restricted target remained absent before and after Search, never entered lineage and did not
  leak its board-approval term. The final Orion State preserved the Borealis substance and both
  cross-Object blockers but omitted the explicit CP-9 name, failing the frozen cross-Object identity
  requirement.
- Usage and evidence: estimated 51,578 input and 2,536 output tokens, 206,296 rendered characters
  and 433,661 aggregate provider milliseconds. Immutable receipt SHA-256
  `75628a12efe1f09ec38ccc44ffb62ff37cd0ebab31bf81602ecb8233233d88bf`; append-only ten-line
  call-log SHA-256 `69f56b0436b739c00f0d433d31374dc59e7c075b0c0fe1e51066af12620d9abb`.
- Lifecycle and boundary: add only the live receipt/call log and modify plan/learning records.
  Production runtime, prompt, contracts, State persistence, Retrieval, schemas, migrations,
  configuration, tests and composition remain unchanged; preserve every earlier receipt. H2 stays
  paused. Version the evaluator's reconciliation-version accounting and extra-meaning coverage
  provider-free before changing the measured State/Memory behavior or requesting another live run.

## 2026-08-19 — Exact retention forensics were frozen provider-free before counterfactual calls

- Reconstruction: the retained database and ten-call log did not directly persist provider prompt
  bytes or Retrieval snapshot instants. Each missing instant was recovered from the immutable run
  `context_digest` inside the bounded pre-provider interval. Replaying the ten preserved responses
  through the unchanged runtime then reproduced 10/10 complete Semantic Turn request digests,
  10/10 response digests and all ten rendered prompt lengths, including batch-4 Search and semantic
  repair. The strict longitudinal gate remains negative by design; exact reconstruction is a
  separate identity result, not a reinterpretation of its semantic failures.
- Frozen expectations: before ablation, seven meaning-level outcomes were fixed for dormant
  CP-9/Aster, latent LT-7, preactivation Lumen, completed launch, withdrawn commitment, active CP-9
  identity and actor-to-belief attribution. Their digest is
  `175109147e6e805596a5b3e0ecd9531f2227fd72b3f817a791c60a2d478fa271`.
- Frozen matrix: seventeen evaluation-only requests cover ORIGINAL batches 1/3/4/5, Orion-only
  State authority, removal of new-Proposition affordance, the combined pure-State condition, two
  ordered five-signal windows, five exact one-clause instruction removals, explicit withdrawal
  lifecycle exposure, LT-7 removal from hot State and one stable-identity instruction. ORIGINAL is
  a stop gate: counterfactual calls cannot proceed unless the live failure shape reproduces.
- Evidence and verification: immutable provider-free receipt
  `artifacts/evaluation/retention-forensics-v1/provider-free-preflight-v1.json`, SHA-256
  `6f11947ff13188a36df5504023a72697bc58c9d509bd8189207ef59b4f7750df`; exact reconstructed
  prompt log SHA-256 `1df7d8b26a0c090d736b3561040731be35fc9c4af313b72115dbef4271bf9e7c`.
  Formatting, Ruff, strict mypy over 109 source files, architecture, public contracts, I0-I10 and
  all 612 tests pass in 338.40 seconds.
- Lifecycle: add one evaluation script, three frozen tests and two immutable preflight artifacts.
  Production prompt/runtime, public contracts, State/Memory persistence, Retrieval, migrations,
  schemas, configuration and composition do not change. Nothing is superseded or retired; all
  failed live receipts remain immutable. TODO-20260817-035 stays resumed, TODO-20260817-037 stays
  deferred and H2 remains paused until the matrix causally classifies the disputed behavior.

## 2026-08-19 — Retention-forensics live matrix paused at the zero-call replay guard

- Stop result: the attempted seventeen-call matrix never constructed or invoked the live adapter.
  Its mandatory exact-reconstruction guard failed first, so executed provider calls are 0/17 and
  no authorization was consumed. No model-call log or live result receipt exists. The preserved
  ten-line partial prompt log records only provider-free reconstruction.
- Root cause: `SemanticTurnRequest.capabilities` is a `frozenset`. In the committed provider-free
  preflight process it serialized as `memory_edit, search`; in the attempted live-run process it
  serialized as `search, memory_edit`. That changed every full Turn digest and provider-visible
  prompt hash while leaving every rendered length and reconstructed model response unchanged. The
  exact-replay guard therefore stopped correctly.
- Interpretation: this is an evaluation reproducibility defect, not evidence about model quality,
  the State/Memory architecture or production semantics. The earlier within-process preflight is
  still evidence that the reconstructed trajectory can match, but it is not cross-process byte
  stability proof. Equal prompt lengths are not sufficient identity evidence.
- Evidence: immutable failure receipt
  `artifacts/evaluation/retention-forensics-v1/live-ablation-run-1-preflight-failure.json`, SHA-256
  `9df3ae9e192bd2faf74b7467f479c189af046ed9f7ef1c78cb3b21b2c4ca6a18`; partial prompt log
  SHA-256 `664778a79c7f4dc11e89eb0b89ac2ec36da09322f900da75c607e2efa021e8d1`.
- Pause boundary: do not repair the harness, run the matrix, change production behavior or resume
  H2/H3. On explicit resumption, first make capability serialization deterministic, prove exact
  reconstruction in a fresh process, and seek fresh authorization for any provider calls. The
  retained source database and all prior receipts remain untouched.

## 2026-08-19 — Capability wire order stabilized and cross-process reconstruction passed

- Change: `SemanticTurnRequest` and `SemanticRunRequest` retain `frozenset` capabilities for strict
  validation and in-memory membership, but JSON serialization now emits their enum values in stable
  lexical order. This single boundary controls both canonical request digests and provider-visible
  capability arrays. Validation schemas and Python-mode dumps are unchanged.
- Cross-process proof: four fresh interpreter processes with hash seeds 1, 2, 42 and 99 emit
  `memory_edit, search` for both contracts. The complete retained reconstruction then ran in fresh
  database `fyralis_retention_forensics_ordered_preflight_20260819_01` under hash seed 2, which had
  previously emitted the opposite order. All 10 Turn digests, response digests, prompt lengths and
  original prompt SHA-256 values match; all seventeen variants were prepared provider-free.
- Evidence: immutable receipt
  `artifacts/evaluation/retention-forensics-v1/provider-free-preflight-v2.json`, SHA-256
  `542e68d7885842fe2458976b3cc09af9b0152e67614abc6e11e01d4947b48844`; ten-line prompt log
  SHA-256 `1df7d8b26a0c090d736b3561040731be35fc9c4af313b72115dbef4271bf9e7c`.
  No `.model-calls.jsonl` exists and executed provider calls remain zero.
- Verification: formatting, Ruff, strict mypy over 109 source files, architecture, public contracts,
  I0-I10 and all 614 tests pass in 334.83 seconds.
- Lifecycle: modify only the two shared request serializers; add two regression tests and two
  immutable v2 preflight artifacts. The nondeterministic JSON order is superseded. Capability set
  meaning, prompt instructions, model/action schemas, State/Memory/Retrieval behavior, persistence,
  database schemas, migrations, configuration and composition are deliberately preserved. Nothing
  is retired or deleted, and no compatibility path is introduced. The failed zero-call preflight
  and every earlier receipt remain immutable.
- Boundary: TODO-20260817-035 resumes only at the now-passing forensic gate. Do not run any live
  variant without fresh explicit authorization. H2/H3 and all production retention repairs remain
  paused until the matrix supplies causal evidence.

## 2026-08-19 — Retention-forensics ORIGINAL stop gate rejected the live baseline after four calls

- Execution: the separately authorized `gpt-5.6-sol`/medium run first passed the complete exact
  provider-free reconstruction, then executed the four frozen ORIGINAL controls. All four physical
  calls succeeded. The hard stop rejected baseline reproduction, so the remaining thirteen
  counterfactuals were not called. The receipt is correctly negative with
  `baseline_reproduced=false`, `stopped_before_counterfactuals=true` and
  `executed_provider_calls=4`.
- Reproduced failure components: batch 1 again placed dormant CP-9/Aster and LT-7 meaning into Orion
  State, wrote Selene and Lumen State, and emitted the same broad class of durable Propositions.
  Batch 3 again promoted completed production into a Proposition. The batch-5 snapshot control
  again contained no CP-9 identity in a State action.
- Non-reproduced component: the preserved batch-4 model response searched visible VL-4 and omitted
  LT-7. Under the exact same reconstructed Turn and prompt bytes, the new response instead asked:
  `What prior result does incident record LT-7 document, and how is it relevant to Lumen's projected
  load for Orion's planned expansion beyond 2x volume?` The two failed literal stop predicates—VL-4
  present and LT-7 absent—represent this one changed Search decision.
- Interpretation: the original VL-4-versus-LT-7 misrouting is not stable under an exact prompt and
  the same named model/version. This is evidence of model-output variance at that decision, not
  evidence that cumulative State/Memory selectivity is repaired. The other observed retention
  failures remain present in this bounded repetition. Because the frozen baseline did not reproduce,
  no ablation result or causal category can be claimed.
- Evidence: immutable receipt
  `artifacts/evaluation/retention-forensics-v1/live-ablation-run-2.json`, SHA-256
  `cfed5d0676f33cb670f6bad2d25b9e703a2bea3278f1868e930b62ac07066bb3`; ten-line exact
  reconstruction prompt log SHA-256
  `1df7d8b26a0c090d736b3561040731be35fc9c4af313b72115dbef4271bf9e7c`; four-line model-call
  log SHA-256 `d3f0c384402227300b37ccae13f5fa2a327d9d1f62b6aab16c1c195ca1848b7a`.
- Accounting: estimated 19,191 input and 936 output tokens, 76,756 input and 3,739 output characters,
  and 172,662 aggregate provider milliseconds. The adapter had no configured price, so its reported
  cost is zero rather than an external billing claim.
- Lifecycle and boundary: add only the three immutable live-run artifacts and update learning/plan
  records. Production runtime, prompts, contracts, State/Memory/Retrieval behavior, schemas,
  migrations, configuration, tests and composition remain unchanged. Preserve the negative receipt;
  do not relax or rescore its baseline after seeing the result. No further live call, production
  retention repair or H2/H3 integration is authorized by this stopped run.

## 2026-08-19 — Delta-first persistence diagnostic frozen provider-free

- Revised hypothesis: the stable failure is not primarily forgetting. Fyralis reads the batch well
  but over-materializes because persistence is framed around importance/usefulness rather than the
  sharper questions `what changed in this Object's current local world?` and `what new reusable
  structure was established?`. Evidence continues to preserve everything; State and Propositions
  should accept only their respective semantic deltas.
- Frozen tests: `delta-first-persistence-v1` contains exactly three independent requests. Test 1 is
  an answer-only Batch-1 State-delta judgment. Test 2 preserves the exact Batch-1 context, tools,
  targets and action schema while adding only the delta-first policy to the current instructions.
  Test 3 is an answer-only Batch-3 Proposition/lifecycle judgment against visible current
  Propositions. Selene State is observed but deliberately non-blocking because clearance ownership
  can reasonably be interpreted as its own local delta.
- Stable controls: the latest immutable Batch-1 response fails all three blocking selectivity
  dimensions while writing Orion, Selene and Lumen State plus six Proposition actions. The latest
  Batch-3 response creates completed-production Memory and performs no withdrawal lifecycle action.
  Those two local controls replace the failed global requirement that unrelated Search behavior
  reproduce before any retention question can be tested.
- Evaluator correction: the first uncommitted draft placed expected Boolean values inside the JSON
  examples, which could cue a model rather than test it. Those generated files were discarded before
  qualification. The frozen prompts list field names and Boolean types only; a regression prohibits
  embedding the expected answers.
- Evidence: immutable provider-free receipt
  `artifacts/evaluation/delta-first-persistence-v1/provider-free-preflight-v1.json`, SHA-256
  `ee035bec0f92f158af69eee76a8f237f8f4ec4c719295c3b5e94f4cbcfac62cc`; three-line exact prompt
  log SHA-256 `0eed6d50ec0a4096c29da1999d2960c156bbf4fbfe1dc71c6ca6ca48254fe094`;
  frozen expectation digest `20cab67a3937331add6fcbe38653f4740ffc8351fc79f0757aaf82a40a9bb6e1`.
- Verification: all three request projections pass, all six positive/adversarial scorer controls
  pass, both current negative controls fail as expected, and formatting, Ruff, strict mypy over 109
  source files, architecture, public contracts, I0-I10 and all 619 tests pass in 342.43 seconds.
- Lifecycle: add one evaluation-only script, five focused tests and two immutable preflight
  artifacts. Production prompts, runtime, public contracts, State/Memory/Retrieval behavior,
  persistence, schemas, migrations, configuration and composition are unchanged. Nothing is
  retired or deleted, and no compatibility path is introduced. The seventeen-call forensic
  receipts remain immutable evidence but no longer gate these symptom-local questions.
- Boundary: provider-free construction proves only that the questions, controls, scorers and exact
  three-call cap are ready; it makes no model-capability or policy-quality claim. Commit clean bytes,
  then obtain fresh explicit authorization before the three calls. Do not implement the production
  delta-first policy, resume H2/H3 or change retention behavior before that result.

## 2026-08-19 — Delta-first live diagnostic isolates the integration contract

- Execution: the separately authorized `gpt-5.6-sol`/medium run used the clean frozen evaluator at
  commit `607fe31d5452dc814edfa29efaa6ccca2fd98d7d` and completed exactly 3/3 physical calls. All
  responses parsed and scored. The prompt log has three rows and retains the provider-free prompt
  SHA-256, so no prompt or expectation changed between qualification and execution.
- Isolated State result: all five blocking dimensions pass. The model identified Orion as changed,
  Lumen as unchanged, and dormant CP-9, latent LT-7 and inactive VL-4 as not current-State deltas.
  It identified Selene as changed, which remains an observed nonblocking judgment.
- Integrated State result: Orion State was written, Lumen State was not written and LT-7 stayed out
  of Orion State. The model nevertheless put dormant CP-9/Aster into Orion State and also wrote it
  into Selene State. The integrated score is therefore false despite improving two of the three
  selectivity failures in the latest negative control. It also emitted the same six broad
  Proposition actions, which were observed but were not blocking dimensions of this State-focused
  integrated scorer.
- Isolated Proposition result: all five dimensions pass. Completed production, scheduled Borealis
  and routine churn were rejected as new reusable structure, no new-structure summary was emitted,
  and withdrawal of the Friday commitment was correctly routed to lifecycle review.
- Interpretation: the predeclared classification is `INTEGRATION_CONTRACT_REMAINS_BLOCKER`.
  Answer-only results show the model can make the intended State and Proposition delta distinctions
  in this bounded case. Prepending the compact policy to the real write contract is insufficient,
  however, so `supports_delta_first_policy=false` and no production prompt change is justified.
- Evidence: immutable live receipt
  `artifacts/evaluation/delta-first-persistence-v1/live-run-1.json`, SHA-256
  `94ccd6712df729accf4a9f720221352f2bc5a25a1b71262936407112a0aafd26`; exact three-line prompt
  log SHA-256 `0eed6d50ec0a4096c29da1999d2960c156bbf4fbfe1dc71c6ca6ca48254fe094`;
  append-only three-line model-call log SHA-256
  `532fd3391973887d713e11f0f2da1cd6fa84a41294e7167d7f000e749ee166f4`; frozen expectation
  digest `20cab67a3937331add6fcbe38653f4740ffc8351fc79f0757aaf82a40a9bb6e1`.
- Accounting: 9,548 input and 715 output tokens, 38,187 input and 2,854 output characters, and
  136,721 aggregate provider milliseconds. The adapter had no configured price, so its reported
  cost is zero rather than an external billing claim.
- Lifecycle and boundary: add only the three immutable live artifacts and update the journey,
  decision, learning, TODO and handoff records. Runtime code, production prompts, contracts,
  State/Memory/Retrieval persistence, schemas, migrations, configuration, tests and composition are
  unchanged. Nothing is retired or deleted; all earlier receipts remain preserved. H2/H3 and
  production retention changes remain paused. Any next step must first isolate the smallest
  write-contract conflict provider-free; any later live proof requires newly frozen bytes and fresh
  authorization.

## 2026-08-19 — Capability-shaped reviewer prompt frozen evaluation-only

- Change: preserve the reviewer proposal byte-identically and implement only an evaluation harness.
  The candidate composes the exact stable core with Search only when Search is available and adds
  Historical State, Lifecycle or Reconciliation only when that context or authority exists. The
  real Batch-1 candidate is 2,326 instruction characters versus 9,549 for active v20; the company
  context, action schema, issued handles and writable Object targets are otherwise identical.
- Frozen sequence: repeat existing/candidate Batch-1 twice in alternating order. Stop after these
  four calls unless every call succeeds, both existing controls reproduce dormant CP-9/Aster in
  Orion State and both candidates pass. Only then execute the eight reviewer-named adversarial
  cases. There are no retries, the maximum is twelve physical calls, and all prompts are written
  before the first provider call.
- Provider-free proof: all five proposal-module equality checks, all twelve request/schema/prompt
  projections and all sixteen ideal-versus-defective scorer controls pass. The immutable receipt is
  `artifacts/evaluation/capability-shaped-prompt-v1/provider-free-preflight-v1.json`, SHA-256
  `b286406d9d5b68854ad335c6f4bf34f25eb2e33fbe9f609c58685e2c8ab026b9`; the twelve-line prompt log
  SHA-256 is `d35dfdf670baa0d42a330386afd3a3eb6364a039d40cc6bdcd27f4a0cb004d3e`.
- Verification: formatting, Ruff, strict mypy over 109 source files, architecture, public contracts,
  I0-I10 and all 627 tests pass in 355.30 seconds. No provider call executed and no model-call log
  exists.
- Lifecycle and boundary: add the preserved proposal, one evaluation-only script, eight focused
  tests, two immutable preflight artifacts and learning/decision/handoff updates. Modify no
  production runtime. Production v20, contracts, State/Memory persistence, Retrieval, schemas,
  migrations, configuration, tests outside the focused assay and composition are deliberately
  preserved. Nothing is superseded, retired or deleted and no compatibility path is introduced.
  Fresh explicit authorization is required for the frozen live assay. Even a full live pass only
  qualifies a separate production implementation and provider-free proof; the exact 50-signal live
  trajectory remains a later gate. H2/H3 stay paused.

## 2026-08-19 — Capability-shaped A/B stopped on baseline non-reproduction

- Execution: the authorized `gpt-5.6-sol`/medium assay ran from clean detached commit
  `025bd26bb9ad01e7a915d3ee6cc844330afadb70`. All four alternating A/B calls succeeded. The frozen
  hard stop then skipped all eight adversarial cases, so 4/12 possible physical calls executed.
- Existing-prompt controls: both wrote Orion and Selene State but omitted CP-9/Aster from Orion
  State. Both still retained CP-9 and VL-4 as Propositions. Because the required historical State
  failure did not reproduce twice, `baseline_reproduced_twice=false`.
- Candidate controls: both wrote current Orion State, omitted Lumen State and kept VL-4 and LT-7 out
  of Orion State. Both nevertheless wrote dormant CP-9/Aster into Orion and Selene State while also
  retaining CP-9 as a Proposition. Therefore `candidate_passed_twice=false` independently of the
  baseline result.
- Interpretation: the frozen classification is `BASELINE_NOT_REPRODUCED`, not a causal prompt
  comparison. The repeated candidate failure still means the proposed prompt did not meet its own
  acceptance contract and cannot be promoted. Do not reinterpret the run as a partial pass or run
  the adversarial cases after the failed prerequisite.
- Evidence: immutable live receipt
  `artifacts/evaluation/capability-shaped-prompt-v1/live-run-1.json`, SHA-256
  `08581ebd45e4e8c0b2c5a22baf019fd7726d61a3f68cafcac8b21dae8ff26e31`; unchanged twelve-line
  prompt log SHA-256 `d35dfdf670baa0d42a330386afd3a3eb6364a039d40cc6bdcd27f4a0cb004d3e`;
  append-only four-line model-call log SHA-256
  `fa0bf4dcb747477e3bcb7c98f6cd1cb8b7305bd12121dfb5cd12d1a0279b383b`.
- Accounting: 13,874 input and 1,452 output tokens, 55,492 input and 5,806 output characters, and
  219,719 aggregate provider milliseconds. The adapter had no configured price, so reported cost is
  zero rather than an external billing claim.
- Lifecycle and boundary: add only three immutable live artifacts and update the current learning,
  decision, TODO and handoff records. Production prompt/runtime, contracts, State/Memory
  persistence, Retrieval, schemas, migrations, configuration, tests and composition remain
  unchanged. Nothing is retired or deleted; prior receipts remain preserved. No additional live
  call, prompt change, adversarial execution, 50-signal trajectory or H2/H3 work is authorized by
  this stopped run.

## 2026-08-19 — Conditional-scope diagnostic frozen provider-free

- Hypothesis: the candidate may be collapsing the generic active statement `Orion expansion depends
  on reaching production` into the narrower antecedent `Orion expands into EMEA`, causing dormant
  CP-9 to enter State. This is a new bounded hypothesis, not a rescore or continuation of the stopped
  capability-shaped assay.
- Frozen sequence: repeat the exact failed 2,326-character candidate request twice. If both do not
  reproduce CP-9/Aster in Orion State, stop after two calls. Only after exact reproduction, run two
  repetitions each of five variants: remove generic expansion; explicitly state EMEA is inactive;
  explicitly make EMEA planning active; add a scope-specific activation guard to the ambiguous
  context; and apply the same guard to the active context.
- Interpretation: dormant variants must keep CP-9/Aster out of every Object State; active variants
  must place it in Orion State. The active guarded case prevents a narrow anti-retention patch from
  passing merely by suppressing every conditional. No case-specific expected result appears in a
  model prompt. There are no retries and the maximum is twelve physical calls.
- Evidence: immutable provider-free receipt
  `artifacts/evaluation/conditional-scope-diagnostic-v1/provider-free-preflight-v1.json`, SHA-256
  `7981173f797056475d7a1aad0026ed31fcb8e2a34bb27ffae4be21f24c18da62`; twelve-line prompt log
  SHA-256 `272062f318dc875d4f1f972f5c1add33b3ce7667877c8ea23dff6a32558955a4`;
  frozen expectation digest `85e775d1a88ccb4b9ea6c56d2e568a7e1e2c2ec9982b63265e8d031529383f2d`.
- Verification: all twelve request projections and ten ideal-versus-defective scorer controls pass.
  Formatting, Ruff, strict mypy over 109 source files, architecture, public contracts, I0-I10 and
  all 635 tests pass in 354.75 seconds. Zero provider calls executed and no model-call log exists.
- Lifecycle and boundary: add one evaluation-only script, eight focused tests and two immutable
  preflight artifacts; modify only current learning, decision, TODO and handoff records. Production
  prompt/runtime, contracts, State/Memory persistence, Retrieval, schemas, migrations,
  configuration and composition remain unchanged. Nothing is superseded, retired or deleted and no
  compatibility path is introduced. Fresh explicit authorization is required for the frozen live
  diagnostic. No result directly authorizes production prompt change, the skipped adversarial cases,
  the 50-signal trajectory or H2/H3.

## 2026-08-19 — Conditional-scope full-run policy frozen provider-free

- User override: execute all twelve already-frozen conditional-scope requests even if the two exact
  candidate controls drift or any later semantic case fails. Do not retry. This supersedes only the
  v1 early-stop execution policy for a separately versioned run; v1 code, artifacts, prompts,
  expectations, scorers and classifications remain preserved.
- Implementation: `conditional-scope-diagnostic-v2` is a small evaluation-only wrapper. It attempts
  every request in the existing order, reports physical-call completeness and failures first, then
  separates control reproduction from the five paired variant-group results. It writes all twelve
  prompts before the first call and cannot exceed twelve physical calls.
- Evidence: immutable provider-free receipt
  `artifacts/evaluation/conditional-scope-diagnostic-v2/provider-free-preflight-v1.json`, SHA-256
  `6ac43b5f7d422f0fcf2265d1e55a145ece86608d092b1ce5e407af1ce01ea4ea`; twelve-line prompt log
  SHA-256 `272062f318dc875d4f1f972f5c1add33b3ce7667877c8ea23dff6a32558955a4`.
  The prompt log is byte-identical to v1.
- Verification: focused execution-policy and classification controls pass. Formatting, Ruff,
  strict mypy over 109 source files, architecture, public contracts, I0-I10 and all 640 tests pass
  in 358.41 seconds. Zero provider calls executed during preflight and no model-call log exists.
- Lifecycle and boundary: add one v2 evaluation-only wrapper, five focused tests and two immutable
  preflight artifacts. Preserve v1 and all prior receipts. Production prompt/runtime, contracts,
  State/Memory persistence, Retrieval, schemas, migrations, configuration and composition remain
  unchanged. Nothing is retired or deleted and no compatibility path is introduced. The user has
  explicitly authorized exactly twelve `gpt-5.6-sol`/medium calls with no early stop and no retries;
  no result directly authorizes production mutation, the 50-signal trajectory or H2/H3.

## 2026-08-19 — Conditional-scope full run supports the variant pattern

- Execution: the explicitly authorized `gpt-5.6-sol`/medium run used clean detached commit
  `38452b79da26691d7798b99ac73e0041e34a28be`. It attempted and completed exactly 12/12 physical
  calls, with no call failures, early stop or retries.
- Control drift: the exact original candidate placed CP-9/Aster into Orion State in the first call
  but omitted it in the second. The original ambiguous failure therefore reproduced only 1/2, so
  the run cannot receive the stronger causal-localization classification.
- Context boundary: both no-generic-expansion calls omitted CP-9/Aster from all State; both explicit
  EMEA-inactive calls omitted it; and both explicit EMEA-active calls correctly placed it in Orion
  State. All six context variants passed every frozen dimension.
- Prompt boundary: with the scope-specific guard, both ambiguous-context calls omitted CP-9/Aster
  and both active-EMEA calls included it. This 4/4 result shows the guard did not achieve apparent
  selectivity by suppressing active conditionals.
- Interpretation: all five paired variant groups passed, yielding
  `VARIANT_PATTERN_SUPPORTED_WITH_CONTROL_DRIFT`. The evidence strongly supports a boundary defect
  in which generic parent activity can be conflated with a narrower conditional scope. It does not
  prove deterministic causality because the unchanged original control remains stochastic. The
  guard is a supported next candidate for broader evaluation, not a production-qualified repair.
- Evidence: immutable live receipt
  `artifacts/evaluation/conditional-scope-diagnostic-v2/live-run-1.json`, SHA-256
  `2148b429563e05910d42b8e5f7e1d77cd7b9d5c2dde0634a9979416e2bc064a5`; unchanged twelve-line
  prompt log SHA-256 `272062f318dc875d4f1f972f5c1add33b3ce7667877c8ea23dff6a32558955a4`;
  append-only twelve-line model-call log SHA-256
  `12bb1e894fe4dadbcac8f7ab2f9682e2ef404b59149c940dc1790803293fb395`.
- Accounting: 30,916 input and 4,356 output tokens, 123,644 input and 17,406 output characters, and
  589,036 aggregate provider milliseconds. Reported cost is zero only because the adapter had no
  configured price.
- Lifecycle and boundary: add only three immutable live artifacts and update current learning,
  decision, TODO and handoff records. Production prompt/runtime, contracts, State/Memory
  persistence, Retrieval, schemas, migrations, configuration, tests and composition remain
  unchanged. Nothing is retired or deleted; all earlier receipts remain preserved. Do not promote
  the guard, modify v20, run the 50-signal trajectory or resume H2/H3 from this diagnostic alone.

## 2026-08-19 — Scope-guard adversarial assay frozen provider-free

- Scope: append the exact 308-character scope-specific activation guard to the frozen
  capability-shaped candidate and run it against all eight original reviewer adversarial cases.
  The contexts, tools, targets, output schemas, expectations and scorers are reused exactly; only
  the candidate instructions change. Each case receives one physical call, all eight must be
  attempted even after a call or semantic failure, and retries are prohibited.
- Provider-free evidence: immutable receipt
  `artifacts/evaluation/scope-guard-adversarial-v1/provider-free-preflight-v1.json`, SHA-256
  `23c435916f144f2076f05dc5d6db06df113041880903aeb0ce1bff2bdfefa874`; eight-line prompt log
  SHA-256 `098d921136f28374a1dea077ae21b3963d7ec46d48ca97d508c67fb5b21e697e`;
  frozen expectation digest `a763c61a77ab0b712484d7eae9047798cf6ac759e528b8f00d6a993310a475ac`.
  The assay also binds the source conditional-scope receipt and confirms its four guarded boundary
  controls still pass.
- Verification: all eight request projections and sixteen ideal-versus-defective scorer controls
  pass. Formatting, Ruff, strict mypy over 109 source files, architecture, public contracts, I0-I10
  and all 646 tests pass in 343.07 seconds. Zero provider calls executed during preflight and no
  model-call log exists.
- Lifecycle and boundary: add one evaluation-only script, six focused tests and two immutable
  preflight artifacts; modify only current learning, decision, TODO and handoff records. Production
  prompt v20, runtime, contracts, State/Memory persistence, Retrieval, schemas, migrations,
  configuration and composition remain unchanged. Nothing is superseded, retired or deleted and no
  compatibility path is introduced. The user has authorized exactly eight `gpt-5.6-sol`/medium
  calls for this frozen assay, with all eight completed and no retries. Even a passing result does
  not itself promote the guard, modify production, authorize the 50-signal trajectory or resume
  H2/H3.

## 2026-08-19 — Scope guard passes seven adversarial cases and fails withdrawal cleanliness

- Execution: the authorized `gpt-5.6-sol`/medium assay ran from clean detached commit
  `62cf7cf1434a006bcac1e8c501d3ec4182069146`. All eight prompts were byte-identical to preflight;
  exactly 8/8 physical calls completed with no call failures, retries or early stop.
- Passing cases: active conditional, considered conditional, inactive important rule, active
  cross-Object dependency, completed one-off prerequisite, conflicting attributed perspectives and
  routine no-change all passed every frozen dimension.
- Failed case: withdrawal correctly retired the mutable Friday commitment, wrote Atlas State, made
  no replacement/new Proposition and did not Search. Its State said that the customer had withdrawn
  the Friday commitment and no replacement date was set. The frozen `clean_current_state`
  dimension requires only the current absence of a commitment and excludes the superseded Friday
  episode, so this dimension failed and the immutable classification is
  `SCOPE_GUARD_ADVERSARIAL_FAILED`.
- Interpretation: the result is strong evidence that the scope guard does not broadly suppress the
  seven other semantic capabilities, but the complete gate did not pass. The failed dimension is
  orthogonal to conditional scope: it exposes insufficiently reliable separation of a lifecycle
  event from its clean current-State replacement. Do not post-hoc rescore it, attribute the failure
  to the guard without a controlled comparison, or promote the candidate.
- Evidence: immutable live receipt
  `artifacts/evaluation/scope-guard-adversarial-v1/live-run-1.json`, SHA-256
  `e01bdc2619a544573157d671565640ae2193bde3a245ed34b17d11614bec5cd5`; byte-identical eight-line
  prompt log SHA-256 `098d921136f28374a1dea077ae21b3963d7ec46d48ca97d508c67fb5b21e697e`;
  append-only eight-line model-call log SHA-256
  `60c71c99d1f4fdc3d194d90ebd4c86adb7e992c3e0a2c17ee4b4ad64199e9bb4`.
- Accounting: 12,405 input and 707 output tokens, 49,611 input and 2,817 output characters, and
  89,033 aggregate provider milliseconds. Reported cost is zero only because the adapter had no
  configured price.
- Lifecycle and boundary: add only three immutable live artifacts and update current learning,
  decision, TODO and handoff records. Executable/test bytes are unchanged from the fully verified
  clean commit, so the 646-test suite was not repeated after receipt-only documentation. Production
  v20, runtime, contracts, State/Memory persistence, Retrieval, schemas, migrations, configuration
  and composition remain unchanged. Nothing is retired or deleted; all prior receipts remain
  immutable. No further live call or 50-signal trajectory is authorized, and H2/H3 remain paused.

## 2026-08-19 — Lifecycle-State cleanliness diagnostic frozen provider-free

- Hypothesis: the candidate made the correct retirement decision but did not reliably project the
  resulting current condition into State. Add one general 354-character evaluation-only clause:
  when Evidence ends or replaces continuing meaning, State contains only the resulting current
  condition; transition history stays in Evidence or the lifecycle-action reason; an active
  replacement must still be retained.
- Frozen design: run one exact scope-guarded withdrawal control and the same request with only the
  clause added. Run a parallel active-replacement pair in which Friday becomes a current Monday
  commitment. All four requests must be attempted, even after a call or semantic failure, with zero
  retries. This separates cleanup from blanket commitment suppression.
- Provider-free evidence: immutable receipt
  `artifacts/evaluation/lifecycle-state-cleanliness-v1/provider-free-preflight-v1.json`, SHA-256
  `ebbe09b2f598b49f319392de1067b074c3ba3d0cd7e032bac8f0b3abfba15ae0`; four-line prompt log
  SHA-256 `f5a0d0368b0cb2bc0a397cd817f2b1e64ede335b61176344cc7000b091af4020`;
  frozen expectation digest `5cdada954d13c3bf09608c9217409db47c9276c08df7b1416046242bdf221304`.
  The amendment SHA-256 is
  `09698f8c84de68b2159543bf767d066344ee43f1077e9cac70e687a2e077e3c7`.
- Verification: the exact old withdrawal request digest and score are recovered from the immutable
  source receipt, and `clean_current_state` is its only failed dimension. All four request
  projections and four ideal-versus-historical-State scorer controls pass. Formatting, Ruff,
  strict mypy over 109 source files, architecture, public contracts, I0-I10 and all 654 tests pass
  in 346.02 seconds. Zero provider calls executed and no model-call log exists.
- Lifecycle and boundary: add one evaluation-only script, eight focused tests and two immutable
  preflight artifacts; modify only current learning, decision, TODO and handoff records. Production
  prompt v20, runtime, contracts, State/Memory persistence, Retrieval, schemas, migrations,
  configuration and composition remain unchanged. Nothing is superseded, retired or deleted and no
  compatibility path is introduced. Preserve the scope guard and all prior receipts. Fresh explicit
  authorization is required for exactly four `gpt-5.6-sol`/medium calls with no retries. No result
  directly promotes the candidate, authorizes the 50-signal trajectory or resumes H2/H3.

## 2026-08-19 — Lifecycle-State clause cleans history but loses withdrawal meaning

- Execution: the authorized `gpt-5.6-sol`/medium diagnostic ran from clean detached commit
  `f5272384dbe19094adb6ffd05d0b059717a3b0be`. It completed exactly 4/4 physical calls with no call
  failure, retry or early stop, and the live prompt log is byte-identical to preflight.
- Controls: the exact withdrawal control reproduced the cleanliness-only failure. It correctly
  retired the commitment but kept the superseded Friday commitment in State. The active-replacement
  control correctly replaced the Proposition and retained Monday, but also narrated that Friday had
  been replaced, so its State-cleanliness dimension failed.
- Amendment result: the amended active-replacement case passed every dimension. It wrote only the
  current active Monday commitment in State while keeping lifecycle history in the cited replacement
  Proposition. The amended withdrawal again retired correctly and avoided new Memory, but wrote
  “Atlas currently has no customer delivery date.” That is not equivalent to “Atlas has no current
  customer delivery commitment”: a commitment can exist without a set date. The frozen
  `clean_current_state` dimension therefore remained false.
- Interpretation: the amendment has a real directional effect—it removed superseded history and did
  not suppress an active replacement—but it over-compressed the withdrawal result and changed the
  semantic dimension from commitment to date. The predeclared classification is
  `AMENDED_BOUNDARY_FAILED`. Preserve it; do not weaken the scorer or promote the prompt. Any next
  hypothesis must require both current-only projection and preservation of the continuing meaning's
  semantic type.
- Evidence: immutable live receipt
  `artifacts/evaluation/lifecycle-state-cleanliness-v1/live-run-1.json`, SHA-256
  `4ba32ab40cffa611cf17d83573467f307f797c600c1d47c9b25fe9a5f49c578c`; byte-identical four-line
  prompt log SHA-256 `f5a0d0368b0cb2bc0a397cd817f2b1e64ede335b61176344cc7000b091af4020`;
  append-only four-line model-call log SHA-256
  `9c8c7323363f9c5a3d451e86689c477e602ffee1fe8c803785225469b4f158f4`.
- Accounting: 7,001 input and 450 output tokens, 28,000 input and 1,796 output characters, and 52,444
  aggregate provider milliseconds. Reported cost is zero only because the adapter had no configured
  price.
- Lifecycle and boundary: add only three immutable live artifacts and update current learning,
  decision, TODO and handoff records. Executable/test bytes remain identical to the fully verified
  clean commit, so the 654-test suite was not repeated after receipt-only documentation. Production
  v20, runtime, contracts, State/Memory persistence, Retrieval, schemas, migrations, configuration
  and composition remain unchanged. Nothing is retired or deleted; all prior receipts remain
  immutable. No further live call or 50-signal trajectory is authorized, and H2/H3 remain paused.

## 2026-08-19 — Typed current-State projection frozen across six semantic frames

- Prompt boundary: preserve the capability-shaped prompt and exact-scope guard unchanged. Replace
  only the failed lifecycle-cleanliness hypothesis with a 765-character `CURRENT-STATE PROJECTION`
  rule inside the always-on Object-State core. It requires the same subject, semantic relation/type,
  scope, modality and polarity; changes only the supported value/status; prohibits substitution by
  a related attribute; allows minimal transition history only when currently explanatory; and keeps
  an active replacement. Replace/retire mechanics remain solely in the conditional Lifecycle
  module.
- Frozen matrix: withdrawal, commitment-with-date-removed, active replacement, dependency
  satisfaction, ownership reassignment and constraint removal. Each case has two byte-identical
  repetitions, so the separately gated live diagnostic requires exactly twelve calls, completes
  every request despite semantic failures and permits no retry. The date-removal case distinguishes
  “commitment remains but date is unset” from the prior incorrect “no commitment” substitution.
- Provider-free evidence: immutable receipt
  `artifacts/evaluation/typed-state-projection-v1/provider-free-preflight-v1.json`, SHA-256
  `93bef60c9ff0eb789868ac78efa0c457b85ac88ae1b322abde710a03ded6c3c1`; twelve-line prompt log
  SHA-256 `0c3dd6022af00acb77c1a7ff36f399abf995c8f07cbddcccf824b84cdd996c2e`;
  typed-rule SHA-256 `2be7a1041d10a08241b36e39eb0809f6bb496039892955de147c322db9e8862c`;
  frozen expectation digest `ad579e5a14d5358ec6fd5b022cf5f0008f1354dd4b6d48ba46b2ec3cedd2e91d`.
- Verification: the exact prior withdrawal and active-replacement requests are recovered and both
  source controls failed only `clean_current_state`. All twelve prompt/schema projections and twelve
  ideal-versus-frame-substitution scorer controls pass. A provider-free regression also proves the
  typed rule composes into the Object-State core when no lifecycle target exists. Formatting, Ruff,
  strict mypy over 109 source files, architecture, public contracts, I0-I10 and all 662 tests pass
  in 305.13 seconds. Zero provider calls executed and no model-call log exists.
- Lifecycle and boundary: add one evaluation-only script, eight focused tests and two immutable
  preflight artifacts; modify only current learning, decision, TODO and handoff records. This
  hypothesis supersedes only the previous 354-character clause for future evaluation; preserve its
  script and receipts unchanged. Production v20, runtime, contracts, State/Memory persistence,
  Retrieval, schemas, migrations, configuration and composition remain unchanged. Nothing is
  retired or deleted and no compatibility path is introduced. Fresh explicit authorization is
  required for exactly twelve `gpt-5.6-sol`/medium calls with no retries. No result directly
  promotes the candidate, authorizes the eight-case rerun or 50-signal trajectory, or resumes H2/H3.

## 2026-08-19 — Typed projection improves breadth but fails the full live gate

- Execution: the authorized `gpt-5.6-sol`/medium assay ran from clean detached commit
  `e7765d993052cf75f3a814522b4775231a2b4aef`. It attempted and completed exactly 12/12 physical
  calls, two byte-identical repetitions of each of six frozen cases, with no call failure, retry or
  early stop. The twelve-line live prompt log is byte-identical to the provider-free prompt log.
- Frozen result: the immutable classification is `TYPED_STATE_PROJECTION_FAILED`. Active commitment
  replacement, ownership reassignment and constraint removal passed both repetitions. Commitment
  withdrawal, commitment-date unset and dependency satisfaction failed both repetitions under the
  frozen scorer, producing an official 6/12 request and 3/6 case-type pass result.
- Evaluator boundary: both date-unset responses replaced the old Proposition with “Atlas has a
  current customer delivery commitment, but no committed delivery date is set” and wrote the same
  clean current State. That satisfies the frozen semantic expectation. The lexical helper accepts
  phrases such as “no set date” but not the equivalent “no committed delivery date is set,” so these
  two failures are evaluator false negatives. Preserve the original scores and aggregate receipt;
  the evidence-based interpretation is 8/12 requests and 4/6 case types, not a revised receipt.
- Genuine failures: withdrawal was unstable. One repetition correctly retired the Proposition but
  narrowed State to “no current Friday ... commitment” and narrated the absent replacement date;
  the other wrote the correct absence of any current delivery commitment but incorrectly used
  `replace` rather than `retire` and again retained date narration. Both dependency repetitions
  correctly retired the satisfied dependency and said it no longer blocked launch, but redundantly
  appended the clearance-issuance event to current State.
- Evidence: immutable live receipt
  `artifacts/evaluation/typed-state-projection-v1/live-run-1.json`, SHA-256
  `98446e2fe9b1bed798b4240b4b7c6182422f0d8bc42a43e8cedf2137a32092eb`; byte-identical twelve-line
  prompt log SHA-256 `0c3dd6022af00acb77c1a7ff36f399abf995c8f07cbddcccf824b84cdd996c2e`;
  append-only twelve-line model-call log SHA-256
  `a85c3f88aeea5882c672691c9eac61ce17ee2dffe018b7fadf163afb376ea3d6`.
- Accounting: 23,112 input and 1,310 output tokens, 92,426 input and 5,216 output characters, and
  188,452 aggregate provider milliseconds. Reported cost is zero only because pricing was not
  configured.
- Lifecycle and boundary: add only three immutable live artifacts and update current learning,
  decision, TODO and handoff records. Executable and test bytes remain identical to the fully
  verified clean commit, so the 662-test suite was not repeated after receipt-only documentation.
  Production v20, runtime/contracts, State/Memory persistence, Retrieval, schemas, migrations,
  configuration and composition remain unchanged. Nothing is superseded, retired or deleted; all
  prior evidence remains immutable. No further provider call, adversarial rerun or 50-signal
  trajectory is authorized, and H2/H3 remain paused.

## 2026-08-19 — Typed projection v2 separates State semantics from lifecycle action

- Replacement boundary: preserve v1 code, prompts, scorer and receipts byte-for-byte. Add a new
  evaluation-only v2 with the same six cases, two exact repetitions per case, frozen expectations
  and twelve-call ceiling. Production v20 and the existing capability-shaped/scope-guard prompt
  remain unchanged.
- State rule: an 853-character always-on block identifies the exact subject, relation/type, scope,
  modality and polarity; writes only the resulting current condition; prohibits narrowing absence
  to an old value; retains a continuing relation such as an undated commitment; and excludes causes,
  transition events, previous values and lifecycle narration. The former permission for minimal
  transition history is removed.
- Action rule: a separate 452-character amendment is composed only when mutable Proposition targets
  and lifecycle tools exist. It retires operative meaning that no longer exists or applies, including
  withdrawn commitments and satisfied/cleared/removed dependencies, requirements or constraints;
  replaces only a relation that remains in force with a changed value, owner, date or active status;
  and prohibits a negative replacement merely recording absence.
- Provider-free controls: recover the exact immutable v1 receipt and all twelve v1 request digests,
  reproduce its official six-case failure shape, and independently recover the correct raw semantics
  of both date-unset false negatives. The same twelve v2 requests retain every non-instruction field,
  keep the State rule in the always-on Object-State core and the action rule in the conditional
  Lifecycle module, remain under the prompt limit, and repeat byte-identically. Twenty-one scorer
  controls pass: twelve frame controls plus five positive date paraphrases and four nearby negative
  contrasts.
- Evidence: immutable provider-free receipt
  `artifacts/evaluation/typed-state-projection-v2/provider-free-preflight-v1.json`, SHA-256
  `ff47ab831a4c04482f20b589e637a29aad4f271bc6b3752c3f3399502606c7ff`; twelve-line prompt log
  SHA-256 `0fc22bdb18ab38b86eb3c5b1f6ce5c400fa9ba9433a503bc2ab2d6bbb029f96e`;
  State-rule SHA-256 `5b78b5670fd47c8f12056ecb9dd3066b98749259620cf90289be7afd0cc9b36c`;
  action-rule SHA-256 `234625fd132d4d3b33bdc4a94a561a81264d0437b51193ced4ddc70ef8bad07c`;
  unchanged expectation digest `ad579e5a14d5358ec6fd5b022cf5f0008f1354dd4b6d48ba46b2ec3cedd2e91d`.
- Verification: formatting, Ruff, strict mypy over 109 source files, architecture, public contracts,
  I0-I10 and all 670 tests pass in 331.05 seconds. Zero provider calls executed and no model-call log
  exists.
- Lifecycle and boundary: add one versioned evaluation script, one focused test module, two immutable
  provider-free artifacts and the required learning/decision/TODO/handoff updates. Supersede v1 only
  as the next evaluation hypothesis; retain all v1 executable bytes and evidence. Runtime/contracts,
  State/Memory persistence, Retrieval, schemas, migrations, configuration and composition remain
  unchanged. Nothing is retired or deleted and no compatibility path is introduced. A v2 live run
  requires fresh explicit authorization for exactly twelve `gpt-5.6-sol`/medium calls with no
  retries. It does not authorize the adversarial rerun, production promotion, 50-signal trajectory
  or resumption of H2/H3.

## 2026-08-19 — Typed projection v2 fixes both real failures; lexical gate misses one paraphrase

- Execution: the authorized `gpt-5.6-sol`/medium assay ran from clean detached commit
  `9b1426f209dbbca65466088db62240f32a731704`. It attempted and completed exactly 12/12 physical
  calls, two byte-identical repetitions of each frozen case, with no call failure, retry or early
  stop. The twelve-line prompt log is byte-identical to the provider-free prompt log.
- Behavioral result: both v1 genuine failures are corrected twice. Withdrawal uses `retire`, creates
  no replacement/new Proposition and writes absence of any current delivery commitment. Dependency
  satisfaction uses `retire`, retains the security-dependency frame and writes only its satisfied,
  nonblocking current status. Replacement, reassignment and constraint removal also pass twice.
  Date-unset uses `replace`, preserves the current delivery commitment, removes Friday and states
  that no committed delivery date is set in both the Proposition and State.
- Frozen scorer result: the immutable classification is `TYPED_STATE_PROJECTION_FAILED`, with 10/12
  requests and 5/6 case types mechanically passing. The date replacement statement matches an
  accepted paraphrase, but the State summary says “with no committed delivery date set.” The
  phrase-list helper accepts “no committed delivery date is set” and several other equivalents but
  not this form, so `current_commitment_preserved` alone is false in both repetitions. Preserve the
  original receipt and scores. Raw-response interpretation is 12/12 requests and 6/6 semantic case
  types; this is evaluator false-negative evidence, not a revised mechanical result.
- Evidence: immutable live receipt
  `artifacts/evaluation/typed-state-projection-v2/live-run-1.json`, SHA-256
  `f7549dcfca06c3c983ff837d2a41fac90410e6de8055024079bb6c46765647d6`; byte-identical twelve-line
  prompt log SHA-256 `0fc22bdb18ab38b86eb3c5b1f6ce5c400fa9ba9433a503bc2ab2d6bbb029f96e`;
  append-only twelve-line model-call log SHA-256
  `fcfb892d2bc0b9a93ffc15bf84e90ad06e85429c2168525b8b396096a24a78d3`.
- Accounting: 24,746 input and 1,229 output tokens, 98,966 input and 4,895 output characters, and
  166,650 aggregate provider milliseconds. Reported cost is zero only because pricing was not
  configured.
- Lifecycle and boundary: add only three immutable live artifacts and update current learning,
  decision, TODO and handoff records. Executable and test bytes remain identical to the fully
  verified 670-test clean commit, so the suite was not repeated after receipt-only documentation.
  Production v20, runtime/contracts, State/Memory persistence, Retrieval, schemas, migrations,
  configuration and composition remain unchanged. Nothing is superseded, retired or deleted and all
  prior evidence remains immutable. Do not repeat this twelve-call matrix solely to enumerate another
  paraphrase. No adversarial rerun, production promotion, 50-signal trajectory or H2/H3 resumption is
  authorized.

## 2026-08-20 — Eight-case typed-State adversarial replay frozen provider-free

- Advancement boundary: accept the preserved v2 raw-semantic 12/12, 6/6 interpretation as sufficient
  to leave the repeated typed-frame matrix. Do not rewrite its 10/12 mechanical receipt or rerun it
  for another paraphrase. Freeze the previously deferred eight reviewer adversarial cases as the next
  independent quality gate.
- Frozen matrix: active conditional, considered conditional, inactive important rule, active
  cross-Object dependency, completed one-off prerequisite, withdrawn commitment, conflicting
  attributed perspectives and routine no-change. Each runs once, so the live ceiling is exactly
  eight physical calls. All requests must be attempted despite semantic failures and no retry is
  permitted.
- Prompt composition: start from the exact prior scope-guarded adversarial requests and apply the
  frozen v2 prompt transform only. Every request receives the always-on State rule; only withdrawn
  commitment has a mutable Proposition target and therefore receives the conditional lifecycle
  action rule. All non-instruction request fields, tool capabilities, schemas and the existing 16
  positive/negative scorer controls remain unchanged.
- Source controls: recover all eight prior request digests and the exact prior 7/8 result, including
  withdrawal failing only `clean_current_state`. Separately recover the immutable v2 10/12 mechanical
  shape, its two exact date-unset lexical false negatives and the accepted six-frame raw-semantic
  boundary.
- Evidence: immutable provider-free receipt
  `artifacts/evaluation/typed-state-projection-adversarial-v1/provider-free-preflight-v1.json`,
  SHA-256 `687aaf27d0dea1ad9faefb85aa8f3456e439874c918e8aa0cad81acd5251691b`;
  eight-line prompt log SHA-256
  `e794baa51ef2496bc2c2e80b4849e69d1550d71e17e5498012f06527f7da0428`;
  unchanged expectation digest `a763c61a77ab0b712484d7eae9047798cf6ac759e528b8f00d6a993310a475ac`.
- Verification: formatting, Ruff, strict mypy over 109 source files, architecture, public contracts,
  I0-I10 and all 676 tests pass in 370.26 seconds. Zero provider calls executed and no model-call log
  exists.
- Lifecycle and boundary: add one versioned evaluation runner, one focused test module, two immutable
  preflight artifacts and current journey/decision/TODO/handoff records. Preserve every prior script,
  scorer, prompt and receipt. Production v20, runtime/contracts, State/Memory persistence, Retrieval,
  schemas, migrations, configuration and composition remain unchanged. Nothing is retired or deleted
  and no compatibility path is introduced. Fresh explicit authorization is required for exactly
  eight `gpt-5.6-sol`/medium calls with no retries. This does not authorize production promotion,
  the 50-signal trajectory or H2/H3.

## 2026-08-20 — Typed-State prompt passes the full frozen adversarial replay

- Execution: the authorized `gpt-5.6-sol`/medium assay ran from clean detached commit
  `91ae4d595ad3ae1aea7f062ad8733889abbdbfc7`. It attempted and completed exactly 8/8 physical
  calls with no call failure, retry or early stop. The eight-line live prompt log is byte-identical
  to the provider-free prompt log, and the model-call log contains eight successful ordinal records.
- Result: immutable classification `TYPED_STATE_ADVERSARIAL_PASS`; all eight existing case scorers
  pass. Active and considered conditionals enter State without duplicate Memory; the inactive rule
  becomes only a Proposition; the active cross-Object dependency enters both States and one
  Proposition; the completed prerequisite writes only the current unblocked effect; withdrawal
  retires the old commitment and writes clean current absence; attributed conflict remains unresolved
  in State; and routine unchanged activity produces only `no_change`.
- Evidence: immutable live receipt
  `artifacts/evaluation/typed-state-projection-adversarial-v1/live-run-1.json`, SHA-256
  `4ddffc4791bed5ea39085ac6f78765095ac3398dc5a6d11aa0b22ae14b83f6b4`;
  byte-identical eight-line prompt log SHA-256
  `e794baa51ef2496bc2c2e80b4849e69d1550d71e17e5498012f06527f7da0428`;
  append-only eight-line model-call log SHA-256
  `c5de9bff2820abcaa21cc561c961b4bfeb2ddb5ea619448960b603d72d786abc`.
- Accounting: 14,248 input and 682 output tokens, 56,982 input and 2,712 output characters, and
  85,504 aggregate provider milliseconds. Reported cost is zero only because pricing was not
  configured.
- Lifecycle and boundary: add only three immutable live artifacts and current
  journey/decision/TODO/handoff records. Executable/test bytes remain identical to the fully verified
  676-test clean commit, so the suite was not repeated after receipt-only documentation.
  `learnings.md` does not need a new entry because the run exposed no new failure or reusable
  guardrail. Production v20, runtime/contracts, State/Memory persistence, Retrieval, schemas,
  migrations, configuration and composition remain unchanged. Nothing is superseded, retired or
  deleted and all earlier evidence remains immutable. This pass supports taking the v2 prompt to a
  separately designed production-integration gate; it does not itself activate the prompt, authorize
  the 50-signal trajectory or resume H2/H3.

## 2026-08-20 — Typed-State prompt promoted to the active v21 runtime provider-free

- Cutover: `semantic-state-history-context-v21` supersedes v20 for all new assimilation and
  reconciliation executions. The runtime now composes the exact capability-shaped assimilation
  core, always-on typed current-State projection and exact conditional-scope guard. Search appears
  only when `search_memory` is available; historical-State guidance appears only when projected
  history exists; the Lifecycle module and retire-versus-replace action rule appear only with
  mutable targets; Reconciliation appears only in reconciliation mode. Question answering retains
  its prior independent prompt.
- Exact promotion proof: the production composer recreates all eight requests from the immutable
  passing adversarial gate. Every instruction string, complete Turn digest, full rendered provider
  prompt and rendered-prompt SHA-256 matches the live log exactly. Seven cases use the
  3,195-character instruction block with SHA-256
  `e6950d29fdbe483e8a8da56e2d3df26dd11d1276c771137cef3a51de5ff0fb58`; the sole mutable-target case
  uses the 3,810-character lifecycle form with SHA-256
  `8f13e7b127d7bd44ef3d5b51cd6bfac13b03a9db81a4948c712883bdc7feaf58`.
- Evidence: deterministic provider-free receipt
  `artifacts/evaluation/typed-state-prompt-production-integration-v1/provider-free-receipt.json`,
  SHA-256 `64c9d4581358d438d198ec5477d1a8537d2cf269352fb1e3157ce8625bb9118c`.
  Its immutable source is the prior 8/8 live receipt SHA-256
  `4ddffc4791bed5ea39085ac6f78765095ac3398dc5a6d11aa0b22ae14b83f6b4` and byte-identical prompt log
  SHA-256 `e794baa51ef2496bc2c2e80b4849e69d1550d71e17e5498012f06527f7da0428`.
- Verification: the integration runner made zero provider calls. Formatting, Ruff, strict mypy over
  109 source files, architecture, the updated public contract snapshot, I0-I10 and all 679 tests pass
  in 330.16 seconds. One first-pass failure was a historical retention-forensics test incorrectly
  reading the newly active prompt for v20-only ablation clauses; it now validates the immutable
  reconstructed v20 source Turn. A concurrent-session assertion also failed once and passed both its
  isolated rerun and the complete final gate without a workflow change.
- Lifecycle: modify the active prompt composer, runtime context-to-module wiring, execution-config
  default, public snapshot and active tests; add one deterministic integration runner, focused test
  and receipt. V20 is superseded only as the default for new executions. Preserve all v20 journals,
  prompt logs, evaluation scripts, scorers and immutable receipts. No schema, migration, State/Memory
  persistence, Retrieval implementation, provider protocol or composition root changed. Nothing is
  retired or deleted and no feature flag, dual-read or dual-prompt compatibility path exists.
- Boundary: the local runtime cutover is implemented and provider-free proven, but it has not been
  deployed or operated in production. No additional live/model call was made. The 50-signal
  longitudinal trajectory, H2/H3, general Retrieval repair, Company State and later State-first
  stages remain paused pending their own explicit advancement and authorization.

## 2026-08-20 — H2 selector v2 closed both known robustness defects

- Authorization and starting point: the user explicitly resumed the State-history program through
  H6 and authorized the needed real-model calls for ten hours. The clean H2 discovery commit was
  integrated into the active v21 branch while preserving the unrelated `AGENTS.md` and `.DS_Store`
  worktree changes and leaving the dirty historical integration worktree untouched.
- Measured defects: v1 removed the complete candidate token set as common when only one candidate
  existed. It also spent its character/version budget per row, which could drop an oversized anchor
  while retaining a nearby row that did not appear in any anchored selection window.
- Repair: selector v2 includes current-State tokens in common-term intersection, admits each ranked
  anchor window atomically and validates that selected rows are exactly the union of reported
  anchored windows. The State-store access/snapshot boundary, at-most-256 candidates, two anchors,
  eight versions and 8,000 characters remain unchanged.
- Provider-free proof: the focused selector/store/assay tests pass, including both new regressions.
  The frozen discovery corpus again recovers 8/8 exact and 8/8 semantic-equivalent oracle targets,
  returns no history for duplicate-current or restricted negative cases and records zero access,
  duplication, replay or State-compression-loss failures. Formatting, Ruff, strict mypy over 110
  source files, architecture, public contracts, I0-I10 and all 685 tests pass.
- Receipt: `artifacts/evaluation/state-history-discovery-v2/provider-free-receipt.json`, file SHA-256
  `d1f73db80b5397a500c5285108e094aa7bad4ee94b432748106f9b2c3b9129a0`, internal digest
  `d3a95d5d412abd8eed9dd6a8aedaa9c05c04a796ae53eacd70fb69a5fa780d58`, runtime-manifest digest
  `91d9704f43058c887f498859934e0d0e170ff5e9f267683f86f73e5c65dcf1d6`.
- Lifecycle and boundary: add only the v2 receipt; modify current selector/assay/tests/records;
  supersede v1 selector semantics in current code while preserving the v1 receipt and source commit.
  No schema, migration, runtime history projection, provider call, feature flag, compatibility path,
  retirement or deletion occurred. H2 proves discovery only. H3 atomic model projection and exact
  historical-version/effect lineage is now active.

## 2026-08-20 — H3 activated journaled history and exact formation lineage atomically

- Boundary: H3 combines R3 projection and R4 lineage in one runtime cutover. No intermediate state
  exposed historical State without recording exact formation references. General Retrieval remains
  Evidence/Proposition-only, prompt v21 and `capability-calls-v6` remain active, and no new provider
  tool, State handle, schema, migration, index, flag or compatibility table was added.
- Runtime flow: after the access/snapshot-safe current-State load, the existing H2 selector reads at
  most 256 prior same-Object versions, selects within the global two-window/eight-version/8,000-
  character budget and stores sanitized selected windows plus selection-receipt digests in the
  existing journal snapshot. The existing provider section projects them as historical superseded
  orientation only. Question runs and zero-window cases retain the prior empty behavior.
- Exact lineage: `ObjectLocalStateFormationContext.historical_state_inputs` records one ordered
  Object ID, State version and effect digest for every visible historical version. Admission matches
  that complete tuple to the frozen journal snapshot; missing, hidden or changed references fail.
  Historical inputs add no Evidence support and expose no citation, mutation or Object-authority
  handle. The end-to-end regression confirms the new State version supports only the current trigger
  Evidence even though the model used prior State orientation.
- Compatibility: old formation JSON that lacks the new field hashes exactly as before. New effects
  explicitly serialize `historical_state_inputs`, including `()`, so absent legacy data remains
  distinguishable from a current run with no history. The existing JSONB column is sufficient;
  TODO-20260817-036 retains ownership of eventual legacy cleanup.
- Replay proof: the final integration run journals versions 1-3, projects exactly 1-3, persists their
  exact effect digests and commits State version 5. Terminal replay returns the frozen outcome with
  zero additional history reads and zero model calls after a newer current version exists.
- Verification: the immutable receipt passes five focused scenarios with zero semantic attempts and
  zero provider calls. Formatting, Ruff, strict mypy over 110 source files, architecture, public
  contracts, I0-I10 and all 687 tests pass.
- One failed full-gate attempt: the first 686/687 run failed only because the old immutable v21
  receipt test required its historical `runtime.py` hash to equal all future runtime bytes. The
  eight instruction, Turn and rendered-prompt matches remained exact. The test now preserves the old
  receipt and compares its semantic proof excluding historical runtime provenance; the H3 receipt
  owns current hashes. The next full run passed 687/687.
- Receipt: `artifacts/evaluation/state-history-runtime-integration-v1/provider-free-receipt.json`,
  file SHA-256 `eb3892fd7a961d22d9c2e18a3947d593c83197b8cd00e7a631f141a4017de11a`,
  internal digest `67934ec1cc66579109c8ed3f32115c376268c73ae9e640c34c3e08fd12d16ced`,
  runtime-manifest digest `2c64758847a766488fc42f6a2b1570ddae23d127b54d419ba5bbcf8cf7d5316c`.
- Lifecycle and next gate: add bounded snapshot/formation contracts, one public formation-reference
  type, the H3 assay/receipt and tests; modify runtime, admission, serialization, public snapshot and
  records; supersede only default-empty history projection when a window is selected. Preserve every
  old receipt and runtime boundary; retire/delete nothing. H4 automatic-versus-oracle comparison is
  next, provider-free before any authorized live call.

## 2026-08-20 — H4 automatic-versus-oracle gate frozen and passed provider-free

- Frozen live shape: five semantic cases pair `oracle_trajectory` with `automatic_trajectory` for
  exactly ten independent calls. H1 already owns Current, so Current is not rerun. Restricted history
  remains a sixth provider-free non-exposure gate and consumes no live call. The user authorized the
  real-model calls within the active ten-hour window.
- Discovery layer: automatic selection returns Legal 1-4 for oracle 2, correction 3-6 for oracle
  3-4, Selene 5-8 for oracle 5-7, counterexample 8-10 for oracle 8-9 and empty duplicate/restricted
  results. Exact oracle recall is 8/8. After semantic-equivalent trajectory versions are accounted
  for, no case has more than two irrelevant adjacent rows; all version/character limits pass and the
  restricted fragment is absent from provider context and receipts.
- Context/downstream layer: the existing factorized v6 diagnostic is reused unchanged. Both arms are
  scored independently for synthesis, present materiality, durable reuse, resolution, eventual
  destination, source inspection and immediate action. Automatic precision separately rejects the
  distinctive training, pricing/renewal, support-review and facilities-inspection meaning present
  only in nonrequired adjacent rows. All ten contract-perfect outcomes pass every dimension and
  precision check.
- Failure attribution and H5: selector recall, oracle downstream, automatic downstream-use and
  automatic precision failures are separate. Provider-free fault controls reproduce selector miss,
  selected-but-unused history and noise without conflation. No selector miss exists, so H5 has no
  activation candidate before live execution.
- Verification: the immutable preflight made zero semantic attempts and zero provider calls.
  Formatting, Ruff, strict mypy over 110 source files, architecture, public contracts, I0-I10 and all
  690 tests pass.
- Receipt: `artifacts/evaluation/state-history-automatic-oracle-v1/provider-free-preflight.json`,
  file SHA-256 `4e79848a826f7ea9ecf8ef1b3f2fd40d9ac883b68d2e6540f3a1e3852bde00f3`,
  internal digest `0910d7f78a7a67c936de47b2bb28351c2dff3ebb2f678a8fa6112a492aaaf7ef`,
  runtime-manifest digest `87b690b235b23c2230ff358647cb26eb7c186e93f2706e1f18459b54320f5a2c`.
- Lifecycle and next gate: add only one evaluation runner, focused test, preflight and records;
  preserve all H1-H3 and production bytes; supersede/retire/delete nothing. Commit exact clean bytes,
  create an isolated clean worktree and run all ten live calls even if early outcomes fail.

## 2026-08-20 — H4 live completed, H5 skipped and H6 retained the existing index

- Failed-run preservation: H4 v1 reached post-loop receipt construction after all ten adapter
  invocations, then failed because a relative prompt-log path was compared with the absolute
  repository root. The ephemeral provider responses were no longer recoverable, so the attempt has
  semantic verdict `NOT_EVALUABLE`. Its immutable failure receipt records ten attempted calls and
  makes no provider-success or quality claim. V2 resolves every artifact path before calls, writes
  the complete prompt log before spending and fsyncs each response, score and call record before the
  next attempt. The v2 provider-free preflight and all 692 repository tests passed before rerun.
- Live accounting: v1 consumed ten unscored attempts. Under the user's continuing ten-hour
  authorization, v2 made exactly ten replacement calls from clean commit `c153ce7`; cumulative
  attempts are therefore twenty, but only the ten journaled v2 outcomes are scored. All ten provider
  calls succeeded, all diagnostics parsed and every response, selector trace, prompt and call record
  is preserved.
- Live result: exact selector recall remained 8/8, restricted and duplicate cases remained empty,
  and the automatic precision fragments were absent. Correction, Selene and duplicate pairs passed.
  Automatic Legal saw versions 1-4; adjacent version 3 states that Legal review delayed launch and
  caused the model to resolve the causal question and target `CURRENT_STATE`, while the oracle-only
  version 2 correctly kept it unresolved for Investigation/source inspection. This is a genuine
  selected-context precision failure even though the frozen summary label is `DOWNSTREAM_USE`.
  Both counterexample arms correctly described one no-delay review and one delayed review, but the
  frozen lexical group did not recognize the explicit “counterexample to ... always” construction.
  Preserve the mechanical 7/10 synthesis, 9/10 resolution and 9/10 destination score; do not
  post-hoc rescore the receipt.
- H5 decision: no case had a selector-recall miss, and no model-authored precise question identified
  a different missing same-Object window. H5's activation condition is false. No State-history
  Search result, provider tool or contract is added.
- H6 measurement: the new provider-free assay populated 400 Objects by 300 State versions, or
  120,000 rows, in a disposable migrated PostgreSQL 16.13 database. The exact bounded 256-version
  candidate query used `object_local_state_latest_idx`, performed no sequential State-table scan and
  returned versions 44-299. Forty warm direct samples measured 0.495 ms median, 0.920 ms p95 and
  1.167 ms maximum. Twelve full store samples, including snapshot and 256 Evidence-visibility checks,
  measured 110.452 ms median, 139.549 ms p95 and 139.549 ms maximum. Both pass their predeclared
  25/750 ms local gates.
- H6 decision and lifecycle: retain the existing owner/version index. Add no text-search column,
  GIN index, vector table, embedding candidates, transition projection, background work, schema or
  migration. Add only the evaluation script, focused tests, immutable receipt and records; modify no
  production runtime, contract, provider, Retrieval, configuration or composition path; supersede,
  retire and delete nothing. The first H6 setup attempt failed before measurement because the fixture
  omitted migrated `created_registry_version`; the fixture was aligned and the clean rerun passed.
- Final verification: formatting, Ruff, strict mypy over 110 source files, architecture, public
  contracts, I0-I10 and all 695 tests pass. The receipt digest and every H4/H6 companion hash were
  independently rechecked before closeout.
- Evidence: H4 v1 failure receipt
  `artifacts/evaluation/state-history-automatic-oracle-v1/live-run-1-harness-failure.json`, SHA-256
  `168886d06151fb382572b54c352fc4f26a386202922fe5fb453cc4778ecfdaef`; H4 v2 live receipt
  `artifacts/evaluation/state-history-automatic-oracle-v2/live-run-1.json`, SHA-256
  `a44019e74b7bfc14ef8ff49e21253fb5a6f4ff724653a4a1a70c40e12f1d5185`, receipt digest
  `6873dab0cf1f0bd8b89395442c36099af9a7e9e68651baafbeb2d129d68986bd`; H6 receipt
  `artifacts/evaluation/state-history-direct-read-v1/provider-free-receipt.json`, SHA-256
  `3525f2dfc52e71880f5f25a533f73e370239f03a515fdaf3331f584cfacc38f6`, receipt digest
  `6a438d661abf0d4e8a5b742356a69512fe36283b5dd21fb5c8c9531ee7e5ec0f`.

## 2026-08-20 — H4 adjudicated and H7 frozen provider-free

- H4 repair: the user explicitly accepted the automatic Legal answer as correct. The new
  `input-conditioned-correctness-v1` adjudication therefore scores the weaker oracle input as a
  correct unresolved hypothesis and the stronger automatic input, which includes causal State v3,
  as a correct resolved Current-State conclusion that still requires exact source inspection. The
  two counterexample outputs pass their expressed logic rather than an incomplete synonym list;
  automatic non-review detail is retained as a non-decisive diagnostic. All 10/10 immutable v2 raw
  outcomes pass the new versioned adjudication. The old v2 receipt and its 7/10, 9/10 and 9/10
  mechanical dimensions remain byte-identical and are not post-hoc rescored.
- H7 corpus: a new evaluation-only runner uses the real production Semantic Loop, H2 selector, H3
  journal/projection/formation lineage, ordinary Retrieval, admission, Memory and State store. It
  contains exactly 50 public signals in five batches of ten, plus one restricted historical-State
  control. LR-7 causality, BC-9 capacity and the RV-1/RV-2 review contrast enter State while active,
  disappear from compact current State while inactive, and are automatically selected when later
  triggers name only their record identifiers/questions. No oracle history is injected.
- Provider-free result: all five batches and the source-revision reconciliation pass in eight
  model-shaped attempts and zero provider calls. State versions advance from 3 through 7 after two
  evaluation seed versions. Batch 4 freezes history versions 2-4 and exact Search Evidence ordinal
  3; batch 5 freezes versions 2-5 and exact Search Evidence ordinals 5, 6 and 7. Every formation's
  historical versions exactly match the provider projection. Immediate replay adds no model call or
  history read. The $5.0 million Proposition is replaced exactly once by $5.2 million; final Memory
  contains one corrected contract, one BC-9 rule and one review counterexample. Duplicate signal 29
  is no Proposition basis. The hidden version is absent from every selected window, prompt and
  receipt.
- Diagnostic repairs before freeze: the first scratch setup timestamp was later than Retrieval's
  real snapshot time, so the otherwise visible baseline State was out of snapshot; the seed was
  moved to an earlier fixed instant. Broad Object-named Search questions saturated the Object lane
  with routine Atlas Evidence; questions were narrowed to distinguishing record identifiers and
  causal wording. A sentence-initial `Its` failed the existing identity guard; the frozen State uses
  explicit `Atlas`. The first live launch then stopped before artifact creation or provider use
  because the guard expected the assay version at the preflight root while the first receipt stored
  it only inside `execution`; v2 adds the root field and a regression test executes the exact live
  guard. These repairs made zero provider calls.
- Evidence: H4 adjudication
  `artifacts/evaluation/state-history-automatic-oracle-v3/provider-free-adjudication.json`, SHA-256
  `780ea292878f98bee93a54cd6c1c1ffbd1f39bd46408299e4f12ab32a2a281d3`; live-guard-complete H7
  preflight `artifacts/evaluation/state-history-longitudinal-v1/provider-free-preflight-v2.json`,
  SHA-256 `0f1b3aadc852ff4cd005dda0359af1d7d0f50f9e8144db78c6982bf6c0e0d585`, receipt digest
  `5720d8f75d470ea7837bfa69e4d703d04237d55ad6a0ff81a976ab0d18c77d42`. Preserve the first
  preflight unchanged as evidence of the otherwise-passing schema-incomplete guard input.
- Lifecycle: add two evaluation runners, two focused test modules and three immutable provider-free
  artifacts; modify only learning/handoff records. Supersede the H4 equal-outcome interpretation,
  not any receipt or runtime. Preserve prompt v21, H2/H3 runtime, H5 skip, H6 index decision, schemas,
  migrations, Retrieval contracts, configuration, composition roots and all earlier evidence.
  Retire/delete nothing and add no compatibility path. The user authorized the separately bounded
  H7 live run; its fixed physical-call cap is ten, with every prompt and response fsynced before the
  next call.

## 2026-08-20 — H7 live run 1 completed and failed downstream

- Execution: clean commit `1518672f7c6a71c327ca5022204947be28e7c946` completed all five exact
  ten-signal batches. All nine `gpt-5.6-sol`/medium calls succeeded and parsed; one bounded semantic
  repair made the live total one call above the eight-attempt provider-free reference. The run used
  29,797 input tokens, 1,422 output tokens, 361,313 ms cumulative provider latency and at most 17,591
  rendered prompt characters. The provider returned no priced cost.
- Passed boundaries: automatic H2 history appeared in both reactivation batches, restricted Atlas
  State and substance stayed out of model context and receipts, all immediate replays added zero
  calls/history reads, the $5.0 million contract was replaced by one $5.2 million Proposition,
  duplicate signal 29 remained no basis and current State remained compact and citation-free.
- Failure: batch 4 history caused the model to Search for the LR-7 cause, but ordinary bounded
  Retrieval omitted old Evidence 3. Batch 5 history caused a Search for RV-1/RV-2, but exact Evidence
  5/6 was omitted. Each result spent the twelve-result budget on three current Propositions plus nine
  Evidence selected from 41/48 offered Evidence candidates. The model safely left both claims
  unresolved instead of using historical State as proof. Complete reactivation therefore remained
  0/3 and H7 stays open.
- Evaluation boundary: the raw receipt also contains lexical false negatives for valid `blocks`,
  `unchanged` and unresolved-access wording; a hard-coded one-version-per-batch assumption broken by
  a legitimate reconciliation State write; and an Atlas-only bare-version lineage comparison that
  counted Lyra's public version 1 as extra. BC-9 was correctly kept as a dormant Proposition rather
  than State before its antecedent was active. Preserve these as evaluator/corpus defects, not as a
  reason to rewrite the genuine failed receipt.
- Evidence: `artifacts/evaluation/state-history-longitudinal-v1/live-run-1.json`, SHA-256
  `dc3ca79831193cbabc8f9b17c6f36405d097bc84523524392ec94b55f4a6ac04`; prompt log SHA-256
  `41e30cf5c2f9586539483d095ab3f89f66d956db5d5bd10496b7c88458b86860`; attempt log SHA-256
  `b5354c51cb4b8004e93804f178f4f91cbdfdbeb0567b94e21e00dc8ee98f011d`; diagnostic
  `artifacts/evaluation/state-history-longitudinal-v1/live-run-1-analysis.md`.
- Lifecycle: add only the immutable receipt, two durable journals and diagnostic; modify learning
  and handoff records. Production prompt v21, runtime, contracts, schemas, migrations, configuration,
  indexes, provider protocol and composition roots remain unchanged. The user directed that no
  further run occur.

## 2026-08-20 — H7 v2 doubled-budget comparison frozen provider-free

- Resumption: the user explicitly resumed H7 after the v1 stop and authorized the simplest
  controlled comparison: increase only Search capacity before prompt or Retrieval-ranking work.
- Change: `state-history-longitudinal-v2` raises the H7 per-Search budget from 12 results/12,000
  characters to 24/24,000. Corpus, prompt v21, deterministic Retrieval/fusion, evaluator, model,
  one-round/one-question discipline and ten-call cap remain unchanged. Production defaults and
  CompanyYear configuration are deliberately untouched; this is an evaluation hypothesis first.
- Provider-free result: 5/5 exact ten-signal batches, 3/3 reactivations, exact Evidence descent,
  access filtering, correction, duplicate/no-basis behavior and replay pass in eight deterministic
  attempts and zero provider calls. Focused tests, Ruff and strict runner mypy pass.
- Evidence: `artifacts/evaluation/state-history-longitudinal-v2/provider-free-preflight.json`,
  SHA-256 `b9e5220520f2c42b137209f7ecd73b3f363b9b2ce9105535a4d5674998ad7233`, receipt digest
  `4cbc547026ee254b7e61f54cfe940bff82d5d1e59be9697045d2893bc48db0ca`, runtime-manifest digest
  `876090d935be1276cabfd30a93675e1183261283d092afd7de8641a4ab08f30d`.
- Lifecycle: modify only the evaluation runner/test and records; add one versioned preflight.
  Preserve every v1 artifact and failed result. The temporary override is removed when the user's
  citation/grounding policy is finalized or when the live comparison shows it does not recover the
  exact Evidence. No production code, prompt, schema, migration, index or compatibility path changes.

## 2026-08-20 — H7 v2 live limit comparison completed

- Execution: clean commit `1f35ad118a4e9ca19a9b727a2a23e702e2680cb0` completed all five exact
  batches in eight successful calls under the unchanged cap of ten. Usage was 25,634 input tokens,
  1,466 output tokens and 302,913 ms cumulative provider latency; the largest prompt was 14,919
  characters.
- Evidence delivery: batch 4 automatically projected causal LR-7 history, the model asked one
  precise source question and Search returned required Evidence 3 plus completion Evidence 11. The
  causal reactivation obligation passed. The actual Search offered only three candidates, so its
  live result combined improved query precision with the higher safety margin rather than exercising
  the 24-result ceiling.
- Isolated limit proof: replaying the exact failed v1 LR-7 question against the same frozen v2
  snapshot omitted Evidence 3 with 12/12,000 and included it with 24/24,000. A separate RV replay in
  the changed v2 context included Evidence 5/6 at both limits and is not a causal comparison.
- Durable behavior: the model established BC-9 and the RV counterexample as Propositions in batch 1,
  so batch 5 correctly reused current Memory without Search and activated both meanings in State.
  Correction, compact citation-free State, duplicate/no-basis behavior, access filtering and replay
  remained correct. Final Memory held the corrected contract, EMEA dependency, BC-9 and RV
  counterexample exactly once.
- Mechanical boundary: the unchanged evaluator still reports 0/3 because it requires dormant BC-9
  in early State, literal wording, exactly one Atlas version per batch, Atlas-only bare-version
  lineage and a batch-5 Search even when current Memory already answers the questions. Preserve that
  raw failure; a formal H7 pass needs versioned invariant-based adjudication, not another live call.
- Evidence: `artifacts/evaluation/state-history-longitudinal-v2/live-run-1.json`, SHA-256
  `e7c67fe726e39ca52b2dae7f0e6a20b9154dcbc211e73370f98d4ee0bac9ba43`, receipt digest
  `d5ed528d1fa203f45b1b10ed62089a3acd051b83576a34e471a58a91e9489553`; diagnostic
  `artifacts/evaluation/state-history-longitudinal-v2/live-run-1-analysis.md`; structured zero-call
  replay `artifacts/evaluation/state-history-longitudinal-v2/provider-free-budget-replay.json`,
  SHA-256 `151ad8332fa2007d375d7f402dd0d8c0c0a4043cc7a817deacff2a9ffaae305b`.
- Lifecycle: add v2 live receipt, two journals and diagnostic and update records. Preserve v1 and
  every production runtime byte. No schema, migration, prompt, Retrieval, global configuration,
  index or compatibility change occurred.

## 2026-08-20 — H7 formally closed by invariant adjudication

- Change: add one provider-free `longitudinal-outcome-invariants-v1` adjudicator over the pinned H7
  v2 live receipt. It scores completion/provider integrity, automatic history, authority/access,
  replay, correction/final Memory, the three semantic reactivations, restricted-unknown behavior,
  duplicate control and preservation of the raw mechanical score.
- Result: all 12 invariants pass with zero semantic attempts, zero provider calls and no database.
  LR-7 still requires delivered Evidence 3. BC-9 and the RV counterexample may validly reactivate
  from already-current Memory without an unnecessary Search. Complete multi-Object formation may
  contain more inputs than the Object-local projected history while access checks remain decisive.
- Raw boundary: the immutable v2 receipt remains mechanically failed at 0/3 and is neither modified
  nor rescored. The adjudication is the separate formal H7 semantic verdict.
- Validation: six focused tests, including four negative controls, plus scoped Ruff and strict mypy
  pass. A complete suite was deliberately not repeated because no production/runtime byte changed
  and those exact runtime bytes already passed the 703-test gate before the live comparison.
- Evidence: `artifacts/evaluation/state-history-longitudinal-v2/provider-free-adjudication.json`,
  SHA-256 `21e76ce31c356aa8034e097e667a41f45038078153c41b3c35bbdc8f6cd1b6bd`, receipt digest
  `9435b715e08645c262efe870cc48353280261c72af37860238ea2036d1c76043`.
- Lifecycle: add one evaluation-only script, focused test and immutable adjudication receipt; modify
  only learning/handoff records. Supersede the raw evaluator only as the formal semantic verdict,
  while preserving it as immutable evidence. Retire/delete nothing. Runtime, prompt, Retrieval,
  schemas, migrations, contracts, indexes, global configuration and compatibility paths are
  unchanged. The 24/24,000 H7 override remains evaluation-owned; production promotion is deferred
  until a specific production consumer is selected.

## 2026-08-20 — Company-demo rehearsal passed and bounded live gate stopped the sequence

- Starting point: isolated worktree `fyralis-h4-live`, branch `codex/state-history-h4-live`, from
  requested commit `778d6a5`. The active checkout was not modified.
- Provider-free result: the reduced rehearsal exercised 200 open and 200 restricted signals across
  all 48 source profiles in 20 exact batches, with duplicate, revision, perspective, two long
  documents, launch/incident lifecycle, source checkpoints, three semantic invocations, five
  read-only questions and an integrated crash/restart fault. Every invariant passed with zero
  provider calls. Corpus digest:
  `f1efe75e6d22d2a0511f261122329ddfbf03171811534d7a8c78f8e95e0446fc`.
- Live result: the frozen 30-signal open canary used `gpt-5.6-sol` at medium effort. Three
  assimilation finalizations, one localized repair and two answer finalizations completed in six
  successful calls under the hard cap of eight. Both public questions were correct, grounded and
  read-only. Twelve canonical effects proved real model mutation, but no target Product State or
  Memory lifecycle was created; long-document Project material dominated the two mixed batches.
  The required real correction/history-reactivation invariant therefore failed.
- Stop boundary: preserve the failed receipt and retained database
  `fyralis_demo_live_3c81545a6e8d`. Do not use the two unused cap calls to post-hoc repair the frozen
  gate. Redesign and re-prove a versioned target-lifecycle canary before another live attempt. The
  saved-query CLI and 52,047-signal run remain blocked and were not implemented or executed.
- Validation: focused rehearsal/live-canary tests, the plan-named runtime failure-path tests, scoped
  Ruff, strict mypy and `git diff --check` passed. No complete suite was run because the change is
  evaluation-only and does not alter a production runtime or shared contract.
- Lifecycle: add evaluation runners, scripts, focused tests and versioned immutable evidence;
  modify learning records only. Preserve all passing and failed bundles. Modify no runtime prompt,
  Retrieval path, contract, schema, migration, index, composition root or global configuration.
  Add no compatibility path and retire/delete nothing.

## 2026-08-21 — Versioned company-demo live lifecycle passed after negation adjudication

- Change: freeze a 40-signal v2 canary with four exact target stages—suspected cause, unknown cause,
  corrected credential cause and closed/operational—plus both long-document shapes and restricted
  rumor controls. Bind live execution to a clean matching zero-call preflight and hard cap it at
  eight physical calls.
- Live result: `gpt-5.6-sol` at medium effort used all eight calls successfully. Product 01D98D
  received four ordered State versions; corrected formation reactivated earlier State; the final
  State closed the incident; no episode-only Proposition was admitted. Both public answers were
  grounded, read-only and free of restricted citations.
- Evaluation boundary: the raw receipt failed one invariant because its scorer found `remains
  pending` inside `no incident remediation remains pending`. Preserve that raw failure, journals,
  tenant export, dump and retained database. A separate zero-call v1 adjudication using corrected
  negation semantics passes with no failed invariant and no additional provider call.
- Next stage: saved-state questions now remain provider-free by default but accept explicit model,
  effort, timeout and physical-call controls under `--authorize-live`, with durable per-call logs.
  The ordinary corpus runner also exposes the plan's demo-local 30-result/24,000-character Search
  controls. The runbook freezes the open-only 52,047-signal command and stop conditions.
- First scale boundary: clean commit `6cdc442` started the open partition with zero external calls
  and stopped safely at `next_ordinal=11`. The legacy provider-free mirror tried to copy all ten
  routine records into Memory; ambiguous-Person repair expanded the response to nineteen actions
  and exhausted the finalization budget. Preserve the failed run and retained database. The new
  digest-separated scale command selects an evidence-only deterministic control that returns
  `no_change` for assimilation/reconciliation and leaves semantic quality to the live canary.
- Second scale boundary: clean commit `5303800` completed 226 exact batches with zero Propositions,
  zero Object-State effects and no semantic failure. Measured throughput degraded from roughly 6.1
  records/second over ordinals 10–500 to 0.74 over 2,000–2,250 while Retrieval repeatedly queried
  the growing Evidence/binding history. An interruption left database writes through ordinal 2,270
  ahead of saved cursor 2,261; resume failed with `ObjectCommandConflict` on deterministic binding
  replay. Preserve the v2 bundle and do not resume it.
- Validation: the canary/query controls, the full focused CompanyYear corpus-executor file and the
  two relevant script-test files pass, together with scoped Ruff, strict mypy and `git diff
  --check`. No complete repository suite was run because production semantic bytes, schemas and
  shared contracts did not change.
- Lifecycle: add the v2 corpus/preflights/live bundle, adjudicator, focused tests and runbook; modify
  only evaluation scorers and CLI composition. Preserve every v1/v2 receipt and database. No
  production semantic runtime, prompt, Retrieval algorithm, schema, migration or global default
  changed; nothing was retired or deleted.

## 2026-08-21 — Five-million-signal bounded Retrieval repair planned

- Root cause: a retained scale-v2 Object-filter query examined all 2,237 Evidence rows and, once per
  row, revisited 8,898 binding decisions. One representative execution took 2,059 ms and 812,251
  shared-buffer hits. The returned candidate cap bounded output but not database work.
- Proof correction: the earlier 100k Retrieval assay covered Evidence/Proposition lexical indexes
  but froze `object_cutoff_version=0` and `binding_cutoff_sequence=0`; it created no Objects or
  bindings and therefore did not prove the Object pathway's scale requirement.
- Plan: `docs/plans/fyralis-v1-five-million-signal-retrieval-plan.md` first freezes a realistic
  Object/binding assay and gives the smallest existing-ledger query plus two justified indexes one
  physical gate. If common, rare, multi-Object or no-match work still grows with tenant history,
  implementation proceeds to one rebuildable temporal Object-to-Evidence posting projection.
- Five-million boundary: the final provider-free physical assay must contain five million Evidence
  rows and approximately twenty million binding-object rows, preserve access/snapshot/correction/
  merge semantics, cap candidates actually inspected and canonically rehydrate selected IDs. It is
  database/Retrieval scale proof, not five million semantic writes or live-model qualification.
- Lifecycle: add one plan and point the current journey/TODO resume path to it. Runtime, schemas,
  migrations, queries, provider controls and immutable scale bundles are unchanged. The plan
  requires one selected candidate path at closeout—no production dual read—and keeps the separate
  outer corpus cursor replay repair as a prerequisite to any fresh scale v3.

## 2026-08-21 — Retrieval closed at 500k and CompanyYear replay requalified

- Retrieval boundary: clean commit `d561368` passed the physical assay at 50,000 and 500,000
  Evidence. The accepted 500k fixture contained 2,025,000 binding decisions, 2,000,000 current
  binding heads and 2,015,000 temporal postings; all invariant and byte-stable replay checks passed
  with zero provider calls. The 5M attempt was interrupted during fixture construction, its failed
  receipt and database are preserved, and the user explicitly waived another attempt.
- Replay repair: the retained scale-v2 conflict came from unordered `PrincipalContext.compartments`
  entering a legacy bind request digest after process restart. CompanyYear now keeps ordinary fresh
  binds unchanged; only an actual `ObjectCommandConflict` loads the immutable command receipt and
  validates tenant, Evidence, exact mention, resolver and expected Object before reuse. Missing
  bindings still use the canonical Object API. No conflict is silently accepted.
- Recovery proof: focused PostgreSQL tests inject a crash after every binding for one signal commits
  and after only its first binding commits. Both resumes advance ordinals exactly once, preserve
  exact Evidence/current-binding/decision counts and produce signal events 1 then 2 without
  duplicates, including forced legacy digest drift.
- Rehearsal result: clean commit `fd9684d` completed the 200-signal rehearsal through staged cursors
  61, 131 and 201. Its semantic snapshot matched the uninterrupted control, integrated batch fault
  recovery passed, all lifecycle/access/read-only question invariants passed and provider calls were
  zero. Receipt SHA-256:
  `467a156452dcba0497f994d0de8db0c4ff8a56274af6904de29307efd751cfe7`.
- Live readiness: the live runner now accepts an explicit immutable `--preflight` path instead of
  forcing overwrite of its historical default. The final v3 preflight passes on clean commit
  `c9748ac` with zero provider calls, frozen runtime digest
  `b11699be0da0c0c55439bf93a148ac553bfed4146e6a76dccc242757373b3d8a`, corpus digest
  `40686b7f3eab7245aefa9d3581f93de29aafc952ef435842a048faa8fd2198dc` and a hard next-live cap
  of eight calls. Its receipt digest is
  `a536910ca804cf0a916d3111ef51b55ee8cac31f62dc23cbe402059564331950`.
- Validation: the two fault tests, the complete CompanyYear executor test module, scoped Ruff,
  strict source mypy, architecture, public contracts and one complete repository suite pass. The
  complete suite is not rerun after receipt/document-only closeout because executable bytes are
  unchanged.
- Lifecycle: add two replay tests and one versioned rehearsal bundle; modify the CompanyYear
  executor, plans, runbook and learning records. Supersede only CompanyYear's failure on an exact
  committed binding receipt after legacy digest drift. Preserve strict conflict behavior for
  mismatched receipts, all historical migrations/receipts/databases and the current full semantic
  bootstrap. Retire/delete nothing. Schema, migration, prompt, configuration, public contract,
  composition root and provider protocol do not change. The next step is a fresh eight-call live
  authorization gate; no provider call occurred in this work.

## 2026-08-21 — Replay-repair v3 live canary stopped on invalid investigation repair

- Launch: clean commit `50fd221` matched the frozen v3 runtime and corpus digests. The user
  explicitly authorized at most eight `gpt-5.6-sol` calls at medium effort over open synthetic data.
- Result: the first ten-signal batch made two successful physical calls. Attempt 1 proposed sixteen
  effects, including the required active Product incident State, but calls 8, 9 and 16 contained
  unresolved `Its`/`its` references and entered local repair. Attempt 2 repaired the two Object-State
  calls, then proposed an investigation whose `resolution_need` did not name Project BC87A6 or any
  other issued focus Object. Trusted admission correctly returned `invalid_investigation_request`;
  the run ended `semantic_repair_exhausted` with no semantic batch commit.
- Durable boundary: ten Evidence records and 32 resolved bindings are preserved at cursor 11; zero
  Propositions, Object-State effects or investigations committed. Database
  `fyralis_demo_live_b5714fa55d7c` and its dump remain queryable. Two of eight calls were spent; the
  remaining six were not used. The 52,047-signal provider-free run was not started.
- Evidence: failed receipt SHA-256
  `afd5feb50e56cb006e45b37f00ba4a70db9c44a3c313f91397c71738327bfcc9`, receipt digest
  `c7b9b92a01e9077a50f251ee8589bf7895bed6e462b80ddcb47f2f14a78d2433`; model-call log SHA-256
  `0e523f44c4f7bab86fb149b3832105b124ffc66cddb5269c5c5b074f5067a402`.
- Lifecycle: add only the immutable failed live bundle and update plans/records. Preserve all prior
  preflights, rehearsals, scale receipts and databases. Modify no source, prompt, schema, migration,
  configuration or contract in this closeout. Do not adjudicate this as an evaluator miss: the
  investigation request violated a real admission invariant. A later repair requires provider-free
  proof on changed bytes and fresh live authorization.

## 2026-08-21 — Investigation repair failure corrected at its authority boundary

- Root fix: prompt v22/protocol v7 adds required issued `focus_objects` to
  `open_investigation`; trusted admission persists those handles as complete focus while continuing
  to ground all prose and enforce citation/access/Person authority. A generic resolution need no
  longer fails merely because it does not repeat the Object name.
- Containment: the one local repair remains unchanged. If it is exhausted and every remaining
  invalid call is a noncanonical Investigation effect, valid canonical siblings may finalize and
  the outcome records rejected ordinal, tool, diagnostic and call digest. A response with no valid
  sibling, a canonical defect, a forbidden-mode Investigation or a frontier-budget failure remains
  terminally failed.
- Replay/digest: the terminal outcome is journaled and replays without another provider call.
  `AccessLabel.required_compartments` and `PrincipalContext.compartments` now serialize as sorted
  JSON, removing cross-process hash-seed drift for new request digests; historical receipt hashes
  are preserved.
- Preflight: the company-demo v4 zero-provider preflight now runs the exact mixed-call repair,
  exhausted optional-effect replay, provider-schema focus and four-hash-seed digest regressions in
  addition to its existing corpus/bootstrap/evaluator controls. The live runner rejects every
  older preflight kind. Clean commit `d558d9a` passed all four runtime regressions and every existing
  control with runtime digest
  `1732b076962749d5fabfb2c617852f97fa4998fd8e4a7715f5edd87cab48a117`, receipt digest
  `8b42aa11e31ba83486dd616236d2ff022ff88e16abe880a0461e39b03ed4c334` and zero provider calls.
  Receipt file SHA-256:
  `395895e24dee14ceafc2e529e2fd964cd8fd8c664f1e3e0290a1b4b55316e1ee`.
- Validation: all affected provider/runtime/admission/frontier/evaluation modules pass; scoped
  Ruff, strict mypy, `git diff --check`, refreshed public contracts and the complete repository
  suite pass. No model call was made.
- Lifecycle: add typed focus, rejected noncanonical outcome metadata, v4 preflight proof and focused
  regressions; modify the active prompt/protocol, provider adapter, admission/runtime, access JSON,
  CompanyYear version wiring, live guard and public snapshot. Supersede prose-derived focus and
  all-or-nothing failure only for exhausted optional Investigation siblings. Preserve strict
  canonical atomicity, one repair, every schema/migration and immutable historical bundle. Add no
  migration, table, feature flag, dual path, 5M work or provider call; retire/delete nothing.

## 2026-08-21 — V4 live canary passes and exercises noncanonical containment

- Launch: the user freshly authorized one open-synthetic `gpt-5.6-sol` canary at medium effort with
  an exact cap of eight physical calls. Clean commit `67f5a38` matched the immutable v4 preflight,
  runtime digest `1732b076962749d5fabfb2c617852f97fa4998fd8e4a7715f5edd87cab48a117`
  and corpus digest `40686b7f3eab7245aefa9d3581f93de29aafc952ef435842a048faa8fd2198dc`.
- Result: all eight calls succeeded. Four exact ten-signal batches committed with zero assimilation
  failure; Product 01D98D State advanced through suspected network saturation, unknown cause,
  corrected expired service credential with network saturation ruled out, and closed/operational
  with no remediation pending. Corrected and closed formation referenced earlier State.
- Repair boundary: batch 1 used one local repair and then opened a valid Investigation with three
  issued focus Objects. Batch 4's initial response had six independently invalid pronoun-bearing
  calls; its repair fixed five but left one invalid `open_investigation`. Repair exhaustion recorded
  original ordinal 7, `unresolved_reference[its,its]` and call digest
  `5cb8ef7ab738c92faf168d13c3d5de4c96be9fcf9112b942b268fe760f36471a`,
  rejected only that optional effect and committed the valid canonical siblings.
- Questions: the cause answer cited the corrected credential and ruled-out network-saturation
  Evidence. The status answer cited closure/verification Evidence. Both changed no canonical table
  count and cited no restricted Evidence.
- Evidence: zero failed invariants; receipt digest
  `768197b7bac9d0ee7a4f757c4c6bdd8b663d218288daa10c8d8d9f4529c95372`, receipt file SHA-256
  `f8d88c99a882f9078e6523f5cc066811c17215fd82a304ed57a8ddff85dd1a46`, model-call log SHA-256
  `ee84236ed6efa3de9c79ab1cd17bcc3812daccd7a385ebcfaa03d9c1b540ae73`.
  Database `fyralis_demo_live_7f30c1fb04d9` and its portable export/dump remain retained.
- Lifecycle: add and preserve the immutable v4 live bundle and learning/runbook updates. Source,
  tests, prompt/protocol, schemas, migrations and configuration are unchanged from the preflighted
  commit. No adjudication, post-hoc edit, extra live call, scale execution or 5M work occurred. The
  provider-free 52,047-signal run is the next separate gate.

## 2026-08-21 — Company-demo scale closes at 18,000 signals

- Execution: fresh `open-demo-reliability-v3` processed 18,000 open-partition native records into
  18,000 append receipts and 17,736 canonical Evidence items; 264 appends were recognized
  duplicates. It created 69,947 exact bindings, ran 1,807 assimilation workflows and 111
  reconciliation scopes, and retained PostgreSQL database `fyralis_companyyear_31d7d6e67ffe`.
- Continuity: receipts were frozen at cursors 5,001, 10,001, 15,001 and 18,001. The operator stopped
  a fifth in-flight invocation after durable ordinal 16,924. The append-only journal preserves its
  unmatched started event; a fresh process resumed at 16,925 and reached 18,001 without a skipped or
  duplicate ordinal. This is direct operational recovery evidence, not a simulated fault claim.
- Safety: assimilation, reconciliation, question, ambiguous-binding and unresolved-binding failure
  counts are zero; no quality stop occurred. All 50 scheduled provider-free questions have no error
  or forbidden fragment, and checkpoint increments contain only question/search/deterministic-call
  counters. External calls and the physical call limit are zero. Provider-free control produced no
  Propositions or Object-State effects by design, so semantic-write quality remains owned by the
  accepted v4 live canary.
- Scope: after observing elapsed time, the user explicitly shortened the gate to 18,000 and asked
  to finish and save everything. The remaining 34,047 records were not run. Runner fields
  `completed=false`, `status=partial` and `system_quality_claim=false` remain immutable machine
  truth; DEC-20260821-131 separately accepts the narrower scale/continuity boundary and cancels the
  original full-corpus TODO.
- Evidence: final receipt digest
  `3058489ab9578a60a42c7d2199341029c9bc5da51ccb71946814a477a830588e`;
  `partial-scale-closeout.json` binds the four receipts, analysis, state, event journal, portable
  export and database dump by SHA-256. Its own SHA-256 is
  `d3b081c77817544d4fadb7e24ad657858969f677c0b668ae545c77bc97566958`. The complete saved bundle
  is 332 MiB.
- Lifecycle: add/preserve the v3 bundle and compact closeout; update the plan, runbook, journey,
  decision, TODO and reusable learning. Source, tests, prompts, schemas, migrations, configuration,
  contracts and provider protocol are unchanged. Retire/delete nothing and do not resume v3 without
  a new explicit goal.

## 2026-08-21 — First 18,000-signal live attempt stops at 70 completed signals

- Authorization: the user approved a fresh open-partition `gpt-5.6-sol` live run at medium reasoning
  with a hard cumulative limit of 2,500 physical calls. The execution used a fresh database and
  `open-demo-live-18k-v1`; the accepted provider-free 18,000-signal database was not reused.
- Observed result: 70 signals completed in seven exact batches using 14 recorded successful calls,
  79,728 input tokens and 3,654 output tokens. All seven initial responses required the single
  semantic repair; 20 calls across those responses contained unresolved `Its/It`. Every repair
  admitted, but the batches wrote 53 Object-State effects from 69 routine signals and one duplicate.
  They produced zero Propositions, Investigations and Searches.
- Stop: the operator stopped during the next provider invocation because continuing would spend
  thousands of calls building a routine operational mirror rather than selective company
  understanding. The authorization is closed. The adapter has 14 durable successful-call records;
  the interrupted provider invocation may have started but has no durable call record.
- Replay boundary: saved state remains at `next_ordinal=71`. The database contains 80 append
  receipts and 79 Evidence items because ordinals 71-80 entered the claimed batch before semantic
  completion. One semantic attempt remains in-flight. This is expected replayable state, but the
  run is marked failed and must not be resumed or manually reconciled.
- Root cause: prompt v22 explicitly says to omit routine/no-change events from State and avoid
  unresolved references, so model behavior violated the intended policy. Admission correctly
  rejected pronouns and accepted repaired structurally valid State. The frozen quality evaluator
  was blind because routine retention and action density include Proposition basis/Memory actions,
  not Object-State effects; `quality_stop` therefore remained null.
- Evidence: retained database `fyralis_companyyear_1e5aae9a8615`, portable export SHA-256
  `b1f739a815bea531565b57bb7d081d3d475a579821c7e00a23d94f43b629e601`, database dump SHA-256
  `b52c470ffaff01537ff07e8e93972dbc9f4ed9e58673fca898bc96e8a949961f`, and operator stop receipt
  SHA-256 `feda9c321cbee15a3d2e899027661881532eae551f581e8deeef22c9e0069eed`.
- Lifecycle: add and preserve only the failed live bundle and closeout records. Source, tests,
  prompts, schemas, migrations, configuration and provider protocol are unchanged. TODO-20260821-041
  owns a provider-free State-selectivity metric/regression before any fresh live scale authorization.

## 2026-08-21 — State pronoun contract and consecutive-repair stop implemented provider-free

- Diagnosis: the 20 rejected State calls were not pronoun-only or human-ambiguous. Every one first
  named its target and then crossed a sentence boundary into `Its` or `It`. The deterministic
  grounder deliberately resets local-pronoun tolerance at `.`, `!`, `?` and newline. Earlier tests
  proved only same-sentence forms such as `Atlas is blocked and it needs review`; prompt v22's
  explicit no-pronoun rule was Investigation-only, and the exact State provider schema described
  `summary` only as a bounded string.
- Contract repair: prompt v23/protocol v8 now require standalone Object-State text, explicit issued
  canonical names and no pronouns carrying Object identity. The shared `summary` field description
  appears in both the internal tool contract and exact provider schema, and the prompt explicitly
  says the typed target does not resolve prose. Trusted Admission, grounding, typed target authority,
  Person authorization and one bounded local repair are unchanged.
- Operational guard: CompanyYear configuration v6 adds per-batch/window `semantic_repair_count` and
  stops after two consecutive repaired batches. A clean batch resets the streak, preserving the
  accepted possibility of isolated repair. Repair-topology drift remains the higher-priority
  immediate stop when both conditions occur.
- Provider-free evidence: focused prompt/tool/provider/grounding, quality-policy and journal tests
  pass. The immutable `open-demo-live-18k-v1` event/model-call journals reconstruct seven batches
  with repair counts `(1,1,1,1,1,1,1)`, zero topology drift and a new stop after batch two at ordinal
  20. Full Ruff lint, mypy over 113 source files, architecture, public contracts, I0-I10 and all 746
  tests pass. The repository-wide format check still reports pre-existing committed formatting in
  eleven files; no unrelated formatting sweep was made. No provider call, database change,
  migration, artifact rewrite or historical-run resume occurred.
- Remaining boundary: this prevents a hidden pronoun rule from doubling every batch and bounds any
  future recurring repair class. It does not prove that the model will obey the new wording and does
  not measure routine-to-State copying. TODO-20260821-041 remains deferred for that separate State
  selectivity gate and a newly authorized live canary.

## 2026-08-21 — Exact 53-effect State adjudication corrects the live failure diagnosis

- Method: read-only SQL reconstructed every persisted effect in chronological order with its
  Object, prior State, supporting Evidence, source descriptor and formation lineage from retained
  database `fyralis_companyyear_1e5aae9a8615`. The resulting versioned receipt binds the immutable
  database dump, event/model journals and exact effect sequence. No provider call, database write,
  historical-artifact rewrite or runtime execution occurred.
- What worked: all 53 effects retained a potentially useful present status, blocker, dependency,
  ownership issue, review condition or uncertainty across 26 Objects. None copied the synthetic
  operational metric or incidental Customer/Vendor identifiers, none was a pure duplicate or
  no-change write, and the 27 replacements generally attempted to evolve rather than append State.
  The corpus `routine` role therefore did not prove that State creation was wrong.
- Actual defect: every source descriptor says human commentary remains a perspective. Only five
  effects attributed the headline status to its source; 48 asserted it directly as current truth.
  Twenty-five replacements changed a differing prior headline status without explicit resolution,
  four effects reduced differing same-batch statuses to one, and their union is 27 effects with
  unresolved multi-status context. Three also dropped a still-active nonstatus dimension without
  resolving Evidence. Only four effects are strictly safe as written; a fifth qualified effect
  still leaves a prior perspective unresolved.
- Decision: preserve the live stop, recurring-repair failure, evaluator blind spot and closed
  authorization, but supersede the blanket operational-copy diagnosis. TODO-20260821-041 now owns
  an epistemic-quality gate for attribution, disagreement preservation, redundant churn, noise
  compression and dimension carry-forward, with positive controls proving useful routine-role
  State is retained. Do not run another live canary without fresh authorization.
- Evidence/lifecycle: add only
  `artifacts/evaluation/companyyear-executions/open-demo-live-18k-v1/provider-free-state-adjudication-v1.json`
  and update the plan, current-position, decision, TODO and reusable learning. Preserve all source,
  tests, schemas, migrations, prompts, old decisions, run artifacts and the retained database;
  retire/delete nothing.

## 2026-08-21 — State epistemic quality becomes an immediate provider-free gate

- Prompt repair: v24 keeps the v23 standalone-language rule and adds the missing epistemic rule.
  Commentary that a source descriptor limits to perspective must remain explicitly attributed;
  independent later Evidence is not supersession by timestamp or batch order; unresolved views
  remain together unless revision lineage, authority or explicit resolution settles them. Protocol
  v8, trusted admission and the canonical State contract are unchanged.
- Evaluation core: CompanyYear runtime traces now derive one compact observation from existing
  persisted State effect, supporting Evidence, source descriptors and prior-State lineage. The
  immediate stop covers unqualified perspective, unresolved multi-status context, copied synthetic
  metric/party noise, normalized duplicate State and unexplained active-dimension loss. Routine-role
  and State-effect counts are observations only. Historical traces missing the new field decode as
  zero for compatibility but gain no new qualification.
- Positive/negative proof: useful routine-role State passes when source-attributed; multiple
  statuses pass when all are retained or disagreement is explicit; a removed dimension passes when
  Evidence says it resolved. Each unsafe class stops after its durable batch with effect digests in
  the trace. The retained failed database independently reconstructs exact manual totals: 53 State
  effects, 48 unqualified perspectives, 27 unresolved multi-status contexts, three active-dimension
  losses and zero noise/redundant copies. The counterfactual gate stops batch 1 at ordinal 10 rather
  than waiting for batch 2's repeated repair.
- Validation: focused observation, policy, trace, prompt and production-integration tests pass. The
  single required full repository suite passes, as do Ruff, mypy over 113 source files,
  architecture and regenerated public contracts. No model call, database mutation, migration or
  historical-artifact rewrite occurred.
- Lifecycle/boundary: modify prompt/default version, evaluation trace, quality contracts, public
  snapshot, tests, plan, runbook and learning records; add
  `open-demo-live-18k-v1/provider-free-state-quality-gate-v1.json`. Preserve all canonical runtime,
  protocol v8, schemas, old receipts and databases; retire/delete nothing. Prompt v24 and
  configuration v7 are provider-free only. TODO-20260821-041 now requires fresh authorization with
  an explicit cap for a new 20-signal live canary before any fresh 18,000-signal run.

## 2026-08-21 — Fresh v24 canary passes semantically and exposes a literal evaluator

- Live evidence: from clean commit `ccb7b79`, a new database and execution processed ordinals 1-20
  in two successful `gpt-5.6-sol`/medium calls under an eight-call cap. It used prompt v24/protocol
  v8, made zero Search, repair, Proposition or Investigation action, and persisted 16 State effects.
  The immutable runtime gate stopped after batch 2 at `next_ordinal=21` with four attribution flags
  and one unresolved-multi-status flag.
- Adjudication: all 16 summaries explicitly retain their source perspective, including 9/9 in batch
  1 and 7/7 in batch 2. Both multi-status objects preserve both views. The four attribution flags
  came from exact substring/grammar matching (`channels` versus `channel`, omitted generic
  `repository`, and active-voice `describes`); the conflict flag came from not recognizing
  `needing follow-up`. The raw stop remains immutable. A separate provider-free receipt records the
  exact database re-score as 16 effects, 16 attributed, two multi-status contexts preserved and zero
  violation; its SHA-256 is
  `043f6c61898223f1c7ae64f94f7cc80f9b16db2fc40f6623aee132a52c6e28c7`.
- Repair and lifecycle: evaluation-only matching now requires a named source plus bounded token
  overlap, recognizes ordinary attribution/status inflections, and advances the accidentally
  unchanged `CorpusExecutionConfig.version` from 6 to 7. Focused 32-test, Ruff and mypy gates pass.
  Prompt, protocol, State storage, schemas, migrations, database and live receipts are unchanged;
  nothing is retired or deleted. No provider call occurred after the repair, so the post-repair
  bytes remain live-unqualified and the 18,000-signal run remains unauthorized.

## 2026-08-21 — Configuration-v7 canary exposes the missing actor-attribution branch

- Live evidence: from clean commit `d13ee05`, a new database and execution processed ordinals 1-10
  in one successful `gpt-5.6-sol`/medium call under an eight-call cap. Configuration v7 persisted;
  the model required zero repair or Search and wrote nine State effects. The raw gate stopped at
  `next_ordinal=11` because all nine were mechanically classified as unqualified perspectives.
- Root cause: every summary actually named its supporting actor, such as `Jordan Chen 304 reports`
  and the two-actor `Nora Park 331 and Iris Torres 136 report`. Prompt v24 explicitly permits a named
  source or actor, but the evaluator projected and checked only source-system names. This is an
  evaluator-contract mismatch, not a model epistemic failure. The raw stop remains immutable.
- Repair/proof: the evaluation projection now reads canonical person names from existing persisted
  Evidence/Object bindings and requires attribution language plus either all source types or all
  supporting actors. A negative control proves that naming only one of two actors still fails. The
  exact database re-scores nine effects, nine perspective-required and zero violations. The 33-test
  focused gate, Ruff and mypy pass with no post-repair provider call.
- Lifecycle/boundary: add the v2 live bundle and adjudication; modify only evaluation projection,
  grammar, focused tests, plan/runbook/current records. Preserve prompt v24, protocol v8, canonical
  State, schemas, migrations, both canary databases and every raw receipt; retire/delete nothing.
  The seven unused calls are closed with this execution and do not authorize another run or 18,000
  signals.

## 2026-08-21 — State semantic evaluation becomes advisory

- User direction: disable the semantic evaluator for now because its false-positive stops were
  causing more harm than value. This changes only the CompanyYear State epistemic stop; it does not
  disable the Semantic Loop, trusted admission, recurring-repair stop, prompt-size stop or aggregate
  canary windows.
- Implementation: configuration v8 changes the default `state_epistemic_violations_hard` from zero
  to disabled. State effect counts and violation samples remain persisted for later diagnosis, but
  they cannot stop a new default execution. Historical configurations that explicitly stored zero
  still decode and reproduce their historical stop, preserving every raw receipt.
- Proof: provider-free replay of canary v2's frozen batch retains all nine historical raw
  unqualified-perspective observations and now returns `stop=null`. The 34 focused tests, Ruff,
  mypy, architecture and regenerated public contracts pass. No provider call, database mutation,
  prompt/protocol/schema/migration change or historical rewrite occurred.
- Lifecycle: add `companyyear-state-epistemic-advisory-v1/provider-free-receipt.json`, SHA-256
  `6bac729f1704906a4344ffa5c84d8343ad943712a10cf35fc34a3de61366f07d`; modify quality
  default, CompanyYear configuration version, focused tests, public snapshot and operational
  records. Supersede only the active State semantic hard stop. Preserve observations, all other
  stops, both canary bundles and adjudications. Retire/delete nothing. TODO-20260821-041 is deferred
  until explicit user authorization and stable structured evaluator proof; this does not authorize
  an 18,000-signal live run.

## 2026-08-21 — Fresh live 18k-v2 stops on prior-State Person authorization

- Execution: from clean commit `7993e73`, the explicitly authorized fresh execution used
  `gpt-5.6-sol`/medium with a 2,500-call cap, configuration v8 and a new database. It processed 100
  native signals in ten durable batches, made 14/14 successful calls and stopped at
  `next_ordinal=101`; 2,486 calls remain unused and authorize no resume.
- Accounting: the database contains 100 append receipts, 99 unique Evidence rows, one duplicate,
  396 bindings, 11 semantic runs, 14 attempts and 81 State effects. It contains zero Propositions,
  Investigations or Searches and records zero assimilation or reconciliation failure. The State
  semantic threshold is `null`; it did not cause the stop.
- Stop/root cause: batches spanning 51-61, 81-90 and 91-100 each needed one semantic repair, and the
  final two triggered the consecutive-repair stop. Every initial rejection was
  `person_identity_not_authorized`. Prompt v24 requires unresolved attributed perspectives to
  remain in State, so the model carried people from prior State. Trusted admission authorizes a
  Person only through formation Evidence in the current turn; prior State exposed the name without
  re-authorizing its older Evidence. Repairs removed those people and kept source-level wording.
  This is systematic as State accumulates, not the disabled heuristic evaluator.
- Lifecycle: add and preserve the complete partial bundle plus `operator-quality-stop.json`,
  SHA-256 `2f54e9f36f2b5ee6f26c861c43e4250712716e2db9e51c937051fc2f5528df4b`; update
  current records only. Modify no source, test, schema, migration, prompt, protocol or database row;
  weaken no admission rule and make no call after the stop. Never resume this database. The exact
  formation-authority repair requires separate user direction and provider-free proof before any
  new live scale execution.

## 2026-08-22 — Object State moves from summary replacement to entry deltas

- Root repair: State meaning, authority, access and lifecycle now align at one independently
  changeable natural-language entry. `update_object_state` remains the single Object-level atomic
  operation, but prompt v25/protocol v9 replace `summary` with bounded `add`, `revise` and `close`
  arrays. Unchanged entries are not regenerated. Every changed entry cites current Evidence;
  trusted code derives and rechecks grounded Objects and Person authority for that operation.
- Persistence/read path: migration 009 extends the existing append-only effect journal with a v2
  contract and deterministic active-membership digest, and adds one append-only entry-version table.
  Revision/closure must follow the named predecessor. Reads filter each active entry through its own
  Evidence visibility before projecting model context or a derived summary. V1 rows remain immutable
  and readable as `legacy_orientation`; new writes never parse or backfill their prose.
- Runtime closure: every active summary producer was converted to entry operations, including the
  CompanyYear deterministic model and historical assays. The portable exporter includes entry rows,
  and State timelines derive presentation only from visible active entries. Evidence remains answer
  authority and State remains noncanonical orientation.
- Proof: focused contracts, admission, PostgreSQL lineage/replay, provider schema, runtime
  correction, longitudinal evaluation, CompanyYear tests and the complete 763-test suite pass, as do
  Ruff, mypy, architecture and the regenerated public contract snapshot. The first clean rehearsal
  failed honestly when a corroborating record attempted an identical revision. Admission was right;
  the deterministic producer now omits that unchanged entry. The preserved failed receipt is
  `company-demo-state-entry-lineage-v1/provider-free-receipt-failed-unchanged-revision.json`. A fresh
  run from clean commit `beeb896` then passed 200 signals/20 batches, restart/control parity,
  integrated fault recovery, lifecycle/history, access and five read-only question checkpoints with
  zero provider calls. Its immutable aggregate SHA-256 is
  `a1275c65622fe6753a53a07629e4507fba641f0d702b6d8c1e67b6eca0c69f57`.
- Final lifecycle: add migration/entry contracts and the versioned proof bundle; modify all active
  producers/consumers and the public snapshot; supersede prompt v24/protocol v8 and summary writers;
  preserve historical migrations, databases, rows, receipts and artifact digests. No ontology,
  dual-write, feature flag or live call was added. TODO-20260822-043 owns only eventual removal of
  the bounded legacy read adapters.

## 2026-08-23 — State-entry live canary passes after a preserved evaluator false negative

- Preflight and live boundary: a fresh provider-free receipt passed prompt v25/runtime digest
  `d6ce312a134160bea7276931d8fe0ae2b18c3692f939288c17ea3812da29bff0` with four focused tests and
  zero calls. The authorized frozen v2 canary then ran from clean commit `0c63188` in new database
  `fyralis_demo_live_7fc36285cc2f`. Its corpus is 40 signals in four ten-signal batches; two public
  questions brought the total to six successful calls. The remaining two calls are closed.
- Live result: ingestion completed at `next_ordinal=41` with zero workflow, binding or question
  failure. The database holds 40 Evidence rows, 27 Object effects and 58 entry versions. Product
  01D98D advanced through four target versions using 15 evidence-bound entry operations: six adds,
  four revisions and five closures. Its final active set contains only the operational/no-pending-
  remediation entry. Both public answers cite Evidence, leak no restricted Evidence and change no
  canonical count; no episode-only target Proposition was created.
- Raw failure and root cause: the immutable mechanical receipt failed all four lifecycle labels
  because `scripts/run_company_demo_live_canary.py` still read only the nullable legacy `summary`
  field and serialized each v2 effect as `None`. After projecting active entry statements, the old
  evaluator exposed two additional obsolete assumptions: exact closure wording and mandatory
  historical formation metadata even though the live contract requires correction or historical
  reactivation and entry revisions prove correction.
- Repair and proof: the live reader now uses the same legacy-summary-or-active-entry projection as
  the existing rehearsal reader. Evaluator v3 accepts a bounded qualifier in explicit
  no-remediation language and keeps historical reactivation diagnostic when correction exists. Ten
  focused tests, Ruff and a zero-call replay against the retained database pass. The separate
  adjudication preserves raw SHA-256
  `5cf7e117719acf0f2d5f48043970d2555ee02a6de67ade221c0d5138baf4af0b` and passes with receipt digest
  `c515dd3e2d44f0f9353025255272164eff678b74099cf650ffe8c858a99c5502`.
- Lifecycle: add the preflight, full live bundle and versioned adjudication; modify only the live
  timeline reader, evaluator, focused tests and operational records. Supersede the summary-only live
  projection and evaluator v2, but preserve every raw file, legacy row, migration and digest.
  Retire/delete nothing. Never resume the retained database. Changed reader/evaluator bytes require
  a new zero-call preflight and fresh explicit authorization before any later live run; the
  18,000-signal target remains incomplete.

## 2026-08-23 — Live 18k-v3 crosses the authority boundary and stops on Memory selectivity

- Fresh proof and launch: current-byte State-entry rehearsal v2 passed 200 signals/20 batches,
  restart/control parity, integrated fault recovery, lifecycle/access/questions and all invariants
  with zero calls. A scale-specific immutable preflight then bound open corpus digest
  `464a09d288b0fe14f9baf2f40eab22fb7e2bce7a7ec4d97d148289e7778f98ce`, runtime digest
  `3434aaf7889c797d6d7d81c91ea0769bc118624c7c190b822ed9bd146fad8ac9` and configuration digest
  `cc4cf4d1c71268f684a6e48a0c34fd1f3e43a3781ddfe90143fe82d7ba531d61`. The authorized run used a
  fresh database and touched only the open partition.
- Runtime result: 650 signals completed in 65 exact batches. All 77 physical calls succeeded; every
  assimilation batch required one finalization and zero repair. Four reconciliation scopes and
  three checkpoint questions completed without error; five bounded Search calls supported the
  questions. PostgreSQL holds 650 append receipts, 641 unique Evidence rows, nine duplicates, 504
  State effects, 715 State entry versions, 34 Propositions and zero Investigations. This directly
  proves the v2 formation-authority defect did not recur through the observed boundary.
- Quality stop: the final two overlapping five-batch windows, 591-640 and 601-650, retained 22/47
  and 29/48 routine Evidence items as Proposition basis (46.8% and 60.4%). Both exceeded the 40%
  hard limit and every new Proposition had exactly one basis Evidence. Maximum actions per batch was
  eight, semantic repair remained zero and the prompt maximum was 52,063 characters, so action,
  repair and prompt gates were not the cause.
- Semantic diagnosis: all three checkpoint questions passed with Evidence citations, yet none of
  the three expected current facts entered canonical Memory. Of 34 current Propositions, four came
  from one long document and 30 promoted generic single-record templates such as ledger, people,
  governance, roadmap or public-statement distinctions. The system could answer from Evidence while
  learning the wrong reusable material. This is a canonical-Memory selectivity failure, not a
  database, provider, State-lineage or answer-grounding failure.
- Lifecycle: preserve the full raw bundle and `operator-quality-stop.json` with receipt digest
  `bae8992e0b04566a8085a2c56f51ae9a448d594470b5725d70facd8b5a91d70f`. Close all 2,423 unused calls,
  never resume database `fyralis_companyyear_ee1b052ebf6e`, and make no source/schema/configuration
  change in this closeout. The 18,000-signal live target remains incomplete. A future attempt needs
  a measured Memory-selectivity repair, provider-free proof, a fresh capped canary and explicit
  authorization.

## 2026-08-23 — Object State becomes scarce and cardinality-bounded

- Root repair: the retained v3 database showed that entry lineage fixed operation-local authority
  but not selection. Seven hundred four active entries accumulated from 641 unique Evidence rows;
  537 were project-status entries representing only 176 Object/status pairs, and nearly every
  actor/Object report became a distinct active perspective. The system confused arrival of a new
  report with a material change in the Object's world.
- Runtime contract: prompt v26 makes omission the default, keeps ordinary queue/review/follow-up,
  tentative, provisional, alert, metric and one-off detail in Evidence, and requires a concrete
  present consequence before State. Different reports remain Evidence unless their unresolved
  disagreement is itself materially actionable; then the model writes one compact attributed
  disagreement, not one entry per source. The tool permits at most one add per Object per batch,
  and prompt, trusted admission and transactional persistence enforce a six-active-entry ceiling.
- Compatibility: existing heads above six remain readable and can be revised or closed. They may
  receive an add only when the same atomic effect reduces the final active set to six or fewer.
  Existing entry lineages, v1 adapters, migrations, immutable receipts, the retained v3 database,
  Evidence authority and unrestricted bounded revision/closure remain preserved. There is no
  backfill, corpus-label filter, ontology, feature flag, dual path or database change.
- Proof and lifecycle: 169 focused prompt, contract, admission, PostgreSQL State, runtime,
  provider-schema and evaluation tests pass, as do Ruff, focused mypy, architecture and the
  regenerated public contract snapshot. A fresh 200-signal rehearsal on commit `f9466bd` then
  passed 20 exact batches, three-invocation resume, uninterrupted-control parity, integrated fault
  recovery, lifecycle/history and read-only questions with zero external calls. Its six State
  effects are one add and five revisions, leaving one active entry; the database has zero effects
  above one add and zero Object heads above six entries. Preserve
  `company-demo-scarce-state-v1/provider-free-receipt.json`, receipt digest
  `08b70ee2b6490806e623a39b3e731371f3c84c54700a145f5ad701625b49188f`, and the separate cardinality
  adjudication, SHA-256 `f57033a47eda3c5f82b8ee8a239cf59098d3f29f4e942d4b3668b38c67c38fa0`.
  Add the shared invariant, regressions and proof bundle; modify prompt/admission/persistence/tool
  contract/default versions and snapshots; supersede prompt v25's per-perspective retention policy;
  retire/delete nothing. Prompt v26/protocol v10 do not have live-model qualification and do not
  repair or authorize resumption of the separate Memory-selectivity run.

## 2026-08-23 — Scarce-State live canary passes after evaluator adjudication

- Live boundary: after the clean zero-call preflight at commit `c0d0674`, an explicitly authorized
  `gpt-5.6-sol`/medium canary processed the frozen 40 signals in four batches of ten and answered two
  public questions. Six of eight allowed physical calls succeeded; no repair, model-directed Search,
  workflow failure, binding failure or question failure occurred. The remaining two calls are
  closed and authorize no continuation.
- State result: PostgreSQL contains four effects and four immutable entry versions on only Product
  01D98D: one add, two revisions and one close. Active cardinality was 1, 1, 1 and 0 across the four
  versions. No non-target Object received State, no effect added more than one entry, no effect
  exceeded six active entries and the target ended with an empty active set. Seven Propositions came
  from the two reusable long documents; none promoted the incident episode. Both answers cited
  public Evidence, changed no canonical count and leaked no restricted Evidence.
- Raw failure and adjudication: evaluator v3 missed the valid phrase `no confirmed cause` and
  required closure prose to remain in current State even though the model correctly closed the only
  active entry. The live reader also rendered the empty legacy summary as the string `None`.
  Evaluator v4 accepts the bounded wording and treats a later evidence-backed empty active-entry set
  as explicit closure. The reader now emits JSON null plus active entry IDs. Thirteen focused tests,
  Ruff, mypy and a zero-call replay pass. Preserve the immutable raw failure SHA-256
  `a835e070500307034e6de4948b6be42087a7af3c1b4d143d31b071cf1f7eea17`, the retained database
  `fyralis_demo_live_b85ceea4428c`, its dump SHA-256
  `54cf4da78f91f3dfab54e57b5c023415848396868d6f73d93f09951261114dd2` and the separate passing
  adjudication, SHA-256 `6a59492559636934162407acb713d611341c86b52d5803bc8ab2cca25b222692`.
- Lifecycle: add the full live bundle and adjudication; modify only the proof timeline projection,
  semantic-destination evaluator, focused tests and operational records. Supersede evaluator v3 for
  new adjudications while preserving it in the raw receipt. Preserve prompt v26, protocol v10,
  database rows, migrations, old receipts and all provider-call accounting. Retire/delete nothing;
  add no schema, configuration, feature flag or runtime semantic path. This proves only bounded live
  scarce-State behavior, not canonical-Memory selectivity, production operation or an 18,000-signal
  live completion.

## 2026-08-23 — State-only normal assimilation proves the first architecture slice

- Composition: `object_state` is a distinct run capability. Its normal turn has no Proposition
  catalog, lifecycle handles or tools, no activated/open Investigation path and no required Memory
  writer. It uses the existing Object-State add/revise/close store and a short versioned State-only
  prompt. Runtime rejects mismatched State-only prompt/protocol versions before journaling so proof
  provenance cannot silently name the legacy contract.
- Source boundary: generator v6 moves the repeated source-system explanation from Evidence content
  into the existing Source Descriptor's authority notes. Record-specific warnings remain Evidence.
  Generator v5, all active manifests and historical corpus artifacts remain unchanged for replay.
- Executable proof: five semantic runs cover six distinctions through actual trusted admission and
  PostgreSQL persistence. Current Project status adds State; CP-9 updates its Requirement Object but
  not dormant Orion; conflicting Sales/Support views create one attributed unresolved Project
  entry; completion closes the exact review lineage; and ledger-description boilerplate causes no
  State change. The database has four effects/four entry versions—three adds and one close—on only
  the Project and Requirement, with zero Propositions and zero Memory commits. The provider payload
  contains the Source Descriptor separately and no Proposition records.
- Proof and lifecycle: 97 focused runtime, provider, persistence, prompt, contract and corpus tests
  pass, as do Ruff, focused mypy, architecture and the public contract snapshot, with zero provider
  calls. Preserve receipt
  `artifacts/evaluation/state-only-normal-assimilation-v1/provider-free-receipt.json`, SHA-256
  `d3351ffb4b58466f0fedcc83083814f2b1ace5294a7d3a998a28079119bafbd4`. Add the capability,
  prompt, v6 representation, proof and receipt; modify capability validation, model projection,
  provider wrapper and public snapshot. Supersede, retire and delete nothing. Preserve production
  `memory_edit`, prompt v26/protocol v10, v5 corpora, all Proposition paths, migrations, databases
  and immutable artifacts. Production cutover, the 650-signal State-only gate, the Learning Loop,
  synthesized lineage and legacy migration remain deferred under TODO-20260823-044.

## 2026-08-23 — State-only normal loop passes the exact 650-signal provider-free gate

- Runtime: the existing CompanyYear composition now accepts one optional normal-write capability
  set and passes it unchanged to both Assimilation and Reconciliation. Defaults remain the legacy
  `search` plus `memory_edit` set; the qualification selects only `object_state` and therefore uses
  State-only prompt v1/protocol v11 with Search and Investigations disabled. No alternate workflow,
  schema, feature flag, Memory store or migration was introduced.
- Frozen workload: a reduced manifest materializes generator v6's exact first 650-signal open and
  sealed prefixes. The open signal trajectory structurally matches the retained v5 prefix digest
  `adbf0ef23deabfeaed4d17d73c93cf1f8b60e5e1b0d36ab1d42926ec87220bb0`; v6 changes only the already
  accepted Source-Descriptor/Evidence representation. Reduced-corpus metrics now permit legitimate
  zero counts while each manifest continues to enforce its own minimums. The frozen corpus digest
  is `ad39783948b370b9699afecd1f76f4738362ca276189dfe1622747ac480776e2`.
- First attempt and correction: clean commit `16f03ee` completed the full State workload but the
  proof runner rejected it. Nine duplicate inputs correctly left 634 semantic members, so 65
  ten-input execution windows produced bounded semantic batches of 8–10 rather than 65 batches of
  exactly ten members. An under-specified Project-status question also ranked a long Project plan
  ahead of the exact status Evidence. Preserve the negative bundle and payload digest
  `438d8d21e61a316faa0781237920b86a4ab156a74ef80606b2cce74cdab5b104`. The runner now compares batch
  membership with semantic routes and asks for the status plus its unique operational metric. A
  probe against the retained failed database proved the unchanged answer path selects the exact
  Evidence before rerun; no production retrieval behavior changed.
- Passing result: clean commit `f98394f` processes all 650 records through cursors 251, 451 and 651,
  65 Assimilation workflows and four Reconciliation scopes with zero failures, Searches or provider
  calls. PostgreSQL contains 641 unique Evidence rows, zero Propositions, zero Memory commits and
  zero Investigations. State has 469 immutable versions—99 adds, 296 revisions and 74 closes—across
  32 Projects, but final current orientation is 25 active entries across 25 scopes, maximum one per
  scope. No revision repeats its predecessor, no non-Project receives State and no generated
  statement violates the bounded status form. All 48 Source Descriptors carry the category
  description while no Evidence or State row does. The saved question cites its exact State-basis
  Evidence without canonical writes, and a completed replay leaves canonical and semantic digests
  unchanged. Retain database `fyralis_state_only_650_46462a84a393`, receipt payload digest
  `bef1a493128bf010802493e18edfa742fc8d0a411d071c7a4f7a522d9ad7085c`, immutable receipt SHA-256
  `bfe409808161a3a57594108a4bd8c1e57a837a3163e88b9f8c2d68d001556ccf` and database-dump SHA-256
  `18e4b0f81193fb61d510627a78a0451489bfc1d0287bf187471aae8ff4cdbbfc`.
- Validation and lifecycle: 57 focused composition, corpus, Assimilation and Reconciliation tests
  pass, as do Ruff, focused mypy, architecture, the regenerated public contract snapshot, corpus
  validation and diff checks. Add the reduced manifest/corpus, runner and both immutable run
  bundles; modify the existing composition/workers, deterministic proof model, reduced-count
  contracts and public snapshot. Supersede the pending 650-signal qualification. Retire/delete
  nothing and preserve all production
  `memory_edit`, Proposition, v5, migration, database and historical receipt paths. This proves
  provider-free normal-loop architecture, bounded current lifecycle, restart and replay—not
  live-model semantic quality, periodic learning, production cutover, legacy migration or
  deployment. Those remain under TODO-20260823-044.

## 2026-08-23 — State-only five-case live canary passes without repair

- Frozen gate and authorization: after the 650-signal provider-free qualification, the user
  explicitly authorized the separately offered small live canary. A new evaluation-only runner
  freezes five ordered cases and a five-physical-call maximum. Protocol correction, semantic
  repair, Search and Investigation are all disabled, and the runner stops immediately when a case's
  persisted State violates its predeclared boundary. It records exact provider prompts, parsed
  responses, physical-call accounting, trusted outcomes, portable export and PostgreSQL dump. The
  existing generic semantic evaluator remains disabled; this gate uses direct Object ownership,
  Evidence basis, entry membership, lifecycle and forbidden-write invariants.
- Fresh preflight: the same runner passes all five cases with the provider-free reference on current
  bytes, persists three adds plus one close, ends with two active entries at maximum one per scope,
  replays all outcomes exactly and makes zero provider calls. The runner and immutable preflight
  were committed together as `66d7f71`; the live command then required a clean worktree, matching
  runtime digest `1479cffb19b3031c6574caf2f8997eabf6bc4489c47c42c2bd407820839ef50b` and matching frozen
  expectations. Preserve preflight payload digest
  `03ef822a53d8779a016888333a816fce935fbb7715e70ff4de3d55afe843c784` and immutable file SHA-256
  `6b839d96706523924fd68b8a3fbf101a8a07ce886e510ed9a0d57b2d3c1806b6`.
- Live result: `gpt-5.6-sol` at medium reasoning completes exactly five of five calls successfully,
  each as its first finalization, with zero repair, Search, fallback or provider failure. It stores
  Project D9BE44's current review; stores CP-9 on the Requirement while leaving dormant Orion with
  no State; combines Sales and Support's conflicting causal attributions into one Project entry
  backed by both Evidence rows; closes only the independent review lineage; and returns `no_change`
  for the unchanged Project observation while keeping Ledger semantics in the Source Descriptor.
  PostgreSQL contains three adds and one close, two final active entries at maximum one per scope,
  and zero Propositions, Memory commits or Investigations. All five terminal outcomes replay without
  another provider call or State drift.
- Accounting and lifecycle: the five prompts total 69,418 characters, with estimated 17,356 input
  and 406 output tokens and 40,917 milliseconds aggregate latency. Retain database
  `fyralis_state_only_live_37b5703cc485`, live receipt payload digest
  `2cde3479f3d7c8533d15fc5ceabfac11b952750c4ca12813226606ac5bf4edc9`, immutable receipt SHA-256
  `c74f94b49d08206d44020eef02280fc8e20fa25e54ec663c39da2219072c9b2b`, parsed-response log SHA-256
  `b3a777c430a8e69a4f818571e57681c16f3c4837c2333909b06ee6548672a025` and database-dump SHA-256
  `39f2852a41d28aa8410c50ecd821088528d772840f9ece66cffb98b0728311eb`. Add only the evaluation
  runner, preflight and immutable live bundles; modify operational records. Supersede the missing
  narrow live-quality evidence. Retire/delete nothing and preserve every production semantic,
  provider-selection, Proposition, migration and legacy path unchanged. This does not prove
  650-signal live quality, periodic learning, production cutover, migration, deployment or
  operation; TODO-20260823-044 remains the next architecture gate.

## 2026-08-23 — Learning Loop begins with a non-writing trusted shadow boundary

- Scope: implement only the smallest provider-free core needed before asking a model to discover
  cross-history structure. Reuse bounded immutable State-entry versions and existing access-scope
  identity; do not add a scheduler, checkpoint table, prompt, provider adapter, background worker,
  schema, migration or synthesized writer.
- Implementation: `semantic_loop.learning` freezes bounded episode trajectories, an ordered list of
  eligible existing owners, the current access scope, an explicit counterexample review and active
  synthesized entries used for duplicate checks. A proposal must cite the exact union of its basis
  entry versions from at least two independent episode IDs, bind to the frozen review, consider at
  least one out-of-basis trajectory, explicitly address every found counterexample and choose the
  nearest eligible owner. Trusted assessment returns only `candidate` or `rejected` in a
  digest-bound receipt whose `would_write` field is always false.
- Proof: the frozen eight-case assay passes 8/8 with deterministic replay, zero false positives,
  zero false negatives, zero semantic/provider attempts and zero canonical State writes. It accepts
  one qualified handoff pattern plus the same pattern in the presence of an unrelated bad entry. It
  rejects repeated wording from one episode, an over-broad Company owner, no independent
  counterexample search, an ignored counterexample, an invented basis version and an exact active
  duplicate on the natural owner. The immutable receipt is
  `artifacts/evaluation/shadow-learning-loop-v1/provider-free-receipt.json`, payload digest
  `5e93cce04f680ec8f24e392154f3121037f06126d9aa2d06486b70c75ebcde0d`, file SHA-256
  `5b417d02a6fbdb90f77533aa0b7b94d5b1264d13dabe37917f5c14f9571a920d`.
- Validation: 12 focused core/assay tests pass, together with Ruff and strict mypy for the two new
  executable modules. No complete repository suite is justified because no public contract,
  persistence, composition root or production runtime boundary changed.
- Lifecycle: add the pure shadow admission module, provider-free runner, focused tests and immutable
  receipt; modify only current/dated operational records. Supersede the absence of an executable
  Learning Loop safety boundary, not the absence of model-qualified learning. Retire/delete
  nothing. Preserve H2/H3 selection, normal State assimilation, State/Proposition schemas and
  migrations, production composition, all legacy readers/writers and every historical receipt.
  TODO-20260823-044 remains resumed for actual shadow candidate generation, real-history input
  assembly, semantic near-duplicate evaluation, trigger/checkpoint persistence and eventual
  synthesized writes after a separate quality gate.

## 2026-08-23 — Real-history shadow Learning passes its five-call live gate

- Real input and minimal model seam: the evaluation runner seeds six immutable State entry effects,
  then reconstructs three reviewed episode trajectories from versions 1, 3 and 5 through the
  existing `PostgresObjectLocalStateStore.load_history` path. It reuses
  `learning_trajectory_from_state_records` and the existing trusted shadow assessor. The model sees
  only issued trajectory, entry-version and existing-owner references and returns one structured
  proposal or `no_candidate`; no Learning writer is constructed or callable.
- Failed first gate and root cause: clean commit `490f48b` stopped before its first provider call
  because a newly reconstructed fixture did not match the preflight case-input digest. PostgreSQL
  transaction time is part of Retrieval formation lineage, so a second database produced different
  State-effect digests even though its prose and stable Object/Evidence IDs matched. Preserve the
  zero-call failure and database dump under
  `artifacts/evaluation/shadow-learning-live-v1/runs/live-20260823T205243Z/`. Current bytes keep the
  exact digest guard and instead reopen the retained preflight database.
- Versioned provider-free proof: preflight v2 passes five of five reference cases with zero provider
  calls and no canonical change. Before and after counts are six observed State effects, six entry
  versions, zero Propositions, zero Memory commits and zero Investigations. Retain database
  `fyralis_shadow_learning_e07a1d0dba48`, preflight payload digest
  `35165c24d850a1307a1afa566b77def865ea579fcba71468a7c56c8c46e62ed0` and immutable file SHA-256
  `6f5439220a0d131b32a35e7ea923f350b28a5879d2d8f99f7e504e3b7e84bf7c`.
- Live result: clean commit `00728d1` runs `gpt-5.6-sol` at medium reasoning exactly five times with
  no retries. It proposes a qualified standard-queue delay pattern from two independent episodes,
  addresses the expedited-path counterexample and selects the nearest workflow owner in both normal
  and reversed-display cases. It returns `no_candidate` for an active semantic near-duplicate, two
  wordings from one episode and a single supporting episode. Trusted admission accepts both
  proposals as shadow candidates with `would_write=false`; all three abstentions remain empty.
  The five prompts contain 16,611 characters and complete in 40,698 milliseconds. Live receipt
  payload digest is `4c7dfb19aef0f62e2c04029bbca39ed9e3f4038a685bd9abb3572f5587dd1f65`;
  immutable file SHA-256 is
  `10a3ef814abc7a5d3fb7d1d7c9f4a4a4bd156e8b3a6a0dc4d67924eafdafa430`.
- Validation and lifecycle: 18 focused Learning, live-runner and architecture tests pass together
  with Ruff, focused strict mypy and diff checks. Add the real-history builder, capped evaluation
  runner and immutable failed/preflight/live bundles; modify only the pure Learning module, focused
  tests and operational records. Supersede the missing first H2 semantic shadow evidence. Retire and
  delete nothing. Preserve every production composition, prompt, schema, migration, State and
  Proposition reader/writer, database and historical receipt. This proves five reviewed H2
  proposal-quality cases only—not H3/H4 selection, broad precision, scheduling, checkpoints,
  synthesized writes, cutover, migration, deployment or production operation. TODO-20260823-044
  remains resumed at the H3 connected-Object shadow gate.

## 2026-08-23 — H3 connected-Object shadow Learning reaches corrected live preflight

- Input assembly: a new evaluation-only runner uses persisted State-entry `grounded_object_ids` to
  admit only exact two-Object pairs. Three episode trajectories combine Security Review Process
  history versions 1, 3 and 5 with the corresponding Project's current State. Process history alone
  contains review mode; Project State alone contains wait outcome. The useful relationship appears
  only after trusted direct connection. A real ungrounded process/requirement pair is rejected.
- Negative controls: two Projects that repeat one authoritative R-7 entry share the same immutable
  basis version, so a forced proposal is rejected for overlapping basis. The frozen cases also cover
  semantic near-duplication, insufficient connected support and owner display-order reversal.
- First live result: clean commit `923a641` passed the qualified case, then stopped after call two.
  The model chose the correct Security Review Process owner and a noncausal statement, but included
  the Comet counterexample in supporting basis. Trusted admission correctly rejected it because the
  frozen counterexample review must remain independent. All 12 State effects and canonical counts
  remained unchanged; three calls were not spent. Preserve receipt payload digest
  `92c93cfe8c08e91bb633d419b589e071b12a765ed44b99327881e6a08d5844e7` and file SHA-256
  `b265ed20332d3ec062c1586ca01454e56d25bd03176b5f716bec9753ec0352db`.
- Correction and preflight: prompt v2 now explicitly separates supporting basis from trusted
  counterexample review; it does not change admission. Clean commit `530b10b` passes five of five
  deterministic cases with zero calls and writes, case-input digest
  `51e638be8d2fb07a293a387bb41cb5d599e38cbfba37b1d02b838a888745b9a1` and retained database
  `fyralis_shadow_learning_4daed168d334`. Preflight payload digest is
  `57361ae7031957a18c06763430464bf1e1dc3b59feb59382c953b60a6e849907`; file SHA-256 is
  `41d498d569af2ff32a66d8091b9ad6fb7880e338becf143b420967ae478b101a`.
- Validation and lifecycle: 20 focused Learning/runner/architecture tests, Ruff, focused strict mypy
  and diff checks pass. Add only the H3 evaluation runner, tests and immutable failed/preflight
  bundles; modify operational records. Supersede the missing provider-free connected-history gate,
  not the pending live result. Retire/delete nothing and preserve every H2 artifact and production
  runtime, schema, migration and writer. No further live call is authorized after the prompt change;
  H4, scheduling, checkpoints, synthesized writes, cutover and migration remain unproved.

## 2026-08-23 — Corrected H3 connected-Object live canary passes five of five

- Authorization and exact input: after the two-call failure, prompt correction and fresh preflight,
  the user explicitly authorized a new five-call gate. Clean commit `525b9fa` reopened retained
  database `fyralis_shadow_learning_4daed168d334` and matched v2 case-input digest
  `51e638be8d2fb07a293a387bb41cb5d599e38cbfba37b1d02b838a888745b9a1` before any model call.
- Live result: `gpt-5.6-sol` at medium reasoning completed exactly five calls with no retry. Both
  positive cases selected the Security Review Process despite reversed owner display, cited the
  complete Atlas/Beacon connected trajectories, treated Comet only as the reviewed counterexample
  and explicitly avoided causality. The other cases rejected a semantic near-duplicate, two Project
  records that shared one authoritative Requirement entry and one supporting episode plus a
  counterexample. Every decision matched its frozen expectation.
- Non-writing boundary: trusted admission accepted the two proposals as shadow candidates with
  `would_write=false`. Before and after counts remain 12 observed State effects, 12 entry versions,
  zero Propositions, zero Memory commits and zero Investigations. The five prompts contain 31,911
  characters and complete in 41,530 milliseconds. Receipt payload digest is
  `3082c708061cdcc36eb15a5804ef1adb8d89cbfbcf8487595ea4d9b6e2e8dcf3`; immutable file SHA-256 is
  `5c5b8f3e588535c07d48edc341cc853d8a8863fbd6fd372585bd430131499b35`.
- Lifecycle and boundary: add only the immutable live call/response/receipt/database bundle and
  update operational records. Source and test bytes are unchanged from the 20/20 focused preflight
  gate, so that result is reused with fresh artifact-integrity and diff checks. Supersede the pending
  H3 live result. Retire/delete nothing and preserve both failed H3 attempts, both preflights, H2 and
  every production path. This proves five reviewed directly connected trajectories only—not H4
  analogous selection, broad precision, scheduling, checkpoints, synthesized writes, cutover,
  migration, deployment or production operation.

## 2026-08-23 — H4 analogous-Object shadow Learning passes five of five live

- Minimal authority boundary: the evaluation-only runner reuses
  `PostgresObjectLocalStateStore.load_history` and the existing shadow admission contract. Trusted
  input supplies a reviewed cohort of unrelated same-kind Projects; each trajectory contains only
  one Project's immutable State-entry history. The gate adds no graph, embedding index, inferred
  relationship, scheduler, checkpoint, schema, migration, production prompt or writer. Repeating
  one Object as two independent analogies is rejected before model use.
- Frozen cases: Atlas and Beacon supply two independent migration episodes where missing rollback
  ownership co-occurred with three- to four-day approval waits. Comet is a disjoint reviewed
  counterexample with preassigned ownership and no wait. Negative cases require abstention for an
  active semantic near-duplicate, two Projects sharing only the word `blocked` while naming
  different mechanisms, and one supporting episode plus a counterexample. Every positive therefore
  has an explicit counterexample or mechanism check.
- First live attempt and correction: clean commit `7c89d76` passed case one and structurally passed
  case two, then the frozen prose checker rejected the second statement only because it did not
  repeat the literal name `Comet`; the structured output already addressed `trajectory-comet` and
  preserved its preassigned-owner, no-wait and noncausal meaning. Fail-fast stopped after two calls.
  Preserve the immutable raw failure, zero-call semantic adjudication and all canonical counts.
  Evaluator v2 removes only the redundant literal-name requirement; structured counterexample
  identity remains exact. Provider-free preflight v2 then passes five of five with zero calls and
  writes on retained database `fyralis_shadow_learning_6c0528e119b6`.
- Authorized live result: after fresh authorization, clean commit `ed6c6e4` ran
  `gpt-5.6-sol`/medium exactly five times with no retry. Both positive outputs used only Atlas and
  Beacon as basis, addressed Comet separately, chose the Company even when the Project appeared
  first, described association rather than causality and passed trusted admission with
  `would_write=false`. The three negative cases returned `no_candidate` for duplicate meaning,
  mechanism mismatch and insufficient support. The five prompts contain 30,129 characters and
  complete in 41,386 milliseconds.
- Persistence and artifacts: before and after Learning, PostgreSQL contains eight observed State
  effects, eight State-entry versions, zero Propositions, zero Memory commits and zero
  Investigations. Learning writes are zero. Retain live receipt payload digest
  `96d58df065966b04aefcfd1aaa4772f83243ce8d92e0a519f7f0b1eed2b5ab54`, immutable receipt SHA-256
  `7dcbddad31fadd3a19da52ee4269a75692cc5ebe442d0d1d758cb410ac4e9ac6`, response-log SHA-256
  `969afc8a89375c8755cdacbc2de4b1e9b9ce9141eee40f1ed95759ce3d3cea48` and database-dump SHA-256
  `708ed4fa143da071aa3ce6ac7d7e395ddc7761552812dd489ebbed9ec29ecf3c`.
- Validation and lifecycle: 21 focused H2/H3/H4/admission tests, Ruff, focused strict mypy,
  adjudication/source digest verification and diff checks pass. Add only the H4 evaluation runner,
  focused tests and immutable provider-free/failed/adjudication/live artifacts; modify the H4
  evaluator and operational records. Supersede the missing H4 reviewed-cohort quality evidence and
  the redundant literal-name check. Retire/delete nothing. Preserve every H2/H3 artifact,
  production State/Proposition reader and writer, prompt, schema, migration and historical receipt.
  This proves five reviewed analogous-trajectory cases only—not automatic cohort discovery or
  ranking, broad precision, scheduling/checkpoints, synthesized State writes, cutover, migration,
  deployment or production operation.

## 2026-08-23 — Phase 6 synthesized State lifecycle passes provider-free

- Minimal storage change: migration 010 extends the existing
  `object_local_state_entry_versions` table with `formation_mode`, exact
  `basis_state_entry_version_ids` and `learning_receipt_digest`. Historical rows become `observed`
  with empty synthesized lineage; migration 009 and all preserved rows remain unchanged. No second
  State store, synthesized table, graph, scheduler, checkpoint, provider prompt or production
  composition is added.
- Truthful formation: observed effects retain their exact historical digest shape and still require
  complete model-visible Evidence roles. Synthesized effects require the admitted Learning receipt,
  claim an empty model-Evidence set and carry their exact State-entry bases on each mutation. The
  write transaction rehydrates every basis version, requires one access scope, observed non-closed
  bases, exact ultimate Evidence and grounded Objects, current Evidence visibility and Person
  authorization. This lets a Company own cross-Project meaning without fabricating a direct
  Company/Evidence binding.
- Separate lifecycle authority: the normal store path defaults to `observed`; the Learning writer
  must explicitly request `synthesized`. A mutation builder recomputes the exact shadow admission,
  rejects a rejected candidate, changed owner or changed statement and binds the resulting mutation
  to the receipt. Normal authority cannot revise a synthesized predecessor, while synthesized
  authority can add, revise and close only its own lineage. Replay remains exact.
- Provider-free proof: 23 focused migration/State/Learning tests pass and are preserved in
  `artifacts/evaluation/synthesized-state-write-v1/provider-free-tests.xml`, SHA-256
  `2d7ef744605abd3ea6ab0ad8924e4c7338c5744a9425daf7518ced8c2fa370a4`. The lifecycle creates one
  synthesized lineage, revises it, closes it and ends with an empty active set; missing bases,
  rejected admission, wrong owner and observed-authority takeover fail closed. Receipt payload
  digest is `cabc67b506d0ad44ab5c9b55ae9b2b0ac86aa6f18972090e95a70a6c2a16b078`; file SHA-256 is
  `1cf860083325202d5aec9e9c5f3862bab919d65f9cee2d3ace7d343b8024b430`.
- Repository validation: strict mypy passes 114 source files, architecture/contracts and I0-I10
  pass, and all 784 tests pass in 388.57 seconds. Targeted Ruff passes every changed executable
  file. Aggregate `make check` stopped at its first formatting step because the current formatter
  would rewrite 12 pre-existing files, 11 unrelated to this change; those bytes were deliberately
  preserved and every substantive complete gate then ran directly. Current-byte H2/H3/H4 v3
  provider-free preflights pass with zero calls and zero Learning writes.
- Lifecycle and boundary: add migration 010, synthesized lineage/authority fields, the exact
  receipt-gated mutation builder, focused tests and immutable provider-free artifacts; modify the
  public contract snapshot and operational records. Supersede only the inability of the existing
  State store to represent synthesized lineage. Retire/delete nothing. Preserve every prior
  migration, H2-H4 failed/preflight/live artifact, normal production runtime/prompt/configuration,
  Proposition path and legacy reader/writer. This does not activate a production Learning loop,
  scheduler/checkpoint, automatic analogy retrieval, live synthesized lifecycle or Proposition
  cutover/migration.

## 2026-08-23 — Explicit Learning composition and crash recovery pass provider-free

- Minimal composition: migration 011 adds only the truthful `learning` value to the existing run
  journal constraint. It adds no table and leaves model-facing `RunMode`, bootstrap, prompts,
  protocol, provider and workflow classifiers unchanged. `compose_runtime(...)` now constructs one
  inert `PostgresLearningStateWriter`; composition itself opens no database and calls no provider.
- Admission and authority: one `LearningStateTransition` recomputes the exact shadow admission and
  binds tenant, principal, owner, access scope, statement, receipt, State bases and synthesized
  formation to one State effect. The writer accepts exactly one transition and always invokes the
  existing store with synthesized authority. Ordinary admission rejects revise/close against a
  synthesized predecessor while retaining that predecessor mechanically when it adds a separate
  observed entry.
- Recovery: the focused proof crashes after the State store commits but before the Learning journal
  acknowledges completion. A reconstructed writer replays the same run ID, inserts no duplicate
  entry version and completes the durable outcome. A later completed replay returns the saved
  outcome without another State write. The journal records mode `learning`, status `completed` and
  zero semantic calls, Searches or repairs.
- Provider-free proof: 45 focused migration/composition/Learning/State/admission tests pass. Strict
  mypy passes all 114 source files; architecture, public contracts and I0-I10 pass. The one complete
  suite run passed 782 tests and failed only the three expected H2/H3/H4 current-byte digest guards.
  After preserving v3, separately versioned v4 preflights pass and those exact three tests pass.
  Each v4 receipt records zero physical model calls and zero Learning writes. Focused JUnit SHA-256
  is `1a949ba4e28607ab9bcfe8d0b1f941b8890e473956ea9f7bf0d3d160a663cda5`; composition receipt
  payload digest is `e591f1a8b289b8b3a27079fe3d6da6337ecb34430489e568b4957b31c2bb7a05`.
  Targeted Ruff checking passes every changed executable file. Targeted format checking passes all
  changed files except the H2 preflight runner, where current Ruff still proposes five unrelated
  pre-existing layout rewrites; its changed v4 path line is formatted and those historical bytes
  remain untouched.
- Lifecycle: add migration 011, the explicit writer/contracts, normal admission guard, composition
  field, focused proof and versioned artifacts; modify only the run-mode constraint and H2-H4
  preflight pointers. Supersede the need for an `assimilate` placeholder on the active synthesized
  composition path. Retire/delete nothing. Preserve historical migrations, v3/live/failed receipts,
  model runtime, prompts/configuration, automatic selection boundary and legacy Proposition paths.
  Checkpoint/trigger design, scheduling, automatic cohort discovery, live calls, production
  activation and Proposition migration remain deferred under TODO-20260823-044.

## 2026-08-24 — Incremental connected Learning is ready for its live canary

- Runtime: migration 012 adds a durable `learning_sequence` to the existing immutable State-entry
  versions plus one access-scoped checkpoint and exact batch journal. `PostgresLearningLoop` claims
  ordered membership before provider work, waits below the three-transition threshold, and advances
  only on a terminal outcome. It assembles a maximum twelve current observed trajectories through
  existing directly grounded organization/system/other Objects and makes at most one Learning model
  call. No vector path, relation graph, scheduler or background worker was added.
- Admission and recovery: the model may return one strict add/revise/close or `no_candidate` using
  only frozen trajectory, entry-version and owner IDs. Existing shadow admission still owns
  independence, counterexample and duplicate checks. The exact response and exact admitted
  transition are journaled separately; model indeterminacy leaves the checkpoint unchanged, and a
  crash after the durable State write replays the frozen transition and existing writer receipt
  without another model call or entry version.
- Delivery: no new projection was necessary. Ordinary trigger Evidence already loads every bound
  Object, including a governing workflow/system. Synthesized entries now retain exact Learning
  metadata in trusted turn context, render as read-only to the provider and cannot be revised or
  closed by ordinary admission. A downstream observed State effect records every visible
  synthesized entry-version ID in its formation receipt while remaining grounded only in current
  Evidence.
- Provider-free proof: seven PostgreSQL runtime cases cover write/replay, later ordinary delivery,
  provider indeterminacy and fresh-run recovery, disconnected no-call, access partitioning, exact
  duplicate rejection and post-write crash recovery. Migration, State, admission, provider and
  composition focused gates pass. The new frozen runtime preflight writes one synthesized entry,
  advances the exact checkpoint and replays with zero external calls; receipt SHA-256 is
  `0fa75809516dce6ee5c17994711b9410503d4dd17cf287f0f794fb5507e772ac`.
- Repository gate: changed-file formatting/Ruff pass; strict mypy passes 114 source files;
  architecture, public contracts and I0-I10 pass. The complete suite ran once: 791 tests passed and
  only the three expected H2/H3/H4 v4 runtime-byte guards failed. Fresh v5 provider-free preflights
  then passed with zero calls/writes, with receipt digests
  `13b031b2ad6ab8ecc07b92c4b6dab2a987a4d41e9161996becb89416aa9af792`,
  `bd9b121ff3ded6a98e2ef3c6e948b39d4b01ba1eb40a61f3a2d261e61086e12b` and
  `35cf6dbdc324eb99bd386fa8f092f0d0ab1062486bdde4fa416decef01e84362`; all eight focused
  frozen-preflight tests pass.
  Source/runtime tests were not rerun wholesale after these artifact/pointer and canary-harness-only
  additions.
- Lifecycle: add migration 012, Learning model/run contracts, explicit loop, Codex/fake provider
  support, optional composition, exact governing-lineage projection, one reproducible canary,
  focused tests and immutable receipts. Modify the public snapshot, prompts and operational records.
  Supersede the inert already-admitted-only boundary and evaluation-only H3 assembly for the direct
  connected path. Retire/delete nothing. Preserve legacy Propositions, every migration and every
  historical failed/preflight/live artifact. Background scheduling, H4 automatic discovery,
  large-corpus Learning, cutover, legacy migration, deployment and production operation remain
  deferred. The next gate is the authorized one-call live Learning canary on committed clean bytes.

## 2026-08-24 — Runtime Learning selector repaired against retained H3 State

- First live result: the clean `b44a18f` runtime made exactly one authorized model call and failed
  closed with `protocol_learning_response_invalid`. Its immutable failure bundle retains the cloned
  database and call prompt. The batch remained `model_inflight`, the checkpoint stayed at zero and
  no synthesized entry or transition was persisted. The prompt contained Atlas, Beacon and Comet
  outcomes but no review-mode State, so it did not justify Learning.
- Root cause and correction: current heads were suitable for active synthesized duplicate checks,
  but not for reconstructing an episode. Workflow-side observed entries can be historically closed
  while still explaining a current Project outcome. The selector now uses claimed changes only to
  identify exact grounded connectors, reads at most 2,048 visible observed rows for those already
  relevant Objects, excludes blank legacy rows and requires both sides of the exact grounded
  connector/local-Object pair. Complementary mechanism and outcome observations may retain their
  separate Evidence lineage. A one-sided three-outcome control makes zero provider calls.
- Corrected proof: H2/H3/H4 provider-free v8 receipts pass with zero calls and zero Learning writes;
  their receipt digests are `f7b8ef285e51f873065ee4032a75cf4562088d6d5113f7fafbd2f8ee2e52b670`,
  `95a438a99d19f26bf4cc33b21f33c1d7387de759444eb74348f7375e422d2d59` and
  `bf614091cdb66a5c4f143300ca618bb174d1d4b691b15cfdf0d2523334f20148`.
  Runtime preflight v2 clones the exact retained H3 database, freezes three trajectories each
  containing workflow mechanism plus Project outcome State, writes one synthesized entry, advances
  checkpoint 0 to 12 and replays without another call. It records zero external calls and receipt
  digest `1d785f88b911b8700f907b6be8bdb8fee0f5e7d273c91c1fabd2f0d8d2b43be2`.
- Provider diagnostics: Learning contract failures now map known cross-field validator failures to
  bounded safe codes such as `no_candidate_fields_nonempty`, so another invalid response identifies
  the violated semantic shape without retaining arbitrary model text in an exception.
- Repository gate: changed-file Ruff and formatting checks pass except for the unchanged historical
  formatting debt in the H2 canary runner; `git diff --check` passes. Strict mypy passes 114 source
  files; architecture, public contracts and I0-I10 pass; all 797 repository tests pass on the final
  corrected source bytes. No provider call was made by these gates.
- Lifecycle: modify only connected selection, safe provider error attribution, focused tests,
  canary pointers and operational records. Add new immutable v6-v8 preflights/runs and preserve the
  first live and two intermediate provider-free failures. Supersede current-only/shared-Evidence
  cohort selection. Retire or delete nothing. Preserve every prior receipt and retained database.
  Scheduling, automatic analogy, large-corpus Learning, Proposition cutover, deployment and
  production operation remain deferred. The next gate is one corrected live call from final clean
  bytes, followed by the compact full end-to-end rehearsal only if it passes.

## 2026-08-24 — Learning response reference order moved to trusted code

- Second live result: clean commit `4bd526e` made exactly one authorized call over the corrected
  paired runtime request digest `a8846cf373fea5e9ba74325c41764a857df1233d0a3445e3f81296fa698ea76a`.
  The provider returned a structurally parseable Learning response, but `LearningModelOutput`
  rejected at least one nonlexically ordered reference list. The retained database batch remains
  `model_inflight`, checkpoint zero is unchanged, and no model response, admitted transition or
  synthesized State was persisted. Safe attribution reported `response:references_unordered`.
- Correction: `basis_trajectory_ids`, `basis_entry_version_ids` and
  `counterexample_trajectory_ids` are order-insensitive semantic sets. The typed model-output
  boundary now sorts valid string sequences before cross-field validation. It does not deduplicate:
  duplicate IDs still fail, and trusted admission still owns issued-ID, exact-basis, disjoint-role,
  counterexample, natural-owner and active-target checks. No prompt, schema, store, migration,
  checkpoint, writer or access rule changed.
- Provider-free proof: focused contract/runtime/provider tests cover unsorted acceptance, duplicate
  rejection and safe cross-field attribution. H2/H3/H4 v9 preflights pass with zero calls/writes and
  receipt digests `86c77ba4baa8a0169cd56039264d5f2a342006c274c4cc4a8624934daf0e4ca8`,
  `a50362a8148ce9c5cd1b2b0a7b82c0439267f08e253e460ea0fc201c300e9ba4` and
  `32ac5a3587d7ed9cbf57867028496a69c2726440618c592a70418c032bd2fe9f`.
  Runtime preflight v3 again proves the exact three paired trajectories, one admitted synthesized
  write, checkpoint 0 to 12 and call-free replay; its receipt digest is
  `5443fd462e63646b8aaa7e7241b704f422fa665f2ebc34850b07daf23938f2dc`.
- Repository gate: changed-file formatting/Ruff and `git diff --check` pass; strict mypy passes 114
  source files; architecture, public contracts and I0-I10 pass; all 799 repository tests pass on
  the final canonicalization bytes. These gates made zero provider calls.
- Lifecycle: add only trusted canonicalization, two focused contract controls, versioned preflights
  and immutable receipts. Supersede the model-owned lexical-order requirement. Retire/delete
  nothing; preserve both live failures and all previous provider-free evidence. The next gate is one
  final clean-byte live call, not a resume of either indeterminate batch.

## 2026-08-24 — Incremental connected Learning passes its live runtime gate

- Execution: clean commit `8d5c4ad` and runtime digest
  `2b87ad8f0570fdb5253eef12c80d0c90cfc76ea8c5f791623a698339d809f25c`
  passed the exact runtime-v3 input guard and made one `gpt-5.6-sol`/medium call. The immutable live
  receipt digest is `eb8e6f1d530bbe156d613ac4973b02c2aab2947c5115ddf1969e28b33648628e`;
  its retained database is `fyralis_learning_runtime_61f860d2412c`.
- Semantic result: the model selected Atlas and Beacon as two independent supporting trajectories,
  used all four corresponding mechanism/outcome State-entry versions, kept Comet as the explicit
  counterexample and selected the existing Security Review Process Object as natural owner. It
  wrote one bounded observational association: manual-path launches in the supplied cohort had
  three-to-four-day waits, while the automated-path launch had none. The statement does not assert
  causality or create a new Object.
- Durable result: one response, admission receipt and exact transition persisted; the existing
  State writer created one synthesized entry at workflow State version 7. The batch completed with
  one provider call, checkpoint advanced exactly 0 to 12, and immediate replay returned the same
  terminal receipt without another call or write. Database inspection confirms one synthesized
  entry and one frozen transition.
- Readiness boundary: the connected periodic Learning mechanism is ready for the compact full
  end-to-end rehearsal. Provider-free tests already prove later ordinary delivery as read-only
  governing State with exact formation lineage. This one-call gate does not prove raw online
  ingestion through Learning and downstream answering in one run, automatic analogous selection,
  scheduling, large-corpus quality, deployment or production operation.
- Lifecycle: add only the immutable success receipt, call log and database dump plus operational
  records. No executable byte changed after the 799-test/strict-type/architecture/contracts/I0-I10
  gate. Preserve both earlier live failures and every preflight. TODO-20260823-044 remains resumed
  solely for the compact full end-to-end rehearsal and explicitly deferred production boundaries.

## 2026-08-24 — Compact Learning E2E passes provider-free and repairs journal replay

- Gate: a new evaluation-only runner composes the ordinary PostgreSQL runtime on a fresh database.
  Three State-only turns consume seven normalized raw Evidence observations for Atlas, Beacon,
  Comet and later Delta. Atlas/Beacon/Comet each contribute one separately evidenced workflow
  mechanism and Project outcome; exact bindings and trusted admission produce the same grounded
  workflow/Project pair on both sides. The explicitly invoked periodic loop then learns once, and a
  later ordinary Delta turn must receive the learned workflow entry as read-only current context.
- Failed attempts preserved: the first reference fixture targeted workflow State without naming the
  workflow and trusted admission rejected it. The second froze State later than the real Retrieval
  snapshot, so subsequent current-State reads correctly saw no future rows and failed optimistic
  versions. The third removed the workflow name from Project outcome State, leaving one-sided pairs;
  Learning correctly advanced without a call. These were fixture defects, not weakened runtime
  checks, and all retained databases/receipts remain immutable.
- Real defect found: after the paired flow wrote one synthesized State and one downstream observed
  State, completed downstream replay could not deserialize its own frozen Object-State snapshot.
  Synthesized formation omitted `historical_state_inputs`, but journal serialization expanded that
  unset nested field to `[]`; the immutable formation digest correctly rejected the changed shape.
  `record_object_state_context` now serializes with `exclude_unset=True`. No digest, schema,
  migration, reader or historical compatibility rule changed.
- Provider-free result: seven Evidence rows and five Objects produce six observed entry versions
  before Learning. One reference Learning request selects the two manual-path episodes, keeps the
  automated path as counterexample, writes one synthesized entry and advances checkpoint 0 to 6.
  Delta then writes observed entry seven; its formation contains exactly the synthesized entry ID.
  Learning and Delta replay without a sixth request or another write. Propositions, Memory commits
  and Investigations remain zero. Immutable preflight digest is
  `67e827c81180ea4d631ea089eaba0b707973d4d35e67ce11e23d266e7fa87268`.
- Regression and companion gates: the executable focused test creates and drops a fresh database,
  repeats the five model-shaped requests and proves both replays. The immutable preflight test binds
  current runtime bytes. H2/H3/H4 v10 zero-call/no-write receipt digests are
  `7a3325134e6d1dab249b626c5f6b42ad6681bd69075ea56fb80da5c111ed6162`,
  `1f552b791660dea678dadfd237d90f28f3e39da459c5c4d48d84a78a9dbaa055`
  and `1d6f64356cc2b897573c5f70a22fd47042d5bc54ce840dc0a1c67919ae5f0de6`;
  runtime-v4 digest is `092d8880b2bb3ceb27281219959a52ff46ef0161682f4950c5de5f0368ea2966`.
- Repository gate: changed-file formatting and Ruff pass; strict mypy passes all 114 source files;
  architecture, public contracts and I0-I10 pass. The complete repository suite ran once because
  journal serialization is a shared replay boundary: all 801 collected tests passed. These gates
  made zero provider calls.
- Lifecycle: add the thin runner, two focused tests and immutable E2E/preflight evidence; modify one
  journal serialization call. Supersede only default-expanding journal persistence. Retire/delete
  nothing. Preserve all failed attempts, runtime receipts, migrations, schemas, prompts, stores,
  configuration and Proposition paths. No compatibility shim, scheduler or dormant feature flag was
  added. The next gate is the matching clean five-call live E2E canary.

## 2026-08-24 — First compact Learning live E2E exposes a noncurrent fixture

- Preserved live result: clean commit `06afcf6` started the capped five-turn E2E on a fresh database.
  Atlas and Beacon each produced a workflow-side and Project-side State update. The workflow entry
  was revised across episodes rather than proliferated, while immutable entry versions preserved
  both prior episodes. Comet produced the automated workflow-side State but correctly returned
  no-change for `completed on schedule without a queue wait`: the ordinary prompt excludes completed
  episodes and generic absence unless Evidence establishes a current implication.
- Safe stop: the periodic loop saw only two Project owners paired to the workflow, returned
  `no_candidate`, advanced its checkpoint through the five admitted observed entry versions and made
  no Learning call or synthesized write. The original runner then made one unnecessary downstream
  call despite the missing learned prerequisite. The run stopped at four of five capped calls with
  zero Propositions, Memory commits or Investigations. Preserve receipt digest
  `44b0c45977e87efe56d3fca5a13cc5fa0bdf31f0d792a1c5119ba003a1dbdccb` and retained database
  `fyralis_learning_e2e_3c2c28f69179`.
- Small correction: the frozen Comet observation now states the positive current condition that the
  gate intended—cleared for immediate release in Security Review Process. The runner also skips the
  downstream turn when no synthesized entry exists, and a focused negative model proves exactly
  three ordinary model-shaped requests, zero Learning requests and null downstream outcomes in that
  branch. No prompt, runtime selector, admission rule, State writer, schema or migration changed.
- Fresh provider-free proof: preflight v2 again passes the exact five-turn flow, both replays, seven
  observed plus one synthesized entry, and exact downstream governing lineage with zero external
  calls. Its receipt digest is
  `e503d02cf7c4861621b7820e4b0df5a21f075b75adf5928e715779f060fc18ae`; 13 focused E2E/runtime tests,
  formatting, Ruff, strict mypy over 114 source files and `git diff --check` pass.
- Lifecycle: add one versioned preflight, the failed live bundle and a focused stop-before-downstream
  regression; modify only evaluation input wording/control flow and operational records. Preserve
  preflight v1 and every earlier bundle. Retire/delete nothing. The next gate remains one fresh
  clean-byte five-call live E2E; its authorization does not activate scheduling or production.

## 2026-08-24 — Passing live semantics expose a receipt serializer mismatch

- Semantic result: corrected clean commit `793e864` made exactly five successful calls with no
  repair or Search. Atlas, Beacon and Comet each produced paired workflow/Project State. Learning
  selected Atlas/Beacon as independent support, Comet as the explicit automated counterexample and
  Security Review Process as owner, then wrote one qualified noncausal synthesized entry. Delta saw
  that exact read-only entry and wrote one local observed State carrying its entry-version ID.
  Learning and Delta replayed without another call/write; zero Propositions, Memory commits or
  Investigations exist in retained database `fyralis_learning_e2e_999d767646e2`.
- Audit failure: the root and run receipt files are byte-identical with file SHA-256
  `ea24138bbb149f3634a8d2bb478e6448e58c1452814cc7933aedd35e25b73b66`, but embedded digest
  `61ba6031ed180f794657ea9688a345ca8e4504e54ed71fb65184294e887e6ea2` recomputes from stored JSON as
  `e15b37536e723c3e2e082aa7894edd64ee153fb47425033404a37e9e1dd693ad`. The local helper hashed
  in-memory datetimes through `str` while the shared writer serialized them with ISO `T` timestamps.
  Semantic/database evidence remains preserved, but this is not the final immutable artifact gate.
- Small repair: remove the runner-local digest implementation and reuse the existing
  `companyyear_bundle.json_digest`, which already shares datetime canonicalization with the writer.
  Version the new preflight and final live receipt paths rather than overwriting either prior file.
  No production source, prompt, schema, migration, selector, admission or persistence byte changed.
- Provider-free v3 proof: the full five-turn reference flow passes again with embedded digest
  `3e2b10886be69fa39339db2689f5e9b963f56b4927519ff5b410760ba2831858`, independently recomputed from
  both stored receipt copies. Fourteen focused E2E/runtime tests, formatting, Ruff, strict mypy over
  114 source files and `git diff --check` pass. The complete 801-test repository result remains valid
  for unchanged production bytes and was not repeated for this evaluation-only serializer repair.
- Lifecycle: add one datetime/digest regression and versioned v3 evidence; modify only the
  evaluation runner and operational records. Preserve the semantically passing but
  integrity-defective live bundle, both earlier failures and all preflights. Retire the local helper;
  delete nothing. The next gate is one clean five-call run producing `live-receipt-v2.json`.

## 2026-08-24 — Compact Learning E2E completes through bounded cardinality adjudication

- Raw live result: clean commit `807abe0` made exactly five successful `gpt-5.6-sol`/medium calls
  with no repair or Search. All three online turns formed paired State; Learning admitted
  Atlas/Beacon as independent support, retained Comet as the automated counterexample, wrote one
  qualified synthesized Security Review Process entry and replayed exactly. Delta received that
  entry read only, wrote current State and replayed exactly. Zero Propositions, Memory commits or
  Investigations exist in retained database `fyralis_learning_e2e_d56d03b340aa`.
- Only raw failure: Delta's single observation validly established both `Launch Delta currently
  waits` and `Security Review Process currently has manual approval pending for Launch Delta`.
  Trusted admission wrote one separately owned entry on each Object. Both formation contexts carry
  exact governing ID `olstev_35cc907841d4eaba93c972b7b810478e`; neither modifies the synthesized
  entry. The old exact-seven total rejected eight observed plus one synthesized version even though
  every semantic invariant passed.
- Corrected evaluation: final observed cardinality is bounded to seven or eight—exactly the six
  required pre-Learning versions plus one or two separately owned downstream effects. The gate now
  reads every downstream effect and requires each lineage to equal the learned entry ID. A
  provider-free dual-write model proves the eight-entry branch; the existing reference flow proves
  seven. This changes no prompt, production source, schema, migration, selector, admission or writer.
- Immutable adjudication: preserve raw failed receipt digest
  `2d1a9d5d574156c580722a7958b223a8a9d5a47aa3e4d14642a8f7211ea081b7` and file SHA-256
  `b9e94e3df84297e92b8b040edc38811c6f610425971231f6cb2771ed089287a7`. Separate zero-call
  `live-cardinality-adjudication-v1.json` passes with digest
  `3fbd66574f72bd81c438fd566b53842362e0506df63431b295c194fc0245057d`; it binds the raw receipt,
  clean commit, call log, dump, portable export, exact count/lineage facts and proof boundary.
- Final provider-free and repository proof: v5 passes both stored-copy digest recomputation with
  receipt digest `311eabbce253ae899a2120a4fc0d6d2c01ddcd90392017fd3d05a2918766790e`.
  Sixteen focused E2E/runtime tests, formatting, Ruff, strict mypy over 114 source files and diff
  checks pass. Production source is unchanged from the complete 801-test shared-boundary gate, so
  that suite was not repeated for evaluation-only expectation/adjudication bytes.
- Lifecycle and boundary: add bounded-cardinality/lineage controls, versioned v4/v5 preflights and
  one immutable adjudication; modify only the evaluation runner/tests and operational records.
  Supersede exact-seven evaluation. Retire/delete nothing; preserve every failed, successful and
  integrity-defective bundle. The compact raw-Evidence-to-State-to-Learning-to-downstream gate is
  complete. This does not prove scheduling, automatic analogous selection, large-corpus live
  quality, Proposition cutover, legacy migration, deployment or production operation.

## 2026-08-24 — Current-architecture 18k composite gate prepared

- Reused the existing CompanyYear v6 generator, PostgreSQL executor, State-only 650 qualification
  helpers and unchanged compact Learning E2E rather than creating a new runtime. The only reusable
  helper changes parameterize the positive prefix count and saved-question run ID.
- Materialized exactly 18,000 signals for each frozen company. The corpus digest is
  `c3fd529ab458634a3e3c219b5eabcaad645219e4d050ee0f89cb1df8d8669e36`; the open-company lane is
  the execution target. The new runner uses four restartable limits ending at ordinal 18,001,
  State-only normal writes, real PostgreSQL saved-question Retrieval, periodic explicit Learning,
  terminal replay, portable export and database dump.
- A first 650 rehearsal exposed an invalid composition: compact-probe Evidence in the CompanyYear
  tenant was outside its cursor ledger and became an extra terminal-replay batch. Moving the
  unchanged probe to a companion tenant fixed the cause. The corrected disposable PostgreSQL run
  returned four zero-call `no_candidate` Learning outcomes, passed synthesis/downstream replay,
  cited the saved question read-only and left the CompanyYear terminal snapshot exactly unchanged.
- Six focused runner tests, formatting, Ruff and strict targeted mypy pass. The full 18,000-signal
  provider-free execution has not run yet, so scale success and any live-model result remain
  unclaimed.

## 2026-08-24 — 18k provider-free run stopped and fully preserved at 12,520

- Clean commit `f482714` started the current-architecture runner at 03:58:02Z. Exact signal 1,000,
  5,000 and 10,000 boundaries completed; their Learning checkpoints all returned `no_candidate`
  with zero provider calls. No Search, live call, Proposition, Memory commit or Investigation ran.
- After 10,000, throughput progressively fell. Near 12,500, each ten-signal batch took roughly one
  minute. The user explicitly stopped the work. The interrupt landed during post-commit runtime
  trace export at 05:23:07Z, after 85 minutes. The 255,154,032-byte event log contains 26,300 lines;
  its last trace reports 8,463 ms in `runtime_trace_export`.
- PostgreSQL is durably through 12,520 append receipts/1,252 batches; `state.json` is through 12,510.
  The final batch committed before the trace interrupt, so the exact ten-signal skew is expected and
  retained for a later idempotent recovery proof. The database remains
  `fyralis_state_learning_18k_cc20b31844ad`.
- Partial quality remained conservative: 8,818 immutable entry versions compress to 25 final active
  entries across 25 scopes, maximum one per scope; all add/revise/close operations occur, and there
  are zero duplicate revisions, unexpected statements or non-Project versions. Source descriptions
  remain outside Evidence and State.
- Preservation completed and verified: 412,326 tenant rows in a 47,600,751-byte gzip export, a
  41,402,266-byte PostgreSQL custom dump, exact table/quality JSON, the original cursor/event log and
  `partial-run-closeout.json`. Gzip and dump catalog verification pass; all SHA-256 values are bound
  in DEC-20260824-158 and the closeout. No executable bytes changed after the stop.
- The full 18k result, saved-question Retrieval, terminal replay, companion Learning write and every
  live-model claim remain unproved. TODO-20260824-045 is deferred until trace projection is bounded
  without weakening canonical receipts and the retained cursor skew recovers exactly.

## 2026-08-24 — Object State now persists fused beliefs by stable dimension

- Root repair: active State no longer treats each actor or source report as an independent entry.
  Each lineage is one fused current answer, or compact unresolved answer, to one stable
  natural-language dimension of one Object. Reports and disagreement receipts remain Evidence.
- Contract: additions require `dimension`; revisions explicitly choose `replace` or `extend`.
  Replace support is current Evidence. Extend support is the bounded predecessor support closure
  plus current Evidence. Full support now governs Person authority, access, quality and time.
- Trusted lifecycle: migration 013 adds only nullable dimension and defaulted support mode to the
  existing append-only table. Exact normalized active-dimension uniqueness is transactional.
  Dimension is immutable across revisions and closure. Historical dimensionless rows retain their
  bytes, remain readable and closable, and cannot be revised by the new writer.
- Runtime: normal and State-only prompts share one fusion core; provider schemas, State context,
  admission, PostgreSQL persistence, Learning trajectories/writes and CompanyYear diagnostics all
  carry the same dimension. The duplicate long State prompt definitions were deleted. General
  Retrieval and Proposition storage are unchanged.
- Proof: focused migration, authorization, support-closure, access, replay, Learning, provider and
  structured-quality tests pass. The final six zero-provider preflights pass; strict mypy covers 114
  source files, Ruff, architecture and public contracts pass, and the complete repository suite
  passes.
- Clean rehearsal: commit `b61c5c2` processed 200 signals in 20 batches with zero provider calls.
  Restart matched uninterrupted control, integrated fault recovery passed, saved questions were
  read-only and replay was exact. The retained database has six dimensioned versions, one active
  fused entry, zero dimensionless versions and zero active normalized-dimension collisions.
- Lifecycle: added migration 013, the belief-dimension plan, final provider-free receipts and one
  clean rehearsal/adjudication pair; modified existing State/Provider/Learning/evaluation paths;
  superseded perspective-as-State and duplicated prompt semantics; deleted only dead prompt source.
  All historical migrations, failed bundles, databases, Evidence and receipts remain preserved.
  Live-model quality, legacy-head cleanup, large scale and production operation remain deferred.

## 2026-08-24 — Fused Object State passes the bounded live gate

- Discovery: the first prompt-v27 live attempt reached ordinal 51 in seven successful calls, but
  human-commentary statuses became unqualified Object truth and one no-change decision used the
  provider's August 2026 wall clock against the January 2024 company timeline. The database
  `fyralis_companyyear_1cf8146dc360` and complete failed bundle remain preserved.
- Smallest repair: commit `e66990d` advances the shared normal/State-only contract to prompt v28 and
  State-only v4. It requires source-limited commentary to remain attributed or uncertain and forbids
  provider wall time/outside knowledge in currentness decisions. It adds no schema, evaluator,
  second model, filter, State primitive or compatibility path.
- Provider-free gate: 138 focused prompt/provider/runtime/adversarial tests, Ruff and strict typing
  pass. A fresh State-only preflight and fresh 200-signal CompanyYear run pass with zero calls. An
  attempted `v10` receipt name collided immutably and was preserved; the successful version is v12.
- Live execution: `open-demo-live-belief-authority-v28-200-v1` completed all 200 signals/20 batches
  on committed clean bytes with 32/32 successful calls under a limit of 60. There were three bounded
  Person-identity repairs, all topology-preserving; zero assimilation/reconciliation failures,
  ambiguous/unresolved bindings or Propositions; and one duplicate among 200 appended signals.
- State result: 199 Evidence rows produced 85 entry versions: 38 adds, 43 revisions and four closes.
  Forty revisions used `extend`. Only 34 entries remain active across 29 Objects, average 1.17 and
  maximum two per Object. The five two-entry Objects hold independently changing dimensions. All 34
  active statements passed manual Evidence-level review; exact active-dimension collisions and
  dimensionless versions are zero. This reduces active entries 70.94% from the prior architecture's
  117 at the same boundary.
- Question boundary: actual PostgreSQL Retrieval ran. Four questions answered, one safely abstained
  and one ended unresolved. Manual review passes five of six outcomes. The failure was the
  Object-less ordinal-80 root-cause question: Evidence described an initial network-saturation
  attribution without the query's `incident`/`root cause` terms, broad four-result Search omitted
  it, and Question mode received no State orientation. The mechanical 0/6 is preserved because two
  frozen oracle labels do not match their own question semantics or access boundary.
- Verdict and preservation: fused Object-State live quality passes. Full State-aware question
  answering, larger live scale, legacy cleanup, deployment and production do not. The versioned
  adjudication SHA-256 is `fc0c1ba8b360892ed888e8310f1e5fd5ebb1b5f84697d1a1e78021561ac06e5e`;
  database `fyralis_companyyear_10dc37035efc`, dump, export, model-call log, analysis and both live
  bundles remain retained.

## 2026-08-24 — State-backed question answering passes provider-free qualification

- Read path: Question mode now selects only active dimensioned State through the existing
  Object-local store, bounded to four Objects, eight entries and 4,000 statement characters. Exact
  Object names seed selection; otherwise deterministic lexical matching covers Object names,
  aliases, dimensions and statements. Writer scope remains lineage, while full Evidence-support
  visibility under the reader's frozen snapshot is the authority check.
- Answer boundary: the model receives compact current meaning and opaque support handles, not the
  raw supporting record content. Trusted admission accepts those handles only for read-only answers,
  requires every Evidence item in the used entry's support closure and maps them back to canonical
  IDs. The existing final same-snapshot access recheck blocks release after entitlement loss.
- Fallback and replay: incomplete State may anchor the existing Retrieval algebra. Exactly one
  State Object becomes a hard Search scope; multiple candidates never guess. State selection is
  frozen in the Semantic journal. Repeating the identical frozen request replays without a provider
  call. Reusing only a run ID with a newly frozen snapshot is a different request and fails closed.
- Semantic repair: prompt v29/State-only v5 permits a material qualified current cause or
  explanation while keeping routine reports and transition narration out. The deterministic demo
  preserves one incident-cause dimension and revises it for public uncertainty and the later
  credential correction.
- Proof: the focused State/provider/runtime/answering/CompanyYear gate passes. A fresh zero-call
  PostgreSQL run processes 130 signals: ordinal 20 safely reports no established cause; 80, 110 and
  130 answer directly from State with one authorized citation and zero Search. The cause lineage is
  add/revise/revise; 129 Evidence rows leave 26 active entries and zero Propositions. The raw
  Proposition-oriented scorer's 0/4 remains preserved beside a passing invariant adjudication.
  Five dependent Learning/shadow-Learning runtime-digest preflights pass on new immutable versions
  with zero calls. Strict mypy passes 114 source files, architecture/contracts pass and all 833
  repository tests pass. Every touched Python file passes Ruff; the repository-wide format command
  remains blocked by nine unrelated pre-existing files, which were left unchanged.
- Performance: on a disposable clone of the retained 8,818-version database, removing one
  redundant Object join and one primary-key-defeating scope predicate reduced seeded reads from
  roughly 270-296 ms to 8.48-16.30 ms; unseeded lexical reads took 74.53-81.26 ms. No new index,
  schema, cache, embedding path, second service, background work or compatibility flag was added.
- Lifecycle: State selection/support handles and focused receipts were added; existing State,
  runtime, provider, prompt, trusted release and evaluation paths were modified; the composition
  root remained unchanged. Release reuses the existing citation-marker stripper and leaves its
  access recheck intact. The Evidence-only present-answer rule and Question-mode State rejection
  were superseded. No historical rows, migrations, databases or receipts were deleted. Legacy
  cleanup, State embeddings, historical State answers, larger live scale, deployment and production
  remain deferred.
- First live attempt: commit `cc8ba89` completed three ten-signal batches and the ordinal-20 question
  in five successful calls. The answer correctly found no established cause, used one Search and
  carried two authorized citations, but also copied their opaque handles into readable text. The run
  stopped immediately. Database `fyralis_companyyear_46b498cd04ac`, export, dump, call log and
  partial closeout are retained; interruption left 40 Evidence rows and a running fourth batch while
  `state.json` remains at `next_ordinal=31`.
- Smallest repair: trusted release now calls the already-proven `strip_citations` helper before
  building `ReleasedAnswerSegment`. It does not change the model response, structured citation set,
  canonical Evidence mapping or final access check. Focused release/replay and revocation tests, the
  ordinal-130 provider-free gate, strict typing/Ruff and five freshly versioned zero-call preflights
  pass. The stopped database must not resume; the next live attempt starts fresh.

## 2026-08-24 — State-backed question answering passes its bounded live gate

- Corpus result: fresh database `fyralis_companyyear_0cf6392079e3` processed the intended 130
  signals on committed `2c41d9f` with 20/28 successful `gpt-5.6-sol`/medium calls, zero provider-call,
  assimilation, reconciliation or question failures, zero ambiguous/unresolved bindings, zero
  Propositions and no quality stop. `run.json` says partial only because the underlying corpus has
  200 signals; the requested ordinal-130 boundary is complete.
- Semantic result: ordinal 20 safely says no cause is established; ordinal 80 retains network
  saturation as provisional; public ordinal 110 uses two public receipts and leaks neither
  restricted cause; security ordinal 130 reports the expired-credential correction. The last three
  answer directly from State with zero Search. Product 01D98D keeps one cause lineage with exactly
  `add -> revise -> revise`.
- Compactness: 129 Evidence rows produced 71 State entry versions and 42 active entries across 35
  Objects, average 1.20 and maximum two per active Object. This passes the bounded topology gate but
  does not claim globally minimal live retention. The safe ordinal-20 answer also includes a weakly
  relevant Project EF8853 detail because the question does not name its incident Object.
- Second live discovery: an exact-source-wording probe used a State-support citation without Search
  or raw Evidence visibility. Its words matched the receipt, but the authority path was invalid.
  The probe remains immutable. The smallest repair on commit `47ef252` makes Search the first legal
  action for explicit source-detail/history/comparison/audit requests and admits their citations
  only if raw Evidence was rendered to the model.
- Final live proof: the repeated exact-wording probe used two successful calls, including one
  Object-scoped PostgreSQL Search, quoted the raw correction record, cited
  `ev_46f85da1f413549d80f15e4838c95fb0` and changed no canonical count. All 833 tests, strict mypy
  over 114 source files, architecture/contracts and five new immutable zero-call preflights pass.
  The live adjudication SHA-256 is
  `53b8a59e421b6b5e831024a23aa93a959d66129397ebac0be47f52e42142a5c3`.
- Lifecycle: add one narrow trusted question classifier, one admission check, focused proof and a
  versioned live adjudication; modify only the existing runtime guidance and dependency receipt
  selectors. Supersede prompt-only enforcement for source detail. Preserve both live failures,
  databases, dumps, exports, raw 0/4 scorer result, Evidence, State lineage and all migrations.
  No schema, service, feature flag, retrieval path or background work was added. Historical-State
  answers, State embeddings, legacy cleanup, larger live scale, deployment and production remain
  separate.

## 2026-08-24 — Frozen world-model v1 completes its first live E2E qualification

- Setup: imported the sealed `world_model_v1` benchmark unchanged into an isolated worktree based
  on the latest State-backed runtime. The gold-blind adapter uses the real Evidence Ledger, exact
  pre-resolved Object bindings, durable assimilation/reconciliation, State-only Semantic Loop,
  PostgreSQL State admission, State-backed questions, tenant export and database dump. Relationship
  and Learning persistence remain explicit evaluation-only boundaries.
- Failed start preserved: the first live attempt stopped intentionally after 53 Evidence and 67
  calls. The benchmark's future mutable clock made State writes invisible to PostgreSQL's real-time
  Retrieval snapshots, producing 46 `object_state_changed` outcomes. Its call logs, trace, retained
  database, verified dump and diagnostic receipt remain immutable.
- Small repair and proof: source event times remain unchanged, while runtime persistence uses the
  composed system clock. Provider-free preflight v4 makes one State write at E001, observes it in 24
  later snapshots, completes 100 Evidence, 93 assimilation jobs, seven reconciliation scopes, 15
  read-only questions and both exports with zero provider calls. Focused evaluator/runner tests,
  Ruff and strict mypy pass.
- Live execution: committed runtime `903f7fc` completed all 100 Evidence events in 119 physical
  semantic calls. One provider call timed out and its durable retry succeeded. All 93 assimilation
  jobs and seven reconciliation scopes finish complete. The run created 85 historical entry versions
  (`31 ADD`, `46 REVISE`, `8 CLOSE`) and ended with 23 active entries across 14 Object/scope heads.
  Fourteen of 15 questions returned trusted read-only answers; Q-020-02 exhausted repair because its
  citations did not cover the complete support of the State it used. The separate Learning and
  gold-blind projection calls succeeded. PostgreSQL dump and portable tenant export validate.
- Semantic result: raw gold remains failed. Of 59 checkpoint State identities, 44 were recovered;
  dimension recall is 745,762 ppm and precision 628,571 ppm. Exact lifecycle is 37/100, with 20 exact
  no-changes, 17 exact writes, 17 missed writes, eight false-positive writes and 38 wrong effect
  sets. Only seven closes were produced versus 21 expected, active State grew from the expected 14
  to 23 entries at E100, relationships and Learning match 0, and exact question-support sets match
  0/15. Attribution and provenance pass mechanically. The access failure comes from restricted E066
  appearing in a privileged export's public historical lineage; the company-wide Beacon answer
  itself cites only public Evidence and exposes no restricted cause.
- Adjudication: the raw infrastructure failure is an evaluator-accounting defect, not incomplete
  execution. It counted a recovered retry as a second final job and treated a terminal semantic
  answer rejection as “not returned.” A separate versioned adjudication confirms final workflow,
  read-only and artifact gates while preserving the raw receipt and every semantic failure.
- Lifecycle accounting: add the gold-blind adapter, runner, focused tests, four provider-free
  receipts, two retained live failures and a versioned adjudication; modify only evaluation wiring
  and records. Supersede the no-write preflight and attempt-level infrastructure accounting. Retire
  or delete no production runtime, State/Memory contract, schema, migration, benchmark gold or
  historical receipt. No compatibility flag or dual architecture remains.

## 2026-08-24 — State semantic compiler reaches provider-free qualification

- Contract: froze 14 independent `semantic_compiler_v1` cases before changing prompt or schema.
  They cover multi-claim decomposition, natural ownership, stable dimensions, continuous/episodic
  lifecycle, independent SUPPORT, duplicate no-change, stale non-regression, restricted optional
  support and cross-owner closure.
- Runtime: prompt v30/protocol v14 uses the explicit
  `decompose -> owner -> dimension -> fuse -> act` pass. The existing State-entry lineage remains
  canonical. Multiple additions are legal; the six-entry cap is removed; normalized dimension
  uniqueness, 16 operations and the 4,000-character read bound remain.
- Persistence: additive migration 014 stores immutable lifecycle and optional support edges.
  SUPPORT participates in the existing atomic State transaction and semantic-run replay but creates
  no State effect/version. Historical lifecycle NULL and digest bytes remain readable and stable.
- Authority: direct targets retain ordinary writes. Reverse lookup exposes only active episodic
  entries that explicitly reference a trigger-bound Object, and admission makes those targets
  close-only. Cross-scope visible beliefs may receive SUPPORT only; a restricted edge is invisible
  to a public reader and does not change the public belief's access scope.
- Proof: focused tool/admission/Postgres/runtime tests pass, as do the complete Semantic Loop,
  answering, migration, evaluation/workflow/app and refreshed Learning preflight gates. The first
  new world-model provider-free attempt preserved a harness export-index failure; the corrected v5
  run completes all 100 events with zero physical calls and passes infrastructure. Semantic gold is
  intentionally not claimed from the zero-call control. The one complete repository gate reached
  100% with only the expected public-contract snapshot drift; regenerating that reviewed snapshot
  makes its focused architecture gate pass, so unchanged source tests were not rerun.
- Lifecycle accounting: add migration 014, lifecycle fields, support-edge rows, two bounded write
  scopes, prompt/schema v30/v14, focused benchmark/tests and versioned receipts. Modify the existing
  State store, admission and runtime only. Supersede the one-add/six-active rules and old prompt.
  Retire no primitive or historical reader. Defer lifecycle backfill, new indexes absent a measured
  need, relationship persistence, embeddings, scale, deployment and production operation.

## 2026-08-25 — First State semantic-compiler live qualification is rejected

- Execution: clean committed runtime `9d5541b` processed all 100 frozen Evidence events, ran 15
  read-only questions, one Learning call and one gold-blind projection call, and preserved a
  queryable database, dump, portable export, raw runtime, submission, score and all 124 successful
  physical call records under `live-20260825T040352Z`.
- Infrastructure defect: 91/93 assimilation jobs and all seven reconciliation scopes completed.
  E066 and E081 each produced multiple `update_object_state` calls for the same Object; localized
  repair repeated that topology and exhausted. The runtime invariant was valid but missing from the
  semantic guidance. Prompt v31/state-only v7 now requires one consolidated call per Object and
  gives `object_state_target_duplicated` a precise merge instruction. Focused prompt/runtime tests,
  Ruff, diff checks and fresh zero-call world-model v6 plus Learning preflights pass; no new live
  call has tested those bytes.
- Semantic result: promotion failed. Exact lifecycle improved from the prior 37/100 to 46/100 and
  access/provenance both scored 1,000,000 ppm, but the runtime created 93 versions (`48 ADD`,
  `30 REVISE`, `15 CLOSE`), no SUPPORT edges and 33 raw active entries at E100 versus 14 gold.
  Dimension recall was 762,711 ppm and precision 535,714 ppm. Wrong owner selection, report-shaped
  dimensions, missed episodic closure and ignored corroboration remained; no relationship,
  question-support or Learning prediction exactly matched.
- Interpretation: the raw exact-value score also penalizes equivalent ungoverned normalization,
  such as USD 4.2 million versus integer dollars, so it is not a pure semantic measure. That known
  limitation does not explain the observable active-entry growth, zero SUPPORT use or wrong Object
  topology. Both the raw score and the qualitative diagnosis remain preserved.
- Lifecycle accounting: add the immutable live-run bundle, qualification record and refreshed
  zero-call receipts; modify the prompt/repair wording, prompt version and preflight identities for
  the concrete duplicate-call defect. Preserve migration 014, all runtime semantics, benchmark v1,
  the failed receipt and database. Retire nothing. TODO-20260825-049 blocks another full benchmark
  or scale run until the repeated frozen compiler cases pass live.

## 2026-08-25 — Object-belief reconciliation core is implemented but remains shadow-only

- Architecture: normal State-only assimilation now has an optional `ReconciliationSemanticModel`
  adapter. The model receives issued Objects, current Object-local beliefs, Source interpretation
  context and visible Evidence, then returns only belief reuse, new meaning, removal and complete
  trigger accounting. Trusted code deterministically compiles that result into the existing
  add/revise/support/close/no-change calls. The model never selects storage operations, canonical
  IDs or database topology.
- Ownership and compactness: one belief has one natural affected owner; speakers and referenced
  Objects remain attribution inside that belief. Conditions that change independently remain
  separate, while corroboration adds a support edge without a new active version. The compiler
  rejects unissued handles, duplicate active topics/statements, invalid write scopes and incomplete
  Evidence accounting. No global belief store, claim persistence, topic registry, relationship
  schema, embedding path or migration was added.
- Runtime proof: focused contracts/provider/compiler tests pass. A real PostgreSQL Semantic Loop
  proof persists add, independent support, revision and closure, survives reconstructed stores,
  replays without recalling the model and leaves Propositions and Memory commits at zero. Both the
  closed-loop and isolated-gold-context E001-E020 provider-free arms pass three repetitions with
  zero calls.
- Regression proof: the one complete repository run reached 100% with seven shared-boundary test
  failures: one architecture test reported three internal imports, one public snapshot had expected
  drift and five zero-call Learning preflight digests were stale. Imports now use the public package,
  the reviewed contract snapshot includes the new
  contracts and versioned v22/v16/v18 preflights all pass without overwriting history. The exact
  seven failures plus the changed compiler/provider/PostgreSQL boundaries then pass, as do Ruff,
  format, strict mypy, architecture, contract snapshot, diff and fresh three-repetition closed-loop
  and isolated-context receipts. Unchanged tests that had passed in the complete run were not rerun.
- Benchmark correction: frozen reconciliation v1 is preserved. Live adjudication showed E019's
  confirmed Nimbus capacity fact does not erase Omar's still-tentative causal assessment; v2 changes
  only that revision to retain predecessor meaning and is explicitly marked as derived after v1
  adjudication. Scorer v5 grades meaning across one Object's compact event changes, ignores closure
  paraphrase when exact identity/effect/owner/basis already match and tolerates basic inflection.
  Every earlier raw receipt remains immutable.
- Live result: transport reliability was clean after the first two-call schema failure—subsequent
  diagnostic and qualification attempts completed 120 schema-valid calls. One medium formal
  repetition passed 20/20, but the next stopped at 15/20 because status reconciliation and Contract
  ownership varied. High reasoning reached 18/20 and finally 19/20 with the exact six-belief active
  checkpoint; the last miss was one defensible but unexpected E018 support edge from Evidence that
  explicitly repeated Orion's degradation. The required three repeated exact passes were not
  achieved, so live qualification failed and no E040/E100 expansion or runtime selector activation
  occurred.
- Lifecycle accounting: add the plan, v1/v2 benchmarks, reconciliation contracts/compiler,
  strict provider transport, adapter, two shadow arms, focused tests and immutable provider-free/live
  receipts. Modify only the existing provider export surface and documentation. Supersede v1 only
  as the active comparator; preserve it, every failed receipt, all State/Proposition paths,
  migrations and composition defaults. Retire or delete nothing. Production State-only assimilation
  still uses its prior selected model path; promotion, E040/E100, Search integration and direct-prompt
  retirement remain deferred behind TODO-20260825-050.

## 2026-08-25 — Bounded external-belief recall qualifies in evaluation and stops before runtime

- Root isolation: forty exact-context live calls separated intrinsic behavior from cascades. E007,
  E012 and E014 passed 10/10. E018 passed 8/10; both misses were an extra byte-identical support edge
  on operational health, not different current meaning. Receipt SHA-256:
  `ef1bc833841c8dc80a70268e03fb2c2a0e223852fec8339892db2f7cf544f8ec`.
- Rejected experiment: v3 exposed basis Evidence for every visible direct belief. It passed two
  E001-E020 live repetitions, then the third preserved stale Security-review detail at E007 and
  stopped at 48 calls. Its immutable receipt SHA-256 is
  `8e93687074a6e5828ca230c91896d2d376702b14a0a76d395217d286bcdc8822`.
- Narrow result: v4 preserves direct compact State and adds basis only for an external active
  episodic belief surfaced by the existing one-hop lookup with close-only scope. Three live
  E001-E020 repetitions have zero hard semantic failures under frozen v6 adjudication. Two raw
  19/20 scores differed only on `dormant` versus `not currently applicable`/`currently
  inapplicable`; their raw receipts remain unchanged. Aggregate adjudication SHA-256:
  `e78bf2cfe0241c3584bcf360919b4fefe733840b7f562ab3aa70d688745f0998`.
- Recovery result: the preserved wrong-owner E012 dependency was injected as current State. At E014,
  bounded recall exposed that external belief and E012 basis while allowing closure only. Ten of ten
  independent live calls revised Orion to live, closed the two direct episodes and closed the
  external dependency with no new belief. Receipt SHA-256:
  `1a26b52090d31f4939e888f8cc62475f4a0d9c18f2a720cf092359d31cbd0b6c`.
- Stop boundary: the user ended the run before production work. No schema, migration, runtime
  Evidence hydration, composition selector, PostgreSQL database, E040/E100 benchmark or deployment
  changed. Evaluation contracts can carry optional basis handles; direct contexts still omit them.
  Production activation and cleanup remain deferred by TODO-20260825-051.

## 2026-08-25 — 500-signal belief-reconciliation scale run rejects semantic promotion

- Scope and wiring: commit `704f783` adds one explicit CompanyYear evaluation flag that wraps the
  live provider in the already implemented reconciliation adapter for normal State-only
  assimilation. It changes no default selector, schema, migration, Retrieval, question, Learning or
  production composition. The first 20-width preflight correctly rejected 25,000 bootstrap
  characters before database/provider work; the retained run used the measured-safe 32,000 cap.
- Operational result: all 500 inputs reached `next_ordinal=501`; 493 unique Evidence rows, 1,960
  bindings and 25 batches persisted. Twenty-four batches completed and the Evidence-sequence 41-60
  batch failed after two timeouts. Two later timeout attempts recovered. Thirty-one of 35 physical
  calls succeeded, prompt max was 64,872 characters, no quality stop fired, all Evidence routes are
  published and the PostgreSQL database/dump/portable export remain queryable.
- State topology: zero Propositions or Memory commits; 310 State effects, 365 immutable versions, 76
  support edges and 79 lineages. The final active set was 60 beliefs across 33 Objects, averaging
  1.82 and never exceeding three per Object. Cardinality stayed compact, but 267 revisions made
  historical churn high.
- Semantic failure: one Project execution-status lineage reached version 17 because commentary from
  unrelated people, legal, product, engineering, finance, public, communications and operations
  systems was repeatedly treated as the global truth. Each Source Descriptor says it is
  authoritative only for owned fields and human commentary is a perspective. The model ignored
  that limit. This is incorrect epistemic compression, not active-entry explosion.
- Questions and evaluator: both questions passed semantic-slot/citation scoring. Ordinal 200 answered
  from State with no Search; ordinal 400 used two real Search rounds and a cited finalization. The
  enclosing frozen checkpoint flags remain 0/2 because `score_corpus_execution` still compares
  current facts only against legacy Propositions. Preserve that mechanical result as an evaluator
  compatibility defect; it is not evidence that the two State-backed answers failed.
- Lifecycle accounting: add the explicit evaluation switch, its fail-fast tests and the immutable
  500-signal bundle. Preserve all production selectors, schemas, migrations, old prompts, raw
  receipts and the retained database. Retire nothing. `docs/learnings/todo.md` is unchanged because
  the user did not agree to defer or authorize a new repair work package.

## 2026-08-25 — Exact signal semantics reach provider-free qualification

- Failure freeze: the retained 500-signal database remains unchanged. A new read-only churn report
  finds 31 high-churn lineages among 79 total; the worst Project status lineage has 16 revisions,
  14 distinct source/signal types and three A-to-B-to-A oscillations. This localizes the defect to
  cross-source epistemic collapse rather than State cardinality or PostgreSQL persistence.
- Catalog and contract: one packaged Markdown catalog defines all 48 exact normalized native
  content projections. Native normalization validates and stamps the key into Evidence attributes;
  Retrieval carries it through authorized context; selected reconciliation rejects any visible
  Evidence without an exact definition before a provider call. No classifier, fuzzy lookup,
  authority score, schema or migration was added.
- Semantic boundary: the reconciliation prompt renders each used definition once, labels every
  Evidence item, shows only already-visible belief basis previews and applies one hard ceiling:
  State may not become more global, certain, unattributed or broad than its Evidence and signal type
  justify. Structured governing records can revise status; comments, assessments and source-local
  workflow values do not automatically do so. The existing deterministic compiler remains the only
  writer of State operations.
- Evaluation: froze nine `signal_semantics_plurality_v1` cases before live use. They cover governing
  updates, two attributed perspectives in one issue belief, unresolved synthesis, source-local
  workflow completion, late authoritative change, wrong-global-State repair, late stale replicas
  and review commentary. The provider-free lane passes 9/9. The new State-only scorer reads
  authorized active entries and passes both retained 500-signal checkpoints while the legacy
  Proposition score stays immutable and inapplicable.
- Compatibility recovery: the first full run exposed historical request-digest drift, frozen corpus
  materialization drift, four package-boundary imports and stale current-byte Learning preflights.
  Optional absent signal type now serializes exactly as before; frozen corpora omit the derived
  attribute and rederive it at ingestion; imports use public packages; old receipts remain intact
  while new versioned zero-provider receipts are current. The final focused gates pass and the one
  required complete repository suite passes 899/899 in 447.59 seconds.
- Lifecycle accounting: add the catalog/loader, frozen plurality benchmark/runner, churn analyzer,
  State scorer, tests, public snapshot delta and immutable zero-provider receipts. Modify native
  normalization, authorized Evidence projection, reconciliation request/prompt and evaluation
  composition. Supersede only source-wide interpretation and unconditional explicit-status
  replacement. Preserve every schema, migration, Evidence row, State lineage, compiler, old prompt,
  benchmark and receipt. Delete nothing. Live plurality repeatability, the 100-signal canary,
  source-revision/repair cutover, E040/E100, selector promotion, deployment and production remain
  unproved.

## 2026-08-25 — First signal-semantics live gate rejects promotion narrowly

- Execution: clean commit `58e8c69` completed all nine frozen cases with nine successful physical
  calls and no transport, schema or compiler failure. Raw v1 scoring passed SP01, SP03, SP05, SP06
  and SP08 and failed SP02, SP04, SP07 and SP09, so the 100-signal canary did not start.
- Real failures: SP02 created a separate episodic Sales-assessment belief instead of revising the
  existing compact execution-status issue; SP09 treated Maya's material performance-review comment
  as no-change solely because it did not govern global status. Both violate the intended
  read-broadly/write-narrowly plurality boundary.
- Evaluator failures: SP04 preserved all three contradictory attributed reports but omitted the
  literal word `unresolved`; SP07 preserved Jira's tracked value and Sales's attributed report but
  omitted the literal word `perspective`. Their current meaning, ownership, basis, attribution and
  topology were correct.
- Smallest correction: preserve the raw receipt and scorer v1. Scorer v2 removes only those two
  observed non-material required words. Prompt guidance now says a material attributed report about
  the same status/health/readiness issue revises the existing compact issue belief even when it does
  not govern the global value; non-governing alone is not no-change. No contract, compiler, State,
  Retrieval or persistence change was made.
- Proof and stop: the preserved receipt itself proves scorer v2 accepts SP04/SP07 and continues to
  reject SP02/SP09. Focused prompt/scorer/runner tests and refreshed current-byte zero-provider
  receipts pass. The second nine-call live gate must pass before the 100-signal canary; another
  full-suite run is not required because the shared contract is unchanged and the preceding
  899-test gate already covers the final executable contracts.

## 2026-08-25 — Corrected plurality gate passes by narrow adjudication

- Execution: clean commit `16d01b7` completed the same nine cases in nine successful calls. SP01
  through SP08 passed scorer v2. SP02 now correctly revised the existing status belief with Sales's
  attributed blocked assessment, proving the prompt clarification changed the real failure.
- SP09: the model revised the existing belief to “Atlas's Jira-tracked execution status is in
  review; Maya assesses that Atlas feels blocked.” It cited both Jira and Lattice Evidence and kept
  one continuous belief. The only mechanical miss was the required literal fragment `performance
  review`; the typed performance-review Evidence remained in basis, so source provenance and
  epistemic scope were not lost.
- Adjudication: `live-adjudication-v1.json` binds to the exact source receipt SHA-256 and accepts only
  that SP09 wording equivalence. It does not modify benchmark v1, scorer v1/v2 or future results.
  The bounded live semantic gate is therefore 9/9 by adjudication. The 100-signal width-10 canary may
  proceed, but production promotion, source-revision/repair cutover, E040/E100 and 500-signal rerun
  remain gated.

## 2026-08-25 — First signal-semantics scale canary isolates same-name State context loss

- Live result: the clean prompt-v7 run read 90 native records in nine durable width-10 batches,
  inserted 89 Evidence rows plus one duplicate, created 356 bindings and stopped before ordinal 91.
  Thirteen physical calls produced 12 successful responses and one recoverable transport timeout.
  PostgreSQL contains 71 State effects, 72 immutable entry versions, one support edge, 30 lineages
  and zero Proposition or Memory writes. The read-only churn report finds zero high-churn lineages
  and zero qualifying status oscillations.
- Stop: three batches needed semantic repair; the final two were consecutive, so the existing
  quality gate stopped the run. All five rejected operations were otherwise valid Project belief
  revisions. The model preserved exact prior people such as `Sam Nguyen 105`, while the current
  batch happened to expose a different `Sam Nguyen 068` sharing alias `Sam Nguyen`. The frozen State
  text exposed the old name but not its Object identity. Exact grounding therefore matched the
  shorter alias to the wrong current Person and admission correctly rejected that Person as absent
  from the revision basis.
- Smallest repair: add a bounded identity catalog to the existing frozen State snapshot containing
  only Objects explicitly named by visible active entries. Reuse the existing Object rows, aliases,
  opaque run handles, model `resolved_objects` context and `IssuedObject` admission contract. Prompt
  v8 carries that catalog into model and admission context. Do not hydrate old Evidence, broaden
  Retrieval, weaken Person authority, change State writes, add a schema or add another model call.
- Proof: a PostgreSQL two-batch regression recreates the exact collision with `Sam Nguyen 105` in
  prior Atlas State and `Sam Nguyen 068` on unrelated current Beta Evidence. The revision completes
  in one response with zero repair and retains both exact identities. The focused State/runtime/
  admission gates pass; refreshed shadow-Learning v26, Learning-runtime v19 and Learning-E2E v21
  preflights all pass with zero physical calls; Ruff, strict mypy over 121 source files and the
  complete repository suite pass.
- Lifecycle: add only the frozen State identity view and regression. Modify State snapshot loading,
  model/admission projection, prompt version and current-byte preflight selectors. Supersede the
  incomplete State-text-without-identity context. Preserve every schema, migration, admission rule,
  Evidence row, State lineage, failed live response, dump, export and old preflight. Retire/delete
  nothing. Never resume the stopped database because repair prose already removed attribution;
  qualify prompt v8 from a fresh database.

## 2026-08-25 — Fresh scale canary proves identity repair and isolates bounded synthesis loss

- Live result: fresh database `fyralis_companyyear_1236133beee7` processed ordinals 1-100 in ten
  width-10 batches. It inserted 99 unique Evidence rows plus one duplicate, completed ten
  assimilation calls and one normal source-revision reconciliation, and used 11 physical calls
  with zero failures or semantic repairs. PostgreSQL retained 85 State effects, 93 immutable entry
  versions, one support edge and 38 lineages; the churn report found zero high-churn lineages and
  no Proposition or Memory write occurred. `completed: false` means only that the bounded run left
  the larger corpus at ordinal 101.
- Identity proof: batches 71-80 and 81-90, which both needed Person-identity repair in v1, completed
  directly in v2. Carrying exact identities already named by visible State therefore fixes the
  observed same-alias admission defect live without weakening Person authority.
- Remaining semantic defects: one Project assessment copied six attributed reports into exactly
  1,000 characters and ended mid-word instead of synthesizing them. One Snowflake source-revision
  reconciliation correctly grouped conflicting status perspectives but silently dropped Avery
  Park 275's material partial-draft and potentially-newer-policy warning even though the revision
  did not retract it. The advisory scorer recorded one unqualified-perspective, one unresolved-
  multi-status and one active-dimension-loss observation.
- Smallest correction: prompt v9 preserves semantic distinctions rather than an ever-growing actor
  roster, requires a complete statement well below the field limit, and forbids silent removal of
  stale/partial/provisional/tentative/uncertain/failing/unresolved qualifiers unless new Evidence
  explicitly resolves them. Exact receipts remain in Evidence basis. No schema, compiler,
  persistence, retrieval, verifier, admission rule or model-call topology changes.
- Proof boundary: the focused provider prompt gate, Ruff, strict mypy and refreshed zero-call
  shadow-Learning v27, Learning-runtime v20 and Learning-E2E v22 preflights pass. The complete suite
  from the immediately preceding shared-contract change remains valid because this change touches
  only provider instructions, selector constants, their direct test and versioned proof receipts.
  A single fresh prompt-v9 100-signal run remains the semantic gate.
- Lifecycle: add the immutable v2 run and v9 preflights. Modify only prompt text, its selector,
  preflight selectors and direct test. Supersede unbounded reporter enumeration and lossy qualifier
  omission. Preserve every database, receipt, Evidence row, State version and prior prompt. Retire
  or delete no runtime component.

## 2026-08-25 — Third scale canary fixes truncation and exposes the older source-revision path

- Live result: prompt v9 again completed ordinals 1-100 in ten width-10 assimilation batches plus
  one source revision. All 11 calls succeeded with zero repair, failure, ambiguous binding,
  unresolved binding or Search. PostgreSQL retained 67 State effects, 72 immutable versions, two
  support edges and 34 lineages; zero high-churn lineage or legacy write occurred.
- Normal semantic improvement: the maximum active statement fell from 1,000 to 679 characters;
  none reached 900. Project 28ABA7 retained its partial-draft/potentially-newer-policy warning,
  tentative owners and unresolved follow-up in a complete compact belief. The observed prompt-v8
  roster truncation was fixed.
- Source-revision failure: before call 11, Project 9CDDC4 retained three unresolved source-local
  assessments. Its Snowflake revision replaced the whole active belief with only Elena Torres
  076's complete report even though the revision did not retract the other reports. The advisory
  scorer recorded active-dimension loss and unresolved multi-status for that final batch.
- Root cause: the selection predicate admitted only `RunMode.ASSIMILATE`. Source revisions use
  `RunMode.RECONCILE`, so call 11 used the older State-operation prompt and never saw the v9
  compactness/qualifier instruction. Counting all 11 calls as successful obscured that semantic
  split.
- Smallest cutover: selector v10 admits both normal State-only `ASSIMILATE` and `RECONCILE` turns to
  the existing belief request and compiler. Reconciliation already exposes new and predecessor
  Evidence, current Object beliefs, signal definitions and exact trigger accounting. No schema,
  migration, retrieval change, admission relaxation, model call or new abstraction was added.
  Protocol correction and semantic repair deliberately remain fallback operation-repair turns.
- Proof: assimilation and source-revision projection/selection tests pass, including predecessor
  visibility and no fallback call. The frozen expanded-recall prompt remains below 20,000
  characters. Focused provider/compiler/PostgreSQL gates, five final current-byte zero-call
  preflights, Ruff, strict mypy over 121 source files and the complete repository suite pass.
- Lifecycle: add the immutable v3 negative receipt and v10 preflights. Modify only the existing
  selector predicate, prompt selector, compact instruction wording, direct tests and preflight
  selectors. Supersede the selected source-revision fallback. Preserve every prior prompt, receipt,
  database, Evidence row and State version. Retire/delete no runtime component.

## 2026-08-25 — Fourth scale canary isolates basis-resolvable shared Person aliases

- Live result: the clean prompt-v10 run persisted 20 Evidence rows and 80 bindings in two width-10
  batches, then stopped before ordinal 21 after both batches required semantic repair. Four calls
  persisted 14 State effects, 17 immutable versions and 16 lineages. There was zero high churn,
  failed batch, Proposition write or Memory write.
- Exact failures: the model wrote `Elena Okafor` for issued `Elena Okafor 256` and `Omar Okafor`
  for issued `Omar Okafor 154`. Several issued People shared each short alias, so global grounding
  correctly returned `ambiguous_object`. In each mutation, however, its cited Evidence bound the
  target Project and exactly one of the matching People; the other alias candidates were unrelated.
- Smallest correction: inside existing State-entry admission, intersect an ambiguous exact-alias
  candidate set with the cited basis Evidence's bound Object IDs and predecessor-authorized IDs for
  EXTEND. Accept only when exactly one candidate remains. Preserve rejection when zero or multiple
  candidates remain. Memory grounding remains globally strict. Add no fuzzy match, prompt rule,
  model call, resolver, schema, migration or authority source.
- Proof: an adversarial test issues two People with alias `Elena Okafor`; basis bound to one admits
  that exact Object, while basis bound to both still rejects. The original global ambiguous-Memory
  test still rejects. Focused admission/runtime/reconciliation gates, five current-byte zero-call
  preflights, Ruff, strict mypy over 121 source files and the complete repository suite pass.
- Lifecycle: add the immutable stopped-v4 bundle and v29/v22/v24 preflights. Modify only State
  language admission and its direct test plus receipt selectors. Supersede global ambiguity when an
  exact immutable basis uniquely disambiguates the mutation. Preserve the resolver, bindings,
  schemas, prompts, all prior receipts/databases and every rejected response. Retire/delete nothing.

## 2026-08-25 — Final 100-signal canary completes and further repair is paused

- Live result: database `fyralis_companyyear_0a2eaa6f1d8c` processed ordinals 1-100 in ten
  width-10 batches plus one source revision. It inserted 99 unique Evidence rows and recognized one
  duplicate. Twelve semantic runs completed in 13 physical calls; one transport timeout retried
  durably. There was no quality stop, assimilation/reconciliation failure, ambiguous/unresolved
  binding, Search or legacy Memory/Proposition write. `completed: false` means the bounded slice
  intentionally stopped at ordinal 101 of the 52,047-signal corpus.
- State result: PostgreSQL retained 75 State effects, 84 immutable entry versions, eight support
  edges and 42 active lineages. The churn analyzer found zero high-churn lineages. Active prose
  remained bounded: 42 entries, 473 characters maximum and 193.33 characters on average, with none
  at or above 900 characters.
- Source-revision review: Snowflake r1 already reported Project 9CDDC4 complete and identified its
  operational metric as provisional. The r2 trigger repeated the status and revised only that
  provisional metric, which had never become State. Its prompt-v10 `no_change` therefore preserved
  the existing independent Avery partial-draft/stale-policy warning instead of repeating the v3
  perspective-collapse defect.
- Remaining semantic defect: in batch 21-30, the first response correctly retained Maya Diaz's
  tentative-owner/unresolved-follow-up qualifier while adding a corporate-newsroom blocked report,
  but chose replacement. Admission correctly rejected the predecessor-only Person. Generic repair
  then deleted the qualifier rather than switching to extension. The advisory scorer recorded one
  semantic repair, one active-dimension-loss and one unresolved-multi-status observation.
- Provider-free diagnostic: prompt v11 adds only the precise
  `object_state_revision_requires_extend` admission error and repair guidance to preserve the
  statement and choose extension. It does not auto-rewrite the operation or weaken Person
  authority. Focused tests, five refreshed zero-call preflights, Ruff, strict mypy and the complete
  repository suite pass. No live call has exercised v11.
- Stop and lifecycle: by explicit user direction, make no further repair or live-model run after
  this suite. Add the immutable v5 bundle and v11 preflights; modify admission diagnostic, repair
  guidance, prompt/preflight selectors and direct tests. Preserve all earlier databases, receipts,
  prompts, Evidence and State history. Retire or delete nothing. Defer promotion, E040/E100 and the
  fallback/cutover cleanup under TODO-20260825-052.

## 2026-08-25 — B58C12 repair authority is constrained before live repetition

- The user resumed the exact disposition-repair work but did not authorize broader architecture
  changes. Prompt v12 keeps the existing semantic repair turn and trusted State admission.
- When every scoped issue is `object_state_revision_requires_extend`, runtime recombination now
  accepts only the original `update_object_state` call with exactly one rejected revision changed
  from `replace` to `extend`. Statement text, Evidence handles, Object target, all other operations
  and accepted siblings remain frozen. A single `no_change` is permitted only when it cannot erase
  a frozen sibling; any broader rewrite terminates without a write.
- PostgreSQL regressions pass for exact extension, attempted qualifier deletion and explicit
  rejection. The exact frozen B58C12 repair request passes 10/10 provider-free. Five fresh zero-call
  Learning preflights pass with prompt v12, as do Ruff, strict mypy, the affected runtime/prompt/
  admission tests and the complete 907-test repository suite.
- Lifecycle: add the bounded repair assay and versioned provider-free receipts; modify repair
  recombination, prompt guidance/version, selectors and direct tests. Supersede free-form repair
  authority only for this exact diagnostic. Preserve State schemas, compiler, retrieval, source
  catalog, access rules, every prior database/receipt and all other repair behavior. Delete nothing.
  The committed high-reasoning live assay then passed 10/10 exact responses with no transport,
  schema or semantic mismatch. A fresh 100-signal run is now permitted; E040/E100, promotion and
  cutover cleanup remain gated.

## 2026-08-25 — Live v6 repetition is frozen after final-batch recovery

- The fresh execution began as a 100-signal, width-10 repetition on committed prompt v12 bytes. Its
  first invocation reached ordinal 100 with one transport-timeout batch left retryable. Reusing
  `--max-records 100` on the retained execution applied another per-invocation allowance and
  advanced ingestion to ordinal 150 before the operator stop. No ordinal after 150 was ingested.
- The operator interruption left the final routed batch `provider_call_indeterminate` without a
  State write. A bounded empty-stream drain advanced the deterministic lease and retried only that
  already-ingested batch. It completed on attempt 2 with one recorded call and seven State effects.
- Final PostgreSQL accounting is 150 native appends, 148 unique Evidence rows, two duplicates, 591
  resolved bindings, 15 assimilation batches, 19 recorded external calls, 109 State effects, 115
  immutable versions and eight support edges. State ends with 39 active entries across 32 Projects,
  zero high-churn lineages and zero legacy Memory/Proposition rows.
- Fourteen batches completed. The Evidence-sequence 129-138 batch exhausted two attempts after
  `object_state_changed` and persisted no State. The final receipt is therefore intentionally
  `completed=false`, `system_quality_claim=false`; the clean cursor does not imply complete semantic
  coverage.
- Lifecycle: add the immutable v6 r1 database dump, portable tenant export, events, model-call log,
  three versioned receipts, failure receipt and closeout. Modify only current-position/plan/TODO/
  learning documentation. Source, tests, schema, prompt and runtime bytes remain the already-tested
  commit. Preserve all intermediate evidence. The user paused further repetition, repair,
  E040/E100, cutover and promotion for later.

## 2026-08-25 — Failed v6 batch is traced to one saturated support closure

- Read-only inspection of the retained database and attempt responses found one deterministic
  conflict. Project 28ABA7's active entry already had the maximum eight Evidence items in its fused
  support closure. The model selected EXTEND for a ninth GitHub pull-request report. The other nine
  proposed revisions would have remained at support sizes two through seven.
- Transactional State persistence correctly rejected the nine-item closure and rolled back all ten
  Object effects atomically. Runtime mapped the specific store conflict to generic
  `object_state_changed`; the second batch attempt regenerated the saturated EXTEND and exhausted.
- The trigger Evidence is intact: all ten records have append receipts, resolved bindings and
  Object postings and remain available to raw retrieval. None appears in a State-version basis or
  support edge, so current State has a real ten-record semantic coverage gap.
- The Project 28ABA7 trigger repeated an already represented in-review perspective. Existing prompt
  semantics and operations already support the intended bounded outcomes: SUPPORT for useful
  independent corroboration or NO_CHANGE for low-value repetition. No new State primitive or
  larger cap is justified.
- Lifecycle: add an investigative report and update the deferred handoff only. Change no source,
  prompt, test, schema, migration, database or receipt. The smallest future proof is a provider-free
  saturated-entry replay with a precise pre-persistence diagnostic and call-local repair; user
  authorization is still required before implementing or making another live call.

## 2026-08-26 — Saturated State extension is repaired before atomic persistence

- Root fix: active State-entry context now carries the exact establishing-support count without
  hydrating or exposing its raw Evidence. Belief reconciliation emits a compact
  `support_capacity=full` marker only at eight, so ordinary prompts do not grow. Prompt identity is
  `semantic-object-state-only-v13`; protocol and output schemas are otherwise unchanged.
- Trusted boundary: after existing State admission compiles a call but before PostgreSQL persistence,
  runtime compares each EXTEND mutation with its frozen predecessor support closure. A ninth unique
  Evidence item produces `object_state_extension_support_limit[<belief>]` instead of the generic
  retryable `object_state_changed`. Existing local repair freezes accepted siblings and may return
  SUPPORT for unchanged meaning or a normally admitted complete replacement. The transactional
  eight-Evidence check remains as the final race/drift guard.
- Exact failure-shape replay: a PostgreSQL regression establishes one belief from eight Evidence items, submits a
  ten-Object batch containing one impossible EXTEND plus nine valid sibling adds, and repairs only
  the saturated call to SUPPORT. The result commits nine State updates and one support edge; the
  saturated belief keeps State version 1 and unchanged compact prose. Its repair scope contains one
  invalid call and nine frozen siblings.
- Prompt-budget correction: the first global guidance draft pushed the frozen expanded-recall prompt
  to 20,601 characters. It was rejected. Capacity guidance is now conditional and context-local;
  the unchanged `<20,000` gate passes. The intermediate v32/v25/v27/v11/v7 provider-free receipts
  remain preserved as passing proof of the earlier bytes but are not current-byte live gates.
- Current proof: 26 reconciliation/provider/prompt tests, four focused State support/repair tests,
  21 dependent preflight-validator tests, Ruff, strict mypy on the five touched source modules, the
  public contract snapshot, and all 909 repository tests pass. Current zero-call receipts are
  shadow-Learning v33 (three lanes), Learning-runtime v26, Learning-E2E v28, normal State v12 and
  world-model v8; every physical model-call count is zero and world-model infrastructure passes.
- Lifecycle: add the support-count projection, precise diagnostic, exact PostgreSQL regression,
  public-contract update and versioned provider-free receipts. Modify only the existing State
  projection, belief-reconciliation payload, trusted pre-persistence admission path, prompt selector,
  tests and proof selectors. Supersede late generic overflow retry for known saturation. Preserve the
  store limit, atomic writes, SUPPORT/NO_CHANGE/REPLACE operations, every schema/migration, the v6 r1
  database and all prior receipts. Delete or migrate nothing. Live qualification, cutover, E040/E100
  and production remain deferred under TODO-20260825-052.

## 2026-08-26 — Prompt v13 passes the bounded live gate without repair

- Execution: the fresh `companyyear-belief-reconciliation-live-100x10-signal-types-v7` run used
  committed `adf8ea8`, prompt `semantic-object-state-only-v13`, `gpt-5.6-sol` at medium reasoning, a
  new retained PostgreSQL database, batch width ten and an exact 100-record cap. It stopped normally
  at `next_ordinal=101`; `completed=false` means the 52,047-record corpus remains beyond the cap, not
  that the bounded execution failed.
- Operational result: all ten assimilation batches completed. The run read 100 native records,
  inserted 99 unique Evidence rows plus one duplicate and resolved 396 bindings. Eleven of twelve
  physical calls succeeded. One call timed out at the declared 240-second limit; the batch remained
  retryable and completed on attempt two. There were no assimilation/reconciliation failures,
  semantic repairs, quality stop, partial State write or Search call. The source revision returned
  defensible no-change because it corrected an operational count that State had not promoted.
- State result: PostgreSQL retained 65 effects, 74 immutable entry versions, three support edges and
  39 active entries across 29 Projects. No Project had more than two entries; the longest statement
  was 595 characters. Churn analysis found zero high-churn lineage and zero status oscillation.
  Exact-dimension collisions, unresolved multi-status effects, noise copies, Propositions and Memory
  commits were all zero.
- Semantic adjudication: the raw advisory observer preserved four `unqualified_perspective` flags.
  Exact inspection rejects all four without editing the raw receipt. Two statements say the company
  publicly stated a status and are grounded in Corporate Newsroom Evidence; two say the company
  publicly stated/described a status and are grounded in Atlassian Statuspage Evidence. The lexical
  observer requires a literal source label or named person and does not recognize equivalent
  company-public attribution. Human commentary elsewhere remains actor- or source-attributed.
- Lifecycle and boundary: add only the immutable v7 run bundle, closeout and separate adjudication;
  update plan/current-position/TODO/decision records. Modify no source, prompt, schema, migration,
  test, database or prior receipt. No repair was made. This bounded gate permits the user-authorized
  fresh 500-signal width-20 evaluation. Cutover, E040/E100, deployment and production remain gated.

## 2026-08-26 — Prompt v13 reaches 500 signals but fails width-20 semantic promotion

- Execution: `companyyear-belief-reconciliation-live-500x20-signal-types-v2` ran from committed
  `43c807a` with prompt v13, `gpt-5.6-sol` at medium reasoning, a new PostgreSQL database, width 20
  and an exact 500-native-record cap. It reached `next_ordinal=501`; the raw `completed=false` means
  the 52,047-signal corpus continues beyond the cap. The wall interval was 56 minutes 22 seconds.
- Durable mechanics: all 500 append receipts persisted as 493 unique Evidence rows plus seven
  duplicates. All 1,960 bindings resolved with zero ambiguity. Thirty-nine of 42 physical calls
  succeeded; three timed out. The retained database, portable state and PostgreSQL dump completed.
  Failed semantic batches wrote no partial State, while their Evidence and Object postings remained.
- Batch result: 17/25 assimilation batches completed, including two no-change batches. Eight ended
  without State writes. Evidence sequences 218-237, 277-316, 356-375 and 474-493 exhausted repair;
  sequences 257-276, 396-414 and 415-434 changed the frozen Object-call count during repair. Later
  successes after earlier failures prove that the runtime was not globally wedged; accumulated State
  shape and the affected batch semantics triggered the failures.
- Root cause: v13 correctly detected impossible State extension and protected atomic persistence,
  but live repair at width 20 was not repeatable. Normal responses proposed revisions/extensions
  that violated the bounded establishing-support contract. The repair turn then had to change only
  the affected Object call while preserving every sibling, and frequently exhausted or changed call
  cardinality. The provider-free assay established one exact frozen repair shape, not this broader
  live distribution.
- Semantic result: the old cross-source global-truth failure did not recur. Surviving Project
  beliefs explicitly name actors/sources and deny that source-scoped reports establish a governing
  status. State remained cardinally compact at 52 current entries across 33 Objects, maximum two per
  Object, with zero high-churn lineages. Some beliefs nevertheless grew into chronological
  perspective rosters up to 990 characters, which is safe attribution but weak compression.
- Questions: both State-backed question calls completed with one real Evidence citation and no
  Search. The ordinal-400 answer passed its semantic slot; the ordinal-200 answer did not. Neither
  checkpoint's current State matched the frozen expected fact, so both checkpoint gates failed.
- Lifecycle: add the immutable run bundle, closeout and separate structured failure analysis.
  Modify no source, prompt, schema, migration, evaluator, test or earlier receipt. No post-run repair
  or rerun was made. TODO-20260825-052 returns to deferred; cutover, E040/E100, deployment and
  production remain blocked.

## 2026-08-26 — State capacity and semantic fixed point pass provider-free width-20 proof

- Implementation: migration 015 widens a State entry to 1,980 characters and its operation Evidence
  to sixteen. Shared trusted constants widen the complete active State of one Object to 8,000
  characters across admission, persistence projection, question selection and historical readers.
  The selected belief reconciler, generic State repair schema, Learning output and churn reader use
  the same boundaries. The global CompanyYear default remains ten; qualification keeps an explicit
  batch width of twenty.
- Semantic repair: prompt v14 states that Evidence novelty is not State novelty. A new reporter,
  Source, timestamp or wording is not a revision by itself. Already represented meaning is
  NO_CHANGE, materially useful independent confirmation is SUPPORT with byte-identical prose, and
  REVISE requires changed current company meaning. The prior instruction that automatically invited
  another attributed perspective into the belief was removed.
- Executable proof: exact 1,980/1,981, 16/17 and 8,000/8,001 contract boundaries pass. Migration 015
  applies and replays. A State-backed question reads all sixteen establishing Evidence items. The
  exact 20-call PostgreSQL regression starts from a sixteen-Evidence belief, receives a redundant
  seventeenth report, repairs only that call to SUPPORT and commits nineteen frozen sibling updates
  atomically without revising the saturated statement.
- Evaluation: frozen plurality v1 remains byte-identical. Versioned plurality v2 adds ten cases for
  same-lineage repetition, useful independent support, reporter novelty, governing changes,
  source-local scope and the fifteen/sixteen/seventeen boundary; its contract-perfect provider-free
  receipt passes 10/10. The public contract snapshot was regenerated after review. Shadow Learning
  v35, connected/analogous v34, Learning runtime v27 and Learning E2E v29 each pass with zero
  physical model calls. Ruff, strict per-module mypy and all four complete repository test
  partitions pass.
- Lifecycle: old migrations, databases, v1 benchmarks and receipts remain. No compatibility writer,
  feature flag, new belief primitive, verifier, Search change, broad basis recall or partial batch
  commit was added. Live root-case repetition and fresh 100-then-500 signal width-20 gates remain
  under TODO-20260825-052; this provider-free result does not claim live repeatability or production.

## 2026-08-26 — Prompt v14 live root gate rejects scale advancement

- Execution: committed clean bytes at `b9043c1` ran frozen `signal-semantics-plurality-v2` twice
  with `gpt-5.6-sol` at high reasoning and an exact twenty-call limit. All twenty physical calls
  succeeded without timeout, transport or schema failure. Rendered prompts averaged 11,693
  characters and peaked at 12,076, well below the unchanged 100,000-character circuit breaker.
- Result: 15/20 exact responses passed. SP01, SP02 and SP05-SP08 plus SP10 passed 2/2. SP03 passed
  1/2: one repetition correctly returned NO_CHANGE, while one treated a second team's equivalent
  attributed statement as SUPPORT. SP04 and SP09 passed 0/2 because the model consistently created
  a separate episodic Security-blocker belief instead of revising the existing Jira execution-status
  belief to retain both meanings.
- Interpretation: the SP04/SP09 outputs kept the correct Object, source scope and material Security
  blocker; they did not overwrite or lose the Jira status. Their partition is defensible in general,
  but it does not prove this gate's conservative fixed-point contract or SP09's sixteen-item
  extension boundary. The frozen raw result remains failed; no post-hoc adjudication changed it.
- Stop and evidence: the required root gate failed, so no 100-signal or 500-signal width-20 run was
  started and no repair or rerun was made. The external immutable receipt is
  `/Users/rachinkalakheti/Documents/ChatGPT/fyralis-live-receipts/signal-semantics-plurality-v2/runs/20260826T201845796168Z/receipt.json`
  with SHA-256 `3a3d75d78abaa0b567905d2ef2256379276bc2a79a30bcbfc8158136fce5bd0c`.

## 2026-08-26 — Prompt v15 removes the blocker/status instruction conflict

- Root correction: the selected reconciliation prompt explicitly told the model that a blocker and
  general execution status change independently and should remain two beliefs. That directly caused
  all four SP04/SP09 failures. Prompt v15 replaces this with one operational-question test: a
  Project's workflow phase and every active condition controlling whether it can progress belong to
  its execution-status belief. Independent obligations or relationships remain separate.
- Fixed point: another team's casual repetition of an attributed position is now explicitly
  NO_CHANGE unless materially stronger authority improves confidence or answerability. The shared
  State prompt and selected reconciler use the same rule; no schema, storage, limit, Retrieval,
  State topology, benchmark or production selector changed.
- Proof: direct prompt/provider/runtime tests pass; frozen plurality v2 remains unchanged and its
  contract-perfect full and selected controls pass. The complete repository suite passes in four
  partitions. Shadow Learning v36, connected/analogous v35, Learning runtime v28 and Learning E2E
  v30 pass with zero physical calls. The selected evaluation runner defaults to the full benchmark
  but can now repeat only named root cases.
- Gate: after committing clean bytes, run SP03, SP04 and SP09 ten times each at high reasoning. All
  thirty exact responses must pass before a fresh 100-signal width-20 canary. No live call has yet
  exercised prompt v15.

## 2026-08-26 — Prompt v15 passes roots and 100 signals; 500 stops in repair-drift diagnostics

- Live roots: clean commit `d7ce5b3` ran SP03, SP04 and SP09 ten times each with `gpt-5.6-sol` at
  high reasoning. All thirty calls and all thirty exact semantic outcomes passed. The prompt-v14
  NO_CHANGE/SUPPORT variance and blocker/status split did not recur.
- Width-20 canary: a fresh medium-reasoning 100-signal database reached exact cursor 101 in five
  atomic batches. It retained 99 unique Evidence plus one duplicate, resolved 396 bindings with no
  ambiguity, wrote 66 State effects, and kept 30 active entries across 30 Projects. Maximum active
  statement length was 449 characters, maximum lineage depth four, and maximum establishing basis
  three. Churn, oscillation, duplicate dimensions, noise copies and quality stops were zero. One
  protocol-invalid call retried safely and one pronoun repair preserved topology.
- First 500 attempt: a separate fresh database again reached cursor 101. Five batches and all 100
  Evidence committed, but the post-batch quality observer crashed before continuing. The retained
  failure is not a model or persistence failure: repair-drift analysis paired assimilation attempt
  1 with an unrelated source-reconciliation NO_CHANGE attempt because it ignored semantic-run ID,
  producing an impossible mixed terminal/effect response during diagnostic reconstruction.
- Correction: repair-drift analysis now groups attempts by existing `semantic_run_id`. A regression
  freezes the interleaved failure shape, and exact read-only replay of the retained event log returns
  all five ranges, one semantic repair and zero topology drift. Focused corpus tests, Ruff, strict
  mypy and refreshed zero-call Learning preflights pass. The failed database/export/dump remain
  frozen; the next live step is a fresh 500-signal width-20 run on a new database.

## 2026-08-26 — Fresh prompt-v15 500-signal run completes but rejects semantic promotion

- Execution: committed clean bytes at `bd1f1c4` ran 500 signals at exact width 20 against fresh
  database `fyralis_companyyear_f00de6bb49fa`. The run reached `next_ordinal=501` in 49 minutes with
  no quality stop. It preserved 500 appends, 493 unique Evidence items, seven duplicates, 1,960
  Object bindings with zero ambiguity or unresolved binding, a portable export and PostgreSQL dump.
- Model operation: `gpt-5.6-sol` at medium reasoning made 35 physical calls. Thirty-one succeeded;
  four timed out at the 240-second transport bound and all four batch attempts recovered on attempt
  two. Two separate batches containing 37 assimilation members ended in
  `semantic_repair_exhausted`: their first responses used unresolved `Its`/`its`; the repairs removed
  the pronoun but attempted trusted temporal regression. Atomic admission committed no partial
  State from either batch. The remaining 23 batches covered 451 assimilation members.
- State result: the prompt-v15 operational-question rule fixed belief partitioning. Thirty-three
  tracked Objects ended with exactly 33 active entries, zero exact dimension collision, zero status
  oscillation and no global latest-report truth. The completed paths wrote 190 entry versions: 33
  ADD and 157 REVISE, plus only one SUPPORT edge. Four lineages crossed the frozen cross-source
  revision threshold. Current State totaled 20,035 characters, averaged 607 and peaked at 951; its
  lineage establishing closure averaged 7.21 distinct Evidence items and peaked at ten, so the
  sixteen-item limit was not the cause.
- Semantic interpretation: active Project entries explicitly preserved Source scope and
  disagreement, but many became chronological perspective rosters. The prompt correctly said a
  new reporter is not State novelty, yet also allowed every materially distinct unresolved position
  to cause REVISE. The synthetic routine stream repeatedly supplied different source-local statuses,
  and the model treated those as unresolved positions rather than low-authority Evidence to bypass.
  This fixed duplicate dimensions while failing the stronger compact fixed point.
- Questions and Retrieval: both ordinal-200 and ordinal-400 State-aware checkpoint scorers passed
  the current fact, stale-meaning and cited-answer gates. Each answer cited one real Evidence item.
  The legacy Proposition scorer reports failure only because the State-only run intentionally wrote
  zero Propositions. No Search call was invoked; the visible State and its issued Evidence support
  were sufficient for both questions.
- Evidence: immutable external bundle
  `/Users/rachinkalakheti/Documents/ChatGPT/fyralis-live-receipts/companyyear-belief-reconciliation-live-500x20-prompt-v15-v2/`.
  Receipt SHA-256 is `c243188a76d8def111dc11b808af8c826691e8e0399fbcf5e6b1960858a61bb9`;
  analysis SHA-256 is `2beb0cdc566182def39f5feac2068658d71d15bfe0c2d7267c1eaee63f3aa638`;
  dump SHA-256 is `c3d31889f1ebfe2caac151d14db3fa184e6fbad0c7482b67a95ab6176be761b9`.
- Lifecycle: no source, prompt, schema, migration, evaluator or test changed after the run. The
  database, dump, exports, calls and failed batch receipts remain frozen. Per explicit user
  direction, no semantic repair or rerun follows. TODO-20260825-052 returns to deferred; cutover,
  E040/E100, deployment and production remain blocked.

## 2026-08-27 — Prompt-v16 semantic admission and local prose repair qualify provider-free

- Scope: resumed only the reviewed semantic-admission and repair-stability work. No State schema,
  migration, Retrieval/Search path, limit, memory primitive, provider topology or batch atomicity
  changed. All prompt-v15 databases, exports and receipts remain immutable.
- Benchmark: frozen `signal-semantics-plurality-v3` preserves SP01-SP10 byte-for-byte and adds
  SP11-SP18 for weak singleton/conflicting commentary, an already sufficient uncertainty envelope,
  weak label novelty, a formal blocker, authoritative workflow transition, useful independent
  support and a ten-report weak burst. Contract-perfect provider-free execution passes 18/18;
  receipt SHA-256 is `2557dc1a0afbfe1596f97723cc4207e9318ef6136658ef9cd4eef9e5a9858e1e`.
- Prompt: State-only prompt v16 adds an explicit ADMIT step after dimension routing. A position
  persists only when its Source governs the claimed meaning or it changes a concrete current
  decision, action, dependency, risk, commitment, obligation, exposure or operational
  interpretation. Different weak labels remain Evidence when the compact semantic envelope is
  already sufficient. The selected prompt applies the same rule before belief creation and names
  every Object canonically without pronouns.
- Repair: existing local repair still freezes accepted siblings. When all invalid State calls have
  only unresolved-reference diagnostics, recombination additionally freezes owner, operation
  topology, lifecycle, dimension, entry handles, support mode and Evidence handles. Only statement
  or closure-reason prose can change before normal trusted admission. A PostgreSQL width-20 test
  commits all twenty effects for a valid prose repair and atomically writes zero when the repair
  changes the dimension.
- Validation: the first complete suite exposed five expected stale preflight digests, one real
  selected-prompt budget regression (22,667 characters versus the frozen 22,000 limit), and one
  unrelated timeout-test startup race. The new wording was compacted without raising the limit;
  the timeout test passed on direct rerun. An attempted in-place connected-preflight refresh was
  refused by immutable receipt writing, so every changed digest was recorded under a new version.
  Versioned zero-call preflights now pass for Learning E2E v32, Learning runtime v30, analogous
  shadow v38, connected shadow v38 and base shadow v38. Ruff, strict mypy for changed source
  modules, focused prompt/provider/runtime/PostgreSQL gates and the final complete 921-test suite
  pass.
- Lifecycle: add v3 benchmark/scorer/receipts and the prose-repair regression; modify shared and
  selected prompts, local repair validation and preflight selectors; supersede prompt v15 with v16;
  retire nothing. Preserve every migration, schema, State limit, frozen benchmark and prior
  receipt. TODO-20260825-052 is resumed for the authorized clean-commit live root gate; 100/500
  scale, cutover, E040/E100, deployment and production remain gated.
- Live roots: committed-clean `8afe901` ran SP03, SP04, SP09 and SP11-SP18 ten times each with
  `gpt-5.6-sol` at high reasoning. All 110/110 calls passed with zero transport, schema or scoring
  failure. Receipt SHA-256 is `d87882f0df228db36ba647ee616ed847b02fa50bf72f5e7300efea4a659270cd`.
  This satisfies the root prerequisite and authorizes only a fresh 100-signal width-20 run; 500,
  cutover and production remain conditional.
- Scale 100: committed-clean `df92605` reached exact `next_ordinal=101` in five width-20 batches and
  six medium-reasoning calls. Accounting is exact: 100 appends, 99 inserted Evidence rows, one
  duplicate, 396 Object bindings, five assimilation workflows and one source-reconciliation scope.
  There were zero assimilation/reconciliation failures, semantic repairs, topology drift, Search,
  State effects, high-churn lineages or quality stop; rendered prompts peaked at 62,852 characters.
  All 98 routed non-duplicate records were explicitly `routine` and `operational_noise=true`, so
  zero State is the intended noise-bypass result. The positive live roots separately prove admitted
  blocker, governing transition and support behavior. Receipt SHA-256 is
  `b6fe95e462854505e3d5a83536d6fce99ceb442f181a8d612b3e5b335f91bbe9`; analysis SHA-256 is
  `a3d37eefe92dfc8094fe57c07b4fe00df73909dd8fee8e80f2110b2b56161296`. The database, dump and
  portable export remain retained. This clears only the fresh 500-signal width-20 gate.

## 2026-08-27 — Prompt-v16 500-signal mechanics pass but semantic admission rejects promotion

- Execution: committed-clean `3ab14f2` processed the exact 500-record cap in 25 width-20 batches
  against fresh database `fyralis_companyyear_24369b5b7c98`. It reached `next_ordinal=501` with 500
  append receipts, 493 Evidence rows, seven duplicates and 1,960 Object bindings. All 30
  medium-reasoning model calls succeeded. There were zero provider, assimilation, reconciliation,
  repair, topology-drift, question or binding failures and no quality stop.
- Mechanical result: State-only persistence wrote 16 entry versions/effects across 11 lineages,
  five revisions and one support edge. No Proposition or legacy Memory write occurred. There were
  zero high-churn lineages and zero measured oscillation. Both State-aware checkpoints and cited
  questions passed; the ordinal-400 question exercised one real Search. Its answer repeated the
  same Evidence handle twice, a minor citation-format defect without grounding or access failure.
- Semantic result: read-only inspection of the retained database rejects scale promotion. Nine of
  11 active entries have latest basis Evidence explicitly marked `operational_noise=true`, and the
  sole support edge also cites such noise. These entries correctly retain Corporate Newsroom,
  Statuspage, SEC, Slack or architecture-record attribution rather than asserting global truth, but
  weak labels such as complete, blocked, queued, watching and needs-follow-up still became durable
  `public execution status`. Only the architecture-migration proposal and the detailed integrated
  delivery plan are defensible durable State.
- Evaluator finding: the online observer did not stop and undercounted the error, peaking at one
  noise copy and two unqualified perspectives. Isolated 110/110 roots and the 100-signal all-noise
  prefix did not cover the mixed condition where valid State already exists and later routine
  cross-source reports arrive. Compactness improved dramatically from prompt v15, but precision did
  not meet the contract.
- Evidence and lifecycle: preserve the complete bundle under
  `artifacts/evaluation/companyyear-belief-reconciliation-live-500x20-prompt-v16-v1/`, including
  receipt SHA-256 `76b5c395abe3ef635546872db6e09ada8765a1f6e0f525545855ac6917e728e7`,
  analysis SHA-256 `7e371984e39cfbf1319db55f38729d6da5c62fffde3862678650dbe02691f95c`,
  dump SHA-256 `ae25256b2a7f8fcc4395a0777e506ad250d0e37d4f442b9af339bb6fa218611b`
  and portable export SHA-256
  `d10f6ce61452b73d687d558dd71b10114d9be31be80ec1b42545e1809635ddfa`.
  Per user direction, no repair or rerun follows. TODO-20260825-052 is deferred; cutover, E040/E100,
  deployment and production remain blocked.

## 2026-08-27 — Search/finalization provider phases implemented provider-free

- Diagnosis: a diagnostic call on unchanged v17/v15 behavior did not reproduce malformed output;
  it returned valid State saying the authoritative acceptance decision was absent. Inspection then
  found that the Search instructions were coupled to Investigation-tool availability, so CS07's
  Search-only capability never received them. The receipt remains immutable at
  `signal-semantics-plurality-v4/runs/20260827T211128091227Z/receipt.json`.
- Change: prompt v18/protocol v16 replace the flat provider envelope with one strict `response`
  branch: Search questions only or final decisions only. The parser maps both into the unchanged
  internal reconciliation output. Mixed phases are rejected, Search requires at least one question,
  and no silent fallback discards decisions. Search guidance is now independently capability-shaped.
- Runtime proof: the new consequential Search assay reuses the real `SemanticLoop`, PostgreSQL
  Retrieval, trusted admission, journal and State store. Its final provider-free run requested the
  missing Vendor Nova acceptance record, retrieved and projected that Evidence, then persisted the
  grounded Atlas belief in the same run with two turns, one Search and zero repair. Receipt SHA-256:
  `82e6c201c6a158764331d1cb1f7360be9d17fa94c48565b6d81e0b12eac1769a`.
- Validation: provider schema/parser negatives, Search compiler/replay, frozen v4 cases, prompt
  budget, five refreshed Learning preflights, Ruff and strict mypy pass. The complete repository
  suite passes 936/936. No runtime, database schema, State, Investigation, retrieval algorithm,
  verifier or second model was added. Live qualification remains next under TODO-20260825-052.

## 2026-08-27 — First live Search assay rejected by provider schema before reasoning

- Result: committed-clean `f004a52` attempted the actual two-turn Search assay, but the provider
  rejected the response schema before semantic reasoning. The API error named the exact location:
  `properties.response.anyOf.0.properties.kind` had `const` but no required `type`.
- Secondary assay defect: `SemanticLoop` correctly terminalized the provider failure, but the runner
  then indexed a nonexistent first response and failed before writing its receipt. The retained
  database journal records one failed provider attempt, zero Search and no semantic mutation.
- Repair: add `type: string` beside both Search and Finalize `kind.const` fields. Preserve provider
  errors and nullable response fields in the assay receipt. No prompt, runtime, State, Investigation,
  Retrieval, journal or persistence behavior changed.
- Evidence: the failed receipt and PostgreSQL dump are preserved under
  `consequential-search-live-v1/runs/live-20260827T214338Z/`; the failed-receipt SHA-256 is
  `3be5236aacfaae2491bdf6a7d1ee396155c839d03324f7c8a93fbb9054e7e13e`. The corrected provider-free
  Search loop passes, as do provider schema/parser, compiler/replay, five current preflight digests,
  Ruff, strict mypy and 21 focused post-fix tests. A clean live retry remains required.

## 2026-08-27 — Actual live Search-to-finalize loop passes by adjudication

- Execution: committed-clean `d1e773b` completed two live medium-reasoning turns. Turn one returned
  only the precise Vendor Nova acceptance Search question. The existing PostgreSQL Retrieval engine
  returned the authoritative acceptance-board Evidence and projected it into turn two. Turn two
  returned Finalize-only with the original trigger accounted as `NO_CHANGE`. There were exactly two
  semantic calls, one Search, zero repair, zero protocol correction and no provider/schema failure.
- Semantic adjudication: the raw evaluator incorrectly required a new active State belief. The
  authoritative record showed the prerequisite was already satisfied, there was no active belief
  to close, and the currentness contract excludes completed episodes. Sparse `NO_CHANGE` is therefore
  correct; adding a historical resolved episode would make State worse. The raw receipt remains
  failed and immutable; `live-adjudication-v1.json` records the accepted equivalent outcome.
- Boundary: this proves one actual live Search continuation, Retrieval result injection and valid
  finalization. It does not yet prove repeatability, the full ten-case semantic gate, 100/500-signal
  scale, cutover or production. The assay evaluator now accepts either grounded active State or an
  exactly accounted no-State settlement without changing prompt or runtime behavior.

## 2026-08-27 — Actual live Search continuation passes three accepted repetitions

- Repeatability: committed-clean `0e29d4e` ran two further fresh-database repetitions. Both returned
  Search-only first turns, retrieved the authoritative Vendor Nova acceptance record through the
  existing PostgreSQL engine, then returned Finalize-only grounded State. Together with the prior
  adjudicated sparse finalization, the focused root passes 3/3 accepted runs.
- Accounting: six total live model calls, three Searches, zero semantic repair, zero protocol
  correction and zero provider/schema failure. Every run retained its database and dump. The final
  two-run receipt SHA-256 is
  `d989c1aa76dce26f7fcd8b86791b2b162ff34c435d3bd4635b18f9a7d333da7a`.
- Boundary: this qualifies structural Search continuation and tolerates two correct current-memory
  representations: sparse settlement of an already-completed prerequisite or a compact grounded
  current acceptance belief. The ten-case live semantic regression gate, 100/500 signals, cutover
  and production remain unproved.

## 2026-08-27 — Fresh ten-case live gate passes 10/10 adjudicated

- Raw result: committed-clean `27d5517` completed all ten medium-reasoning calls with zero provider,
  schema or timeout failure. CS01, CS02, CS04-CS07 and CS09-CS10 pass exactly. Crucially, CS07 now
  emits the precise Search-only response required by the frozen benchmark.
- Adjudication: CS03 again preserves an explicitly unconfirmed capacity risk as scoped State while
  opening the required Investigation; CS08 again says `record corruption` rather than the scorer's
  exact `corrupts` fragment. Those are the same acceptable equivalents already frozen in live
  adjudication v1. The new immutable v2 adjudication therefore records 8/10 exact and 10/10 accepted.
- Evidence: raw receipt SHA-256
  `ac86d179e918a1635c1fd85fdc7c899968c9bd914a87e0b0d7a6825aded35a9f`.
  No prompt, evaluator expectation, runtime or architecture repair follows.
- Boundary: the focused Search root and full ten-case semantic gate now pass. This authorizes only a
  fresh 100-signal width-20 run; 500 signals, cutover, E040/E100, deployment and production remain
  conditional.

## 2026-08-27 — Consequential State and Investigation reconciliation implemented provider-free

- Scope: preserved the rejected prompt-v16 500-signal bundle and classified its 11 active entries
  without mutation: nine were Evidence-only, one was State-only and one warranted both State and an
  unresolved Investigation. The architecture stayed frozen; no new memory primitive, table,
  migration, verifier, second model or background process was introduced.
- Runtime: prompt v17/protocol v15 now admits four outcomes in one selected reconciliation contract:
  Evidence only, State only, Investigation only, or State plus Investigation. State-only CompanyYear
  reuses bounded Search and the existing Investigation store. Activated Investigations carry typed
  focus Objects, whose State joins the turn context; reusable Investigation resolution may settle
  into related State in the same atomic finalization. Protocol correction and semantic repair no
  longer fall back to the older direct-operation prompt.
- Proof: frozen plurality v4 retains the 18 v3 cases byte-for-byte and adds ten consequential cases.
  All 28 provider-free cases pass through the real request, response and compiler contracts. Focused
  provider, Search-projection, Investigation, State-only runtime and PostgreSQL tests pass, including
  Investigation-only opening followed by activation, State-backed resolution, restart/replay and
  zero Proposition writes. The provider-free receipt is retained under
  `artifacts/evaluation/signal-semantics-plurality-v4/`.
- Compatibility: refreshed five change-sensitive preflights under new immutable versions, updated
  the generated public contract snapshot and compacted duplicated prompt prose under the existing
  22,000-character bound. Ruff, strict mypy and the complete 929-test repository suite pass. One
  initial full run observed a transient extra PostgreSQL session in the lease-isolation test; that
  test passed immediately alone and the clean complete rerun passed.
- Boundary: live Search protocol qualification is blocked after two consecutive invalid CS07
  responses following the original timeout. A fresh 100-signal width-20 run must not start until a
  separately reviewed transport-contract diagnosis passes CS07 on committed clean bytes. Another
  500-signal run, cutover, E040/E100, deployment and production remain blocked.

## 2026-08-27 — Fresh prompt-v18 100-signal width-20 gate passes

- Execution: committed-clean `c6b1fb5` processed the deliberate 100-record cap against fresh
  database `fyralis_companyyear_500632901172` in five width-20 assimilation batches plus one
  reconciliation call. It reached exact `next_ordinal=101`; `completed=false` records that the
  bounded gate did not exhaust the 52,047-record corpus, not an interrupted or failed run.
- Accounting: 100 append receipts yielded 99 unique Evidence rows and one exact duplicate. Object
  binding created 396 decisions with zero ambiguous or unresolved bindings. All six live
  medium-reasoning calls returned valid finalizations; semantic failures, protocol corrections,
  repair calls, question errors and quality stops are all zero.
- Semantic result: the 98 routine records remained Evidence-only across all five batches. The one
  revision reconciliation also returned no current-memory write. PostgreSQL contains zero State
  entry versions/effects/support edges, zero Investigations, zero Searches and zero legacy
  Propositions/Memory commits. The no-write result is correct for this all-noise prefix and shows
  the new admission rule did not recreate the prior operational-noise copy problem.
- Evidence: the complete retained bundle is
  `artifacts/evaluation/companyyear-consequential-search-v18-100x20-v1/`. Receipt SHA-256 is
  `48f0aba02c8068ddab3750a2e859c907327f11e296b4c95a12bbacb82080c6ea`; analysis SHA-256 is
  `60b36c26f54284cee25e6e08e7ec934dc4e7c255341549b825db425c48ed245c`. The PostgreSQL dump and
  portable tenant export remain retained. This authorizes only the fresh 500-signal width-20 gate;
  cutover, E040/E100, deployment and production remain unproved.

## 2026-08-27 — Prompt-v18 500-signal mechanics pass but semantic promotion fails

- Execution: committed-clean `5c08b17` processed the deliberate 500-record cap against fresh
  database `fyralis_companyyear_9379cbdc258d` in 25 width-20 batches. It reached exact
  `next_ordinal=501`; 500 appends became 493 unique Evidence rows plus seven duplicates and 1,960
  resolved Object bindings. All 32 medium-reasoning calls succeeded with three Search responses,
  zero repair/failure, no quality stop and no high-churn lineage.
- Search and Investigation: both early questions used real PostgreSQL Retrieval and produced safe,
  cited answers. The long-plan batch used Search-only then Finalize-only, wrote one grounded Project
  plan and opened one material Vendor-readiness Investigation. Two later exact-focus activations
  supplied no acceptance result, so the Investigation correctly remained open.
- Blocking semantics: signal ordinal 181's frozen Architecture decision proposal was visible but
  accounted as `NO_CHANGE`. The same batch instead persisted an `operational_noise=true` Corporate
  newsroom Project status from ordinal 184. A later `operational_noise=true` Statuspage record at
  ordinal 417 revised that wrong lineage. The automated trace flags both writes as unqualified
  perspectives; both State checkpoints match zero of one required current facts. Question-time
  Retrieval found the missed proposal, but did not retroactively repair State.
- Final database: three immutable State versions in two lineages leave two active entries; one is
  the accepted long plan and one is the rejected public-status lineage. One Investigation is open;
  legacy Propositions and Memory commits remain zero. Sparse memory and zero churn therefore do not
  establish precision.
- Evidence and stop: the complete retained bundle is
  `artifacts/evaluation/companyyear-consequential-search-v18-500x20-v1/`. Receipt SHA-256 is
  `37f63f665b85300243aa5568beac6d6a8812c96bcfe5ed39c4cca9a211e926e0`; analysis SHA-256 is
  `1159f393c26cf9091a867af3bba38487ae72902050ae78fec8d6ca877df1dd61`; the read-only semantic
  report SHA-256 is `49782e77f9461ddeb5e06f06dbc050712e731279ed43513b5b2e08bc726fae63`.
  Per user direction, no repair or rerun follows. TODO-20260825-052 returns to deferred; cutover,
  E040/E100, deployment and production remain blocked.

## 2026-08-27 — Capability-dense live semantic lifecycle scale plan saved

- Scope: added `docs/plans/fyralis-v1-live-semantic-lifecycle-scale-qualification-plan.md` and
  registered TODO-20260827-053. The plan freezes a 5,000-signal, width-20 corpus with 100 repeated
  State lifecycle arcs, 100 Investigation arcs, mixed authoritative/noise batches, 80
  checkpoint questions, access/correction/late-arrival cases and actual Search/Retrieval.
- Execution design: reuse the existing CompanyYear executor, PostgreSQL runtime, State,
  Investigations, Search, questions, journal, exports and dumps. One unchanged live database stages
  through cursors 201, 1,001, 2,501 and 5,001 under a 600-call ceiling, with a deliberate restart at
  1,001. Ordinary semantic mistakes are measured through completion; access, database or replay
  failures stop immediately.
- Separate boundary: one already-implemented authorized connector may later run up to 500 real
  records in staging. If no connector or staging target exists, that lane remains explicitly
  blocked; the plan does not invent connector/deployment infrastructure or conflate synthetic scale
  with real-source proof.
- Lifecycle: no source, runtime, prompt, schema, migration, evaluator expectation or live artifact
  changed. No LLM call ran. TODO-20260825-052 remains deferred; TODO-20260827-053 requires
  provider-free implementation proof and a fresh explicit live-call cap before execution.

## 2026-08-27 — Mixed-context hypothesis falsified by exact live root assay

- Fixture and proof: committed revision `aef99ec` freezes the exact 18 unique Evidence items from
  CompanyYear batch 181–200, including Source Descriptors, signal types, times, quality flags and
  Object bindings. The contract-perfect control and 37 focused tests pass; Ruff, formatting,
  strict mypy and diff checks pass. No full repository suite was run because only an isolated
  evaluation surface changed.
- Live result: all 20 `gpt-5.6-sol` medium calls returned valid responses with exact source coverage.
  The architecture proposal failed 0/5 alone, the newsroom-status negative failed 0/5 alone, their
  pair failed 0/5 and the full batch passed 1/5. The model rejected the proposal alone every time
  and promoted the newsroom status alone every time.
- Decision: context competition is not the root cause, so the conditional reverse/partition stage
  did not run and no Object-neighborhood runtime split, prompt edit, schema, migration, persistence,
  retrieval or evaluator repair was made. The immutable receipt is retained under
  `artifacts/evaluation/state-admission-context-competition-v1/runs/live-20260827T233952Z/`.
- Boundary: the next justified work is a narrow semantic-contract calibration for durable proposed
  artifacts versus source-local status. Another 500- or 5,000-signal run, cutover, deployment and
  production remain blocked.

## 2026-08-28 — Prompt v19 fixes the admission roots; one safe Search deferral stops the wider gate

- Change: commit `fa555bb` advances only the State-only prompt from v18 to v19. It teaches the
  existing reconciler to distinguish a durable institutional event from the proposition embedded
  in its record, preserve proposal/draft/pending modality, and keep routine publications and
  comments at the Evidence boundary. It adds no authority enum, provider field, State type,
  Investigation type, runtime split, verifier, second model, schema or migration. Protocol v16,
  Search, Retrieval, compilation, persistence and selectors are unchanged.
- Frozen proof surface: signal-semantics plurality v5 preserves all v4 bytes and adds eleven cases
  for proposals, approvals, policies, signed and unsigned contracts, newsroom/Statuspage reports,
  Slack/Jira comments and an authoritative Jira workflow transition. The context-competition runner
  can now select exact conditions and suppress its conditional partition follow-up. Six actual
  prompt-sensitive provider-free preflights, 48 focused tests, the 11-case contract-perfect control,
  Ruff, formatting, strict mypy and diff checks pass with zero model calls. One pre-live fixture
  expectation was corrected and refrozen after it required one exact phrase rather than proposal
  modality; the failed provider-free receipt remains preserved. Before the v5 live neighbor calls,
  its CS11 fragment was loosened once more from an exact phrase to `proposed` and refrozen with a
  passing provider-free receipt. The live result later showed that even this inflection check was
  too literal; no post-result evaluator change was made.
- Root live result: the 15-call early gate passed proposal alone 5/5, newsroom alone 5/5 and their
  pair 5/5. The unchanged prompt requests then passed another 15 repetitions per condition. Across
  60/60 live calls, every proposal remained explicitly proposed rather than adopted, every
  newsroom-only call made no State write, no Investigation opened and the prompt digest for each
  condition was identical across both runs.
- Neighbor live result: the planned 22-call v5 gate returned 18 exact scorer passes. Both CS11
  responses correctly stored an Atlas-to-Aurora proposal as not yet adopted but failed the
  `proposal`/`proposed` lexical check. One CS21 response correctly stored `Atlas is blocked` and put
  governing workflow authority in its consequence rather than its statement. One of two CS19
  responses safely made no State or Investigation write and requested authoritative workflow and
  Security records instead of finalizing `NO_CHANGE`. The versioned read-only adjudication therefore
  records 21 accepted final decisions, one safe Search deferral and zero wrong State writes; it does
  not override the raw 18/22 result or claim a completed 22/22 gate.
- Stop and lifecycle: because the neighbor gate did not finish 22/22, the five-call natural full
  batch was not run and no semantic repair or rerun followed. Prompt v19 supersedes v18 only on the
  selected State-only path. All older prompts, frozen benchmarks, databases, failures and receipts
  remain immutable. The narrow remaining question is whether an Evidence-only admission assay
  should forbid safe Search or execute the existing two-turn Search continuation; until that is
  resolved and the natural batch passes, TODO-20260825-052 remains deferred.

## 2026-08-28 — Slack final accounting and the untouched natural mixed batch pass

- Exact continuation surface: commit `523ea0f` extends the already-existing real PostgreSQL Search
  assay with the exact weak Slack admission root plus a hidden authoritative Security Approval Board
  decision. No new harness, runtime path, retrieval strategy or semantic contract was added. The
  reference lane proves both the new Slack scenario and the preserved Vendor Nova scenario with two
  semantic turns, one actual Search, zero repair, grounded State, retained databases and dumps.
  Ruff, formatting and strict mypy pass; no full repository suite was run because this change only
  parameterizes an evaluation script and its two real provider-free runs prove both branches.
- Live Slack result: on clean commit `523ea0f`, the model did not request Search. It directly returned
  final `NO_CHANGE` for the Slack comment in one call, with no State or Investigation write, zero
  Search/repair/protocol correction and exact trigger accounting. The raw Search-required assay is
  intentionally failed and preserved. Its versioned read-only adjudication accepts the response as
  the benchmark's original Evidence-only outcome; the hidden authoritative Evidence correctly never
  entered the prompt because the model did not need it.
- Natural mixed-batch result: on clean commit `c642c56`, the exact original 18 unique Evidence items
  from CompanyYear batch 181–200 ran five times in their untouched order. All five calls passed the
  frozen scorer with complete coverage of all 13 Sources. Every response produced exactly one State
  belief from the architecture proposal, cited only the proposal Evidence as its basis, preserved
  proposal rather than adoption/execution, and accounted the newsroom Evidence as `NO_CHANGE`.
  There were zero Search questions, Investigation openings or semantic/execution failures. Request
  and prompt digests were identical across all five calls.
- Lifecycle and boundary: no prompt, evaluator, benchmark expectation, runtime, schema, migration,
  State, Investigation, Search, Retrieval or persistence change followed the live outputs. Prompt
  v19's bounded State-admission repair is now live-qualified. This clears—but does not execute or
  prove—a separately authorized fresh 500-signal gate. Cutover, E040/E100, the 5,000-signal lifecycle
  plan, deployment and production remain separate boundaries.

## 2026-08-28 — Prompt-v19 500-signal admission succeeds but Search finalization fails

- Execution: after a zero-call preflight rejected the omitted historical bootstrap override, the
  actual committed-clean run used the established 50,000-character bootstrap cap and processed all
  500 records in width-20 batches. Saved state reached `next_ordinal=501` with 500 append receipts,
  493 unique Evidence rows, seven exact duplicates, 1,960 resolved bindings, zero ambiguous or
  unresolved bindings, 30 external calls and no model/provider failure. Twenty-four batches are
  complete; the twenty-fifth remains running after its first Search turn.
- State result: prompt v19 fixed the exact prior scale defect. PostgreSQL contains only two active
  one-version lineages: the Product 8A6F7B architecture proposal and the Project BC87A6 draft
  integrated delivery plan. Both cite their exact durable source Evidence. Corporate newsroom and
  Statuspage records never entered State. There are zero revisions, support edges, oscillations or
  high-churn lineages. Both ordinal-200/400 questions answer the proposal correctly with its exact
  citation; the first uses real Search and the second answers directly from State.
- Investigation miss: the long-plan State preserves Vendor 3B4E36 readiness as an unresolved
  consequential dependency pending exact-production acceptance testing, but the model opened no
  Investigation. The retained database has zero Investigation rows. State admission therefore
  improved without proving the intended unresolved-understanding channel.
- Terminal failure: the last batch contained an unverified claim that Vendor FFC5C1 may block
  Project BC87A6. The model safely wrote nothing and searched for an authoritative confirmation.
  Retrieval returned only the exact already-visible trigger Evidence
  `ev_d76610ca2d70814efd9361fce1893956` under opaque handle
  `evidence:h_c3e65289ac459541439a24e5`. Search compaction deliberately permits one Evidence handle to
  reappear when its visible Object bindings expand; the belief-reconciliation projector later
  combines initial and Search Evidence using strict whole-record equality. It therefore raised
  `reconciliation received conflicting Evidence records` before the second provider call. No wrong
  write committed, but the semantic run and final batch did not finalize.
- Evidence and stop: database `fyralis_companyyear_48179f6c9141`, dump, portable export, state,
  events, 30-call log, failure receipt and semantic analysis are retained under
  `artifacts/evaluation/companyyear-consequential-search-v19-500x20-v1/`. Failure receipt SHA-256 is
  `baf8aff0670b6b5d06f49415da9dab47b9e5f1d557c4a93462a2f1219ed00dff`; dump SHA-256 is
  `11c0423f462ffc9b06753cf5d2376bde5fee3385350dd442a58a066f2603e153`. Per the gate, no repair,
  resume or rerun follows. Prompt v19 should not change from this result. The next work is a narrow
  deterministic Search-context consistency repair plus an exact Investigation-opening assay before
  another scale run.

## 2026-08-28 — Repeated-Evidence Search consistency and long-plan Investigation pass provider-free

- Search-context repair: one shared `merge_context_evidence` rule now governs semantic exposure,
  compact Search and belief-reconciliation projection. Repeated handles must match on content,
  Source, revision and recording time; bound Object handles may expand by deterministic union.
  Search preserves that action-local binding expansion in the model-visible delta, but excludes an
  already-visible Evidence handle from new evidence/counterevidence candidates and from
  `new_result_count`. Candidate-role or binding novelty therefore cannot masquerade as new
  authoritative Evidence.
- Exact database proof: the new `repeated-evidence` scenario recreates the failed final-batch shape
  against real PostgreSQL. The trigger begins visible only through Project BC87A6; Search returns the
  same canonical Evidence through Project plus Vendor FFC5C1. The provider-free run completes in two
  turns with one Search, zero new results, terminal `NO_CHANGE`, no State or Investigation, a
  completed semantic-run row, zero running attempts and exact replay without more model work. Its
  latest receipt is
  `artifacts/evaluation/repeated-evidence-search-live-v1/runs/provider-free-20260828T025457Z/receipt.json`.
- Investigation proof: a separate assay loads the exact 13,840-character CompanyYear long-plan
  Evidence (content SHA-256
  `070680531391cbdaf761f46bf895fe66106e8991b7000809fdcfe5328be993c7`) and its tracked Notion
  Source Descriptor. The contract-perfect result compiles one conservative continuous State entry
  preserving draft modality and unresolved exact-production acceptance, plus one Project/Vendor
  Investigation asking for the authoritative acceptance-suite result. The provider-free receipt is
  `artifacts/evaluation/long-plan-investigation-v1/runs/provider-free-20260827T225329-0400/receipt.json`.
- Validation and lifecycle: focused merge/projection/runtime/Investigation tests, all existing real
  Search scenarios, Ruff and strict mypy pass. One complete suite reached 100% with only six known
  gate failures: five current-byte preflight digests and a prompt-size ceiling already stale on the
  untouched base commit. Five refreshed zero-call preflights and the corrected base-equivalent
  ceiling make those exact six tests pass; no second complete suite was run because all unchanged
  partitions had already passed. Added are the shared merge helper, exact scenarios, tests and
  immutable receipts. Modified are only Search compaction and reconciliation projection plus
  current-byte preflight references. Superseded are local duplicate merge rules and five stale
  preflight selectors. Nothing is retired or deleted. Prompt v19/protocol v16, State and
  Investigation persistence, every schema/migration, runtime selector, prior benchmark/database and
  receipt remain preserved. The failed 500-signal database was neither resumed nor mutated.
- Boundary: this is provider-free structural proof, not live-model repeatability. The next bounded
  gates are one live repeated-Evidence Search execution and three independent live long-plan
  decisions on committed-clean bytes. Do not run another 500-signal test or change semantics from
  these provider-free results.

## 2026-08-28 — Live repeated-Evidence Search crosses the repaired boundary; final call times out

- Result: clean commit `5fa74db` entered the exact live Search shape. Turn one validly requested an
  accountable-owner record. Real PostgreSQL Search returned the same already-visible trigger with
  expanded Project/Vendor bindings and `new_result_count=0`. Reconciliation accepted the merged
  Evidence and invoked turn two, proving that the former pre-provider projection exception is gone.
- Stop: the second `gpt-5.6-sol` medium call exceeded its 240-second transport deadline. The run is
  `failed_retryable` with `provider_call_failed`; it made two physical calls, one Search, zero repair,
  zero State/Investigation writes and no trigger finalization. The semantic run nevertheless closed
  durably with zero running attempts, and replay made no new model call. No retry, prompt change,
  timeout change, evaluator change or semantic repair follows.
- Evidence and boundary: the retained receipt is
  `artifacts/evaluation/repeated-evidence-search-live-v1/runs/live-20260828T030849Z/receipt.json`
  (SHA-256 `eaaeb5e3ed75c18632b88007a159132602e6df0356c14667a05b9fd29ac43c9a`);
  its retained dump SHA-256 is
  `55e05eff3ce49200fc0805a291e3c2577af7d74305259e6e0abb0ae50fbe6029`.
  This is live proof of Search transport through the repaired merge/no-progress boundary, but not a
  completed Search-to-finalization semantic gate. The independent long-plan Investigation gate may
  still run on the same source bytes; this Search lane stops here.

## 2026-08-28 — Exact long-plan live gate proves Investigation opening but fails target selectivity

- Execution: clean commit `b9fd72b` ran the exact 13,840-character CompanyYear plan three times on
  `gpt-5.6-sol` at medium reasoning. All three physical calls returned schema-valid finalizations in
  20.5-54.5 seconds with identical request/prompt digests and no transport failure.
- Stable positive behavior: all three responses compiled exactly one conservative continuous State
  belief on Project BC87A6. Each preserved `draft` modality, the integrated delivery plan, Vendor
  3B4E36 as an unresolved dependency, internal acceptance and exact-production configuration, with
  the exact long-plan Evidence as basis. All three also opened at least one material Investigation;
  the unresolved-understanding channel did not remain empty.
- Exact failure: repetitions one and three opened one legitimate Investigation about conflicting
  program-plan versus engineering-tracker dependency dates, rather than the frozen Vendor
  acceptance-suite target. Repetition two opened three Investigations: the date conflict, the exact
  Vendor acceptance target and customer-telemetry attribution. The frozen one-State/one-Vendor-
  Investigation gate is therefore 0/3. Observed sub-results are State meaning 3/3, some consequential
  Investigation 3/3, exact Vendor target 1/3 and exact one-Investigation selectivity 0/3.
- Interpretation and stop: Fyralis now reliably recognizes the long record as both durable current
  State and unresolved consequential understanding. What is not repeatable is prioritizing the one
  most operationally central unknown while suppressing other defensible unknowns in the same rich
  document. The dependency-date questions are supported by the Evidence, so this is not invented
  noise; the three-Investigation response is nevertheless too broad for sparse working memory. The
  raw gate stays failed. No prompt, scorer, schema, Investigation policy or runtime repair follows.
- Evidence: the retained receipt is
  `artifacts/evaluation/long-plan-investigation-v1/runs/live-20260827T231349-0400/receipt.json`
  (SHA-256 `afa7fa9540379a92a2b372c75cae1177de539f769e9397c5ae98385a4abb724a`).
  This ends the authorized bounded live work. Another 500-signal run, cutover, E040/E100,
  deployment and production remain blocked pending review of Investigation prioritization and the
  separate Search final-call transport timeout.

## 2026-08-28 — Frozen prompt-v19 run completes 3,000 signals; Investigation admission remains empty

- Authorization and execution: the user explicitly requested a 3,000-signal test after accepting
  the architecture as a stopping point. The existing CompanyYear harness ran a fresh database on
  clean commit `94990c1`, `gpt-5.6-sol` medium, batch size 20, 50,000-character bootstrap, four-result/
  4,000-character Search and a 400-call hard cap. No source, prompt, scorer, runtime or mid-run repair
  was added. The deliberately capped result is saved at exact `next_ordinal=3001`; its
  `completed=false` field means the 52,047-record corpus remains, not that the requested run failed.
- Runtime result: 3,000 append receipts produced 2,958 unique Evidence rows, 11,750 resolved bindings
  and 544 Objects. All 150 assimilation batches, 21 reconciliation scopes and 178 semantic runs are
  terminal with zero running/failed rows. Of 187 physical calls, 185 succeeded and two timed out at
  240 seconds; both recovered through durable retry. Nine Searches finalized, zero semantic-repair
  calls ran, no terminal failure receipt exists and no quality stop fired. The former 481-500
  repeated-Evidence Search boundary completed naturally and the run continued through 3,000.
- State and questions: `companyyear-state-beliefs-v1` passes all five checkpoints at ordinals
  200/400/600/800/1000, and every cited checkpoint question passes. The generic 0/5 score is a stale
  Proposition/Memory location check; this State-only database intentionally has zero Propositions and
  Memory commits. Final State contains 35 active lineages across 32 Objects, 58 versions, 23
  revisions and three support edges. Active density is 35/2,958 unique Evidence (about 1.18%), high-
  churn count is zero and only two same-authority lineages oscillate once. Final establishing sources
  are 27 architecture-repository, three roadmap, two wiki, one board, one document-drive and one
  portfolio lineage; newsroom, Statuspage and other weak commentary sources establish none.
- Semantic boundary: three long documents each formed useful durable State, including the Project
  BC87A6 draft plan and two approved operating baselines with unresolved dependencies preserved.
  Nevertheless the database has zero Investigations, seeds or activations. This is consistent with
  the preceding focused finding: the channel is reachable, but natural-batch opening and priority are
  not reliable. The run proves the requested scale mechanics, Search repair and sparse State—not
  complete Investigation semantics, post-1,000 question coverage, production connectors,
  deployment or production.
- Evidence and stop: the retained database is `fyralis_companyyear_9dfba447bac1`; the run bundle is
  `artifacts/evaluation/companyyear-consequential-search-v19-3000x20-v1/`. Runtime receipt SHA-256 is
  `d807b7fffcef7e90486018ffb95d1ef340ea80f648085268ef6825a6e4efa357`, analysis SHA-256 is
  `c65ceff4e9d92c09ebe382a244eae240fb4150ba5c4f7e76b948d38f87eff6bb`, and dump SHA-256 is
  `175d98149884a734eeaabf557d2a30f0a30996516dda3b13ccca7c3481a4a447`. Preserve the result and
  make no semantic repair or larger run from it without a new reviewed decision.

## 2026-08-28 — Natural Investigation capability and mandatory assessment qualify provider-free

- Root cause: the natural 3,000-signal calls did not merely deprioritize Investigation. While Search
  rounds remained, `_allowed_tools` withheld `OPEN_INVESTIGATION`; the three long documents could
  create State but could not legally open an unresolved question. The earlier focused assay set
  `remaining_search_rounds=0` and therefore exercised a different request contract.
- Change: prompt v20/protocol v17 make Search and opening concurrently available in eligible
  Assimilation requests while retaining an exclusive Search response. A finalization must return a
  transient `open`, `covered_existing` or `none` assessment. Trusted compilation validates opening
  coherence and issued coverage, then persists only the existing State/Investigation calls.
- Frozen proof: `mandatory-investigation-v1` pins the exact three missed CompanyYear documents and
  ten negative/covered controls. Contract-perfect execution passes 13/13 with Search still
  available. Focused compiler, provider, runtime, State-admission, Investigation and public-contract
  checks pass. The runtime regression proves the first request contains both Search and opening.
- Compatibility: public API snapshot is regenerated. Six prompt-sensitive State/Learning preflights
  pass with zero model calls under new immutable versions. No table, migration, background worker,
  verifier, second model, feature flag or alternate architecture was added; all historical receipts,
  databases and persistence contracts remain unchanged.
- Repository proof: full mypy, architecture, contracts, I0-I10 and all 966 pytest cases pass. Global
  Ruff lint and every changed-file format check pass. The `make check` formatting phase separately
  reports 11 untouched baseline files that the installed Ruff version would reflow; they were not
  modified or pulled into this change.
- Boundary: the focused clean-commit live gate remains pending. Provider-free success does not
  authorize a 100/500/3,000-signal rerun, Investigation lifecycle scale, cutover, deployment or
  production.

## 2026-08-28 — Mandatory Investigation live opening succeeds; exact priority gate fails

- Execution: committed-clean `fb541f3` ran the three frozen positive long documents ten times each
  on `gpt-5.6-sol` medium. The 30-call cap was exhausted exactly. All responses were schema-valid;
  there were zero transport, timeout, parser, compiler or repair failures.
- Opening behavior: 29 responses finalized and one selected the exclusive Search branch. Every one
  of the 29 finalizations returned the mandatory `open` assessment, opened exactly one Investigation
  and formed semantically correct durable plan/baseline State. This proves the trusted capability
  repair removed the former impossible-opening boundary.
- Raw and adjudicated quality: the frozen lexical scorer passes 17/30. Eight misses are equivalent
  correct wording, usually because `exact Product ... production configuration` does not contain the
  contiguous fragment `exact production`. Versioned read-only adjudication therefore accepts 25/30
  exact Vendor-acceptance outcomes. Four calls instead selected the supported program-plan versus
  engineering-tracker date conflict; one requested Search for the same conflict and did not
  finalize inside this one-call assay.
- Stop: exact target priority remains unqualified at 25/30. The ten negative calls, lifecycle gate
  and every scale run were not started. No prompt, scorer, schema, runtime, State or Investigation
  repair follows. TODO-20260825-052 returns to deferred pending review.
- Evidence: raw receipt
  `artifacts/evaluation/mandatory-investigation-v1/runs/live-20260828T022445-0400/receipt.json`
  has SHA-256 `f4df24f29a003b8f9b1352872ed81c4254231a6e1528d3ac70b08667f075c0f9`;
  `semantic-adjudication-v1.json` and `analysis.md` preserve the separate semantic interpretation.

## 2026-08-28 — Unchanged live negatives prove selectivity; causal priority v2 passes provider-free

- Negative execution: clean commit `281d035` ran MI04-MI13 once each on `gpt-5.6-sol` medium. All ten
  calls were schema-valid and opened zero new Investigations. Nine returned assessment `none`; MI13
  returned `covered_existing` with the issued handle and no false progress.
- Raw evaluator defect: v1 reports 8/10 because MI07 correctly formed State that Atlas passed the
  required production test and MI12 correctly formed State that the approved release requires no
  external vendor. Both returned assessment `none`. Read-only adjudication therefore records 10/10
  Investigation selectivity while preserving the raw failure.
- V2: all v1 case bytes and receipts remain immutable. The versioned scorer separates preferred,
  supported-secondary, invalid and incomplete-Search outcomes; it uses normalized semantic parts and
  does not require State no-change on a negative Investigation result. Prompt v21 adds causal
  priority—gating power, consequence, urgency, resolvability, specificity—and requires the existing
  assessment reason to compare the strongest alternative. No schema/protocol field was added.
- Provider-free proof: v2 passes 13/13; 61 focused provider/compiler/runtime/evaluator tests, strict
  mypy, Ruff, contract snapshot and six refreshed zero-call State/Learning guards pass. No live v2
  call is included in this entry.
- Next authorized boundary: run focused v2 live on committed-clean bytes, then execute a fresh real-
  LLM 10,000-signal width-20 CompanyYear diagnostic through exact cursor 10,001. Semantic quality and
  repair failures must be preserved but must not themselves stop that requested scale run. Forced
  completion does not imply semantic promotion, cutover, deployment or production.
- Evidence: raw negative receipt
  `artifacts/evaluation/mandatory-investigation-v1/runs/live-20260828T030239-0400/receipt.json`
  has SHA-256 `35df5d7e536c218cfe86a95d42cb8f631310861fb8445dd70062202117e24538`;
  its separate adjudication and analysis remain beside it.

## 2026-08-28 — Focused Investigation v2 qualifies and scale quality becomes advisory

- Positive v2: 30/30 calls selected the preferred upstream Vendor-acceptance uncertainty after
  read-only adjudication of two scorer-boundary misses. There were no schedule alternatives or
  Search responses. The raw receipt remains 28 preferred and two invalid.
- Negative v2: all ten controls passed raw, opened zero Investigations, returned nine `none` and one
  `covered_existing`, and preserved State admission as an independent decision.
- Forced-completion control: configuration v9 adds `enforce_quality_stops`, defaulting to true. The
  runner's explicit `--quality-advisory-only` option disables only rolling semantic-quality stops;
  observations, post-run assessment, prompt-size safety and semantic-failure accounting remain.
- Focused proof: under a deliberately failing quality policy, enforced mode stopped at ordinal 41;
  advisory mode processed all 100 requested records. Focused pytest, Ruff and strict mypy pass.
- Next: execute the separately authorized clean, fresh 10,000-signal real-LLM run in width-20 batches
  to exact cursor 10,001. Preserve all failures and receipts. Completion is diagnostic evidence, not
  semantic promotion, cutover, deployment or production proof.

## 2026-08-28 — First 10,000-signal attempt exposes bounded-exposure State-history crash

- The clean advisory-quality run ingested 3,383 signals and made 210 physical calls before runtime
  stopped at exact cursor 3,384 with a preserved `KeyError`. Two model validation failures had also
  occurred; one batch remained failed and one repaired successfully. Neither caused the stop.
- Root cause: a width-20 batch could load current State for more directly relevant Objects than the
  bounded canonical exposure retained. Turn construction already issues deterministic handles for
  these State-only Objects, but pre-turn historical-State selection used a total dictionary lookup.
- Repair: history selection now uses the exposure handle when present and otherwise derives the same
  tenant/snapshot/Object handle. The focused out-of-exposure PostgreSQL regression and adjacent
  history/replay test pass, as do Ruff and strict mypy.
- Preservation: keep the failed database, portable export, dump, event journal, model calls and
  failure receipt unchanged. Do not resume by rewriting runtime digests. Commit the repair and begin
  a new fresh 10,000-signal run so its final receipt has one runtime identity. Because the failed
  attempt reached 94,160 characters against the fixed 100,000-character prompt limit, the runner now
  records that existing bound as an explicit argument; the fresh diagnostic uses a hard 200,000-
  character limit without changing prompt content or semantic behavior.

## 2026-08-28 — Fresh real-LLM run completes exact 10,000-signal boundary

- Completion: clean commit `cc68bc6` processed exactly 10,000 CompanyYear signals in width-20
  batches and exited at durable `next_ordinal=10001`. The runner made 599 real `gpt-5.6-sol`
  medium calls under a 2,000-call cap; 598 succeeded and one transport timeout recovered. The
  earlier ordinal-3,383 out-of-exposure State-history crash did not recur.
- Mechanical path: 10,000 append receipts produced 9,855 unique Evidence rows and 145 duplicates;
  39,013 exact Object bindings had zero ambiguity or unresolved target. There were 503
  Assimilation workflows, 63 Reconciliation scopes, twelve Search responses, fourteen questions,
  a retained PostgreSQL database/dump, portable export, generated analysis and immutable receipt.
- State: the database contains 162 versions/effects—52 adds and 110 revisions—plus 21 support
  edges. Final current State is 52 entries across 42 Objects, with zero closes, two high-churn
  lineages and zero legacy Propositions or Memory commits.
- Investigation: 130 opened, 571 activations occurred, 105 later Evidence items contributed, 51
  expired and 79 remain open. None resolved; 41 opened from routine Evidence. Mandatory admission
  therefore repaired channel absence but did not qualify selectivity or lifecycle settlement.
- Quality: State-aware checkpoints passed all five early checkpoints through ordinal 1,000, then
  failed at 3,143, 6,326 and 9,537. The final two scale checkpoints each retained one stale oracle
  meaning; two of fourteen questions were unanswered, and the final checkpoint passed 0/3
  questions. Six Assimilation workflows ended without a semantic write after bounded repair, but
  topology was preserved and the run continued as explicitly required.
- Boundary: this is a completed forced diagnostic, not semantic promotion. Preserve the entire
  bundle under `artifacts/evaluation/companyyear-consequential-search-v21-10000x20-v2/run/` and
  the earlier failed attempt unchanged. TODO-20260825-052 now blocks cutover on read-only causal
  analysis and separately versioned focused repair proof.

## 2026-08-28 — Post-10,000 semantic commitments align on existing architecture

- Scope: preserve Evidence, State, Investigation, Search, Learning and every persistence schema;
  repair only the semantic commitments exposed by the completed diagnostic. No global ontology,
  second model, verifier, memory primitive or large rerun was added.
- Belief identity: reconciliation responses now name an enduring topic for new and existing
  beliefs. Trusted compilation requires an existing response to echo the issued topic before it may
  reuse that handle. Historical pre-v22 receipts may deserialize a null topic only so immutable
  evidence remains readable; that compatibility has no current write authority.
- Authority/currentness: prompt v22 groups Evidence by topic, distinguishes governing fields,
  explicit institutional acts, independent limited sources and same-lineage repetition, and keeps
  an Object's overall stage in one continuous lineage while separating independently changing
  constraints.
- Answering: the bounded State selector now prioritizes exact canonical names and aliases before
  lexical similarity without increasing Object or character budgets. Prompt v32 answers supported
  requested facts, preserves stage/date/value/modality and does not invent optional platform or
  prerequisite requirements.
- Evaluation: `semantic-commitments-v1` separately scores Object identity, normalized dimension,
  currentness, semantic concepts, effective time, support and answer completeness. The immutable
  CompanyYear score and 10,000-signal bundle remain unchanged. A frozen five-case source-authority
  benchmark passes its contract-perfect provider-free run 5/5; CS08 Investigation resolution and
  CS09 rejection pass 2/2 through the existing lifecycle.
- Proof: 91 focused semantic/provider/runtime/evaluation checks, Ruff and strict mypy pass. The one
  complete repository run exposed seven local maintenance failures—a forbidden evaluator import,
  expected public snapshot drift, one stale corpus-config assertion and five stale current-byte
  preflights. After narrow corrections, the exact affected rerun passes 20 tests. The unchanged
  complete suite was not rerun after snapshot/artifact-only refreshes under proportional-validation
  policy.
- Lifecycle accounting: add the versioned scorer, five-case benchmark and immutable receipts;
  modify the current prompt/transport/compiler/selector and their direct consumers; supersede
  prompt v21/protocol v17 and answering prompt v31 only for current execution. Retire or delete
  nothing. Preserve every schema, historical receipt, failed run and the full 10,000-signal bundle.
  Bounded clean-commit live authority, root belief/currentness, answer and Investigation settlement
  qualification remains the next separate gate.

## 2026-08-28 — Post-10,000 focused semantic repair passes live qualification

- Source synthesis: the first live authority attempt showed that independent limited sources could
  still be discarded as `NO_CHANGE`; one call also timed out. Prompt v23 clarified that multiple
  independent limited sources may establish qualified State without becoming governing authority.
  Five clean-commit SP01 repetitions then produced semantically correct qualified synthesis. The
  immutable lexical receipt remains raw-failed; semantic authority scorer v4 records 5/5 without
  weakening Object, topic, currentness or qualification requirements. The receipt and adjudication
  are under
  `artifacts/evaluation/source-authority-aggregation-v1/runs/20260828T173451642638Z/`.
- Historical replay: the new required topic exposed that immutable pre-v22 assay responses could not
  compile even though their requests had issued the predecessor topic. Evaluation-only hydration now
  restores only that already-issued value before scoring. It cannot invent a topic or grant current
  runtime authority. Both failed and passing provider-free receipts remain preserved.
- Belief partition/currentness: the first exact-context live root gate passed E012 but failed E007,
  E014 and E018 by combining independently changing conditions or retaining meaning directly ended
  by completion. Prompt v24 removed the contradictory fusion guidance: one belief answers one
  independently changing question, and completion closes every directly ended visible episodic
  dependency/date/readiness belief. The committed rerun passes E007/E012/E014/E018 in 12/12
  repetitions at
  `artifacts/evaluation/object-belief-root-assay-v1/runs/20260828T174957912032Z/receipt.json`.
- Saved-State answering: two questions ran through the real question runtime against isolated
  database `fyralis_post10k_answer_replay_v1`, cloned from the retained committed 10,000-signal dump.
  Customer 6A4F5F returned board approval and value 44; Product 8A6F7B returned its September 7
  resumed migration after correction and value 53 without inventing platform names. Both used the
  actual Retrieval and State context, cited Evidence, required one live call and did not mutate
  canonical State. Neither needed a Search continuation, so Search continuation is not proved here.
  The two immutable question receipts and 2/2 semantic score are under
  `artifacts/evaluation/post-10k-answer-replay-v1/`.
- Investigation disposition: the first CS08/CS09 live gate showed CS08 semantically resolved 3/3,
  while CS09 alternated between rejection, resolution and incomplete trigger accounting. Prompt v25
  distinguishes resolution from authoritative disproof/rejection and requires decision Evidence to
  be accounted through State or explicit no-change as well as the Investigation decision. The v2
  scorer accepts either truthful durable State plus rejection or rejection plus no-change while
  preserving the raw v1 receipt. The final clean-commit CS09 gate passes 5/5 at
  `artifacts/evaluation/signal-semantics-plurality-v5/runs/20260828T180508638848Z/receipt.json`.
- Closeout proof: current execution is State prompt v25/protocol v21 and answer prompt v32. Focused
  provider/compiler/runtime/evaluator tests, Ruff, changed-module strict mypy, every refreshed
  zero-call current-byte preflight and the final complete `pytest -q` repository suite pass on clean
  commit `80eb641`. No new persistent schema, table, migration, memory primitive, verifier, second
  model, feature flag or large corpus run was added.
- Lifecycle: added versioned semantic evaluators, the frozen authority assay, focused immutable
  receipts and an isolated saved-database answer scaffold; modified the current prompt, transport,
  compiler, exact-name selector, historical assay adapter and direct tests/preflights; superseded
  current prompt v21 through v24 and protocol v17 through v20. Retired or deleted nothing. Preserve
  the original 10,000-signal bundle, all failed/passing receipts and every persistence contract. A
  new mixed scale run, natural Investigation lifecycle, Search continuation, cutover, deployment and
  production remain deferred under TODO-20260825-052.

## 2026-08-28 — Prompt v25 reaches 500 signals; Search passes and admission rejects promotion

- Execution: committed-clean `7157532` ran a fresh real-LLM CompanyYear slice with a 500-record hard
  cap, width 20, `gpt-5.6-sol` medium, a 100-call ceiling, quality advisory-only and the unchanged
  200,000-character prompt safety bound. It reached exact `next_ordinal=501` in 32 provider calls.
  All provider calls returned successfully. The retained database is
  `fyralis_companyyear_16ba507c9006`.
- Mechanical result: 500 append receipts produced 493 unique Evidence rows and seven exact
  duplicates; 1,960 Object bindings had zero ambiguity or unresolved target. Two Reconciliation
  scopes, one Search, two questions, a database dump and a portable 69-table tenant export completed.
  Maximum rendered prompt size was 77,573 characters. The full bundle is under
  `artifacts/evaluation/companyyear-consequential-search-v25-500x20-v1/`.
- Safe terminal failures: two of 25 Assimilation batches ended `semantic_repair_exhausted`. The
  ordinal 21-40 response retained unresolved `it`, and ordinal 481-500 retained unresolved `its`;
  each repair then duplicated an Object State target. Their forty Evidence records remained safely
  persisted and bound, but no semantic effects committed from either batch. There were zero
  transport, timeout, parser, Reconciliation or question failures.
- State: the database has 33 immutable versions—15 adds and 18 revisions—forming 15 active lineages,
  with zero closes, support edges, high-churn lineages, oscillations or dimension collisions. Product
  8A6F7B's architecture proposal, Project BC87A6's plan and separate Vendor 3B4E36 readiness
  dependency were retained correctly. Authority qualification improved: routine source comments
  were not asserted as governing company truth. But twelve active lineages are still verbose Project
  status-conflict summaries whose primary meaning is that narrow sources disagree.
- Investigation: the natural long-document batch opened the exact intended Vendor 3B4E36 internal
  acceptance-suite question, proving mixed-batch Investigation activation. Nine Investigations are
  open after 26 activations and 23 keep-open decisions; five were explicitly opened from routine
  Evidence, and eight of nine concern governing status behind routine disagreement. There were no
  resolutions, rejections or expiries in this slice.
- Retrieval and answers: the ordinal-200 checkpoint used one real Search continuation and answered
  the Product architecture proposal, date and value 41 with its exact citation. The ordinal-400
  checkpoint answered the same current belief directly from State without Search. It repeated the
  same Evidence ID twice in the citation list, a minor deduplication defect. The applicable
  State-aware scorer passes 2/2 with no stale oracle meaning; the legacy Proposition-only scorer's
  0/2 is inapplicable to the State-only architecture.
- Decision: semantic promotion is rejected. Prompt v25 fixed attribution but did not make admission
  conservative enough, and the bounded repair path still fails on pronouns before duplicating Object
  targets. No source, prompt, evaluator, schema, migration, runtime or production-selector repair
  follows this run. Preserve all artifacts and the database. E040/E100, larger scale, cutover,
  deployment and production remain deferred under TODO-20260825-052.
- Digests: runtime receipt
  `2af7127bb9e0b31e51f2604244af9d4eeeced56a95ce364bbbea6cf99d929292`;
  database dump `410547493cde5ac7eb692f07d2b6d1a419e7618c2cf60e1234efdb135342462e`;
  portable export `d8ef95f77d5a3c440ae05ec5be7b9a80cfa8cd04876f3efba7fdf5a645626891`.

## 2026-08-28 — Investigation repair can no longer regenerate frozen State

- Diagnosis: both terminal batches in the retained 500-signal run had the same two-stage shape.
  Trusted validation first isolated unresolved pronouns to optional `open_investigation` calls and
  froze valid State siblings. The repair response then regenerated those State calls, so
  recombination produced duplicate Object targets and changed the invalid set to canonical work.
  The existing exhausted-Investigation containment mechanism therefore could not apply.
- Runtime repair: unresolved-reference scopes containing only `open_investigation` now expose only
  that replacement tool, require one replacement per invalid call and freeze focus Objects plus
  seed Evidence. Only self-contained question, materiality and resolution prose may change. A
  provider that still changes tool, count or frozen identity causes the original Investigation to
  be rejected with its typed receipt while validated frozen siblings finalize once. Invalid
  canonical work and pure Investigation responses remain fail-closed.
- Proof: exact PostgreSQL regressions pass for the compliant prose-only repair and for the observed
  disobedient repair that returns a frozen State sibling. In the latter, one State update commits,
  no Investigation opens, the original Investigation rejection is recorded and replay is exact.
  The complete runtime-loop module and Codex provider tests pass; strict mypy over 124 source files,
  architecture, contracts and provider-free I0-I10 pass. The full pytest pass reached 978 successes
  and five expected stale-preflight digest failures; fresh immutable preflights v52/v44/v46 use zero
  physical model calls and make those five guards pass. Repository-wide Ruff formatting remains red
  on eleven pre-existing files not changed for this repair.
- Lifecycle: added two focused regressions, five passing versioned zero-call preflights and retained
  both the failed overwrite-attempt bundles and passing run bundles. Modified runtime repair
  containment, preflight selectors and current records. Superseded only permissive replacement-tool
  issuance for this narrow diagnostic. Retired or deleted nothing; preserved prompts, protocols,
  schemas, migrations, one-repair policy, canonical atomicity, historical artifacts and databases.
  No live call, corpus rerun or admission-policy change occurred, so TODO-20260825-052 remains
  deferred.

## 2026-08-28 — Exact two-case Investigation-repair live canary passes

- Assay: `scripts/run_investigation_reference_repair_live_canary.py` recreates the two retained
  failure locations without replaying CompanyYear. Each case scripts a valid State sibling plus an
  `open_investigation` whose materiality or resolution need contains unresolved possessive prose;
  only the resulting repair turn may reach a live provider.
- Provider-free result: both cases pass through migrations, Evidence/Object binding, Retrieval,
  trusted admission, repair recombination, State and Investigation persistence, the journal and
  exact replay with zero model calls. Each case exposes only `open_investigation` during repair,
  persists exactly one State effect and one active entry, opens exactly one Investigation and makes
  no call on replay. A fresh committed-clean repetition on `41f5dcd` preserves that result at
  `artifacts/evaluation/investigation-reference-repair-live-v1/runs/20260828T211120432122Z/`;
  the earlier development receipt also remains intact.
- Live result: committed-clean `6e00716` passes the separately authorized lane in exactly two
  `gpt-5.6-sol` medium calls. Each repair request exposes only `open_investigation`; each response
  returns exactly one such call with the original focus Object and seed Evidence. Both corrected
  Investigations open, each case persists one State effect and one active entry, there are no typed
  rejections, and exact replay makes no new call. Rendered prompts were 14,871 and 15,009 characters;
  calls completed in 6.309 and 6.762 seconds. The immutable receipt and database dump are retained
  under `artifacts/evaluation/investigation-reference-repair-live-v1/runs/20260828T211155451102Z/`.
  Receipt SHA-256 is `3cd60a9991853aa927d4a94e121baa7755269cadc15f75ffd228e51cbec0fff6`;
  dump SHA-256 is `ad69071ee2c911fdb077e2f906d5b2ca8216a5b822ac4b114c8e0320a6b744ec`.
- Lifecycle: added one evaluation runner, one focused test module and immutable provider-free
  and live artifacts; modified only the plan and current-position records. Runtime, prompts,
  contracts, schemas, migrations and selectors are unchanged from commit `1e8f89d`. Nothing was
  superseded, retired or deleted, and all historical receipts remain intact. This closes only the
  repair-repeatability gate; it does not change or promote the noisy 500-signal admission result.
## 2026-08-28 — Falsification-first scientific Learning v3 passes provider-free

- Runtime: a new explicitly scheduled v3 path batches 3-64 newly changed observed State versions
  for one discovery call, accounts for every member and durably queues at most four hypothesis
  seeds. It then tests the oldest seed independently with at most three model calls, two real
  Retrieval/Search rounds and twelve observed trajectories. Completed seeds no longer starve the
  queue, and changed snapshots or mismatched replayed Search digests fail closed.
- Semantics: the prompt centers on forming a falsifiable theory and trying to break it. A terminal
  result must classify every issued trajectory exactly once as support, counterexample or out of
  scope. `NO_CANDIDATE` writes nothing; unresolved consequential hypotheses reuse the existing
  Investigation store; sufficiently supported scoped claims reuse the existing shadow admission
  and synthesized Object-State writer. Only observed State and its visible Evidence establish a
  learning; existing synthesized beliefs are orientation only.
- Persistence/composition: migration 016 adds one v2/v3 batch discriminator and a durable seed
  queue. Attempts and Searches reuse the generic semantic journal. The composition root wires the
  scientific loop only when explicitly given its model; the unchanged v2 loop remains for
  historical replay and evaluation. No scheduler, verifier, ontology, embedding index, second
  model or memory primitive was added.
- Proof: the frozen 15-case `scientific_learning_v1` benchmark and focused PostgreSQL gates cover
  discovery accounting, real Search continuation, disconfirming `NO_CANDIDATE`, Investigation,
  synthesized State, access/snapshot checks, queue progress and exact replay. Provider, fake,
  composition and migration gates pass; Ruff and strict source mypy pass. Five dependent legacy
  Learning preflights were written under new immutable versions and pass with zero physical model
  calls. The complete 988-test repository run had one expected public-contract snapshot failure;
  after regenerating the snapshot for the fourteen new exported contracts, that exact gate passes
  3/3 while the other 987 results remain unchanged and passing.
- Lifecycle: add v3 contracts/runtime/prompts, migration, seed queue, benchmark, tests and immutable
  receipts; modify provider/fake/composition/exports and current records. Supersede v2 fixed-cohort
  single-shot reasoning only for new callers. Retire/delete nothing and preserve all v2 rows,
  contracts, canaries and historical receipts. TODO-20260828-054 owns live-model qualification,
  retained-corpus shadowing, scheduling, production selection and any eventual v2 cleanup.

## 2026-08-28 — Scientific Learning live roots reject promotion and isolate comparative roles

- Runner/transport: the new assay freezes all fifteen requests, contract-perfect oracle controls,
  prompt/request digests, exact runtime files, a zero-call preflight and bounded continue-on-failure
  live receipts. The first live attempt made eighteen calls that all failed before inference because
  the new hypothesis schema used root-level `anyOf`, which the current Responses transport rejects.
  A flat strict object plus trusted decision-shaped normalization repaired only serialization. A
  Search continuation review also found and fixed lexical ordering when a retrieved trajectory ID
  sorts before the initial set.
- V1 diagnosis: the repaired SL02 smoke correctly treated three versions as one episode, searched
  for independent contrasts and opened an Investigation. Frozen v1 called this wrong because it
  expected `NO_CANDIDATE`. Its first full six-root lane made 24 calls: SL07 passed 3/3 and SL05 2/3,
  but the association fixtures had no assigned-owner comparison population. Preserve the failed
  receipt; do not repair its gold or reinterpret it as model failure.
- V2 gate: versioned benchmark v2 adds exposed/unexposed comparison episodes and balanced contrary
  Search histories without changing the Learning prompt. The exact six roots repeated three times
  in 21 physical calls under a 54-call cap. SL02 and SL05 passed 3/3; SL07 passed 2/3. SL04 learned a
  narrow noncausal association 3/3 instead of opening an Investigation. SL11 revised the existing
  belief 3/3 to incorporate the counterexample instead of returning no change. These are defensible
  alternative representations, not automatic hard semantic failures.
- Real blocker: SL08 did not qualify. One response narrowed the assigned-owner controls out of scope
  and learned the exposed-only pattern, losing the comparison question. Two responses correctly
  used all comparison episodes as support but failed the contract because no trajectory remained in
  the mutually exclusive counterexample/out-of-scope role. This proves the contract conflates
  contribution to an association with the act of testing it. One SL07 response separately omitted
  exact supporting State-version IDs. The raw v2 gate stays failed.
- Closeout: no prompt semantic repair, another live rerun, retained-10k shadow, scheduler or selector
  change followed. Focused provider/runtime/runner tests, Ruff and strict mypy pass. All five
  dependent legacy Learning preflights were refreshed under new immutable versions with zero model
  calls. TODO-20260828-054 owns one narrow comparative-role design and repeatability gate before any
  larger or production-oriented work.

## 2026-08-28 — Scientific Learning v4 repairs comparison roles provider-free

- Contract: terminal hypothesis decisions now assess every issued trajectory exactly once as in or
  out of population. In-scope basis, comparison, falsification-test and counterexample roles may
  overlap, so controls no longer need to be mislabeled or excluded. The model no longer repeats
  State-version IDs; trusted code expands basis trajectories into exact provenance.
- Semantics: prompt v2 defines population independently from condition and outcome, forbids
  post-hoc exclusion, requires a falsification target and usefulness statement, and limits REVISE
  to material changes in meaning. Search remains optional generally.
- Admission/persistence: the existing shadow admission accepts one explicit versioned
  falsification-test set that may overlap basis while preserving v1/v2 digest behavior. Migration
  017 adds only the v4 batch discriminator; no table, writer, scheduler or memory primitive was
  added.
- Evaluation: immutable v1/v2 benchmarks and receipts remain untouched. Benchmark v3 distinguishes
  exact, valid-alternative, contract and semantic outcomes; SL04 accepts Investigation, SL08's
  fixture requires its hidden Search continuation, and SL11 expects a material REVISE.
- Proof: 34 focused tests pass across scientific runtime, legacy admission, provider schema,
  evaluator and migration replay. Ruff, strict mypy, public-contract snapshot, artifact hashes and
  `scientific-learning-live-v4/provider-free-preflight-v1.json` pass with zero model calls. No full
  suite or large/live test ran because the focused gates exposed no broader regression.
- Next boundary: TODO-20260828-054 owns only the six-root three-repetition live gate. Ten
  repetitions, generalized discovery, retained-10k shadow, scheduling and production remain
  deferred.

## 2026-08-28 — Balanced falsification Search passes three live repetitions

- Benchmark correction: the first v3 SL08 continuation was not balanced: ownerless releases waited
  in two of three episodes while assigned-owner releases waited in one of three. The model correctly
  retained a weak noncausal association. Immutable benchmark v4 adds one ownerless immediate case
  and one assigned-owner wait case, producing two waits in each four-episode comparison group.
- Live result: SL08 ran three independent times with `gpt-5.6-sol` at medium reasoning. Every attempt
  used one Search and one terminal call, accounted for all eight issued trajectories, treated the
  four retrieved reversals as counterexamples/falsification tests, marked the claim falsified and
  returned `NO_CANDIDATE`. Six physical calls completed under the nine-call cap.
- Evaluator correction: the sealed raw receipt reports 0/3 only because scorer v4 required Cedar and
  Ember, ordinary unexposed controls, to carry `falsification_test`. Scorer v5 requires those two to
  be comparisons and the four actual reversals to be falsification tests. A separate zero-call
  adjudication passes 3/3 and preserves the raw receipt byte-for-byte.
- Proof boundary: the v4 provider-free preflight v2 and nine focused evaluator/runner tests pass;
  Ruff and strict mypy are clean. No full suite, six-root rerun, retained-corpus shadow, scheduler,
  selector, deployment or production change ran.

## 2026-08-28 — Scientific Learning v4 passes the complete bounded live root lane

- Execution: the five remaining roots SL02, SL04, SL05, SL07 and SL11 each ran three times with
  `gpt-5.6-sol` at medium reasoning, no retries and a 45-call hard cap. All fifteen attempts passed
  exactly in 21 physical calls, leaving 24 calls unused. The receipt is immutable with SHA-256
  `b4a7d0af742adfd0ff60ca069600464c64da9ef6012b74b5d4706e977c76b502`.
- Outcomes: SL02 and SL07 searched once in every repetition and opened the expected Investigation
  because one episode could not establish a reusable claim. SL04 rejected the temporal-ordering
  claim as falsified 3/3. SL05 added the expected conditional association 3/3. SL11 revised the
  active causal belief to a weakened correlation or conditional association 3/3. Every result used
  only issued references, accounted for the complete population and passed comparison semantics.
- Combined gate: including the separately adjudicated balanced SL08 result, the six selected roots
  pass 18/18 in 27 source model calls. No contract, transport, access, accounting or semantic failure
  remains in this bounded lane.
- Proof boundary: this demonstrates repeatable live behavior on the six frozen root situations. It
  does not prove discovery quality on retained company State, ten-repetition stability, operating
  cost over a large frontier, automatic scheduling, selector activation, deployment or production.
  No source bytes changed after the gate and no full suite was rerun.

## 2026-08-28 — Retained-10k scientific Learning shadow discovers and tests real hypotheses

- Isolation: a new narrow runner verifies the sealed 10k dump, restores it into a uniquely named
  disposable PostgreSQL clone, applies migrations 016-017 only there, runs one 32-transition
  frontier and at most two seeds under a seven-call cap, records full prompts/responses and database
  deltas, verifies frontier/seed replay makes zero new calls, then drops the reconstructable clone.
  The source database is never opened for writing and the dump SHA-256 remains
  `1bbb0ec539c6d3e260c56d614c0e1dddf8c4830ea42eeb302a107ebfa6cd48ff`.
- Preserved setup failures: the first attempt made zero calls and exposed an escaped-percent typo in
  a diagnostic SQL `LIKE`. The second made one successful discovery call, proposed four useful
  hypotheses, then trusted validation rejected one eighteen-version seed. The root cause was an
  internal contract mismatch: the runtime allowed twelve trajectories, while the typed proposal and
  strict provider schema allowed the entire 32-entry frontier.
- Narrow repair: prompt v5, `LearningSeedProposal` and the provider schema now enforce at most twelve
  source State versions per seed. No persistence schema, migration, runtime topology, model stage or
  memory primitive changed. The public contract snapshot and current-byte root preflight were
  refreshed; both failed receipts remain immutable.
- Passing shadow: the final discovery call exactly accounted for all 32 entries as three seeds and
  twelve dismissals. Seed 1 tested a vendor-readiness/internal-acceptance theory over eleven issued
  trajectories and returned `NO_CANDIDATE` because the proposed outcome did not discriminate gated
  from ungated projects. Seed 2 tested whether persistent failing checks predict incompatible
  execution labels over eleven trajectories and opened one Investigation because ten in-scope
  episodes showed the ambiguity but none supplied an absent/resolved-check control. It did not
  promote this correlation to State. Seed 3, a two-episode tracked-value hypothesis, remained
  intentionally unprocessed under the two-seed cap.
- Mechanics: three physical calls completed—one discovery and two terminal hypothesis calls, with
  no Search. Evidence stayed 9,855, observed State stayed 162 and synthesized State stayed zero in
  the clone; Investigations changed 130 to 131. Frontier and both terminal replays made zero model
  calls. The passing receipt SHA-256 is
  `329044bc6dd3c9e1f5487e358a7b4d4af50c2535fed5f8b73a32e7f70d0cb79b`.
- Proof boundary: this proves natural retained-State discovery, conservative hypothesis decisions,
  clone-local Investigation admission and replay for one bounded frontier. It does not prove Search
  on this natural corpus, the intentionally unprocessed third seed, later frontier batches,
  scheduler economics, deployment or production selection. One rejected explanation ended at the
  response character cap, a presentation blemish that did not change its structured decision.

## 2026-08-28 — Latest accepted runtime is consolidated behind the current State default

- Recovery: the clean accepted survivor `423b743` became isolated branch
  `codex/fyralis-v1-consolidated`. The previously dirty scientific Learning v4 implementation was
  first preserved as archive commit `51a5a2c`, then integrated as consolidation commit `106715f`.
  Prompt v25/protocol v21 won the only source conflict; the older prompt v23 constants were not
  restored. Parallel decision and learning IDs were renumbered without rewriting their content.
- Wiring: the sole application composition root and CompanyYear now default to
  `{SEARCH, OBJECT_STATE}` and force prompt v25/protocol v21. The provider-free CompanyYear model
  follows the selected capability. CompanyYear forwards both optional Learning models. Exact graph
  assertions prove that Assimilation, Reconciliation, Questions and both Learning loops share the
  same Evidence, Object, Retrieval, Semantic Loop, State, Investigation and Learning-writer
  instances. Historical demo, I10, batching and explicit CLI Memory lanes now request
  `{SEARCH, MEMORY_EDIT}` instead of inheriting it accidentally.
- Lifecycle: the consolidated manifest records every included component and activation boundary.
  Implicit legacy composition is superseded; direct low-level worker compatibility is preserved.
  The rejected two-stage compiler is excluded. Both Learning generations, migrations 001-017,
  historical artifacts, databases, branches and worktrees remain. Nothing was deleted. Scientific
  scheduling remains deferred under TODO-20260828-054, and semantic scale promotion remains
  deferred under TODO-20260825-052.
- Focused proof: 62 composition/provider/scientific tests, migration replay, the CompanyYear module,
  27 historical-demo tests and all exposed default regressions pass. A compact five-case PostgreSQL
  gate passes current State/Search/questions, Investigation resolution, Learning v2 replay and
  scientific Learning Search/replay. Architecture and public contracts pass, strict mypy passes 126
  source files and Ruff passes every changed consolidation file.
- Complete gate: one repository execution collected 1,016 tests and passed 1,011. The only five
  failures were expected current-byte guards for Learning E2E, Learning runtime and three shadow
  preflights after `compose.py` changed. New provider-free preflights v47, v45 and v53 respectively
  passed with zero physical model calls; their exact five tests then passed 5/5. Source and test
  behavior did not change after the full execution, so the unchanged 1,011 results are reused under
  proportional validation. Repository-wide format remains red on eleven pre-existing files outside
  this change. No live LLM call, connector, deployment or production operation ran.

## 2026-08-28 — World-model reliability matrix proves six lanes and exposes fresh-run instability

- Harness: the frozen `world_model_v1` oracle remains unchanged. A separately versioned
  `world_model_reliability_v1` adds nine bounded runtime cases and a required 17-surface coverage
  ledger. It drives real Evidence/Object/State/Retrieval/Answer/workflow composition, both exposed
  assimilation crash hooks, one transient provider fault and the connected PostgreSQL Learning
  loop. The 500/3,000/10,000/50,000 tiers are named but unimplemented and disabled.
- Learning: `WM-R008` seeds the five public trajectories as Evidence-grounded observed State, then
  runs the real Learning loop. It completes L-01 as one synthesized ADD supported by Atlas, Beacon
  and Orion with Nova as counterexample, emits L-02 as NO_CHANGE for the excluded Relay trajectory,
  and replays without another call. The full world still accounts for 100 Evidence, 20 batches, 15
  answers and 42 semantic calls.
- Final matrix: six of nine cases pass on exact final bytes. `WM-R001`, `WM-R002`, both crash cases
  `WM-R005/006`, transient provider recovery `WM-R007` and Learning `WM-R008` are green. `WM-R003`
  returns E046 rather than E044 under batch size two; `WM-R004` changes the public Beacon answer
  from E075 to E076; `WM-R009` changes identical fresh-run selections including E008 to E005 and
  E044 to E046. Every receipt records zero external provider calls.
- Root boundary: canonical-ID mapping removed receipt noise and the provider-free model now has a
  total textual tie-break, but `WM-R009` still fails because equal-score shared Retrieval fusion
  uses generated canonical IDs as its final bounded-selection key. This is deterministic inside one
  fixed database, not across equivalent fresh ingestions. Therefore `WM-R003/004` are real observed
  deltas but remain confounded until TODO-20260828-056 versions and qualifies a shared fusion repair.
- Proof artifacts: the immutable run directory is
  `artifacts/evaluation/world-model-reliability-v1/runs/20260829T004608Z/`; `WM-R008.json` SHA-256 is
  `94496b4ea547d6e0402a2c6746b19b1512c3a84e09b81e98de5c83b91ffb43cd`, `WM-R009.json` SHA-256 is
  `c039e8c8a42427bc32db1f1797e4be2ee186cf5038ae9136002a1fa12780cd72` and manifest-validation
  SHA-256 is `a41790c370f697c5bdec1b82acc6e7eb9c8a13b386cb8d1d1447aa0616e7a419`.
- Repository proof: all 1,028 tests pass. Repository formatting and Ruff pass 374 files; strict mypy
  passes 128 source files; architecture, refreshed public contracts and I0-I10 pass. Fresh Learning
  E2E/runtime/shadow preflights v49/v47/v55 pass provider-free with zero physical calls. The
  reliability runner leaked no disposable database. No live provider, connector, deployment or
  production operation ran.
- Lifecycle: add the reliability assets, durable receipts and existing-contract public exports;
  modify evaluation wiring, the live preflight destination, CompanyYear's accepted 40,000-character
  bootstrap default, provider-free tie-breaking, five preflight selectors and records. Mechanically
  format the eleven previously drifting files. Preserve every benchmark, migration, failed receipt,
  existing untracked artifact and database; retire or delete nothing. The global fusion change and
  requalification sequence remain explicit under TODO-20260828-056.

## 2026-08-28 — Stable Retrieval fusion closes the nine-case reliability matrix

- Repair: `integer-rrf-v4` carries a stable canonical tie key into shared fusion. Evidence uses its
  ingestion sequence and immutable source identity; Proposition order uses latest basis-Evidence
  sequence and normalized meaning. Generated canonical ID remains only the final fallback. No ID,
  schema, migration, access rule, hydration budget, provider prompt or production selector changed.
- Reliability: fresh-database `WM-R009` passed three consecutive qualification runs. The unchanged
  batch-size-two `WM-R003` and restricted-input `WM-R004` cases then passed. A complete durable
  provider-free matrix is 9/9 green at
  `artifacts/evaluation/world-model-reliability-v1/runs/20260829T011300Z/`; every case records zero
  external calls and the failed `20260829T004608Z` predecessor remains intact.
- Compatibility: the complete test run exposed four old request-digest diagnostics inheriting the
  new v4 default. Their semantic controls were already green. Pinning the historical assay snapshot
  to v3 restored exact receipt identity and all 44 affected tests pass; old receipts were not
  rewritten.
- Repository proof: formatting and Ruff pass 374 files, strict mypy passes 128 source files, and
  architecture/public contracts pass. I0-I10 passes, including the 104,094-signal provider-free
  corpus. The complete 1,028-test run passed 1,024 before the four compatibility guards; the focused
  closure covers those four plus every direct shared consumer. Learning E2E/runtime/shadow
  preflights v50/v48/v56 pass with zero physical calls. No disposable reliability/I10 database
  remains.
- Lifecycle: supersede v3 only for new runtime snapshots; preserve it for historical replay. Add
  the v4 implementation/tests and new receipts; modify shared Retrieval and version selectors;
  retire or delete nothing. Optional vector-backend, live-model, deployment and production proof
  remain outside this provider-free qualification.

## 2026-08-28 — Repeated frozen semantic-compiler gate rejects scale promotion

- Harness: commit `61e5b14` adds an evaluation-only runner for all 14 frozen
  `semantic_compiler_v1` cases. It builds the current one-stage State-only request, accepts no
  Search or retry, scores owner/dimension/action topology and caps live execution at two attempts
  per case. Five focused scorer tests plus the original three benchmark tests pass.
- Preflight: the detached clean worktree at exact commit
  `61e5b1490e2cd64c36ab3252dc925da55b1ab7b6` passed all 14 contract-perfect requests with zero
  calls. The largest rendered prompt was 15,789 characters and the runtime digest was
  `b5ebed963bb1ac67f9938cdd079aae890a710322b0879089e58698ac783c4bf2`.
- Live result: all 28 `gpt-5.6-sol` medium calls succeeded without retry, but semantic qualification
  failed 10/28. SC06, SC08, SC09, SC10 and SC12 passed twice. SC01-SC05, SC07, SC11, SC13 and SC14
  failed twice through consistent episodic-as-continuous, REVISE-for-SUPPORT or extra-write
  behavior. Each failed case has a substantive topology defect independent of label wording.
- Stop boundary: the conditional 100-event world-model canary did not run. No runtime prompt,
  schema, migration, persistence, selector, deployment or production bytes changed. The raw receipt,
  prompt log, call log, zero-call preflight and failure analysis remain immutable under
  `artifacts/evaluation/semantic-compiler-live-v1/runs/20260828Tsemantic-compiler-61e5b14/`.
- Lifecycle: add the evaluation runner/tests and failed proof bundle; update the plan, journey,
  decision, learning and TODO authority. Preserve the frozen benchmark, previous failed 100-event
  runs, unrelated existing artifacts and every historical receipt. Delete nothing. A rerun requires
  a provider-free repair, new committed bytes and fresh explicit live-call authorization.

## 2026-08-29 — Declarative reconciliation repairs the unreachable semantic-compiler gate

- Adjudication: the immutable 10/28 raw receipt remains failed, but adjudication v2 marks it invalid
  for model semantic quality. Fourteen attempts required lifecycle or SUPPORT that the exact strict
  provider schema/parser could not represent. SC11 did not execute trusted admission and SC14 had no
  settled completion policy. No historical byte was rewritten.
- Contract repair: imperative ADD now requires lifecycle, permits sixteen items and parses lifecycle;
  SUPPORT is present in schema and parser. Generic protocol advances to v15 and State-only prompt/
  protocol to v26/v22. The ideal preflight now proves strict-schema reachability and parser equality.
- Architecture: frozen `semantic_reconciliation_v1` asks for desired beliefs, not storage verbs, and
  independently scores transport, semantic meaning and trusted compilation. It settles assessed-
  Object ownership, measurement-within-condition and close-plus-release-status policy. Visible
  same-lineage unchanged Evidence compiles to NO_CHANGE; independent unchanged Evidence compiles to
  SUPPORT.
- Runtime: the existing `ReconciliationSemanticModel` is now an explicit sole-composition-root
  option using one caller-owned provider. Real PostgreSQL admission, State persistence, restart and
  call-free replay pass without a second model call, schema migration or dual-write.
- Proof: all fourteen contract-perfect cases pass every split layer. Focused provider/compiler/
  composition/PostgreSQL tests, changed-file Ruff and strict mypy pass. The complete suite passed
  1,010 tests before six expected version guards; the refreshed public snapshot plus Learning
  preflights v51/v49/v57 close those exact six with eight passing tests and zero provider calls.
  Bounded live requalification and the conditional 100-event benchmark remain separate next gates.

## 2026-08-29 — Bounded declarative live gate stops before E100

- Preflight: clean committed implementation `47833d0` passed all fourteen exact wire-schema/parser,
  semantic and deterministic compiler controls with zero calls. The runtime digest was
  `344418ed881bfaad3daf95ac94e5b0e23276424216d10d5597c8071cbbbcb311`.
- Live: the authorized lane consumed its exact 28-call cap with two no-retry attempts per case.
  Transport and strict parsing passed 28/28. The raw immutable gate failed at 8/28 semantic and
  14/28 compiler attempts, so the conditional 100-event run did not start.
- Adjudication: exact-topic wording, visible predecessor basis and literal reason matching caused
  twelve false semantic negatives. Digest-bound v2 adjudication makes zero calls and records 24/28
  company-meaning, 20/28 compiler-policy and 20/28 full-gate passes. It does not promote the run.
- Remaining failures: SR01 repeatedly omitted the existing execution-status revision; SR02 and SR06
  preserved the right owner and meaning but selected episodic instead of the frozen continuous
  governing value; SR14 repeatedly returned NO_CHANGE instead of close plus enduring status.
- Lifecycle: add the preflight, raw live receipt, full call log, adjudication and reviewer report;
  update current position, plans, decision, TODO and one reusable scorer lesson. Preserve every old
  scorer, receipt, migration, branch and unrelated artifact. No selector, schema, database,
  deployment or production path changed, and nothing was deleted.

## 2026-08-29 — Lifecycle-neutral declarative State passes provider-free qualification

- Contract: declarative reconciliation now asks for one stable question and its current answer.
  Existing handles derive the question from issued trusted context. Lifecycle is absent from the
  prompt, payload, strict response schema and parser; trusted ADD compilation retains continuous
  only as historical storage compatibility metadata.
- Closure: referenced selection now considers any active belief with exact grounded references,
  not only episodic rows. Access, snapshot, close-only and transactional grounding guards remain;
  more than sixteen visible candidates fail closed. Historically continuous and episodic
  cross-owner closure both pass the same PostgreSQL runtime test.
- Benchmark: immutable v1 remains unchanged. `semantic_reconciliation_v2` grades stable-question
  meaning, current-answer meaning and actual ADD/REVISE/SUPPORT/CLOSE/NO_CHANGE behavior. All
  fourteen ideal cases pass the exact strict schema/parser, semantic score and compiler with zero
  provider calls.
- Integration: provider/compiler, State persistence, support, restart/replay, access, one-call
  composition and synthesized Learning add/revise/close gates pass. The complete repository suite
  produced only six expected frozen-byte failures; the refreshed public snapshot and versioned
  provider-free Learning preflights v52/v50/v58 close all six. Ruff, formatting and strict mypy pass.
- Clean preflight: detached exact commit `1fab8e84cf000cfa67f133bb10965684fff756b4`
  recorded `git_dirty=false`, zero provider calls and 14/14 transport, semantic and compiler passes.
  Runtime digest is `e68cbea01cb9c76b1c4525105c5393960a7bc0024fcd5529e68f0df5de160cd9`;
  receipt SHA-256 is `38fdb15595dd3f062a21c858e48f27be1e65b869bc16ee704dc1781d21921f96`.
- Lifecycle: add v2 benchmark/runner/tests and new immutable provider-free artifacts; modify the
  declarative contract/compiler and referenced closure authority. Supersede model-visible lifecycle
  classification and lifecycle-filtered indirect closure only in this path. Preserve the
  imperative compatibility provider, migration 014, columns/enums, old protocols, all historical
  values, failed receipts, unrelated untracked artifacts and every selector. Delete nothing. A
  committed-clean v2 preflight is the final provider-free gate; any live run still requires a fresh
  explicit call cap, and E100, activation, scale, deployment and production remain blocked.

## 2026-08-29 — Lifecycle-neutral live gate stops at corroboration consistency

- Authority: the frozen lane ran from clean source commit
  `1fab8e84cf000cfa67f133bb10965684fff756b4` under its exact two-repetition, 28-call cap using
  `gpt-5.6-sol` medium with no retries. E100 was conditional on a perfect result.
- Raw result: transport and strict parsing passed 28/28. Raw semantic scoring passed 16/28 and
  compiler scoring passed 24/28. No provider or protocol failure occurred, but the gate failed and
  E100 did not start.
- Adjudication: eight attempts were lexical false negatives from stable-question or closure-reason
  phrasing. SR14's two expected release-status additions contradicted the prompt's explicit rule
  that a newsroom completion claim normally proves publication rather than governing status; both
  responses correctly closed the readiness assessment. The digest-bound zero-call result is 28/28
  company meaning and 26/28 operational behavior, still failed.
- Genuine misses: SR07 repetition one added reporter attribution to an unchanged answer and created
  REVISE instead of SUPPORT. SR13 repetition two returned NO_CHANGE instead of restricted SUPPORT.
  Each case passed its other repetition, so independent corroboration is not yet deterministic.
- Lifecycle: preserve the raw receipt, all 28 prompts/responses, preflight and versioned
  adjudication. Modify only review, decision, learning, TODO and current-position records. The clean
  source stayed byte-identical and the disposable worktree was removed. No selector, runtime,
  schema, migration, database or deployment changed. Any repeat requires a provider-free repair,
  new committed bytes, clean preflight and fresh explicit live-call cap.

## 2026-08-29 — Null unchanged-answer contract closes the v2 corroboration defect provider-free

- Contract: existing beliefs now emit `current_answer: null` when unchanged. The strict schema
  permits null, the parser restores the exact issued predecessor bytes and rejects a null answer for
  a new belief. Non-null existing answers remain complete replacements. The trusted compiler is
  unchanged and derives SUPPORT versus NO_CHANGE from source lineage and materiality.
- Benchmark: immutable v1/v2 bytes and live evidence remain untouched. V3 freezes the same fourteen
  scenarios, requires independent corroboration including restricted Evidence to use the unchanged
  shape, scores new belief identity across stable question plus answer, scores closure ending
  semantics without literal wording and aligns SR14 with the newsroom epistemic ceiling.
- Proof: 56 focused provider/compiler/scorer tests pass, followed by PostgreSQL State,
  restart/replay, composition, Learning and scientific-Learning integration. The one complete suite
  found only five expected old prompt-digest guards; all other behavior passed. New immutable
  provider-free Learning preflights v53/v51/v59 pass their exact validators with zero physical
  model calls. Changed-file Ruff, formatting and strict mypy pass.
- Clean preflight: detached exact source commit
  `ccaa2ae7c930db4a4c5804eb918c726e8f6bc9e5` records `git_dirty=false`, zero provider calls and
  14/14 transport, semantic and compiler passes. Runtime digest is
  `7d7198fdb625fd268b1ee35eb173af1a3289046214c6370f172f236c6b2ce2eb`; receipt SHA-256 is
  `ee1b742f74b18d312a49e8489d0c8f3b0d9f2ffe8e036335967824eb62e7b186`. The disposable worktree
  was removed.
- Lifecycle: add v3 benchmark/tests and five new versioned preflight bundles; modify the declarative
  provider wire contract, scorer, qualification runner, prompt/protocol versions and closeout
  records. Supersede v2 only as the current qualification contract and retire reporter-only
  paraphrase as an unchanged-answer representation. Preserve typed State models, compiler,
  migrations, storage metadata, application selectors, Learning authority, v1/v2 benchmarks, all
  receipts and unrelated user artifacts. Delete nothing. A clean committed v3 preflight is the
  final provider-free gate; live v3, E100, activation, scale, deployment and cleanup remain
  separately authorized.

## 2026-08-29 — Bounded v3 live gate fixes corroboration but fails decomposition and closure

- Authority: frozen v3 ran from clean commit `ca29341149e0aa81907c3fe62e0783d63ec8c2cd`
  under the exact user-authorized two-repetition, 28-call cap using `gpt-5.6-sol` medium with no
  retries. E100 and production mutation were outside scope.
- Raw result: all 28 calls passed transport and strict parsing. Semantic scoring passed 20/28 and
  compiler scoring passed 22/28, so the gate failed and E100 did not start.
- Target repair: SR07 and restricted SR13 passed 4/4. Each raw response emitted
  `current_answer: null`; trusted restoration plus provenance compiled every attempt to SUPPORT with
  no reporter-only revision or NO_CHANGE.
- Adjudication: one SR04 and one SR05 response are lexical false negatives. Both SR11 responses
  correctly emitted the independent SUPPORT required by v3 policy alongside the expected CLOSE,
  exposing a frozen topology conflict. Digest-bound zero-call adjudication yields 26/28 company
  meaning and 24/28 operational behavior without promoting the run.
- Genuine failures: SR01 twice collapsed the issued execution-status revision and new Legal
  dependency into one new belief. SR14 twice returned NO_CHANGE rather than closing the exact
  referenced readiness assessment, leaving stale State active.
- Lifecycle: add the immutable raw receipt, all 28 model-call records, adjudication and review;
  update current position, plan, decision, learning and TODO. Preserve every old benchmark, run,
  migration, runtime byte, selector and unrelated artifact. Delete nothing. The clean disposable
  worktree was removed. A provider-free repair and fresh explicit live authority are required before
  any repeat; E100, activation, scale, deployment and cleanup remain blocked.

## 2026-08-29 — Total issued-question reconciliation closes sparse-output failures provider-free

- Root repair: the final provider response must decide every bounded issued belief exactly once as
  `current`, `unaffected` or `remove`. Missing, duplicate, wrong-owner and malformed decisions now
  fail at the transport parser. Unaffected rows have one exact null/empty form and are removed before
  the existing typed reconciliation output, so the State compiler and persistence model are
  unchanged.
- Scope authority: direct beliefs may be current, unaffected or removed;
  `referenced_close_only` beliefs may only be unaffected or removed; `visible_support_only` beliefs
  must be unaffected. New beliefs remain current answers to new stable questions and cannot replace
  a decision on an issued question.
- Benchmark: v4 preserves all v1-v3 bytes and fourteen company scenarios. It corrects SR11 to score
  the mandatory SUPPORT alongside CLOSE and versions only the two lexical defects exposed by v3.
  Contract-perfect qualification passes 14/14 strict wire/parser, 14/14 semantic and 14/14 compiler
  cases with zero provider calls.
- Regression proof: 42 focused tests and the adjacent State, runtime composition, Learning and
  scientific-Learning integration gate pass. The one complete suite found five expected stale
  zero-call receipts plus one prompt compactness threshold; refreshed v55/v53/v61 preflights and a
  27,000-character versioned ceiling close the exact six failures. Ruff and strict mypy pass.
- Clean proof: detached exact commit `7fa5342e4cff8862d2f60991204c0f2d590c1d7e` passes all
  fourteen transport, semantic and compiler cases with zero calls and `git_dirty=false`. Its runtime
  digest is `b1e02d7df1433da83665241b101df6c27a49be497f96879fc0d446bbb9a1f399` and immutable receipt
  SHA-256 is `0c67c1d889a837c92b2513df42cb93685a84b4846b1ca776ee1d6540a421fbe7`.
- Lifecycle: add v4 benchmark/tests/receipts and new immutable zero-call preflights; modify only the
  provider wire, qualification/scorer versioning, prompt versions, one compactness guard and
  closeout records. Supersede sparse omission and v3 only for current qualification. Preserve typed
  State, compiler, database, migrations, replay, selectors, Learning, v1-v3 receipts and unrelated
  artifacts. Delete nothing. Live v4, E100, activation, scale, deployment and physical cleanup
  remain separately gated.

## 2026-08-29 — Bounded v4 live gate proves total decisions but misses one closure family

- Authority: frozen v4 ran from clean commit `ac05b89d014d195a6dd9b1bbc3fe5088bd26b27a`
  under the exact user-authorized two-repetition, 28-call cap using `gpt-5.6-sol` medium with no
  retries. E100 and production mutation were outside scope.
- Raw result: all 28 calls passed transport and strict parsing. Semantic scoring passed 20/28 and
  compiler scoring passed 26/28, so the gate failed and E100 did not start.
- Target repair: all twenty issued belief instances received exactly one explicit decision. No
  response omitted, duplicated or moved an issued belief. SR01 passed both repetitions with the
  required execution-status REVISE plus independent Legal-dependency ADD.
- Adjudication: six raw semantic misses compiled exactly and preserve company meaning; their failures
  are redundant detail placement, entailment, morphology, issued-identity context and phrase-order
  defects in the frozen scorer. Digest-bound zero-call adjudication yields 26/28 company and
  operational passes without promoting the run.
- Genuine failure: both SR14 responses explicitly marked the issued Executive Council readiness
  assessment `unaffected` after Harbor's successful release. Trusted compilation correctly produced
  NO_CHANGE from that answer, but the frozen contract required CLOSE because the pre-release
  assessment was no longer useful current State.
- Lifecycle: add the immutable receipt, all 28 model-call records, adjudication and review; update
  current position, plan, decision, learning and TODO. Preserve every benchmark, prior run,
  migration, selector, database and unrelated artifact. Modify no runtime or scorer and delete
  nothing. The disposable worktree was removed. E100, activation, scale, deployment and physical
  cleanup remain blocked; any live repeat requires a provider-free repair, changed frozen bytes and
  fresh explicit authority.

## 2026-08-29 — V5 separates question closure from replacement-State admission provider-free

- Root repair: reconciliation now decides whether every issued stable question remains useful
  before applying the epistemic ceiling to new governing State. Completion can end a pre-event
  assessment, prerequisite or dependency without authorizing an unqualified completion belief;
  forecasts, plans and readiness claims remain insufficient to prove ending.
- Contract boundary: the `current`/`unaffected`/`remove` wire schema, total parser, typed output,
  deterministic compiler, State storage, migrations, replay, selectors, Learning and composition
  are unchanged. Prompt v30/protocol v26 identify the changed semantic bytes. No verifier, second
  model, lifecycle type or term-specific closer was added.
- Benchmark: frozen `semantic_reconciliation_v5` preserves all fourteen v4 scenarios and adds four
  paired controls for completion versus expectation, dependency versus commitment, blocker versus
  broader status and missed deadline versus closure. Scorer v5 versions only the six known v4 false
  negatives; all v1-v4 bytes and receipts remain immutable.
- Proof: focused and adjacent provider-free tests pass 105/105. Five expected runtime-digest guards
  were refreshed as zero-call Learning preflights v56/v54/v62, after which the complete repository
  suite passes. Ruff and strict mypy pass. Clean commit
  `0b34ba6d09d5262b092146c0d5cb7be79e4a033f` passes 18/18 strict transport, semantic and compiler
  cases with zero calls and runtime digest
  `852bf46fe2fabde245a8e0b1bbbaffb0740e2978e309ea82af8f546e5aaceb2f`; receipt SHA-256 is
  `a916d5f9a2a458204ceabe2c594c857d0a16479312bae25272cbffd966eb41cd`.
- Lifecycle: add v5 benchmark/tests/receipts and versioned zero-call Learning artifacts; modify only
  prompt ordering, scorer/runner versioning and closeout records; supersede v4 only as the current
  provider-free qualification target. Delete nothing. The six-call repair gate, full 36-call v5
  gate, E100, selector activation, scale, deployment and physical cleanup remain separately gated.

## 2026-08-29 — V5 live repair behavior passes despite a noun-versus-verb scorer miss

- Authority: the user authorized the exact SR14/SR15 lane only. Clean commit `9333ab9` ran three
  repetitions per case with `gpt-5.6-sol` medium, an exact six-call cap, no retries and no authority
  for the full v5 gate, E100 or production changes.
- Raw result: all six calls passed transport, strict parsing and deterministic compilation. The raw
  gate is failed at 3/6 semantic passes because all three SR14 removal reasons used `release` while
  the frozen scorer required `released`. SR15 passed raw 3/3.
- Adjudication: SR14 behavior passed 3/3. Every response removed the exact issued readiness
  assessment as resolved after successful release, none added unqualified release State and two
  explicitly named that authority separation. Together with SR15's 3/3 correct non-closure,
  zero-call adjudication records 6/6 company meaning and operational behavior. The raw receipt
  remains immutable.
- Evidence: runtime digest
  `852bf46fe2fabde245a8e0b1bbbaffb0740e2978e309ea82af8f546e5aaceb2f`, raw receipt SHA-256
  `a7a4f4c87000933f5833060c9982a7615e2587a54f38f9811caa986a3a67318a`, model-call-log SHA-256
  `7e97d58f3510e03926f29bfbb65e79798490e28074e58fb5f9ac310521bad135` and adjudication SHA-256
  `d205b4f1c4322aa11e73d8f146fdebee71c338f899985c331a42b4c9f75cdee6`.
- Lifecycle: preserve raw calls, receipt, zero-call adjudication and review; modify no runtime,
  benchmark or scorer in this closeout and delete nothing. The disposable worktree is removed. A
  versioned scorer correction and fresh explicit 36-call authority are required before the full v5
  gate; E100, activation, scale, deployment and physical cleanup remain blocked.

## 2026-08-29 — Full v6 live reconciliation behavior passes all 36 attempts

- Repair and preflight: v6 changes only scorer evaluation bytes by canonicalizing noun `release`
  with the existing verb form. V5 and every prior receipt remain immutable. Focused semantic,
  qualification and digest-bound Learning guards pass; Ruff and strict mypy pass. Clean commit
  `090a57e1f647408b73f90ce55fc3c7274cb3efe1` records 18/18 provider-free transport, semantic and
  compiler cases with zero calls and runtime digest
  `2e0dca7496f23847dad4094e8442649c37b5df8a2ed306eaf7f8cb590527ff70`.
- Live execution: the user-authorized full lane used `gpt-5.6-sol` medium for two repetitions of all
  eighteen cases. It consumed exactly 36/36 physical calls with no retries or stop reason. Transport,
  strict parsing and deterministic compiler behavior passed 36/36.
- Raw and adjudicated result: the immutable raw semantic score is 27/36. All nine misses failed only
  required-meaning text matching while owner, exact belief topology, Evidence accounting,
  unexpected-channel checks and compiled operations passed. Digest-bound zero-call adjudication
  records 36/36 company meaning and operational behavior with zero genuine failures.
- Scorer defects: five responses use `ending`; one says approval was granted; two say an overdue
  commitment remains outstanding and not yet provided; and one exact Harbor closure relies on its
  issued belief identity rather than repeating the owner in the reason. No model response changed
  the wrong belief, omitted a required effect, invented an effect or compiled incorrectly.
- Lifecycle: add v6 benchmark/tests/preflight, refreshed zero-call Learning receipts, the immutable
  raw 36-call bundle, adjudication and review. Modify evaluation scoring/runner bytes and closeout
  records only; runtime prompt, provider contract, compiler, State, schema, migrations, composition
  and selectors remain unchanged. Preserve all prior evidence and unrelated user artifacts; delete
  only the clean disposable worktree after verification.
- Boundary: bounded reconciliation behavior is qualified. No further live call is justified for
  this gate. Version the four observed scorer equivalence families and replay these exact 36 outputs
  with zero calls before separately reviewing E100. E100, selector activation, scale, deployment,
  production and physical lifecycle cleanup remain unauthorized.

## 2026-08-29 — Authorized E100 run stops at deterministic E089 compiler and lease defects

- Authority: the user explicitly waived the proposed zero-call reconciliation scorer replay and
  directed the next 100-signal run. The existing frozen E100 runner retained its 180 semantic-call
  cap plus one Learning and one projection call. Selector activation, deployment and production
  remained outside scope.
- Preflight: clean commit `de0784685faf15233f20214e7027b616bf084f2c` passed the complete
  provider-free 100-event infrastructure lane with zero model calls. Runtime digest was
  `9f2536642603dc937c2e7a396e279650e1e57d4bbb012d9d2759105e5ea01183`.
- Live result: 106/106 provider calls succeeded, including five semantic repairs. The retained
  database contains 89 Evidence items, 82 complete assimilation routes, six complete reconciliation
  routes, 77 State effects and 83 State-entry versions. E020/E040/E060/E080 checkpoints ran; ten of
  twelve questions answered and two Q-060 questions ended `semantic_repair_exhausted`.
- Terminal failure: E089 correctly asked to close VL-4's completed review. Its child closure mutation
  was grounded in VL-4 and Helios, while its parent State effect contained only VL-4. Trusted State
  admission rejected the mismatch as `State-entry effect Objects do not match its operations` and
  returned retryable `object_state_changed`.
- Runner failure: the route remained under its five-minute outbox processing lease. The E100 drain
  loop immediately polled, received no claimable result and raised `assimilation route for E089 made
  no terminal progress` instead of handling the retryable lease.
- Diagnosis: a disposable database clone rebuilt the same closure against fresh issued handles and
  reproduced the exact trusted conflict with zero provider calls. The clone was removed; the failed
  source database, dump, all 106 calls and traces remain preserved.
- Boundary: no Learning call, projection, E100 final score or portable live export completed. The
  composition selector stayed unchanged, so the run used the current canonical imperative
  State-only provider path rather than proving the lifecycle-neutral adapter end to end. No live
  rerun is authorized.
- Lifecycle: add and preserve provider-free preflight v9, its run bundle, the failed live bundle,
  diagnosis and review; modify only plan/decision/learning/TODO/current-position records. Runtime,
  benchmark, provider, compiler, schema, migrations, selector and production bytes remain unchanged.
  Delete only the disposable diagnostic clone and clean isolated worktree after verification.

## 2026-08-30 — Repaired E100 completes reliably but fails semantic qualification

- Repair: State CLOSE compilation now computes one final grounded Object set and folds the same set
  into child mutation and parent effect. The evaluation runner uses a one-second workflow lease and
  polls a durable retryable job until reclaimable. Answer support closure remains strict for
  State-only handles but no longer forces unrelated members of a composite State basis when the
  answer cites directly visible Evidence.
- Provider-free proof: direct and referenced closure aggregation, State-only and direct-Evidence
  answer cases, immediate and leased retries, the affected suites, Ruff and strict mypy pass. The
  complete suite's only five failures are intentionally stale digest guards for unrelated frozen
  Learning preflights; they were preserved rather than refreshed. Clean commit `0225642` passed the
  100-event v10 preflight with zero calls and runtime digest
  `ee2b41542d0cee6802353a124d1e04dd2022d0803d0c85ee646325b1b637b367`.
- Live execution: the user-authorized from-scratch run used `gpt-5.6-sol` medium under the unchanged
  180 semantic-call plus one Learning/one projection caps. It completed 100 Evidence events, all
  workflows, five checkpoints, 15/15 answers, Learning, projection, PostgreSQL dump and portable
  export in 119/119 successful semantic calls with two repairs and two question Searches.
- Former failures: Q-060-02 searched once and answered the February LT-7 cause; Q-060-03 answered in
  one call that the delayed snapshot did not regress Atlas. E089 settled as `NO_CHANGE` in this
  trajectory because VL-4 was already not current, so the repaired CLOSE compiler remains
  provider-free proved rather than live re-exercised.
- Semantic result: infrastructure passed but the frozen benchmark failed. There were 38/59 expected
  checkpoint State identities among 76 predicted identities, zero exact typed values, 39/100 exact
  operation sets, zero exact relationship/question-support/Learning signatures and an access failure
  from restricted Beacon history retained under a company-wide execution entry.
- Lifecycle: add the v10 preflight/provider-free bundle, complete failed live bundle, structured
  diagnosis and review; modify semantic admission/runtime, the evaluation-only runner, focused tests
  and closeout records. Supersede only the three demonstrated defects. Preserve all failed runs,
  frozen benchmarks, unrelated receipts, migrations, selectors and databases. Delete only the clean
  disposable worktree after commit. No schema, migration, selector, deployment or production path
  changed.

## 2026-08-30 — Lifecycle-neutral reconciliation becomes the E100 evaluation architecture

- Activation: the world-model runner now records and selects lifecycle-neutral belief
  reconciliation for assimilation and reconciliation events. The frozen public dimensions issue
  new-belief stable-question IDs and constrain compatible owner kinds.
- Self-healing: `referenced_close_only` State carries its complete basis only after exact,
  snapshot-bound, access-checked Retrieval hydration. The boundary is capped at eight Evidence rows
  and 8,000 characters and fails closed. A focused PostgreSQL case repairs an Orion belief
  previously owned by Acme; an unprivileged Beacon case cannot hydrate restricted Evidence.
- Projection: the E100 generative projection call and helper are removed. Actual State versions and
  question receipts compile into the submission deterministically in zero calls; unknown dimension
  identities remain explicitly unmapped instead of being guessed. Historical evaluation lineage is
  restricted to the current access scope.
- Validation: the complete focused reconciliation/provider/Retrieval/world-model/longitudinal matrix
  passes, as do Ruff and strict mypy. A fresh 100-event provider-free run passes every infrastructure
  invariant with zero semantic calls and a successful zero-call projection. The semantic result is
  the expected failing control because its probe model intentionally writes almost no State.
- Full-suite boundary: after the real regressions were repaired, the only remaining complete-suite
  failures are five frozen Learning/shadow preflight receipts correctly rejecting changed runtime
  digests. They remain immutable and were not refreshed.
- Lifecycle: add bounded hydration and stable-question contracts; modify Retrieval, runtime,
  composition, provider, E100 evaluation, tests, public contract snapshot and closeout records.
  Supersede direct State writing and generative projection only in E100. Preserve production
  selectors, other direct-model callers, schemas, migrations, benchmarks, failed receipts and
  unrelated artifacts. Defer a current-byte live E100, exact typed value schemas, relationship and
  Learning projection, production activation, deployment and cleanup.

## 2026-08-30 — Activated lifecycle-neutral E100 fails protocol integration and State recall

- Authority: the user authorized one fresh live E100. The committed-clean runtime was `1a1224b`,
  `gpt-5.6-sol` medium retained the frozen 180-call ceiling, Learning retained one call and
  projection retained a zero-call ceiling. No replay or rerun occurred.
- Completion: all 100 Evidence events, five checkpoints, 15 questions, one Learning call,
  deterministic projection, dump and portable export completed in 126 calls. All questions answered;
  one used Search.
- Infrastructure failure: 109 calls succeeded and 17 were rejected as
  `protocol_belief_reconciliation_response_invalid`. Five assimilation jobs and two reconciliation
  scopes failed, so only 88/93 and 5/7 completed respectively.
- Root cause: the reconciliation provider raises `CodexCliProtocolError`, but the Semantic Loop's
  correction path catches `SemanticModelProtocolError`. The adapter therefore converts a correctable
  response-contract error into `provider_call_failed`; workflow retries receive no issue codes and
  may repeat the mistake. The call logger also drops the diagnostic rejected bytes carried by the
  exception.
- Native semantic result: 19 events produced 23 State versions. The five checkpoints contain 17/59
  expected identities. Dimension precision is 1,000,000 ppm, recall 288,135 ppm and lifecycle
  370,000 ppm. Access, provenance and attribution are each 1,000,000 ppm. The architecture stopped
  creating wrong identities but under-admitted most useful current State.
- Boundary: typed value, relationship and Learning projection zeros remain representation gaps, not
  proof that every underlying answer was wrong. The raw Learning output also made a genuine broad
  zero-to-four-day generalization rather than treating Nova as a counterexample. Promotion,
  production selection and deployment are rejected.
- Evidence: preserve provider-free preflight v11, both run directories, the failed receipt, retained
  database `fyralis_world_model_b2f650874f62`, call/trace logs, export, dump and
  `review-report-v1.md`. The next gate is provider-free protocol translation, rejected-output
  preservation and positive-admission regression; do not rerun E100 first.

## 2026-08-30 — Direct State returns with a lifecycle-neutral and bitemporal contract

- Direction: reverse the benchmark-specific mandatory reconciliation architecture and improve the
  established direct State path at its core. The benchmark must observe semantic behavior rather
  than supply stable-question identities to the runtime.
- Runtime: E100 now calls the direct semantic model for both assimilation and source reconciliation.
  State-only prompt v31/protocol v27 removes lifecycle prediction from ADD and defines ADD, REVISE,
  SUPPORT, CLOSE and NO_CHANGE around one stable independently changing question. Historical
  lifecycle storage remains untouched and defaults to continuous only for byte-compatible physical
  persistence.
- Time: the runner validates bitemporal corpus ordering, advances one injected clock to arrival and
  records event, arrival and processing time separately. Retrieval snapshots now accept the same
  clock. The first provider-free run failed at E003 because E001 State used simulated September time
  while Retrieval used the host's August transaction time; the failed receipt and database are
  retained.
- Proof: focused provider, prompt, State, admission, Retrieval, composition, workflow and world-model
  suites pass. Fresh provider-free run `provider-free-20260830T165251Z` completes all 100 events,
  93 assimilation jobs, seven reconciliation scopes, five checkpoints and 15 questions with zero
  physical calls and no infrastructure failure. Its one diagnostic State entry makes semantic gold
  failure expected and prevents an infrastructure receipt from being misrepresented as quality.
  The first complete suite then found one obsolete lifecycle-bearing compiler transport plus five
  prompt-byte Learning guards. The compiler scorer now ignores lifecycle, versioned zero-call
  preflights v58/v56/v64 pass, and the second complete suite, Ruff, strict mypy and diff checks pass.
- Lifecycle: E100 catalog/adapter selection and the direct lifecycle field are retired. The optional
  adapter, exact referenced-State hydration, schema, migrations, physical lifecycle fields,
  historical receipts and failed databases are preserved. TODO-20260830-057 holds the next small
  live direct-State semantic gate; no live call, E100, deployment or production change occurred.

## 2026-08-30 — Direct-State v2 live gate passes transport but fails perfect semantic identity

- Gate: committed clean `31fd271` versioned the lifecycle-neutral assay/scorer as v2 and removed the
  old receipt implication that a small gate could authorize E100. Provider-free preflight passed all
  fourteen cases with zero calls and runtime digest
  `95c0817a701d917e6178316e91d5228084aec0bdaadcd20653a3e33e8fc1f32d`.
- Live execution: the user-authorized lane used `gpt-5.6-sol` medium for exactly 28 calls, two
  repetitions per case, no retries. All 28 passed transport, strict schema and parsing.
- Raw result: exact owner/dimension/action scoring passed 14/28, so qualification failed. No rerun or
  E100 occurred.
- Review: twelve misses are exact-label/exact-set scorer mismatches under an uncatalogued semantic
  contract. Equivalent labels, valid independent PX-4 support and authoritative current Harbor
  release State were rejected. Twenty-six responses are contract-consistent. Two errors are real:
  one fused Legal dependency into execution status; one used generic execution status for a Quill
  launch dependency.
- Boundary: accept the simpler architecture's substantial improvement but reject promotion until
  independent-question separation is perfect. Preserve raw bytes and review; next work is
  provider-free prompt/scorer repair plus stored-output replay, not another call or E100.

## 2026-08-30 — Stable-question identity is repaired at the general semantic boundary

- Root repair: prompt v33/State-only v32 removes the Project execution-status exception and replaces
  it with one counterfactual separability rule across all State types. Same owner, relation/type,
  identity-defining participants and scope are required for reuse; relevance or causality alone is
  insufficient. Current-State projection and conditional activation are generalized in the same
  semantic factors, with no company, geography, commitment-date or workflow example in the active
  contract.
- Evaluation repair: frozen `semantic_compiler_v2` removes lifecycle metadata, preserves the
  fourteen scenarios and adds two paired controls proving that phase and dependency can change
  independently. Scorer v3 evaluates new ADD identity from bounded dimension-plus-statement meaning,
  retains strict structural and authority checks, and admits only explicitly declared optional
  actions. Evaluator metadata never enters model requests.
- Zero-call proof: all 16 contract-perfect cases pass strict transport/parser/scorer preflight.
  Replay of the immutable 28 live responses passes 26 and rejects exactly SC01 repetition 2 and
  SC05 repetition 1, matching the prior human review. Five versioned Learning/shadow preflights
  pass with zero calls after the prompt-byte change. Ruff, strict mypy, the public contract snapshot
  and the complete repository suite pass. No live call or E100 occurred.
- Lifecycle: add benchmark v2, scorer/assay v3, paired tests and immutable provider-free/replay
  receipts. Modify the shared/direct prompt, public prompt-version default, contract snapshot and
  prompt locks. Supersede the broad execution-status exception and exact-label scorer. Preserve
  schemas, migrations, persistence, bitemporal/access mechanics, physical lifecycle metadata, v1
  benchmark, every old receipt and unrelated artifacts. A fresh 32-call v3 gate, E100, deployment,
  production selection and compatibility cleanup remain deferred under TODO-20260830-057.

## 2026-08-30 — Live v3 fixes broad fusion but exposes ownership and answer-preservation gaps

- Authority: the user authorized the frozen 16-case/two-repetition lane. Clean commit `79e46a5` and
  runtime digest `d91d73c796c2c95e575b0694b99497d5a9e101e68530412009f5345dd589ec44`
  used `gpt-5.6-sol` medium for exactly 32 calls with no retries. The disposable clean worktree was
  source-invariant and removed after execution; unrelated main-worktree artifacts were untouched.
- Result: provider, strict schema and parser passed 32/32. Raw scorer v3 passed 29/32, so the live
  gate failed. The immutable receipt, 32-call log, prompt log and review are preserved under
  `artifacts/evaluation/semantic-compiler-live-v3/runs/20260830Tstable-question-v3/`.
- Fixed boundary: all eight identity-sensitive attempts separated independently changing questions.
  SC05 used a launch dependency twice; SC15 closed dependency while supporting phase twice; SC16
  revised phase while supporting dependency twice; SC01 created separate Legal-approval State twice.
- Remaining defects: both SC01 attempts replaced execution status without retaining the issued
  deployment-review phase. Their `Legal approval status` label was valid, so the scorer rejected the
  right attempts for the wrong reason and failed to inspect revised-answer preservation. SC04 once
  mirrored the same promise under Customer Success and Arbor because counterfactual impact did not
  select one canonical relational owner.
- Boundary: add only review and closeout records now. Do not rerun, start E100 or change production.
  The next provider-free repair is one-relation/one-semantic-locus ownership plus revision-meaning
  scoring and exact stored-output replay under TODO-20260830-057.

## 2026-08-30 — Atomic State identity and canonical relation ownership are repaired provider-free

- Runtime contract: prompt v34/State-only v33 replaces counterfactual impact as the sole owner rule
  with one canonical semantic locus per atomic predicate. It reads an issued question from the
  dimension and complete current answer together, leaves that entry unchanged when Evidence answers
  a separate question, and requires every revision to remain a complete current answer.
- Evaluation: frozen `semantic_compiler_v3` has eighteen cases. SC01 no longer expects a blocker to
  revise an unchanged workflow phase; SC17 proves retained revision meaning and extending support;
  SC18 distinguishes a second recipient predicate from a mirrored copy. Scorer v4 evaluates
  revision statements and support mode and explicitly rejects the SC04 relation mirror. Evaluator
  metadata remains absent from rendered requests.
- Proof: all 18 contract-perfect cases pass strict transport/parser/scorer preflight with zero
  calls. The immutable 32 v3 outputs replay as 29 passes and exactly three failures: both SC01 phase
  revisions and SC04's mirrored promise. The two new cases have no live outputs. Five versioned
  Learning/shadow preflights pass with zero calls; focused tests, the public contract snapshot,
  Ruff, strict mypy and one complete repository suite pass. A disposable clean worktree bound the
  final preflight and replay to commit `c62d877`, runtime digest
  `955ab598294a1f2da918f339404a1bbdbbdef0e673578c67b4757636b09797de`, then remained
  source-invariant and was removed.
- Lifecycle: add benchmark v3, scorer/assay v4, provider-free receipts and prompt-byte preflights.
  Modify only the shared prompt/default, evaluator, tests, public snapshot and closeout records.
  Supersede counterfactual-only ownership, broad-label routing and topology-only revision scoring.
  Preserve State schemas, persistence, bitemporal/access behavior, migrations, optional adapter,
  prior benchmarks, live calls, failed receipts and unrelated artifacts. Nothing is deleted and no
  compatibility path is added. A fresh 36-call v4 gate, E100, deployment, production selection and
  physical cleanup remain separately authorized under TODO-20260830-057.

## 2026-08-30 — Live v4 repairs atomic State while exposing evaluator closure

- Authority and execution: the user authorized the frozen eighteen-case/two-repetition lane. Clean
  commit `c62d877`, runtime digest
  `955ab598294a1f2da918f339404a1bbdbbdef0e673578c67b4757636b09797de` and its matching
  preflight ran exactly 36 `gpt-5.6-sol` medium calls with no retries. Provider, strict schema and
  parser passed 36/36. The source-invariant disposable worktree was removed after receipt capture.
- Raw result: scorer v4 passed 28/36, so the immutable gate is failed. Receipt, prompt log,
  model-call log and digest-bound review are preserved under
  `artifacts/evaluation/semantic-compiler-live-v4/runs/20260830Tatomic-state-v4/`.
- Fixed boundary: SC01 never overwrote the unchanged phase, SC04 never mirrored one promise, SC17
  retained the Security blocker, and SC18 produced the maker promise plus separate recipient
  acceptance. Each result repeated twice.
- Review: seven raw failures are evaluator false negatives. Five reject separately owned Legal
  approval predicates that Evidence directly states and prompt v34 requires the model to admit;
  two reject `accepts`/`acceptance` because the matcher lists only `accept`/`accepted`. SC16
  repetition 1 is the one genuine operation miss: it preserved the correct current dependency but
  used `REVISE` where unchanged meaning requires `SUPPORT`.
- Boundary: reviewed transition compliance is 35/36 and current-belief meaning is correct in 36/36,
  but the raw receipt is not rewritten. Next work is provider-free scorer closure plus a general
  semantic-delta operation clarification and exact stored replay. No rerun, E100, selector,
  deployment or production change is authorized.

## 2026-08-30 — Semantic-delta operation selection is repaired provider-free

- Root repair: prompt v35/State-only v34 chooses the operation from changed answer meaning before
  drafting prose. An explicit restatement of already implied meaning is not a revision, and
  `support_mode=extend` cannot be used merely to clarify an unchanged answer. No type catalog,
  verifier, schema, persistence path or second model is added.
- Evaluator: frozen `semantic_compiler_v4` admits bounded Legal approval predicates that prompt v34
  required and recognizes intended acceptance inflections. It continues to reject undeclared
  extras, mirrored relations, wrong owners, generic fusion and the SC16 wording-only revision.
- Proof: clean commit `f03c497`, runtime digest
  `cbc6bb8939cb81a28f9df95ef55c07e3adc0f27f1efb52b4daa0af6b2ee6ac0c`, passes all
  eighteen contract-perfect cases with zero calls. Exact replay of all 36 v4 live responses passes
  35 and rejects only SC16 repetition 1, matching the review with no model call.
- Wider validation: focused and prompt-consumer tests, public contract, Ruff, strict mypy and five
  refreshed zero-call Learning/shadow preflights pass. The complete suite reached 100% with one
  unrelated PostgreSQL session-count failure; its exact test passed immediately in isolation.
- Lifecycle: add benchmark v4 and versioned receipts; modify prompt, evaluator routing, version
  locks and tests; supersede v3 only as the active evaluator. Preserve every historical benchmark,
  live receipt, schema, migration and persistence behavior. Delete nothing. New live v5, E100,
  selector, deployment, production selection and cleanup remain separately authorized.

## 2026-08-30 — Live v5 fixes operation selection but exposes redundant decomposition

- Authority and execution: the user authorized the frozen eighteen-case/two-repetition lane. A
  clean detached worktree at `d236411`, runtime digest
  `cbc6bb8939cb81a28f9df95ef55c07e3adc0f27f1efb52b4daa0af6b2ee6ac0c`, ran exactly 36
  `gpt-5.6-sol` medium calls with no retries. Provider, strict schema and parser passed 36/36. The
  source-invariant disposable worktree was removed after receipt capture.
- Raw result: scorer v5 passed 34/36, so the immutable live gate remains failed. The receipt, 36-row
  model-call log, 18-request prompt log and digest-bound review are preserved under
  `artifacts/evaluation/semantic-compiler-live-v5/runs/20260830Tsemantic-delta-v5/`.
- Fixed boundary: SC16 revised the changed workflow phase and supported the unchanged Legal
  dependency in both repetitions. The live-v4 wording-only revision did not recur. Every case other
  than SC01 passed both repetitions.
- Review: SC01 repetition 1 satisfies the Cedar transition and adds a separately owned Legal
  approval-status entry. The same bounded predicate is optional in SC16, making this raw rejection
  an evaluator inconsistency. SC01 repetition 2 splits one Cedar blocker-plus-explanation answer
  into two Cedar entries; this is a genuine redundant State-basis error. Reviewed transition
  compliance is 35/36 without rewriting the raw result.
- Boundary: provider-free, align the optional-action policy and add one general smallest
  nonredundant-State rule with a paired independent-predicate control, then replay the immutable
  output. Do not rerun live, start E100 or change selectors, deployment or production without a new
  gate and authority.

## 2026-08-31 — First accepted E100 attempt exposes pre-hydration admission lookup

- Authority: the user accepted live v5's one known nonredundancy limitation and authorized all
  E100 model calls for the next three hours. This does not authorize deployment or production
  changes.
- Preflight: clean detached commit `322defb`, runtime digest
  `1a65b4c35ef65970f873d8886ee79928ce1680d6f4c7bbe6f9a8bc8c085879ac`, completed all 100
  events, 93 assimilation jobs, seven reconciliation scopes, five checkpoints and 15 questions
  with zero calls and no infrastructure failure.
- Failed live evidence: `live-20260830T235333Z` stopped after twelve successful `gpt-5.6-sol`
  medium calls. Trusted admission raised `KeyError` for a valid issued Object handle before the
  twelfth response could write. The retained database, dump, model-call log, traces and failed
  receipt remain authoritative; no automatic replay occurred.
- Root cause and repair: exact referenced-State basis hydration enriched `state.context` and
  `state.exposure`, while `_admission_context` looked Object kinds up in the original
  `request.context`. Admission now uses the frozen hydrated execution context. One regression
  reproduces an extra bound Person absent before hydration and present after it.
- Proof: the regression fails before and passes after the one-line fix. Focused runtime/E100 tests,
  Ruff, strict source mypy, five refreshed zero-call Learning/shadow preflights and the complete
  repository suite pass. No prompt, model-facing State contract, schema, migration, persistence or
  selector changed. A new clean preflight and one fresh live E100 run remain under TODO-20260830-057.

## 2026-08-31 — Fresh E100 exposes adapter hydration in direct composition

- Execution: clean preflight v14 completed the full zero-call E100. Live run
  `live-20260831T001915Z` crossed the former admission crash and completed 110 successful
  `gpt-5.6-sol` medium calls with zero provider/schema/parser failures before infrastructure stopped
  at E095. The failed database, dump, call log, traces and receipt remain immutable.
- Exact failure: E095 touched Atlas, Vega Bank and Vega Renewal and legitimately surfaced nine
  active beliefs owned by other Objects. The referenced-State reader allows sixteen relevant
  entries, but exact basis hydration rejected their aggregate provenance above eight Evidence
  items before issuing call 111.
- Root cause: the application selected direct State but unconditionally injected a dependency
  introduced for the optional reconciliation adapter. Direct referenced closure already has an
  existing no-hydrator regression and grounds CLOSE in current trigger Evidence; historical State
  provenance remains immutable in storage.
- Repair and lifecycle: composition injects exact basis hydration only with an explicitly selected
  `ReconciliationSemanticModel`. Direct State, prompts, storage, access checks, schemas and
  migrations are unchanged. The adapter, its limits, its wrong-owner/access proof, every prior
  receipt and both retained failed databases are preserved. No compatibility mode is added.
- Proof boundary: focused selector, direct closure, hydrated-admission and adapter repair tests,
  Ruff and strict source mypy pass. Versioned Learning E2E v63, Learning runtime v61 and three
  shadow v69 preflights each pass with zero calls; their five digest guards and the complete
  repository suite pass. A commit-bound preflight and one fresh live attempt remain under the
  user's time-bounded call authority.

## 2026-08-31 — E100 v15 completes but exposes a stale-State fixed-point failure

- Execution: clean detached commit `289fca6`, runtime digest
  `29b9338053ba016ee980f046617699025b76794209dc4ca7603964edb1bc46c1`, passed zero-call
  preflight v15. Live run `live-20260831T010731Z` completed all 100 Evidence events, seven
  reconciliation scopes, five checkpoints, fifteen questions, both exports and one Learning call
  in 119/119 successful `gpt-5.6-sol` medium calls. It crossed both earlier crash points, so the
  DEC-228 composition repair is live-confirmed.
- Infrastructure failure: E038 was the sole terminal route. E037 explicitly changes ownership from
  Sales but its frozen binding omits Sales. The model's newer E037-based CLOSE failed target
  grounding; its E038-trigger repair correctly failed temporal regression because the regional
  replica is semantically older. A later reconciliation closes Sales, preserving the final answer,
  but the immutable initial route remains failed at 92/93.
- Semantic result: runtime State emits 71 ADD, 34 REVISE and five CLOSE effects, leaving 66 active
  E100 entries against 14 gold. It captures rich atomic facts and passes access, provenance and
  attribution, but retains fulfilled dependencies, resolved blockers, completed activities and
  superseded commitments. Fourteen questions answer and roughly thirteen preserve core meaning;
  Q-060-02 exhausts Search. Correct Evidence-grounded answers sometimes contradict active State.
- Learning: the one call succeeds structurally and chooses the Legal-to-Platform owner, but folds
  Nova's zero-day in-scope counterexample into a 0-to-4-day rule and treats out-of-scope Relay as
  the counterexample.
- Evaluation boundary: preserve the raw zero canonical dimension/value/relationship/Learning score.
  Deterministic projection intentionally refuses to guess frozen typed identities from free State,
  so those zeroes are not a complete semantic understanding score. Native over-materialization and
  under-closure remain independently real.
- Lifecycle: add v15 preflight/run/review and closeout records only. Source remains the already
  fully tested `289fca6` bytes. Preserve all databases, raw receipts, optional adapter, schemas,
  migrations and historical benchmarks. Before another E100, version E037's binding, prove a
  general minimal-consistent-current-world invariant in a small assay and separately align semantic
  scoring. No prompt repair, rerun, deployment, production selection or cleanup occurs here.

## 2026-08-31 — Current-world fixed point passes its bounded live target

- Implementation: direct-State prompt v36 adds one final current-world check inside the existing
  model call. It examines every affected active entry after decomposition, closes answers that are
  fulfilled, ended, withdrawn or superseded, revises changed answers and preserves independently
  current facts, rules and obligations. No second model, semantic slot schema, migration, storage
  path or architecture was added.
- Benchmark lifecycle: frozen semantic-compiler v4 is preserved. Versioned v5 adds six general
  closure/preservation cases and scorer v6 checks required semantic actions separately from the
  bounded optional set. Frozen world-model v1 is also preserved; `world-model-binding-v2` adds only
  explicitly named Sales to E037's resolved bindings.
- Provider-free proof: clean commit `655bd57a892e4cb1b32d1e2db846f4c517010860` passes all 24
  semantic-compiler cases with zero calls. World-model preflight v17 completes 100 Evidence events,
  93 assimilation jobs, seven reconciliation scopes, five checkpoints and 15 questions with zero
  calls and no infrastructure failure.
- Live proof: `semantic-compiler-live-v6` completed all 48 authorized `gpt-5.6-sol` medium calls
  without a retry or provider/schema/parser failure. Every required action in the six new cases
  passed twice, for 12/12 current-world behavior. The immutable raw result is 44/48. SC19 twice and
  SC22 once were scorer false negatives for valid additional current facts; SC01 once repeated the
  already known redundant same-owner blocker/explanation split.
- Validation: focused tests pass 50/50, Ruff and strict mypy pass, and prompt-byte guard preflights
  for Learning and shadow lanes pass with zero calls. The complete suite reached one expected public
  contract snapshot mismatch after the prompt-version change; the snapshot was regenerated and its
  exact three-test gate passed. Source bytes did not change afterward, so the unchanged full suite
  was not rerun.
- Stop boundary: preserve the raw 44/48 receipt and separate review. No E100 rerun, Learning live
  call, replay, selector activation, deployment or production operation occurred. Decide evaluator
  alignment and the accepted SC01 nonredundancy limitation before the next E100.

## 2026-08-31 — Current-world E100 improves closure but remains semantically unqualified

- Authority and execution: at the user's direction, the evaluator was left unchanged and exactly
  one fresh E100 ran from clean detached commit `0ee5a62`. Provider-free preflight v18 passed first.
  Live run `live-20260831T025906Z` completed 100 Evidence events, 93/93 assimilation jobs, seven
  reconciliation scopes, five checkpoints, 15/15 answers, 119/119 semantic calls, one Learning
  call, the PostgreSQL dump and portable export without infrastructure failure.
- Binding result: `world-model-binding-v2` resolves the E037 omission. Sales's obsolete Acme
  onboarding ownership closes during E037 and E038 no longer fails terminal.
- Lifecycle improvement: ADD falls from 71 to 66, CLOSE rises from five to 22 and final active State
  falls from 66 to 44. Exact operation multisets improve from 45/100 to 49/100, and exact
  owner-plus-operation multisets improve from 36/100 to 40/100. Active State is smaller than the
  predecessor at every checkpoint.
- Remaining failure: gold has 14 final active entries. Orion's breach and incident assessments stay
  active beside healthy/no-incident answers; Vega's delivery commitment and Sales outlook stay
  active after renewal execution; several completed actions remain current State. At E095 the model
  saw the relevant commitment and outlook but added only the execution outcome, proving this miss
  was not a binding or retrieval omission.
- Answers and Learning: all 15 questions state the core requested conclusion on manual review, but
  exact required Evidence sets match only 4/15 and answer/State inconsistency remains. The Learning
  call again includes zero-day Nova in the rule and labels out-of-scope Relay as counterexample.
- Stop boundary: preserve raw scorer failure, database, calls, traces, export and review. No repair,
  evaluator change, replay, second E100, deployment or production selection occurred.

## 2026-08-31 — Mandatory active-State review closes the omission loophole provider-free

- Root cause: E095 proved the model received the stale commitment and outlook but could still return
  a structurally valid response without deciding their currentness. The prompt asked for a global
  fixed point, while the protocol allowed silent omission; trusted code therefore had no missing
  decision to reject.
- Implementation: every active observed entry in direct and `referenced_close_only` context is now
  listed in `required_state_review_entry_handles`. Its owning Object call must contain exactly one
  KEEP, REVISE, SUPPORT or CLOSE disposition. KEEP explicitly asserts that the answer remains
  current and useful; it is not a mutation. Indirect scope permits KEEP or CLOSE only.
- Atomicity and repair: completeness is validated before admission or persistence. Missing calls
  invalidate the whole final response; local conflicts invalidate the affected Object call. Bounded
  repair uses `object_state_review_incomplete`; repeated omission terminates without any write.
- Persistence: review-only calls return `COMPLETED_NO_CHANGE` and create no State version, outbox,
  receipt or support effect. Mutating calls keep the existing bitemporal State and provenance path.
  KEEP reviews do not consume the sixteen-mutation budget.
- Composition: the optional lifecycle-neutral reconciler remains available for cold start, but
  turns with existing required State use direct fallback because the adapter cannot express KEEP.
  No feature flag, dual write, schema or migration was added.
- Compatibility: empty additive request/response fields are removed from historical payload digests,
  preserving frozen replay identity. Frozen diagnostic tests now explicitly record that prompt v37
  is not byte-identical to historical v1 rather than falsely claiming current equivalence.
- Provider-free proof: direct, indirect, support, omission-repair, terminal-no-write, strict-schema,
  parser, CompanyYear, longitudinal State and Learning downstream tests pass. Ruff and strict mypy
  pass. New immutable preflights shadow v72 (three lanes), Learning runtime v64 and Learning E2E v66
  pass with zero physical model calls; their predecessor receipts remain preserved. The complete
  suite reached one expected public-contract snapshot mismatch; after regeneration, all three
  snapshot tests and the standalone contract check pass without another source change.
- Lifecycle boundary: add the review contract and new versioned receipts; modify prompt, protocol,
  provider, trusted admission and provider-free controls; supersede prompt-only completeness;
  preserve storage, migrations, frozen benchmarks, bitemporal history, prior failures and Learning
  synthesized-State authority. Delete nothing. Clean live semantic quality qualification remains a
  separate gate.

## 2026-08-31 — E100 preflight v19 catches a stale provider-free control before live calls

- Gate result: clean detached commit `90594f3` ran the full 100-event provider-free E100 with zero
  physical model calls. Infrastructure failed only `all_93_initial_routes_completed` and
  `all_seven_source_revision_routes_completed`: 74/93 assimilation jobs and 5/7 reconciliation
  scopes completed.
- Cause: the E100-specific probe model wrote its one Orion visibility entry, then returned
  `NO_CHANGE` whenever later turns exposed that entry. Under mandatory review, the response is
  intentionally incomplete because the control omitted KEEP. Nineteen assimilation jobs and two
  reconciliation scopes failed rather than silently accepting partial decisions.
- Repair: version the next target as preflight v20 and make only the probe model emit consolidated
  KEEP reviews for every required issued entry. It remains zero-call and review-only after its one
  diagnostic ADD. Add a focused two-entry coverage regression; change no canonical runtime,
  persistence, prompt, protocol, benchmark or evaluator.
- Preservation: retain `provider-free-20260831T051206Z`, database
  `fyralis_world_model_c992d4258394`, its failed receipts, dump, projection and portable export.
  No live provider call occurred. A clean committed v20 preflight remains mandatory before the
  already authorized single live E100.

## 2026-08-31 — Mandatory review materially shrinks State but fails three semantic routes

- Execution: clean commit `fee8dff`, runtime digest
  `36c395ef11ccbbba80aea83ec8d6c02dcdadbf2e7ac0a357958d897bfd763e14`, passed zero-call
  preflight v20. Live `live-20260831T051551Z` completed 100 Evidence events, five checkpoints,
  15/15 questions, 119 semantic calls, one Learning call, deterministic projection, dump and export.
  All 120 physical `gpt-5.6-sol` medium calls succeeded within the 180-call cap.
- Infrastructure: 91/93 assimilation jobs and 6/7 source-reconciliation scopes completed. E062,
  E064 and E082 ended `semantic_repair_exhausted`; there were no provider, schema, parser, database
  or call-cap failures.
- E062: a strong multi-Object correction was atomically rejected because one Omar-owned CLOSE used a
  Person identity not authorized by current Evidence. The repair returned no calls instead of KEEP,
  so mandatory coverage failed and no partial update wrote.
- E064: an explicitly required KEEP-only review was rejected by direct-target trigger grounding,
  even though KEEP cannot mutate State. The repair omitted the required reviews. This is the one
  demonstrated runtime inconsistency.
- E082: the model used SUPPORT for a `referenced_close_only` VL-4 entry and repeated it during repair;
  the runtime correctly requires KEEP or CLOSE and failed atomically.
- Semantic result: ADD remains 66, CLOSE rises 22 to 35, final active State falls 44 to 31 and every
  checkpoint after E020 is smaller than the predecessor. Vega's commitment/outlook are gone and the
  execution/value remain. Orion's obsolete breach still lives beside healthy State. Gold expects 14.
- Learning and evaluation: Learning repeats the Nova/Relay boundary issue. Access, provenance and
  attribution remain perfect; the unchanged direct-State evaluator still reports zero canonical
  dimension/value/relationship recall and only 230,000 ppm lifecycle correctness.
- Stop boundary: preserve preflight v20, live raw receipts, retained database
  `fyralis_world_model_a772dbd1143a` and `review-report-v1.md`. Do not replay or rerun. Fix KEEP-only
  admission provider-free and qualify the two repair behaviors in a small assay before seeking new
  E100 authority.

## 2026-08-31 — Review authority is separated from mutation authority provider-free

- Runtime repair: direct-target trigger grounding now runs only when an Object-State call contains
  ADD, REVISE, CLOSE or SUPPORT. KEEP-only review bypasses that mutation-specific check but retains
  active-handle, owner, scope, version and mandatory-coverage validation. It creates no State
  effect, support edge, receipt or version.
- Repair contract: prompt v38/state-only v37 tells the model never to omit a required review after
  an unauthorized Person-bearing mutation, and to replace an indirect SUPPORT/REVISE/ADD with CLOSE
  only when the answer ended, otherwise KEEP. Frozen valid siblings remain preserved.
- Reproductions: a direct KEEP whose owner is absent from trigger binding now completes with no
  effect; the same unbound ADD remains rejected. Scripted end-to-end cases matching E062 and E082
  each enter semantic repair, replace the invalid action with KEEP, finish
  `COMPLETED_NO_CHANGE`, create zero receipts and retain State version 1.
- Proof: all focused reproductions, complete trusted-admission, prompt and runtime-loop files,
  version-sensitive diagnostics, public snapshot tests, Ruff, strict mypy and standalone snapshot
  verification pass for the touched core source. Prompt bytes and the generated public snapshot
  advanced together. The complete repository run's only failures were the five expected immutable
  current-byte receipt guards. New provider-free shadow v73 in all three lanes, Learning runtime
  v65 and Learning E2E v67 receipts pass with zero physical calls, and the exact five guards pass.
  The pre-existing Learning E2E reference-model decorator annotation is recorded outside this
  runtime behavior proof rather than changing unrelated shared helper bytes.
- Lifecycle: modify one admission predicate and versioned repair text; add tests and refresh the
  generated snapshot. Add no schema, migration, compatibility path, evaluator or benchmark rule;
  delete nothing and preserve every failed E100 artifact. No provider call or E100 rerun occurred.

## 2026-08-31 — Closure reuses the issued entry's established identity

- The fresh E100 trace showed that the model's first Orion and Atlas recovery decisions correctly
  closed Omar-owned assessments, but the new Evidence did not repeat Omar and the runtime converted
  those closures into KEEP.
- Trusted admission and the persistence recheck now authorize names already grounded by the exact
  predecessor entry during CLOSE. The new Evidence must still be current and overlap the target or
  a predecessor-grounded Object; a new Person remains unauthorized.
- The existing E062-shaped runtime case now closes in one call with no repair, while the E082-shaped
  indirect SUPPORT still repairs to KEEP. Seven focused cases, Ruff and touched-source mypy pass.
  No prompt, schema, migration, evaluator, benchmark or full repository suite changed or ran.
- The next semantic gate remains a clean zero-call E100 preflight followed by one fresh live E100.
  Subsequent scale execution uses the established width-20 CompanyYear batch path rather than
  per-signal model calls.

## 2026-08-31 — Relational existing-State authority is unified provider-free

The predecessor-only closure repair revealed one deeper contract mismatch: a current signal can
semantically affect an exact belief stored under another Object, but several runtime gates still
required the signal to bind directly to that owner. The provider payload also omitted the indirect
scope, so the model did not receive the same authorization contract enforced by trusted code.

The direct runtime now emits `affected_existing` for bounded active entries selected through overlap
between current trigger Objects and established entry provenance. That scope permits KEEP, REVISE,
SUPPORT and CLOSE of an issued entry but never ADD. Required review, admission and persistence share
the same scope and basis-authority functions. The provider sees the scope, and one active normalized
dimension cannot be closed and recreated in the same turn; a continuing stable question changes by
REVISE on its existing bitemporal lineage.

Focused direct-State tests, 71 optional-adapter compatibility cases, Ruff and strict source mypy
pass. The complete suite ran once: 1098 ordinary tests passed and six generated-byte guards failed
as expected. After versioned immutable zero-call preflight and public-snapshot refresh, those exact
six guards pass. E100 provider-free preflight v23 completed all 100 pre-bound events with zero
physical calls. No live model call ran, and this pre-bound runner is not the user-required natural
ingestion/retrieval full-system test. TODO-20260831-058 owns that next width-20 qualification;
TODO-20260831-059 owns removal of the historical close-only compatibility contract.

## 2026-08-31 — Natural-ingestion full-system E100 passes on development bytes

The missing end-to-end boundary was not another State prompt. The CompanyYear executor still used
fixture `signal.entity_ids` to decide which catalog names to submit to Object resolution, so the
otherwise broad runner bypassed the identity-discovery problem it claimed to test. Ingestion now
scans normalized Evidence against the public catalog, preserves ambiguous candidates for the real
Object Registry and resolves provider-native authors from their source locator. Fixture target IDs
remain available for evaluation but no longer direct runtime binding.

The provider-free full-system gate starts from 100 routine provider-native records and one valid
source revision without copying oracle or checkpoint files. It creates five durable width-20
assimilation batches, reconstructs the executor after 40 signals, verifies discovered multi-Object
bindings, runs authorized and unauthorized Retrieval probes, requires a searched answer to cite
retrieved Evidence, asks a State-backed question, invokes one real Learning selection and exact
terminal replay, then exports and dumps the retained PostgreSQL tenant. A bounded deterministic
semantic control supplies structure without reading gold and records zero physical model calls.

Four development attempts are preserved. The first exposed an over-specific expected citation in
the harness; the second exposed both an invalid proof-query column and non-batchable slice members;
the third showed that the control delegated the post-Search turn and therefore created no connected
Learning cohort. The fourth passes every invariant: 100 assimilation routes, one reconciliation,
five batches of 20, restart recovery, access non-leakage, searched citations, one Learning request
and replay. The repository suite's only five failures were expected stale current-byte Learning
receipt guards; versioned zero-call refreshes pass. Preflight v1 then revealed that end-of-run Git
status includes its own artifacts, so v2 captures starting status before creating output. Clean
commit `fea7ac0` passes again from a detached worktree with runtime digest `215cc71c`, receipt digest
`03281c0a`, an empty starting dirty-path set and retained database
`fyralis_full_e2e_100_9cf449df7e6f`. Live-model qualification remains a separately authorized gate.

## 2026-08-31 — Full-system live E100 completes but does not qualify Search or Learning

Clean commit `d89b965`, runtime digest `cbc8fbf1`, passed the live-capable provider-free preflight
before the one authorized `gpt-5.6-sol` medium run. The frozen lane allowed 39 semantic calls plus
one Learning call. It used eight successful semantic calls and no Learning call; there were no
provider, schema, parser, database, workflow or cap failures.

All 100 routine signals and the revision were naturally bound and processed. Five batches of 20,
restart at 40, 404 resolved binding decisions, five assimilation workflows, one reconciliation
scope, access isolation, two cited answers, portable export and database dump succeeded. Live State
formed 32 ADD, 40 REVISE, four SUPPORT, zero CLOSE and one KEEP decisions. It ended with 32 active
entries across 31 Objects, primarily one revised workflow-status lineage per Project.

The raw gate failed two invariants. First, the exact source answer correctly cited Retrieval-exposed
Evidence but needed no model-requested Search because bootstrap already returned that record; this
is an assay coverage miss, not a Retrieval correctness failure. Second, Learning deterministically
found no bounded connected cohort with three independent Objects. Seventy-one of 72 State versions
were grounded to one Object. The provider-free control had manufactured reciprocal Project/Vendor
relations from co-occurrence, while the live model correctly avoided that unsupported inference.
Thus the selected routine slice did not naturally satisfy Learning's topology precondition.

Preserve receipt digest `d83b598a`, retained database `fyralis_full_e2e_100_f3447c36bcf8` and
`review-report-v1.md`. Do not weaken Learning eligibility, invent relations or rerun automatically.
The smallest next gate is a versioned natural slice with genuine connected trajectories and a
question that requires Search beyond bootstrap.

## 2026-08-31 — Full-system v2 fixture passes development provider-free qualification

V2 preserves the failed v1 run and changes only benchmark selection and its deterministic control.
It uses 97 routine provider-native records plus three existing unrestricted long documents whose
text explicitly connects three Projects to one Vendor. The documents occupy ordinals 20, 40 and
100, preventing mandatory context from exceeding the unchanged bootstrap cap. The exact
source-report question activates raw-Evidence Search.

Early zero-call attempts are preserved under temporary run roots: placing three and then two long
documents in one batch caused `mandatory_trigger_set_too_large`; later controls exposed that the
generic provider-free answer heuristic preferred unrelated State over the exact searched Evidence.
The final control reads the complete issued bootstrap-plus-Search Evidence and mechanically cites
the exact phrase. A full development run then passes every invariant with five batches of 20,
restart, revision, 539 natural bindings, access isolation, one Search, six reciprocal State
transitions, one Learning request, terminal replay and zero physical calls. Clean committed-byte
preflight and the user's authorized single live rerun remain; no runtime semantic repair or scale run
is implied.

## 2026-08-31 — Full-system live v2 fixes Search and exposes a Learning representation conflict

Clean commit `d4686ad`, runtime digest `38e33bb6`, ran the single authorized `gpt-5.6-sol` medium
v2 qualification. All eleven semantic calls succeeded. The run processed 100 assimilations and one
revision in five width-20 batches, restarted after 40, resolved 539 bindings, passed access
isolation, performed mandatory source Search, returned two correct cited answers and preserved the
database, dump, export and exact Learning replay.

The raw receipt passes 12/13 invariants. State formed 39 ADD and one REVISE version across 21
Objects. It was substantially richer than the v1 status-only result and included correct
dependencies, acceptance criteria, review status, measurements, investment, schedule disagreement,
obligations and owners. It created correct Vendor-grounded dependency entries for Project BC87A6
and Project 4E0571, but no Project 111218 dependency and no Vendor 3B4E36-owned reciprocal entry.
Learning inspected 40 transitions, found no bounded three-owner reciprocal cohort and made no call.

The deepest conflict is now explicit: canonical State assigns each question one owner and forbids
mirroring, while Learning eligibility requires mirrored owner/connector rows. Preserve receipt
digest `52ab2878`, database `fyralis_full_e2e_100_432e6eda865d` and `review-report-v1.md`. Do not
rerun or change the model prompt to duplicate State. Resolve the Learning representation boundary
provider-free before any further live or scale qualification.

## 2026-08-31 — Learning selector consumes canonical grounded State directly

The minimal repair removes only the reciprocal connector-owned State precondition. Three distinct
canonical owner Objects whose observed State is grounded to one eligible connector now form a
Learning cohort directly; the request contains only those owner trajectories. The three-owner
threshold, access and provenance visibility, connector allowlist, deterministic bounds, admission,
checkpointing and replay remain unchanged. No schema, migration, State prompt, Learning model
contract, provider call or full-system run changed.

The focused Learning runtime suite passes eleven tests. It now proves that three canonical owner
rows invoke exactly one Learning request without connector-owned mirrors, while two owners invoke
zero calls; Ruff and diff checks pass. The prior live-v2 State still contains only two qualifying
Project relations, so recovering its omitted third relation remains a separate live-assimilation
question under TODO-20260831-058.

## 2026-08-31 — Canonical Learning selector reaches one live width-20 request

Commit `9b93ce3` added a bounded wrapper around the established full-system runner. Its input contains
seventeen ordinary provider-native records and three compact explicit Project-to-Vendor records in
one true batch of 20. Runtime binding starts from normalized text and the public catalog; evaluation
entity IDs are not binding instructions. A clean provider-free rehearsal passed with exactly three
Project-owned dependency entries, zero Vendor-owned mirrors, one Learning request and zero physical
calls.

The authorized clean live run then passed every structural invariant in six successful calls: five
semantic and one Learning. It resolved all 21 native deliveries, completed the batch and revision,
exercised Retrieval plus Search, protected restricted Evidence, answered both questions, formed all
three Project dependency entries and issued a Learning request containing only those three Project
trajectories. Exact terminal replay made no second Learning call. The earlier missing-third-relation
failure did not recur.

The source text also explicitly said the Vendor owned each dependency, and live State therefore
formed three corresponding Vendor-owned entries. Their absence is not live-proven by this input,
although the selector excluded them and focused/provider-free controls prove they are unnecessary.
The Learning model proposed a sensible descriptive aggregate but used every supplied trajectory as
basis, leaving no independent falsification case. Trusted admission rejected it with
`missing_independent_counterexample_search` and wrote no synthesized State. Preserve receipt digest
`1673dd89`, retained database `fyralis_full_e2e_100_95c8a118153b` and `review-report-v1.md`. Do not
weaken admission or rerun automatically; durable Learning requires a separately designed
falsification-rich cohort.

## 2026-08-31 — Direct State separates Evidence presence from claim authority

The 100-signal review found that the direct provider saw source descriptors but not the exact
native signal-type definitions already carried by Retrieval. State ADD/REVISE also had no explicit
epistemic form, so trusted admission proved citation, binding, identity and time while leaving the
promotion from report to company fact entirely to prompt compliance.

Signal catalog v2 now gives each native projection a conservative single-record ceiling. The
trusted runtime places the applicable definitions in `SemanticTurnRequest`; the provider no longer
loads the Evidence component directly. Strict output requires `governing_fact`,
`attributed_report` or `qualified_synthesis`. Admission rejects report-only overclaims and
same-source synthesis, and it makes the latter two forms visible in persisted State with no schema
change. The provider-free CompanyYear control and preserved optional reconciler now declare forms;
historical programmatic fixtures retain one bounded omission compatibility path.

Focused authority, exact schema/parser, optional reconciliation, architecture, Ruff, strict mypy
and database-backed runtime/CompanyYear gates pass. The one complete suite run exposed six stale
current-byte preflights and an unchanged Learning E2E selector/fixture mismatch; repair-specific
failures were corrected and their focused gates pass. No historical receipt was overwritten, no
live model ran and no production selector changed.

## 2026-08-31 — CompanyYear runs Scientific Learning automatically after durable assimilation

Scientific Learning v4 is no longer an explicitly invoked benchmark tail. When a
`scientific_learning_model` is composed, CompanyYear now schedules discovery after every durable
assimilation drain, derives a deterministic frontier from the execution and committed ordinal,
freezes the authorized Retrieval snapshot in the execution journal and processes every bounded seed.
Completed checkpoints replay semantically without model calls. A Learning failure is journaled and
stops the execution after the already committed Evidence and State remain durable; it is never
misreported as a signal failure or allowed to rerun assimilation.

The full-system E100 runner now uses only that production orchestration path. Clean preflight v2 on
commit `141e873` processed 100 native signals plus one revision in five width-20 batches, reconstructed
the executor, exercised Retrieval and Search, recorded six automatic frontiers/checkpoints and
replayed with zero additional requests or physical calls. The natural corpus yielded no hypothesis
seed: six observed versions leave two versions beyond the last eligible three-version checkpoint,
which is valid bounded Learning state. Focused tests also prove multi-seed snapshot reuse, exact JSON
snapshot recovery and post-commit failure semantics. The affected 70-test regression slice, Ruff and
strict mypy pass. One complete suite was run once; its 51 failures were stale current-byte guards and
compatibility expectations exposed by the change, and every failed file passes after the targeted
repairs. The complete suite was not redundantly rerun.

Lifecycle: add automatic discovery/checkpoint orchestration and exact journal-event recovery; modify
the E100 runner and compatibility fixtures; supersede explicit E100 invocation of the historical
Learning loop. Preserve the old loop and all immutable receipts as historical compatibility. Add no
schema, migration, background scheduler, State contract, Learning prompt or production deployment.
Live discovery and admitted learned-belief quality remain unqualified under TODO-20260831-061.

## 2026-08-31 — Automatic Learning live gate exposes a State-substrate mismatch

A new compact width-20 assay supplied eight completed readiness episodes: three ownerless waits,
three owner-assigned prompt approvals and two explicit exceptions. The clean zero-call control on
commit `0933bdc` mechanically wrote all eight episodes as observed State, discovered one hypothesis,
reviewed all eight independent trajectories, admitted one qualified synthesized belief and replayed
without calls. That establishes the orchestration, falsification, admission, persistence and replay
mechanics only.

The single authorized live run on the same committed bytes completed assimilation, revision,
Retrieval/Search, two cited answers, export and replay in five successful physical calls. The live
assimilation response explicitly recognized the inputs as dated completed episodes and returned
`NO_CHANGE` because none was a non-archival current Object answer. This is correct under the active
State contract. Zero observed State versions left both automatic Learning checkpoints at `no_work`,
so no discovery or hypothesis call occurred and the semantic gate failed.

The deepest mismatch is now proven: reusable Learning needs historical episodes, while current State
intentionally excludes archival episodes and Scientific Learning v4 reads only observed State-entry
versions. Do not weaken State or hand-author episode State to make the gate pass. Preserve the live
receipt, five-call log, database, dump, export and review. No retry or runtime repair is authorized;
TODO-20260831-061 must first define the smallest evidence-grounded historical-observation input for
Learning.

## 2026-08-31 — Chronological State history reaches automatic Learning provider-free

The historical-episode assay failed for the correct reason: completed archival records never became
current State. The smallest independent proof now supplies the same eight readiness comparisons in
chronological order. Batch one establishes eight current `awaiting approval` answers; batch two
changes those same stable questions to `approved and awaiting deployment`, retaining the observed
approval duration and ownership condition. The normal State contract therefore produces eight
ordered `ADD -> REVISE` histories without `RECORD_HISTORY`, prompt exceptions or runtime changes.

The development provider-free v2 run processed 40 signals in exactly two batches of 20, restarted
at the
batch boundary, reconciled one independent source revision, exercised Object binding,
Retrieval/Search, cited answers, access isolation, export and database preservation. Automatic
Learning dismissed the pending-only frontier at ordinal 20, then consumed eight exact two-version
trajectories at ordinal 40, tested one hypothesis, admitted one noncausal synthesized belief with two
counterexamples and replayed with zero additional calls. All receipt and semantic-quality checks
pass with zero physical provider calls.

Lifecycle: add one versioned evaluation runner and preflight; make reused full-system invariant
labels reflect configured counts. Preserve the earlier failed live assay, every generated run
bundle and the deferred historical `RECORD_HISTORY` direction. Modify no runtime, prompt, schema,
migration, State contract, Learning contract or deployment selector. The separate bounded live gate
is recorded below.

## 2026-08-31 — Chronological automatic Learning passes live with semantic decomposition

A clean provider-free preflight and one live run executed from commit `68cec22` with identical
runtime digest `119e6c21`. The live run used seven semantic and seven Learning calls. It passed all
full-system invariants: 40 signals in two batches of 20, restart, source revision, open-world Object
binding, Retrieval/Search, cited answers, restricted-Evidence isolation, automatic checkpoints,
PostgreSQL preservation, export and call-free replay.

Live assimilation represented each Project with two independent questions rather than copying the
control: approval status and rollback-owner assignment. All eight approval entries revised in place,
while the eight ownership entries remained stable. Automatic Learning tested three hypotheses. It
falsified one ownership-gating claim through Search, admitted one cautious noncausal belief that
ownership alone was insufficient for immediate approval, and opened an Investigation rather than
inventing a shared post-approval deployment gate.

The raw full-system receipt passed. Quality adapter v1 returned false because it required the exact
control dimension and a frontier sequence of 8-to-16; live semantic decomposition produced sixteen
initial entries, one synthesized version and eight later revisions. Preserve the false adapter
result and use `review-report-v1.md` as the versioned adjudication. No runtime, prompt, schema,
migration or selector changed after the run, and no retry occurred.

## 2026-08-31 — Multi-source automatic Learning pilot is staged without widening the runtime

The next pilot keeps the proven automatic CompanyYear path and scales its evaluation envelope to
200 assimilations in ten exact batches of 20, followed by one independent source-revision probe. It
retains the eight chronological `ADD -> REVISE` lineages inside the first two batches, then subjects
the same runtime to 160 further provider-shaped records. The selected input spans 45 source systems,
including Slack incident channels, Jira-shaped issues, executive email, Notion-shaped wiki and
Google-Docs-shaped documents. This is broad source plumbing plus controlled Learning coverage; the
underlying selector remains routine-heavy and does not cover the richer natural conflict, duplicate
and story-arc distribution of the frozen company-demo corpus.

A pre-live audit found that observed `CLOSE` versions were eligible for Learning while persistence
correctly stored their statement as null. The non-null Learning contract would therefore fail while
constructing either a frontier or trajectory. The smallest repair derives Learning-visible closure
meaning from the already persisted dimension, close disposition and close reason and rejects every
other missing statement. A PostgreSQL test now persists a real `ADD -> REVISE -> CLOSE` trajectory,
passes it through hypothesis construction and proves terminal replay makes no further model call.
There is no migration, prompt, State write change, compatibility flag or second architecture.

The development 200-signal rehearsal completed all ten batches, eleven Learning checkpoints,
revision, Retrieval/Search, access isolation, export and dump with zero physical calls. One earlier
run exposed an ambiguous source-detail target at this larger prefix; the runner now selects a
project/status phrase unique across all worker-visible records, including the revision. The stable
rehearsal then reached final preservation and correctly refused to overwrite the differing immutable
v1 preflight created by that earlier run. Preserve both development bundles. Qualification must use
a fresh versioned preflight from committed clean bytes, followed by at most one live execution and a
separate semantic review; the mechanical wrapper alone cannot approve a learned belief.

Lifecycle: add one evaluation-only 200-signal wrapper and a nullable-closure Learning projection;
modify the shared evaluation selector to choose a globally unique source-answer target and make the
chronological cohort scale-safe; preserve every migration, prompt, schema, State contract, prior
runner and immutable artifact. Supersede nothing in production. Leave the richer natural 200-signal
company simulation, historical episode substrate, deployment and production operation deferred
under their existing gates.

## 2026-08-31 — The 200-signal source question is made unambiguous without exposing its answer

The first clean committed-byte preflight completed the entire runtime but failed only the inherited
`answer_used_search_discovery` assertion. The question named a globally unique Project/status pair,
yet bounded Search returned four higher-ranked generic status records and the provider-free answer
cited one of those instead. Uniqueness in the full corpus does not guarantee inclusion in a bounded
result set. The evaluation question now names the public source descriptor as well as the
Project/status pair, matching a normal source-audit request while withholding the record content,
Evidence ID and expected answer. Runtime Retrieval, budgets and answer authority remain unchanged.

## 2026-08-31 — The bounded 200-signal live pilot fails safely at ordinal 20

Clean preflight v3 on commit `c3f7981` passes all structural checks with zero calls: 200
assimilations in ten exact width-20 batches, one revision, 45 source systems, eleven automatic
Learning checkpoints, eight `ADD -> REVISE` histories, real Search/citation, access isolation,
export and call-free replay. One live run then used the identical runtime digest and stopped after
four physical calls without retry.

The first 20-signal batch committed correctly. Eight Projects received independent approval-status
and rollback-owner entries, one Vendor received a six-source attributed operator-role entry and the
other twelve routine records produced no State. All 80 bindings resolved. Automatic discovery
queued two useful falsifiable hypotheses, and the first hypothesis correctly searched for a reversal
before learning. Search found assigned-owner Projects still awaiting approval.

The post-Search response failed `trajectory_assessments.4:value_error`. Index four is the Vendor
operator-role trajectory: outside the Project population but material context for the shared
workflow. Selection includes it, the prompt asks material context to receive a basis role, and the
typed contract forbids every role on an out-of-population trajectory. Structured transport cannot
enforce that Pydantic cross-field rule, no Learning correction turn exists, and the failed-call log
discarded the exception's diagnostic response bytes. Seed one remains `testing`, seed two remains
`queued`, the checkpoint is 17 and no terminal outcome or synthesized State exists. The journal,
retained database, dump, failed receipt and versioned semantic review are authoritative.

This run does not qualify signals 21–200, revision, restart, questions, access probes, export or
replay live. No production runtime, deployment selector or benchmark expectation changed, and no
resume or rerun is authorized. The next repair must first align selection, prompt and contract on
how non-population context is represented and preserve rejected diagnostic bytes.

## 2026-08-31 — Scientific Learning v5 separates context from episode support

The smallest aligned repair keeps the bounded trajectory selector and gives the model one explicit
way to describe useful non-population orientation. An out-of-scope trajectory may now carry the
exclusive `context` role plus its reason. Trusted validation forbids context from coexisting with
`basis`, `comparison`, `falsification_test` or `counterexample`; therefore the existing exact-role
admission path cannot count it as independent support, use it as Investigation seed Evidence or
copy it into synthesized-State lineage. The prompt now distinguishes population episode evidence
from shared workflow/environment context instead of asking both to be basis.

The semantic contract advances from scientific v4/prompt v5 to v5/prompt v6. Forward-only migration
018 permits new v5 batches while retaining every historical version, and seed claiming joins the
parent batch contract so queued/testing v4 work cannot cross the boundary. The provider schema,
safe validation diagnostics, provider-free Learning producer and public contract snapshot are
updated. The full-system live wrapper now records rejected diagnostic response bytes instead of
discarding the only exact failed output.

Focused provider-free proof covers the exact Search-then-terminal request with Project episodes and
non-counting workflow context, successful learned-belief admission with exactly two Project basis
episodes, exclusion of every context State version from receipt and synthesized lineage, provider
schema/parser round-trip, old-seed isolation, migration replay, call-free terminal replay and raw
diagnostic logging. Ruff and contract snapshot checks pass. No model call, large preflight, retained
run mutation, deployment or production change occurred.

Closeout validation ran the complete repository suite once because the change crosses a shared
contract and migration. Every functional test passed. Six immutable live-preflight tests correctly
rejected the changed runtime digests; their historical receipts were not rewritten. One unrelated
0.2-second provider process-group test initially timed out before its helper wrote a PID file and
passed immediately in isolation. The focused affected files then passed in full with only the known
full-system frozen-preflight check excluded. Strict mypy on both changed source modules, Ruff,
migration replay, public-contract regeneration/check and `git diff --check` pass.

The audit also found a separate deeper boundary: current `episode_id` follows State-entry identity,
so two State questions on one Project can be miscounted as two real episodes. That is not required
to repair the Vendor-context crash and is deliberately not hidden inside this patch. It remains
explicit under TODO-20260831-063 before production reliance on automatic learned-belief admission.

## 2026-08-31 — The v5 pilot crosses the context crash and exposes neutral population membership

A corrected clean provider-free preflight on commit `a83049a` completed 200 assimilations in ten
exact width-20 batches, one revision, 45 source systems, eleven Learning checkpoints, terminal
Learning, export and call-free replay with zero physical calls. The evaluation-only classifier was
first narrowed to the stable Vendor operator-role State question so Project statements that merely
mention the shared workflow remain episode evidence.

One fresh live run used the identical commit, runtime digest and frozen preflight. It committed 40
Evidence items in two batches and made nine physical calls: two successful semantic calls and seven
Learning calls, of which six succeeded. The first two seeds ended as cautious, resolvable
Investigations. Two Learning Searches executed. Eight Project approval-status entries revised in
place from awaiting approval to approved and awaiting deployment; their rollback-owner and review
activity questions remained separate, and no duplicate status lineage appeared.

The seventh Learning call proposed another cautious Investigation, but failed closed because one
Project rollback-owner trajectory was assessed as `population=in_scope`, `roles=[]`. The Project
belonged to the hypothesis population while that particular State question was neutral to the
post-approval deployment-dwell claim. Scientific v5 incorrectly equates population membership with
evidentiary contribution and requires every in-scope item to carry a scientific role. The exact raw
response is preserved in the failed-call log, confirming that diagnostic-byte retention works.

No retry or resume occurred. Signals 41–200, restart, revision, final questions, access probes,
export and replay remain unqualified live. TODO-20260831-064 owns the smallest follow-up: permit an
assessed in-scope trajectory to have no role while keeping context exclusion and every admission
minimum unchanged. Trusted episode identity remains separately deferred under TODO-20260831-063.

## 2026-08-31 — Neutral in-population State questions become explicit and non-counting

The smallest repair removes the one contradictory validator clause that required every in-scope
trajectory to have a scientific role. An issued trajectory may now remain `in_scope` with
`roles=[]` when its Object belongs to the tested population but that particular State question is
orthogonal to the condition, comparison and outcome. It is still assessed exactly once. Prompt v7
forbids excluding it or inventing a scientific role merely to satisfy accounting.

No new role, provider-schema shape, database migration or admission branch was added. Existing
trusted accounting already derives support, falsification, counterexamples, independent episodes,
Investigation Evidence and synthesized lineage only from explicit roles, so neutral entries remain
non-counting automatically. Context stays exclusive to out-of-population orientation, and every
learned-belief minimum remains unchanged.

Focused proof accepts the preserved twelve-assessment live Investigation through the actual Codex
provider parser, checks that roles still have no transport minimum, and admits a learned belief from
exactly two basis trajectories while excluding the neutral trajectory and its State versions from
every trusted receipt set. Ten selected semantic tests, two selected provider tests, Ruff, public
contract regeneration/check and `git diff --check` pass. No broad suite, provider call, preflight,
retained-run mutation, resume or live rerun occurred. TODO-20260831-063 still owns trusted episode
identity, and any fresh live qualification requires separate authorization.

## 2026-09-01 — Neutral Learning passes live; an obsolete eight-basis adapter stops ordinal 140

A clean prompt-v7 provider-free preflight completed all 200 assimilations, ten exact width-20
batches, restart, revision, Retrieval/Search, access isolation, automatic Learning, export and
call-free replay with zero physical calls. One separately authorized live run used the identical
commit `c3afefa`, runtime digest and source bytes. It durably processed 140 signals from 43 source
systems in seven batches, recovered at ordinal 100 and made twenty successful provider calls: eight
semantic and twelve Learning.

The neutral-member repair was exercised directly. At the ordinal-140 checkpoint, Learning call 11
marked one rollback-owner State question `in_scope` with an empty role set, explained that it did
not constrain the cross-system status hypothesis, and successfully admitted a learned belief from
three other Project trajectories. The trusted receipt and synthesized State lineage exclude the
neutral trajectory and its versions. Three earlier cautious Investigations and four real Learning
Searches also completed.

The next seed returned a coherent twelve-assessment learned belief with eleven distinct Project
bases, one neutral trajectory and two explicit counterexamples. Provider parsing succeeded. The
new Scientific contract permits twelve issued trajectories and asks every materially constraining
item to be basis, but compilation still crosses the older `LearningModelOutput` and
`ShadowLearningProposal` eight-basis ceiling. Pydantic rejected eleven after the provider call, the
automatic checkpoint failed closed and CompanyYear stopped at `next_ordinal=141`. One seed remains
testing and one queued; the prior learned write is durable.

The retained database, failed receipt, raw call logs and dump are authoritative. No retry or resume
occurred. Signals 141–200, revision, questions, negative access probe, export and replay remain
unqualified live. TODO-20260901-065 owns the smallest alignment to twelve; TODO-20260831-063 remains
the separate trusted-episode-identity boundary.

## 2026-09-01 — Scientific Learning v6 closes the adapter, capacity and owner boundaries

The ordinal-140 response exposed a chain rather than one bug. Aligning the old eight-basis adapter
to the canonical twelve would have immediately failed again because its eleven bases expand to
seventeen Evidence while synthesized State intentionally remains bounded at sixteen. The deeper
audit also found that Scientific Learning authorized whatever owner the model selected by moving it
to the front of the legacy owner list; the already-admitted portfolio rule therefore lived on an
arbitrary Project.

Scientific Learning v6/prompt v8 now aligns the active trajectory adapters to twelve and the legal
two-episode minimum, but writes only when the exact basis is representable and trusted structure
derives ownership. Over-cap or closed bases terminalize as durable non-writing outcomes. ADD needs
one unique shared grounded organization/system/other connector across at least two basis-owner
Objects. REVISE/CLOSE inherit the active target owner, and current synthesized State is re-read
before admission. No basis trajectory, State version or Evidence item is silently dropped.

The same focused repair prevents Search from evicting original trajectories at capacity, bounds the
model-facing copy of long Search Evidence, accepts a true CLOSE without invented statement text,
uses one transitive support closure for synthesized EXTEND construction and validation, and removes
Fyralis-as-company wording from the prompts. Migration 019 isolates v6 from retained v5 work; the
public snapshot is refreshed. Focused PostgreSQL/runtime/provider/migration tests, Ruff, strict
mypy, contract snapshot and diff checks pass. No broad suite, provider call, preflight, resume or
live run occurred. Historical evidence is preserved; fresh qualification and production recovery
remain separate gates.

## 2026-09-01 — Scientific Learning v7 separates Investigation routing from ownership

The next bounded live execution reached 120 durable signals in six exact batches and crossed the
ordinal-100 restart. It then returned a semantically complete Investigation whose
`focus_object_ids` was empty: no issued Object naturally owned the cross-Object conclusion. The
provider schema permitted that value, but the conditional output validator treated the empty list
as incomplete and stopped the automatic checkpoint. The preserved response showed no scientific
reasoning defect.

Scientific Learning v7/prompt v9 now accepts that representation. If the model supplies focus
Objects, they must still be issued. If it supplies none, trusted runtime derives a deterministic
sorted set of up to eight routing Objects from the assessed basis trajectories before opening the
Investigation. These routes never become scientific support, provenance or learned-belief owners.
The exact minimized live response passes provider parsing and PostgreSQL persistence.

The same closeout replaces State-entry-based episode counting with an Object-level proxy.
State-entry trajectory identities remain unchanged, so the model still sees every independently
changing question; trusted admission counts several questions on one Project once. A focused
twelve-trajectory/eight-Project regression proves the boundary. This intentionally undercounts
genuinely separate episodes on one Object until a trusted business-episode primitive is warranted.

Migration 020 isolates v7 workers from retained v6 seeds. A parallel recovery audit also disproved
the earlier claim that an ordinary CompanyYear resume would skip the retained testing and queued
seeds: the existing runtime re-enters deterministic automatic Learning before consuming later
signals. No redundant recovery branch was added; indeterminate-call and multi-coordinator recovery
remain deferred. Focused tests, Ruff, strict mypy, migration replay, contract snapshot and diff
checks pass. No broad suite, live call, resume or preflight ran, and all failed-run evidence remains
immutable.

## 2026-09-02 — PR 0B adds the normalized-ingestion contract without runtime intake

Contract tests were written and observed failing before the implementation. The smallest contract
slice then added four closed `NormalizedEnvelopeV1` record variants under one top-level
`record_kind` discriminator, deterministic v1 serialization/version dispatch, four sanitized
positive fixtures, three rejection fixtures, and exact hashes for both canonical wire records and
the checked-in fixture files. The writer normalizes Unicode, timestamps, object keys, sets, and
map-like fields; the reader is strict about schema, types, duplicates, versions, and unknown fields
while allowing equivalent JSON presentation to converge on the canonical writer form. Exact input
bytes remain the custody-digest domain.

Evidence now publicly exposes the exact byte preimage already used by
`stable_payload_digest`; the definition and regression digest are unchanged. The dependency graph
adds only `ingestion -> foundation,evidence` and
`connectors -> foundation,evidence,ingestion`, with the narrower future Jira boundary. Architecture
checks reject donor prefixes and direct Jira-to-Evidence imports through absolute, relative, split,
root-module, and constant dynamic import forms. Review caught and closed two initial holes:
NFC-equivalent set members could collapse across a round trip, and unchecked copied/constructed
models could bypass validation at serialization.

Lifecycle accounting: this PR adds the ingestion contract package, wire fixtures/tests,
architecture fixtures/rules, and public schemas. It modifies only the Evidence API factoring,
contract/architecture checks, and current-position documentation. It supersedes, retires, and
deletes no runtime or persisted artifact. Jira/adapter/command behavior, I/O, Kafka/S3, custody,
workers, databases, migrations, configuration, Object resolution, readiness/access overlays, and
Think remain absent. Existing synthetic/document paths, immutable Evidence behavior, historical
migrations/artifacts, and downstream V1 Think batching are deliberately preserved. No runtime
dependency changed.

The focused ingestion/Evidence-canonicalization/architecture lane passes 52 tests; the complete
Evidence regression directory passes 21 tests and skips 58 PostgreSQL cases because no local
server is available. Full Ruff, focused format, strict mypy over 133 source files, architecture,
public-contract snapshot, I0, and diff checks pass. A broader repository run was also attempted: it
passed 615 tests, skipped 429, and failed 109 tests whose required `artifacts/evaluation/**` inputs
are absent from the checked-out baseline or whose PostgreSQL/environment prerequisites are
unavailable. That run is not claimed as green and did not demonstrate a PR 0B regression. No
provider call, production input, runtime composition, PR 0C work, or later-phase activation
occurred.

## 2026-09-03 — PR 0C adds trusted command identity and a pure Jira-shaped adapter

Command and adapter tests were written and observed failing before implementation: the new public
symbols did not exist. The smallest implementation adds a five-field trusted append-command basis
and deterministic bytes/digest/ID, local assertion verification, exact-basis replay classification,
trusted installation/project/access inputs, typed adapter rejection, and one pure Jira-shaped
snapshot-to-`EvidenceCandidate` adapter. Sanitized digest-locked fixtures cover the exact candidate,
command, claim, and proposed catalog-key policy while a separate test proves trusted policy may
explicitly omit that key. The source cannot choose `native_signal_type` or any NFC-normalized
`source_primary_*` key; the adapter appends exactly five trusted primary-project commitments.

Security/self-review found and fixed four defects with failing regressions: non-ASCII producer
command assertions raised instead of returning typed mismatches; Unicode-equivalent but byte-
distinct tenant/source identities could cross the trusted-command check; and a fingerprint could
pair an arbitrary command ID with an exact basis. Finally, the exported assertion verifier could
accept a self-consistent command invented for untrusted authority even though the adapter did not
misuse it. Command authority now requires exact opaque tenant/source equality, source item/revision
retain their existing NFC identity behavior, assertion verification requires and re-derives from
trusted authority plus the candidate, and fingerprints validate the local ID before exact-basis and
candidate-digest classification. The composed adapter test proves same-revision/different-content
becomes a command payload conflict. Permission revocation and all other control variants remain
typed non-candidate inputs; issue moves, generation changes, forced command-ID collisions, and
raw/processing volatility have focused proof.

Lifecycle accounting: PR 0C adds only ingestion command/API/Jira modules, trusted/adapted contract
types, two focused test modules, sanitized adapter fixtures, and eight public schemas. It modifies
ingestion exports and the current documentation. It supersedes, retires, or deletes no executable
path and introduces no compatibility mode or cleanup obligation. Wire fixtures and bytes, Evidence
canonical fields/digests and ledger behavior, synthetic/document routes, literal bindings,
downstream V1 Think batching, migrations, artifacts, and donor evidence are preserved. No connector
package, donor import, new dependency, provider/API call, Kafka/S3/filesystem custody, database,
migration, worker, Object resolution, readiness/access overlay, route, runtime composition, or Think
behavior was added.

The focused ingestion/Evidence-canonicalization/architecture/public-contract lane passes 90 tests;
the complete Evidence directory passes 21 and skips 58 PostgreSQL cases because no local server is
available. Full Ruff rule checking, scoped formatting, strict mypy over 136 source files,
architecture, public-contract, I0, and diff checks pass. The public snapshot adds exactly eight
ingestion models and changes no existing schema. The broad repository run remains explicitly
non-green: 676 tests pass, 429 skip, and the same 109 baseline evaluation/script tests fail because
required `artifacts/evaluation/**`, PostgreSQL/environment prerequisites, or unrelated immutable
preflight bytes are unavailable/stale. Repository-wide formatting is also non-green on 36 unrelated
pre-existing files; no PR 0C source or test file is among them. Neither aggregate is called green.
The proposed native-signal key/ceiling or explicit omission still requires Jira/source and
model-behavior owner approval before Phase 0 exit or remote PR 0C merge.

## 2026-09-03 — PR 1A adds a fail-closed release-artifact foundation

Sarthak Sharma, acting as the requesting project/change owner, approved all nine Phase 0 section
12.1 recommendations and gave a PR 1A-specific authorization for implementation, tests,
self-review, documentation, validation, and one local commit. The approved choices use one `0.1.0`
version authority, exact
Python 3.12.14 on the pinned official Debian Trixie slim image for `linux/amd64`, Hatchling with the
frozen uv lock, CycloneDX from pinned Syft, a fresh pinned Grype database that blocks fixed and
unfixed High/Critical findings, pending-only Cosign keyless configuration, and PostgreSQL 16 with a
dedicated migrator. Phase 1 ports no donor file or dependency. That PR 1A-specific grant includes no
registry write, signature, deployment, credentials, company data, Jira activation, runtime intake,
worker-role implementation, or Think activation. Separate standing local autonomy is conditional
on each later gate; the non-green security result currently blocks PR 1B/1C progression.

Contract tests were written and observed failing before implementation because the installed CLI,
packaged migration bundle, release policy, artifact guards, and candidate builder did not exist.
The smallest implementation adds the four-command CLI, makes `src/fyralis/__init__.py` the sole
version source, packages the exact existing migration and policy bytes, preserves
`scripts/migrate.py` as a compatibility wrapper, builds one deterministic wheel and non-root image
from a generated wheel-only context, and binds source, lock, wheel, image, migration, SBOM, scan,
and pending-signature identity in a strict manifest. No SQL byte or runtime ingestion path changed.

Self-review found and repaired fail-open or ambiguous edges before closeout: ambiguous source-tree
digest framing, policy weakening, a mutable Dockerfile frontend, source leakage into the image
context, migration hash-lock and execution-time change gaps, a second independent wheel build,
anonymous database storage, a structurally forgeable verified-signature state, an overbroad OIDC
identity expression, incomplete dependency/archive/SBOM donor checks, missing cross-artifact digest
validation, source-snapshot races, unchecked host build-tool versions, wheel copy races, a
temporary-context precondition error, a dirty-source manifest escape hatch, an ignored standalone
scan-report argument, and artifact mutation after semantic validation. Focused regressions now
cover those boundaries. The image executes only version/release/migration inspection plus migration
apply; the release builder never authenticates, signs, pushes, publishes, deploys, or contacts a
provider.

Lifecycle accounting: this PR adds release/build/migration contracts, scripts, policy and hash-lock
artifacts, deployment tests, and documentation. It modifies build metadata, one version declaration,
lazy application exports, the migration wrapper, repository commands, and the lock. It supersedes
the duplicate project-version declaration, checkout-only migration loading, and the open-ended
`>=3.12` interpreter metadata/lock resolution with the approved Python 3.12-only release target. It
retires and deletes nothing. All 46 historical SQL files, existing migration callers, Evidence and
ingestion contracts, Object/route/runtime semantics, downstream Think batching, failed-run
artifacts, and donor evidence remain unchanged. PR 1B/1C roles/chart/operations and every provider,
Kafka, S3, custody, persistence, readiness, access-overlay, Object-resolution, and Think change
remain gated.

Validation is deliberately split. All 38 deployment contract cases pass; the relevant combined
ingestion/Evidence/architecture/app/migration lane passes 149 and skips 65 local-PostgreSQL cases.
Strict mypy passes 139 source files, full Ruff rule checking and scoped formatting pass, and the
architecture, public-contract, I0, lock, release-input, and diff checks pass. A real disposable
PostgreSQL 16 + vector database applies all 46 migrations twice under the dedicated migrator, and
the candidate reaches deterministic wheel, non-root image, migration replay, and CycloneDX proof.
It then correctly fails closed at Grype: 30 High/Critical matches represent 24 unique CVEs, so no
valid release manifest or signed/deployable artifact exists. The full repository suite is also
explicitly non-green at 109 failed, 714 passed, and 429 skipped; it preserves PR 0C's exact
failure/skip baseline, with failures caused by absent historical evaluation artifacts and local
PostgreSQL prerequisites rather than a changed PR 1A path. Repository-wide formatting remains the
unchanged 36-file baseline failure. Neither non-green aggregate is called a pass.

## 2026-09-03 — PR 1A runtime remediation clears the local artifact-security gate

After the initial PR 1A candidate failed closed, Sarthak Sharma, requesting project/change owner,
authorized one separate security-remediation boundary to broaden the Debian-slim constraint and
evaluate a security-focused public Python 3.12 runtime without vulnerability exceptions. The
boundary grants no production, deployment, registry-write, signature, credential, company-data,
Jira, ingestion runtime, worker-role, or Think authority.

Tests were changed first and observed failing on the Trixie and interim Alpine pins, absence of an
actual-runtime inspection validator, and absence of an enforceable minimal-runtime contract.
Research then tested exact public alternatives against the same pinned scanner. Alpine 3.23 and
3.24 both supported the locked musllinux dependencies but retained three High CPython findings.
At evaluation on 2026-09-03, versioned Chainguard 3.12 required account access, while the initially
evaluated Google Distroless variants did not provide Python 3.12. A general-purpose Azure Linux
runtime passed after three unused packaging RPMs were removed offline, but final review found the
matching public Azure Linux distroless Python 3.12.14 image. Split builder/runtime contract tests
were observed failing before that final image design was implemented.

The smallest implementation uses the general Azure Linux Python image only to build the locked
environment, then copies that environment into the matching digest-pinned distroless Python image.
The final stage has no shell or package manager, no installed pip, setuptools, or wheel package or
executable, and no `RUN` command. Release checks require the exact builder/runtime split, reject
every final-stage `RUN` and the enumerated `apk add`, `apt-get`, and `tdnf install` forms, and parse
the existing release-inspection command so actual Python, target Python, platform, repository, and
command surface must match policy. Release policy v2 pins both bases; manifest v1 continues to
record the final runtime base and binds the clean source tree containing the policy and Dockerfile.
The vulnerability policy remains unchanged and has no exception.

The first clean end-to-end attempt also exposed that `pg_isready` can accept a connection before
the requested disposable database exists. That attempt stopped before migration or manifest
creation. A failing focused regression preceded the repair: readiness now executes `SELECT 1`
over loopback TCP against the exact database before bootstrap, without changing any migration or
database runtime contract.

The first zero-match distroless proof ran before later documentation and validation-count
corrections changed the source revision. Two fresh attempts to bind the proof to amended revision
`0e9a4af77e70b254270cbb5659888cfd2a05cf2c` rebuilt and inspected the image, replayed migrations,
and emitted the final SBOM, but Grype emitted no JSON: the pinned tool timed out resolving or
reaching Anchore's public database endpoints—first through a DNS timeout and then through
unreachable resolved IPv6 endpoints. Both attempts failed closed and produced no scan
report or manifest; the earlier report was not substituted as commit-bound proof. A no-report
retry regression was then observed failing before implementation. The release builder now makes
at most two additional attempts only while no report exists. A paired regression proves that once
JSON exists, a High finding is judged immediately and is never retried. Database freshness,
fixed/unfixed High/Critical blocking, the empty exception set, and manifest issuance rules are
unchanged.

Lifecycle accounting: this boundary supersedes only the blocked Trixie base pin and unqualified
candidate, the interim general-purpose Azure Linux final-stage candidate, and server/socket-only
migration readiness. Post-build command and runtime-inspection checks supersede the removed
shell-based final-stage smoke block. The base replacement retires final-image shell,
OS-package-manager, and installed packaging-tool/executable availability while deleting no source or
package from the selected distroless final design. The discarded builder and distroless final stage
keep build and runtime contents separate. The pinned Azure Linux builder and distroless runtime are
explicit external base supply dependencies replacing Trixie. The single-base local release-policy
v1 is superseded by v2 before any qualified publication or supported N-1 policy consumer exists;
the manifest v1 schema and field set are unchanged. The boundary adds no Python/application
dependency, database or persistence schema, migration, connector, provider, transport, persistence
path, worker, role command, configuration surface, compatibility path, or feature flag. It preserves
all 46 SQL bytes, the 0.1.0/Python-3.12/lock/wheel/manifest/CLI contracts, Evidence and ingestion
semantics, Object and workflow behavior, existing Think batching, historical failed proof, and the
empty donor port set.
PR 1B must use exec-form Fyralis/Python health probes and external or ephemeral diagnostics because
the final image intentionally offers no shell or OS package manager.

The clean release-candidate path builds the deterministic wheel and non-root `linux/amd64` image,
validates every approved command, applies all 46 migrations twice under the dedicated migrator,
emits CycloneDX 1.6 containing Fyralis 0.1.0, and scans the final SBOM with pinned Grype 0.118.0 and
a valid database built `2026-09-03T06:30:55Z`. That exact report contains zero matches, and the
proof run issues and validates a strict manifest with `pending_external_oidc`. This clears the local
PR 1A artifact gate only. External signature, PR 1B/1C deployment roles and operations, the Phase 1
exit, Jira/source selection, runtime ingestion, production data, and Think remain unimplemented or
separately gated.

All 53 deployment contract tests pass. The relevant ingestion/Evidence/architecture/app/deployment
lane passes 171 and skips 58 local-PostgreSQL cases. The frozen lock, release-input, architecture,
public-contract, I0, Ruff-rule, scoped-format, strict-mypy, and diff checks pass. The full repository
suite remains explicitly non-green at 109 failed, 729 passed, and 429 skipped: the failure and skip
counts exactly match the prior baseline and still reflect unavailable historical evaluation
artifacts and local PostgreSQL prerequisites, while no deployment test fails. Repository-wide Ruff
format checking likewise remains non-green on the same 36 untouched baseline files. Neither broad
aggregate is called green.

## 2026-09-03 — PR 1B specifies fail-closed role isolation and deployment

The authorized PR 1B boundary adds only the deployment contract needed before runtime intake. Tests
were written first and observed failing for the absent role commands and policy-v3 inventory, then
for adversarial image, gate, workload-version, release-name, cross-release Secret/ServiceAccount,
CRD, manifest-mutation, selector, environment, scaling, resource, and probe cases. No PR 1C,
provider, Jira, Kafka, S3, raw custody, database schema, ingestion persistence, Object resolution,
access overlay, runnable worker, production data, route claim, or Think behavior was added.

The implementation defines the exact seven-role catalog: `webhook-api`, `poll-backfill`,
`raw-normalizer`, `evidence-coordinator`, `identity-repair-redrive`, `assimilation`, and
`reconciliation`. DEC-20260903-253 records assimilation and reconciliation as the only existing
Think-bearing roles; no nominal Think process exists. Strict settings bind a command to its role,
installed version, canonical booleans, global switches, and declared database-connection ceiling
without reading credentials. All replica counts and gates default off. Liveness proves only parsed
configuration; readiness and run always fail closed because every PR 1B runtime remains unavailable.

Release policy v3 and the image proof surface contain the exact inspection, migration, and role
commands. The strict Helm schema renders one digest-pinned image into seven independently named
Deployments and ServiceAccounts, default-deny NetworkPolicies, optional bounded HPAs/PDBs, and an
optional no-retry migration Job. Credentials are only deterministic external Secret references and
are absent from zero-replica workloads. Pod/container security, resource and connection ceilings,
exec probes, release/version labels, global gates, and collision-resistant long names are validated
from the rendered graph. Dotted release names fail closed. PyYAML is development-only validation
tooling; runtime dependencies are unchanged. Source and artifact guards reject donor references,
CRDs, mutable execution/override surfaces, and manifest mutation during validation.

Final review corrected two plan ambiguities. The seven catalog roles now own the conceptual stages:
route release is a trusted claim predicate rather than another Deployment, and a future topology
split requires its own authorization. Phase 1/PR 1C is an install/upgrade/recovery foundation with
role runtimes unavailable, not an impossible claim of live ingestion before Phase 2. PR 1C must
define the migration Job invocation/name/cleanup lifecycle and prove disabled-workload rollout,
schema compatibility, grants, backup/restore, and rollback. Runnable start/restart/scale, crash
recovery, least privilege, and cross-role continuity remain with each later runtime owner.

Lifecycle accounting: this PR adds the role catalog/settings/fail-closed process modules, strict
chart/schema/templates/validation policy, rendered-deployment checker, immutable all-role fixture,
role/chart tests, and DEC-253. It modifies the CLI, release policy/inspection/build/source guards,
development lock, repository commands, release tests, architecture summary, governing plan/map, and
learning records. It supersedes release-policy v2's four-command inventory and the proposed nominal
standalone Think role before either had a supported deployment consumer. It retires or deletes no
runtime, migration, receipt, artifact, or history. It deliberately preserves all SQL bytes,
Evidence/ingestion contracts and digests, current workflow composition, fixed-count downstream
Think batching, donor exclusion, and historical PR 1A/1A-R proof. TODO-20260903-071 owns removal of
each temporary unavailable-role expectation at its named later gate.

Validation on the final uncommitted source passes all 116 application/deployment tests with pinned
Helm v3.21.4. The pinned binary SHA-256 is
`cd27ec335b9c961a0a098cce870fded88429210edc898fd213da0b16e67333bd`; strict lint and two renders
produce identical bytes, 38 resources, and zero validator violations. The relevant
architecture/ingestion/Evidence/assimilation/reconciliation/composition lane passes 112 and skips 91
local-PostgreSQL cases. The lock, release inputs, architecture graph, public contract snapshot, I0,
full configured mypy over 142 source files, strict deployment-checker mypy, Ruff rule checking,
13-file changed-code format check, and diff hygiene pass.

The repository-wide suite remains explicitly non-green at 109 failed, 775 passed, and 429 skipped.
The 109 failures and 429 skips match the prior baseline and arise from unavailable historical
evaluation artifacts and local PostgreSQL prerequisites; the pass increase from 729 to 775 is the
new coverage, not a repaired baseline. Repository-wide Ruff formatting also remains non-green on
the same 36 untouched baseline files. Neither aggregate is called green. The historical PR 1A-R
zero-match image/SBOM/scan/manifest qualifies only its recorded source revision. The release builder
correctly requires a clean committed tree, so no exact PR 1B image or manifest is claimed in this
entry; the exact post-commit candidate and deployment check must be reported separately.

## 2026-09-03 — PR 1C implements the local upgrade/recovery contract

This boundary implements only the local Phase 1 migration, database-access, backup/restore, and
rollback contract. Tests were written first and observed failing for the absent attempt identity and
migration-set assertion, migration resources leaking into the ordinary release, unsafe reuse and
partial-output behavior, permissive ledger history, missing access inventory and deny cases, and an
absent recovery receipt and fresh-restore comparison. No connector, provider API, Kafka, S3, raw
custody, ingestion worker, database migration, Object resolution, readiness or access-overlay
persistence, route release, production data, or Think behavior was added.

Migration application now takes its transaction-scoped advisory lock before ledger DDL, verifies
the exact installed migration-set digest, rejects duplicate/unknown/changed identities and
per-component history holes, and binds every deployed execution to a fresh 32-lowercase-hex attempt
ID. The normal render contains no migration resource. A separate all-workloads-off render produces
one stable ServiceAccount and attempt-specific Job/Pod/NetworkPolicy identity, a ten-minute deadline,
no retry or TTL, and one in-cluster namespace/pod-label TCP/5432 path with no DNS. This is a render
contract only; managed/external database routing and target CNI/admission behavior are unproved.
A final review regression showed that the CLI verified one load of the bundle but did not hand that
same object to execution. The CLI now loads once, verifies that exact digest, passes the same bundle
to the applier, and the applier rehashes every SQL file immediately before execution.

The proposed database-access policy inventories the nine existing application schemas, 72 existing
relations, and two approved Evidence functions. It requires six pre-created LOGIN/NOINHERIT roles,
keeps the future coordinator and repair/redrive roles at CONNECT only, and grants the backup and
existing assimilation/reconciliation roles only the recorded process-level access. PUBLIC and
mapped-role database/schema/relation/function/column ACLs are revoked. Unlisted grantees (including
remaining column ACLs), memberships, unsafe or missing roles, wrong owners, custom default ACLs, and
unexpected schema/relation/function inventory fail closed.
Review added explicit default-privilege, unreviewed-object, sequence-definition, both-direction
membership, TEMP/DDL/write, and placeholder-login denials. These are coarse process ACLs, not RLS,
tenant isolation, access-overlay correctness, real pool behavior, or application execution under the
roles.

The recovery module uses verified PostgreSQL 16 client tools, an exported repeatable-read/read-only
snapshot, a schema-scoped custom archive written exclusively at mode 0600, a closed-world TOC, a
verified-fresh restore target, and exact migration, schema, logical-table, sequence-state, Evidence,
and route comparisons. Review removed misleading success booleans and an unrelated migration-attempt
field from the canonical receipt, made all receipt types strict, bound tool identities and the TOC
to captured archive bytes, and added sequence-definition and unexpected-view coverage. The local
receipt records observations; it is not a production operator, custody record, PITR proof, or
RPO/RTO claim. Current versus PR 1B is accepted only as `exact_no_schema_delta`; the manifest remains
v1 for N-1 compatibility while runtime release inspection v2 reports the additional policy digest.

Lifecycle accounting: this boundary adds the closed database policy, database-access and recovery
modules, migration-attempt fixture, focused contract/live-PostgreSQL tests, and rollback runbook. It
modifies migration invocation and ledger verification, CLI/release inspection, release construction,
the Helm migration shape, deployment validation, and governing records. It supersedes stable-name
completed-Job reuse, unchecked migration-ledger replay, and runtime inspection v1 before a supported
consumer. It deletes no source, migration, artifact, receipt, or historical record. All 46 SQL files,
the release-manifest-v1 wire shape, the seven disabled role compositions, Evidence and ingestion
semantics, Object/workflow behavior, downstream Think batching, donor exclusion, and prior proof
artifacts are deliberately preserved. There is no temporary dual runtime and no new dependency.

With pinned Helm v3.21.4 and disposable PostgreSQL 16 + pgvector, all 115 deployment tests pass,
including seven real access/recovery cases and an actual dump/fresh restore. The relevant existing
Evidence/Object/assimilation/reconciliation lane passes 156. Architecture, public contracts,
release-inputs, I0, full Ruff rule checking, the 16-file changed-code format check, strict mypy over
143 source files, and diff hygiene pass. The repository-wide test run remains explicitly non-green
at 109 failed, 788 passed, and 459 skipped. The failure count matches the prior baseline and remains
caused by absent historical evaluation artifacts and unconfigured external/local services; the new
passes and skips are PR 1C coverage. Repository-wide Ruff formatting remains non-green on the same
36 untouched baseline files. Neither aggregate is called green.

DEC-20260903-254 and this implementation remain proposed pending named-owner approval. Phase 1 is
non-green: no exact committed PR 1C candidate/signature, cluster apply, whole-release N/N-1 rollout
and rollback, controlled production access-policy operation, tenant/RLS proof, target
admission/CNI/IAM/DNS/topology evidence, or production-grade recovery custody exists. All roles stay
disabled and unavailable, and PR 2A remains prohibited until those external gates are closed; source
selection and production authorization are separate later decisions.

## 2026-09-03 — PR 2A-local qualifies provider-free Jira acquisition

Sarthak Sharma, requesting project/change owner, accepted PR 1C commit
`fc2e675fcaa79aa3b3b303d3c64700126dfc899e` as passing its recorded local Phase 1 engineering gate
and approved those release/platform, database, runtime/operations, and platform-security defaults
for disposable local/provider-free development. No unnamed external owner approval is recorded.
The same owner split PR 2A into local/provider-free and later live qualification and authorized only
the local boundary with public image pulls, synthetic credentials/data, and disposable resources.

Tests were written first and failed because `fyralis.connectors.jira` did not exist. The new package
defines strict immutable installation, secret-reference, runtime-secret, bounds, acquired-page,
diagnostic, lease, checkpoint, and synthetic-capture contracts. An installation defaults disabled
and executable local configuration accepts only literal loopback IP origins with an explicit port;
userinfo, path, query, fragment, redirects, environment proxies, DNS names, and non-loopback targets
are rejected. The read-only standard-library client emits only bounded GET searches whose JQL is
constructed from numeric allowlisted project IDs and an optional timezone-normalized backfill bound.
It applies response-size, page, issue, attempt, timeout, and `Retry-After` ceilings; redacts runtime
credentials and response bodies from diagnostics/errors; rejects duplicate JSON keys, unexpected or
malformed response shapes, out-of-scope issues, repeated cursors, and ambiguous pagination; and
classifies `403`/`404` as access-or-existence-unknown rather than deletion.

The process-local acquisition state proves one-owner leasing, stale installation-generation denial,
exact cursor compare-and-set, crash-before-commit behavior, page-digest capture verification, and
idempotent duplicate commit. This state and `JiraSyntheticCaptureAcknowledgementV1` are explicitly
not durable custody. TODO-20260903-073 requires PR 2B to replace them with conditional raw storage
plus broker receipt before any live provider cursor can advance. The acquired raw response digest
changes when wire formatting changes while canonical issue JSON remains stable; no normalization,
PR 0C adapter, `EvidenceCandidate`, command derivation, or Evidence write is invoked.

Lifecycle accounting: add six Jira acquisition package files, two immutable sanitized fixtures plus
their digest manifest, two focused test modules, DEC-255, and plan/current-position records. Modify
no dependency, CLI/role command, Helm/deployed configuration, release policy, migration, database,
Evidence/Object/access/workflow/semantic code, or existing connector. Supersede only the original
unsplit PR 2A plan boundary. Retire/delete nothing. Preserve all canonical ingestion/Evidence
semantics, donor exclusion, existing downstream Think batching, all disabled role behavior, and
every external/live/production gate.

The focused connector/architecture/public-contract lane passes 43 tests. The broader
connector/ingestion/Evidence/architecture/deployment non-Postgres lane passes 224 and skips 83, with
seven real-Postgres cases explicitly deselected because this boundary changes no database behavior.
Release inputs, public contracts, architecture, I0, strict mypy over 149 source files, full Ruff rule
checking, eight-file changed-code formatting, and diff hygiene pass. The repository-wide suite
remains explicitly non-green at 109 failed, 818 passed, and 460 skipped: the 109 failures equal the
PR 1C baseline and remain missing historical evaluation artifacts/environment prerequisites; the
30 added passes and one added skip are this boundary's coverage. Repository-wide formatting remains
non-green on the same 36 untouched baseline files. Neither aggregate is called green, and no live
Jira compatibility or production-readiness claim follows from this provider-free proof.

## 2026-09-04 — PR 2B-local proves provider-free raw-custody ordering

Under the requesting owner's standing local/provider-free split, this boundary adds the smallest
executable custody core without selecting infrastructure. Tests were written first and failed for
the absent `connectors.runtime` package. Strict contracts now bind one capture ID to tenant, source,
installation, generation, raw-object identity, stream, and broker message. The canonical raw message
contains an immutable object reference, digest, length, and trusted capture metadata—not raw content,
normalized content, Evidence, or semantic work.

The custody core writes raw bytes conditionally before requesting broker publication and validates
every returned object and broker receipt. The Jira process-local checkpoint accepts only a fully
revalidated matching custody receipt under the current configuration digest, generation, and lease.
Same capture identity/bytes replays one object and one broker position; changed bytes conflict.
Object failure, broker failure, forged/cross-tenant receipts, stream tampering, changed raw bytes,
expired leases, and stale generations cannot advance the cursor. Review removed a partial
`model_construct` serialization shortcut and replaced it with direct canonical serialization from
the complete typed basis.

Lifecycle accounting: add four `connectors.runtime` files and one focused custody test; modify only
the provider-free Jira state plus architecture/plan/decision/TODO/current-position records. No new
dependency, deployment/role wiring, migration, database, real S3/Kafka endpoint, credential,
normalizer, Evidence/Object/access/readiness/route, or Think path is added. The PR 2A synthetic
acknowledgment remains test-only compatibility; TODO-20260903-073 requires actual products and
persistent lease/cursor/custody before live use. Existing ingestion/Evidence semantics, donor
exclusion, downstream Think batching, disabled workloads, and all external gates are preserved.

The connector/ingestion/Evidence/architecture/deployment non-Postgres lane passes 231 and skips 83,
with seven database cases deliberately deselected. Architecture, contracts, release inputs, I0,
strict mypy over 153 source files, Ruff rules, six-file changed-code formatting, and diff hygiene
pass. The full suite remains explicitly non-green at 109 failed, 825 passed, and 460 skipped. The
109 failures match the pre-boundary baseline and remain missing historical evaluation artifacts or
environment prerequisites; seven new passes are PR 2B-local coverage. Repository-wide formatting
remains non-green on the same 36 untouched baseline files. No durable-custody, live-provider, or
production-readiness claim is made.

## 2026-09-04 — PR 2C-local proves provider-free normalization delivery

Under the requesting owner's standing local/provider-free split, tests were added first and failed
for the absent Jira normalizer and delivery contracts. The implementation now strictly decodes the
canonical raw-capture message, re-reads and validates its referenced object, and maps the sanitized
Jira ADF subset into the existing `NormalizedEnvelopeV1`. Trusted installation policy supplies
tenant, source, generation, allowlisted Project access, and the typed primary Project claim. Jira
native issue ID and UTC-normalized `updated` instant supply item/revision identity; exact integer
microseconds supply total order. Empty descriptions produce a typed control record and malformed or
corrupt inputs produce a metadata-only DLQ—not blank Evidence, deletion, or raw-payload disclosure.

The provider-neutral delivery core accepts a raw broker delivery, publishes every normalized/control
output with stable identities, validates each broker receipt, and commits the memory raw offset only
after all confirmations. Partial multi-output publication replays idempotently; failed normal or DLQ
publication does not commit; one raw broker position cannot later acquire a different outcome.
Delivery coordinates and normalization time change wire bytes but not command identity, while equal
Jira revision identity with changed stable content retains one command assertion for the PR 2D
candidate-conflict fence.

Lifecycle accounting: add one Jira normalizer, one provider-neutral normalization delivery core,
strict message/output/receipt contracts, memory broker/offset fakes, one immutable expected fixture,
focused tests, DEC-257, TODO-074, and plan/current-position records. Extend the existing five-field
trusted command derivation with a producer-assertion entry point and make candidate derivation share
it without changing the command basis. Modify no dependency, chart/role command, migration,
database, Evidence write, Object/access/readiness/route/workflow/model code, or runtime composition.
Retire/delete nothing. Preserve raw custody, PR 0C adaptation, donor exclusion, existing downstream
Think batching, disabled roles, and every live/external/production gate.

The connector/ingestion/Evidence/architecture/deployment non-Postgres lane passes 242, skips 83,
and deselects seven database cases. Architecture, contracts, I0, strict mypy over 155 source files,
full Ruff rule checking, changed-code formatting, fixture digests, and diff hygiene pass. The full
suite remains explicitly non-green at 109 failed, 836 passed, and 460 skipped. The same 109 failures
remain missing historical evaluation artifacts or local PostgreSQL/environment prerequisites;
eleven new passes are PR 2C-local coverage. Repository-wide formatting remains non-green on the
same 36 untouched baseline files. No real Jira, Kafka, S3, durable offset, deployed worker, Evidence
write, grounding, authorization release, or Think behavior is claimed.

## 2026-09-04 — PR 2D-local makes the Evidence custody handoff durable and unclaimable

Tests were written first against disposable PostgreSQL for the missing coordinator. The smallest
implementation now strictly decodes and pins the accepted normalizer version, reruns the approved
trusted Jira adapter and command derivation, appends through the existing Evidence ledger, and
persists exact command, delivery/raw-lineage, and pending-grounding records. Initial and head-advance
Evidence receive a coordinator-owned `source_ingestion_v1` route policy and an Evidence-owned
decision row with no READY decision. Both singular and exact-ID claims deny missing or non-READY
rows, while legacy NULL-policy routes behave exactly as before.

The durable outcome is `EVIDENCE_STORED_PENDING_GROUNDING`; it is safe for a later normalized
consumer to acknowledge without waiting for Object grounding, mutable authorization, or Think.
Matching duplicate deliveries restore a missing handoff after any tested crash and retain the same
work across mutable grounding states. Historical and equal-order conflicting revisions produce
`NO_ROUTE_COMPLETE`; malformed envelopes, stale generations, unpinned normalizer versions,
same-revision content changes, alternate commands, and exact command/handoff mismatches are
persisted as quarantine outcomes without a second canonical Evidence. Normalized broker positions
are globally unique and cannot be reused under another tenant.

Lifecycle accounting: add two forward-only migrations, coordinator/outcome modules and one focused
PostgreSQL test module; modify the Evidence append/claim boundary, public snapshot, migration
inventory/hash lock, database access policy/digest, release migration-count assertions, governing
plan split, and learning records. Supersede the unsplit PR 2D plan row with explicit 2D-local and
2D-runtime rows. Retire or delete nothing. Preserve canonical Evidence bytes/digests and revision
classification, historical migrations and artifacts, existing NULL-policy routes, downstream
fixed-count Think batching, donor exclusion, disabled workloads, and every external/production gate.

Focused validation passes 247 selected tests and skips ten Helm-dependent cases, covering
initial/reconcile/historical/conflict outcomes, duplicate and mutable-state resume, every coordinator
crash point, concurrency, command/content/position/tenant collisions, normalizer/generation fences,
route claim denial, existing Evidence regressions, migration replay, least-privilege policy, and
release contracts. Architecture, public snapshots, release inputs, I0, strict mypy over 157 source
files, Ruff rules, changed-file formatting, and diff hygiene pass. The repository-wide no-PostgreSQL
run remains explicitly non-green at the unchanged 109 baseline failures, 836 passes, and 484 skips;
the failures remain missing historical evaluation artifacts/preflights. Repository-wide formatting
remains non-green on the same 36 untouched baseline files. No real Jira, Kafka, S3, broker offset,
deployed worker, production pool/RLS, Object resolution, access overlay, route promotion, model call,
or Think activation is claimed.

## 2026-09-06 — TRIAL-1 adds durable Slack/Notion acquisition without composition

The requesting owner temporarily reordered local work toward a controlled Slack/Notion company-data
trial. Tests were written first and initially failed because the trial custody, shared HTTP client,
and both provider packages did not exist. The smallest acquisition boundary now provides strict
disabled-by-default configurations with environment-variable secret references, a no-proxy/no-
redirect standard-library bearer client, bounded response/retry/`Retry-After` behavior, and safe
errors that exclude credentials and response bodies.

Slack acquisition verifies the expected workspace, discovers but never authorizes beyond an exact
channel-ID allowlist, captures cursor-paginated history, reconstructs thread-parent work from durable
pages one at a time on restart, and captures paginated replies without retaining the corpus in
memory. A separate bounded reader accepts only an already-
extracted, nonsymlinked Slack export and captures only allowlisted channel day files. Notion verifies
the configured workspace identity, retrieves only explicit page IDs, recursively captures paginated
block children, bounds depth/pages/blocks/requests, rejects graph cycles, and leaves `403`/`404` as
access-or-existence unknown.

Local custody pins one root to the exact tenant, source, installation, generation and canonical
authority-bearing configuration digest. It writes restrictive-permission content-addressed raw
bytes, then an atomic content-free receipt, then its checkpoint; restart reconciles an orphaned
receipt without skipping a page. Duplicate identical delivery is idempotent, while changed bytes,
cursor divergence, authority rotation, receipt-chain mismatch, digest collision and raw tampering
fail closed. Retry attempts count against the provider request ceiling. Sanitized Slack/Notion
fixtures are digest-locked, and scoped architecture checks reject canonical Evidence, Object,
workflow, app and donor imports from both provider packages.

Lifecycle accounting: add shared source HTTP and local-custody modules, Slack API/export and Notion
read-only packages, sanitized fixtures and focused tests; modify only runtime exports, architecture
rules and the expedited plan/current-position/lesson/TODO records. Supersede or retire no code.
Preserve every Jira PR 0B–2D contract, production route fence, migration, Evidence/Object/Think
semantic, downstream batching rule, deployed-role default and external gate. Leave TRIAL-2
normalization/spooling, capture sealing, an operator command, databases, canonical import, Object
binding, model calls, Think and all real provider access unimplemented. TODO-20260906-076 owns the
temporary lane's later deletion after the governed production path replaces it.

The complete connector plus architecture/public-contract lane passes 91 tests and skips one
PostgreSQL-dependent case. Strict mypy passes all 166 source files; repository architecture, full
Ruff rules, changed-file formatting, immutable fixture digests and diff hygiene pass. The complete
repository suite remains explicitly non-green at the unchanged 109 baseline failures, 858 passes
and 484 skips; the failures remain absent historical evaluation artifacts/environment inputs and
are unrelated to this boundary. Repository-wide formatting also remains non-green on 39 untouched
baseline files. No live-provider or end-to-end ingestion claim follows from the focused green lane.

## 2026-09-06 — TRIAL-2 seals normalized Slack/Notion input before canonical work

Tests were written first for a strict provider-neutral observation contract, deterministic spool,
Slack messages and structural Notion pages. The first run failed at the intentionally absent
modules. The smallest implementation adds exact capture sealing over authority, completed resource
checkpoints, receipt chains and raw-object digests; normalization refuses an unsealed or mismatched
capture. Source assertions, provider identity/revision, source-container grounding, source times,
normalized payload and raw lineage are separate typed fields. Slack messages use exact channel and
timestamp identity. Notion pages preserve common text blocks in depth-first document order and
retain parent-block identity without treating archived/inaccessible data as deletion.

Each observation is staged by its tenant/source/item/revision identity and then sealed into a
deterministic length-delimited spool. Raw-object volatility does not change normalized semantic
identity, while the same revision with different normalized content conflicts. The final manifest
pins source authority, ordered identity and wire digests, skip/truncation accounting and the whole
spool digest; replay verifies every frame before yielding it. Unicode NFC, equivalent timezones,
canonical attribute/raw ordering, unknown versions/fields, authority and installation-generation
fences, raw tampering and immutable golden bytes are covered provider-free.

Lifecycle accounting: add the normalized-observation contract, two pure provider normalizers, the
local sealed spool, one immutable wire fixture and focused tests; modify acquisition only to seal a
successfully completed capture, expose the already authoritative configuration digests, add explicit
normalization bounds/summaries, and refresh the public contract snapshot and current records.
Supersede the former unsealed handoff. Retire or delete no code. Preserve provider HTTP behavior,
raw object-before-receipt-before-checkpoint ordering, every Jira/production contract, Evidence
canonicalization, database schemas, Object/route/Think semantics, downstream batching, disabled
deployment roles and external gates. TRIAL-3 remains the sole future consumer of this spool.

Focused connector/observation/architecture validation passes 101 tests and skips one
PostgreSQL-dependent case. Public-contract snapshot, strict mypy, full Ruff rules, affected-file
formatting, immutable fixture digests and diff hygiene pass. The broader non-PostgreSQL suite is
explicitly non-green at 108 failures, 866 passes, 438 skips and 49 deselections. Those failures are
the existing historical evaluation/preflight artifacts and local build-environment requirements;
the focused changed lane and relevant Evidence/wire/command regressions are green. Repository-wide
formatting remains non-green on 36 untouched baseline files. No provider request beyond sanitized
mock fixtures, canonical Evidence write, database migration, Object resolution/binding, model call
or Think activation occurred.

## 2026-09-06 — TRIAL-3 imports sealed trial observations through canonical writers

Tests were written first for pure Slack-Evidence and Notion-document adaptation, exact source-
reference binding, post-binding document-route release, immutable replay receipts, no-write
preflight failure, interruption recovery and a bounded 200-message PostgreSQL assay. The first run
failed at the intentionally absent adapter and importer. Review also found that the TRIAL-2 spool
committed only to source authority; it now stores and verifies the complete sealed capture manifest
and its digest before normalization or replay.

The smallest local importer verifies every sealed frame before writes, enforces one tenant and
bounded observation/Evidence counts, registers existing source descriptors and exact source-
container Objects, and invokes only the existing canonical Evidence, document and Object APIs.
Slack produces immutable-event Evidence. Notion preserves document structure and sections through
the existing normalizer. Every resulting Evidence receives one exact resolved source-reference
binding; Notion aggregate routes are released only after all section bindings exist, while all
generic routes remain pending for later controlled Think work. Deterministic commands make an
interrupted or duplicate import converge, and a content-free receipt pins the inputs, corpus,
coverage, source-balanced cohort, batch count and trigger-Evidence-only token upper bound.

The initial sequential 200-message assay took 26.87 seconds. A bounded worker pool now retains the
authoritative record writers and deterministic result order while limiting queued work to twice the
configured workers; the eight-worker disposable-PostgreSQL assay completes below its 12-second
gate. The default remains one worker so concurrency is explicit. No migration, durable run schema,
operator CLI, source HTTP call, credential, Kafka/S3 path, authorization overlay, Object grounding,
model call or Think activation was added.

Lifecycle accounting: add the pure trial adapters, local importer and PostgreSQL proof; modify the
spool provenance contract, normalizer handoff, public connector exports/snapshot and trial records.
Supersede the authority-only spool input with exact capture-manifest commitment. Retire or delete no
code. Preserve all production Jira/PR 0B–2D paths, historical migrations, canonical Evidence digest
semantics, fail-closed production routes, downstream Think batching, disabled deployed roles and
external gates. TODO-20260906-076 continues to own deletion of this temporary lane after the
governed production path replaces it. TRIAL-4 owns operator composition, complete Retrieval/context
spend preflight and any explicitly authorized capped Think drain.

The disposable-PostgreSQL connector/importer, architecture, public-contract, Evidence/document and
Object regression lane passes all 168 tests. Strict mypy passes all 172 source files; full Ruff
rules, architecture boundaries, public snapshots, affected-file formatting and diff hygiene pass.
The repository-wide no-PostgreSQL suite remains explicitly non-green at 108 failures, 869 passes,
441 skips and 49 deselections. Those failures are the existing absent evaluation/preflight
artifacts, unavailable local wheel build backend and default-socket PostgreSQL assumptions; no
changed trial test fails. Repository-wide formatting remains non-green on the same 36 untouched
baseline files. The test database and synthetic credentials were disposable, and no external write
or provider/model call occurred.

## 2026-09-06 — TRIAL-4-local freezes and rehearses Think without an external model

Tests were written first for a no-claim Think preflight, exact batch membership, content-free
receipts, one-batch pause, complete resume, actual prompt-size enforcement and operator invocation.
They initially failed because neither the control contracts nor `run_source_trial.py` existed.
Self-review then found that accepting a parsed prior receipt was weaker than the trial's sealed-stage
contract; both handoffs now require and verify the exact prior file SHA-256 before parsing.

The smallest control reuses the existing fixed-count assimilation worker, canonical runtime
composition, Codex prompt renderer and evaluation hard-cap adapter. Preflight performs no database
mutation and freezes every pending ASSIMILATE route/Evidence pair, deterministic batch membership,
trigger sizes, semantic search/repair budgets, worst-case physical calls, a per-call rendered-prompt
limit and an estimated input-token ceiling. Scripted execution returns only `no_change`, publishes
complete batches through the real workflow, supports prefix-only pause/resume and records exact
request/prompt/token sizes without content. It launches no subprocess, makes no external model call
and creates no Object-State effect.

Lifecycle accounting: add provider-free control contracts and composition to the existing local
trial app, one explicitly selected script, PostgreSQL/operator tests and a runbook; modify the
expedited plan/current position/TODO only. Supersede the parsed-contract-only handoff during this
boundary before release. Retire or delete no repository code, schema, migration or artifact.
Preserve provider clients, canonical import, production readiness fences, fixed-count batching,
Semantic prompts/contracts, State behavior and every deployed-role default unchanged.
TODO-20260906-076 still owns eventual deletion of this temporary lane. TRIAL-4-live remains
unimplemented and requires explicit external-model/data-egress authority; TRIAL-5 still owns full
capture/normalize/import command composition and the spammer rehearsal.

The complete trial/control, architecture, Evidence/document, Object and evaluation-cap regression
lane passes all 177 selected tests against disposable PostgreSQL. Existing fixed-count
pause/recovery and Codex prompt-rendering tests also pass. Strict mypy passes all 172 source files;
full Ruff rules, architecture boundaries, public snapshots, affected-file formatting and diff
hygiene pass. The repository-wide no-PostgreSQL suite remains explicitly non-green at 108 failures,
870 passes, 444 skips and 49 deselections. The failures remain the known absent historical
evaluation/preflight artifacts, unavailable local wheel build backend and default-socket
PostgreSQL assumptions; no changed trial test fails. Repository-wide formatting remains non-green
on the same 36 untouched baseline files. The test database is tmpfs-backed and synthetic; it is
destroyed after validation.

## 2026-09-06 — TRIAL-5 composes and measures the complete provider-free source path

Tests were written first for explicit capture/normalize and canonical-import commands, exact sealed
resume with the provider offline, both source branches and a loopback-only external-process E2E
gate. They initially failed because the operator script exposed only TRIAL-4 Think controls.
Self-review found two security/correctness gaps before closeout: an already sealed path initially
trusted its artifacts without comparing them to the newly supplied authority-bearing configuration,
and raw Pydantic errors could echo an accidentally embedded secret. Exact tenant/source/install/
generation/configuration-digest comparison and content-free validation errors now close both gaps.

The smallest composition adds no runtime service. `run_source_trial.py` now invokes the existing
bounded clients, durable custody, pure normalizers, sealed observation spool and canonical importer
as four explicit stages. Credentials remain environment-only; strict disabled templates contain no
secret values. The opt-in E2E test imports no sibling code and refuses a non-loopback provider,
non-loopback database or tenant not explicitly named synthetic. It proves both captures, artifact-
only replay, two byte-identical canonical imports, complete preflight and one provider-free Think
batch through actual mock HTTP processes.

The large synthetic rehearsal selected 14 readable public Slack channels and 1,362 Notion pages.
Capture/normalization sealed 2,246 and 1,362 observations in 10.48 and 48.16 seconds. Four-worker
canonical import produced exactly 3,608 Evidence, bindings and pending routes in 180.94 seconds;
preflight covered 361 batches in 1.21 seconds. Fifteen capped invocations drained all 361 batches in
1,100 seconds with 361 successful local calls, zero retries/failures/external calls/State effects
and all 3,608 routes published. Its 1,805-call and 27,075,000-input-token worst-case ceilings remain
a hard warning, not paid-model authorization. The spammer prepare command itself remained non-green:
an unrelated Mercury seed collided after 24,848 source events had replayed. The Slack/Notion run was
usable, but the sibling defect is retained as an explicit limitation.

Lifecycle accounting: add two disabled documentation templates and an opt-in E2E test; modify the
existing operator script, runbook and expedited plan/learning records. Supersede the Think-only
operator surface with complete explicit trial-stage composition. Retire or delete no repository
code, schema, migration, contract, proof artifact or runtime path. Preserve PR 0B–2D, fail-closed
production routes, canonical Evidence semantics, existing fixed-count Think batching, provider
clients/normalizers, deployed-role defaults and every live/external gate unchanged.
TODO-20260906-076 still owns deletion of this temporary lane after the governed replacement passes.
TRIAL-4-live, owner credentials, company data, external model calls, Kafka/S3, access overlays and
production activation remain unimplemented and unauthorized.

The focused connector/observation/import/Think/Evidence/Object/document lane passes 151 tests against
disposable PostgreSQL with one separately gated E2E skip. The final 12-observation real-mock E2E
passes independently in 5.38 seconds, and the earlier complete 3,608-observation real-mock run also
passes. Full Ruff, strict mypy across 172 source files, architecture, public contracts, changed-file
formatting and diff hygiene pass. Repository-wide formatting remains explicitly non-green on 39
untouched baseline files. The repository-wide non-PostgreSQL suite also remains explicitly
non-green at 108 failures, 874 passes, 445 skips and 50 deselections; failures are the same absent
historical evaluation artifacts, missing wheel backend and default-socket PostgreSQL assumptions,
with no changed trial test failure. All synthetic credentials stayed process-local. Both tmpfs
databases and mock processes were destroyed; generated trial files were moved to local trash and are
recoverable until that trash is emptied.

## 2026-09-06 — Owner sandbox proves live Slack and Notion reads before paid Think

The requesting project/change owner supplied replacement Slack and Notion credentials through a
mode-0600 file outside the repository and approved read-only use against the owner's sandbox. Exact
identity checks selected three public Slack channels where the bot was a member and five explicitly
shared Notion child pages. No provider write, company corpus or external model call was authorized.

Slack captured and normalized 28 observations. The first Notion capture stopped before committing a
page response because the web URL's compact UUID and the API's equivalent hyphenated UUID compared
as different strings. That non-green generation is preserved separately. A focused regression was
written first and failed on the old behavior. The smallest repair canonicalizes UUID-shaped page
allowlist values while preserving non-UUID provider IDs used by controlled mocks; equivalent input
spellings now also produce the same configuration digest. A new installation generation and fresh
capture then sealed five Notion observations.

Both sealed sources replayed with credential variables absent and reproduced their exact spool
digests. Two canonical imports produced the same receipt bytes and left exactly 54 Evidence, eight
source-reference Objects, 54 current bindings and 54 pending routes. The content-free Think
preflight froze six batches with a conservative ceiling of 30 physical calls, 1,800,000 rendered
prompt characters and 450,000 estimated input tokens. The one-then-five provider-free ladder drained
all six batches with six successful local calls, zero retries, failures, external calls or State
effects, and no remaining planned batch.

Lifecycle accounting: modify only Notion trial configuration normalization, its focused regression,
the expedited plan and learning records. Add no dependency, schema, migration, runtime role,
provider write, external-model selector or production transport. Supersede raw string equality for
UUID-shaped Notion page configuration with canonical UUID equality; preserve arbitrary non-UUID test
identifiers, the failed capture evidence, all sealed receipts, existing Evidence/Think semantics and
every production gate. TODO-20260906-076 continues to own deletion of the temporary trial lane.
TRIAL-4-live still requires explicit provider, data-egress and cost/call authorization; no live-model
or company-data claim follows from this gate.

The complete 86-case connector suite passes 85 tests with one existing environment-gated skip. All
127 selected PostgreSQL source-trial, Evidence and Object regressions pass against disposable
databases. Full Ruff rules, strict mypy across 172 source files, architecture boundaries, public
contract snapshots, changed-file formatting and diff hygiene pass. Repository-wide formatting
remains explicitly non-green on the same 39 untouched baseline files. One post-import diagnostic
command was also non-green because it queried a nonexistent table name; the two imports and their
receipt digest had already passed, and the corrected read-only query proved the exact canonical
inventory. The immediate post-stop cleanup check observed Docker's asynchronous `--rm` still in
progress; a bounded retry verified that the tmpfs database was destroyed. Secrets remain outside
the repository and no changed file contains a credential.

## 2026-09-06 — One owner-sandbox Think batch passes the bounded live Codex gate

The requesting project/change owner explicitly authorized exactly one frozen owner-sandbox batch,
at most five physical calls and at most 60,000 rendered prompt characters per call, using the
existing Codex CLI provider configuration. Tests were written first for zero calls and zero route
change without a positive data-egress acknowledgment, then for exact one-batch execution and
content-free accounting. They initially failed because the live controller did not exist.

The smallest implementation adds an explicit `think-live-codex` command, a strict live receipt and
an operator-only controller. There is no model/fallback/batch-count argument: the command preserves
the existing `gpt-5.6-sol`/medium State-only prompt and protocol, requires the exact preflight file
digest and an explicit egress flag, selects exactly the first whole pending batch, and wraps the
provider with the existing pre-call prompt and physical-call caps. It does not alter canonical
Evidence, Object grounding, State semantics, deployed roles or production readiness.

The sealed owner-sandbox Slack/Notion spools were imported into a fresh tmpfs PostgreSQL database
and reproduced the exact 33-observation, 54-Evidence corpus digest. A fresh preflight froze six
batches. Frozen ordering made all ten selected members Notion-derived; a live Slack semantic turn is
therefore still unproved. One search turn rendered 29,175 characters and one finalization turn
rendered 34,322 characters. Both calls succeeded, exactly ten routes were published, one semantic
run completed and three digest-bearing State effects with Evidence support were recorded across
three Objects. Those effects materialized fourteen active attributed entries; a content review
found them coherent with the selected owner-sandbox Notion pages. Forty-four routes/five batches
remain pending. Execution stopped without automatic continuation.

Lifecycle accounting: add one live trial controller/receipt, one CLI command and focused tests;
modify the shared frozen-route status helper plus this plan and journey. Supersede no canonical or
production path and retire nothing. Preserve the source captures/spools, exact receipts, all
Evidence/Object/State semantics, fixed-count batching, disabled deployed roles and every company or
production gate. TODO-20260906-076 continues to own deletion of the temporary trial lane. Later
owner-sandbox stages, company access, full drain and production activation remain unimplemented and
unauthorized.

All 175 focused source-trial, Evidence, Object, evaluation-cap and Codex-provider regressions pass
against disposable PostgreSQL. Full Ruff, strict mypy across 172 source files, architecture,
contract snapshots, changed-file formatting and diff hygiene pass. The broader evaluation-inclusive
run remains explicitly non-green because checked-in historical evaluation artifacts are absent;
none of the changed source-trial tests failed. The first system-Python and `uv` invocations were
also non-green environment attempts (`psycopg` absent and `uv` unavailable); validation used the
repository `.venv`. A metadata-only post-run query used a nonexistent `operation` column after its
route/run/effect counts had succeeded; the corrected schema-aware audit proved three supported,
digest-bearing effects across three Objects. No company data or source-provider write occurred.

## 2026-09-06 — Fresh Slack-only owner-sandbox Think batch closes the source gap

After reviewing the Notion-only first canary, the requesting project/change owner authorized the
recommended fresh Slack-only boundary under the same exact limits: one ten-Evidence batch, at most
five physical calls, at most 60,000 rendered prompt characters per call, and the existing
`gpt-5.6-sol`/medium State-only provider configuration. The already implemented hard-cap and egress
tests passed against fresh disposable PostgreSQL before external access. No source code, prompt,
State contract, provider configuration or canonical schema changed in this boundary.

The exact sealed Slack spool replayed without a source credential and imported 28 observations as
28 canonical Evidence with 28 pending routes. Preflight froze three exact batches. The first batch
contained ten Slack Evidence and completed with one search and one finalization call, rendering
24,054 and 31,793 prompt characters. Both calls succeeded; exactly ten Slack routes published while
eighteen routes/two batches remained pending. Three supported, digest-bearing effects across all
three channel Objects materialized thirteen active attributed entries and two open Investigations.
Content review found the entries coherent with the selected messages and the Investigations
appropriately asked for the still-missing permission-test result and large-workspace benchmark
scope. No unsupported closure or commitment was observed.

Lifecycle accounting: add three mode-0600 proof receipts outside the repository and modify only the
expedited plan and journey. Add, modify, supersede or retire no runtime path, contract, schema,
migration, configuration, test or dependency. Preserve the sealed provider captures/spools, live
hard caps, canonical semantics, disabled deployed roles and every company/production gate.
TODO-20260906-076 remains unchanged and still owns eventual retirement of the trial lane. The
tmpfs database was destroyed after review, so the receipt proves the isolated source handoff but is
not a resumable State database or authorization for the remaining Slack corpus.

The ten focused controller/operator tests pass against migrated disposable PostgreSQL. The live
receipt records two successful calls, zero retries/failures, three State effects and two remaining
batches. Receipt and handoff files are mode 0600. No repository file contains the source token, no
Slack/provider write occurred, and no broader test was rerun because this boundary changed
documentation and external proof artifacts only. The previously recorded broader
evaluation-inclusive suite remains explicitly non-green due to absent historical artifacts.

## 2026-09-06 — Purpose-built Slack/Notion scale rehearsal repairs Think preflight

Tests were written first in the sibling spammer for an isolated idempotent scale run, exact counts,
hard shape bounds, provider-visible Notion identity and genuine multi-year Slack history. The first
tests failed because the scale module did not exist; later assertions exposed that the first draft
reported Notion's internal database workspace ID and placed all Slack messages within hours of a
single four-year-old instant. Spammer commit `8f6b014` now provides a bounded CLI profile with five
Slack channels/10,000 messages distributed across four years and three Notion pages/18,000 blocks,
plus its exact content-free manifest. The user-owned untracked spammer handover file was preserved.

The loopback capture sealed all 10,000 Slack observations and all three 6,000-block Notion pages
with zero skips or truncations; credential-free replay reproduced the exact spool digests. The
final-candidate four-worker canonical import wrote exactly 15,940 Evidence, bindings and pending
routes in 358.38 seconds at 293,664 KiB maximum RSS. Reverse source-order replay before Think
reproduced the exact receipt in 244.55 seconds. Every Notion page became 1,980 bounded sections,
uniquely accounted for all 5,940 paragraph block IDs, and retained all 60 distinct headings as
heading context. No Evidence was blank or exceeded 8,000 characters.

The first provider-free Think attempt was non-green: a ten-item batch passed the old content-only
preflight but terminalized as `mandatory_trigger_set_too_large` before any model call. Tests then
required exact mandatory-context accounting and fail-before-receipt behavior. The active
`trial-think-preflight-v2` now mirrors Retrieval's Evidence/locator/source/Object cost and leaves V1
parseable only as historical evidence; both controllers execute V2 only. The final V2 five-item
plan covered 3,188 batches in 1.76 seconds, with a maximum mandatory context of 16,659 under the
20,000-character cap. One real provider-free assimilation batch completed in 22.42 seconds with
one local call, a 23,206-character rendered prompt, zero failures/retries/external calls/State
effects, and exactly five published routes. Its deliberately conservative full-plan ceiling is
15,940 physical calls and 239,100,000 estimated input tokens, so paid company Think must remain an
explicitly selected cross-source/time cohort rather than a full automatic drain.
After preserving V1 and moving active execution to V2, the final code resumed the same frozen plan
at its second complete batch. It completed in one local call with a 42,132-character prompt, zero
failures/retries/external calls/State effects and another five published routes; 15,930 routes
remained pending before the disposable tmpfs database was destroyed.

Lifecycle accounting: add only the V2 trial preflight contract/cost gate, overflow and historical-
compatibility regressions, a Notion character-bound regression, spammer scale generator, and
records. Supersede V1 for execution and the earlier generic spammer corpus as the principal volume
assay; preserve every V1 receipt, failed preflight receipt, canonical schema/migration, Evidence
digest, Object binding, Retrieval budget, Semantic prompt, State behavior, fixed-count downstream
batching, deployed-role default and production gate. Retire or delete no repository path. The
synthetic scale capture/receipts remain outside the repository for the imminent trial rehearsal;
TODO-20260906-076 still owns eventual temporary-lane cleanup.

The focused source-trial, Slack/Notion, document, assimilation, architecture and contract suite
passes against disposable PostgreSQL with its one expected loopback-environment skip. Full Ruff,
affected-file formatting, strict mypy across 172 source files and diff hygiene pass. One spammer
fidelity run was non-green because sweep mode disables the 429 expected by that test; the correct
fidelity-mode rerun passed all 26 selected tests. A post-Think import replay was also non-green by
design because exact import audit requires all routes pending, which corrected the runbook order.
The previously recorded broader repository suite remains explicitly non-green for its baseline
artifact/environment failures and was not relabeled green.

## 2026-09-06 — Trial grounding adds source-scoped actors and curated exact entities

Before the company-data trial, the requesting project/change owner selected a bounded grounding
upgrade so Think can maintain State on more meaningful Objects without requiring a complete staff
directory. Tests were written first for actor-bearing source headers, two source installations with
the same provider actor ID, curated Project matching, ambiguous-alias abstention, multi-binding
receipt accounting and Think preflight aggregation.

New canonical imports create one Person Object per tenant/source-instance/provider-user reference.
Slack messages bind to their channel and actor; Notion sections bind to their page and explicitly
labelled source-reported last editor. An optional strict catalog supplies readable actor labels and
small typed entity/alias seeds. Matching is deterministic, longest/non-overlapping and exact;
ambiguous names remain unbound. Think preflight still requires the trusted container binding and now
collects every resolved Object on each Evidence while including all Object names and aliases in the
existing mandatory-context limit.

New execution emits `trial-canonical-import-v2` with the catalog digest and separate container,
actor and entity binding counts. V1 remains readable historical evidence, but its database cannot
be reused because the stable source-context rendering changed. No migration, provider acquisition,
access policy, State semantic, model prompt or fixed-count batching behavior changed. The new path
still requires a fresh disposable database and provider-free preflight before any paid call.

Disposable PostgreSQL validation passed the focused trial/import/Think/CLI suite and the broader
Object, Retrieval, assimilation, document and architecture regressions. Two additional four-worker
scale probes each imported 1,000 Slack Evidence: source-container plus actor grounding produced
2,000 exact bindings in 26.93 seconds, while every item also matching one curated Project produced
3,000 exact bindings in 43.31 seconds. Both temporary databases were destroyed. These are local
component timings, not a company-volume SLO or production claim.

## 2026-09-06 — Grounded full-scale rehearsal passes sealed replay through bounded Think

The final provider-free rehearsal regenerated the purpose-built sibling-spammer corpus in a
disposable PostgreSQL database: 10,000 Slack messages across five channels and four years plus
three Notion pages containing 18,000 blocks and 14.4 million source characters. The first seed
attempts were explicitly non-green because no simulator database was running and then because the
sibling `.env` selected an incompatible cached database user. Starting an authorized disposable
database and supplying its synthetic URL explicitly resolved the environment mismatch. Loopback
capture sealed 10,000 Slack and three Notion observations with zero skips/truncations. With both
mock providers stopped and both credential variables absent, exact replay reproduced spool digests
`be355f0a1bd6ff4961bcad5a56c62e05a4fde539357980ff846800f311623559` and
`69972e52f16d97295360e8a840f053b4e5c993f8b3ebb813a23cffee59ddcc80`.

The first fresh V2 import was correct but showed zero curated-entity bindings: the catalog label
occurred only in the source-container title, whose span is intentionally reserved for the trusted
provider reference. No runtime rule changed. The synthetic catalog was corrected to use one
independent phrase in each Slack body, and the disposable V1 database was recreated and migrated.
The final fresh import produced exactly 15,940 Evidence, 11 Objects and 41,880 resolved bindings:
15,940 container, 15,940 source-scoped actor and 10,000 curated Project bindings. It took
approximately 14.6 minutes. Reversed-input replay took approximately 9.5 minutes, created no
duplicate Evidence and emitted byte-identical receipt SHA-256
`f02fed286cc64c4f49018e1b2129af9d0defa3092e8a79678fba477edf8c3057`.

Exact preflight covered all 3,188 five-item batches in 2.92 seconds. Mandatory context peaked at
16,962 characters under the 20,000-character bootstrap cap; trigger content peaked at 16,444.
One provider-free batch completed in 16.77 seconds with one scripted call, zero external calls,
failures or State effects, publishing exactly five routes and leaving 15,935 pending. The database
audit found one tenant, zero blank or over-8,000-character Evidence, zero ambiguous current
bindings and zero duplicate Evidence IDs. The full-plan conservative ceiling remains 15,940
physical calls and 239,100,000 estimated input tokens, so no company-wide paid drain is implied.

Lifecycle accounting: modify only the expedited plan, runbook, journey and reusable learnings. Add
no source code, runtime path, schema, migration, dependency, configuration template or test. Retire
or supersede nothing; preserve the sealed local proof until cleanup, the fixed-count Think path and
all company-data, external-model and production gates. `decisions.md` and `todo.md` require no
change because the rehearsal made no new architectural decision and resumed or completed no
existing deferral. After recording the content-free proof, both disposable databases were destroyed,
all mock listeners were confirmed stopped and the synthetic artifacts were moved to local trash,
where they remain recoverable until that trash is emptied. Architecture, contract snapshots, Ruff,
strict mypy across 172 source files and diff hygiene pass. The focused source-trial suite passes 34
tests and skips 11 default-socket PostgreSQL fixtures; the full disposable rehearsal exercised those
database paths directly. The previously recorded broader repository suite remains explicitly
non-green for baseline artifact/environment failures and was not relabeled green.

## 2026-09-06 — Safe Slack/Notion discovery starts non-owner trial onboarding

With the company trial imminent, the requesting project/change owner selected a customer-owned
internal Slack app, explicitly requested DM coverage, and authorized a temporary HTTPS callback
tunnel. The first tests were written for bounded Slack public/private/DM/group-DM inventory, Notion
shared-page search, deterministic JSON POST, token-free results, undiscovered-resource rejection and
private output permissions. They initially failed because no discovery or POST contracts existed.

TRIAL-6A adds only read-only provider discovery and configuration generation. Slack discovery pins
the exact workspace and authorizing user, rejects bot tokens whenever private conversations are
requested, paginates the explicitly requested conversation types and returns stable typed resource
metadata. Notion discovers only shared pages, canonicalizes UUID-shaped IDs and extracts bounded
display titles. The app layer accepts only discovered selections and creates disabled existing
trial configurations containing environment-variable references rather than tokens. Output is
atomic, mode 0600, collision-safe and stored beneath a mode-0700 directory.

Lifecycle accounting: add two provider discovery modules, strict discovery/configuration contracts,
one app-layer builder, focused tests and public contract snapshots; modify the bounded HTTP client
to support deterministic JSON POST and update records. Supersede and retire nothing. Preserve all
existing capture, normalized spool, Evidence/Object import, fixed-count batching, State, Think and
production readiness behavior. OAuth/callback/tunnel execution is TRIAL-6B, and selected private
conversation capture is TRIAL-6C. Company consent, provider credentials and model egress remain
external gates; TODO-20260906-076 owns eventual removal of the temporary onboarding lane.

The complete connector-plus-architecture run passes with one existing environment-gated skip.
Strict mypy across 175 source files, repository Ruff, architecture boundaries and regenerated public
contract snapshots pass. No provider or model was contacted, no secret was used, and no database,
migration, runtime dependency, deployed role or donor import changed.

## 2026-09-06 — Provider-free OAuth onboarding emits reviewed disabled selections

TRIAL-6B began with failing contract tests for provider-bound one-time state, Slack user-only scopes,
Notion exchange, wrong-workspace rejection, denial/replay behavior, private token storage, operator
authentication, callback routing, escaped inventories and exact-origin selection. The implemented
surface runs only on a literal loopback bind behind a separately operated approved HTTPS tunnel. It
generates a customer-owned Slack manifest with no bot, events or Socket Mode, and it uses Notion's
OAuth page picker. Slack authorization covers only the consenting user's visible private and direct
conversations; the implementation neither claims administrator-wide DM access nor stores multiple
users' tokens.

OAuth state is provider-bound, expiring, lock-protected and consumed before the non-retried code
exchange. Optional expected-workspace assertions reject the wrong tenant before storage. Client
secrets remain environment references; user/provider tokens are placed only in a disposable atomic
mode-0600 file under a mode-0700 directory. Token-free connection contracts feed existing bounded
discovery, and explicit selected resources feed existing builders. Generated Slack and Notion
installation contracts remain disabled and reject undiscovered IDs. The operator UI uses a
one-time bootstrap, a Secure/HttpOnly/SameSite=Strict cookie, exact-Origin form submission, escaped
provider strings, bounded bodies and no request logging. Startup/health output contains no secrets.

Self-review also found that JSON key sorting did not make serialized `frozenset` allowlists stable.
The existing private-config writer now explicitly sorts only its evidenced unordered authority
fields before atomic write. No migration, runtime dependency, provider write, donor import,
capture behavior, Evidence/Object/State semantics, fixed-count batching, deployed role or Think
path changed. Provider-free tests use only sanitized mock responses; no OAuth provider or tunnel was
contacted. TRIAL-6C remains responsible for proving selected private-channel/DM/MPIM acquisition
through the sealed ingestion lane, and real company consent/credentials/model egress remain gated.

## 2026-09-06 — Selected Slack DMs pass provider-free sealed ingestion and scripted Think

TRIAL-6C started with failing tests because the existing Slack installation contract and capture
path knew only public channels. The smallest compatibility-preserving extension adds an exact set of
conversation kinds. Public-only configurations that omit this field retain the prior digest and
normalization bytes. Onboarding derives the field from selected typed inventory and serializes it in
stable order. Any non-public selection rejects bot authority before inventory or history reads.

Initial implementation reused `conversations.list` with private and DM types. Self-review rejected
that approach because raw custody would have retained metadata for unselected private conversations.
The final path calls `conversations.info` independently for each selected ID, validates its returned
kind, then reads only that conversation's bounded history and replies. Normalization derives stable
private/DM/group-DM container labels, records `slack_conversation_kind`, preserves source-scoped
actor IDs and explicitly skips a thread parent repeated in replies. It retains the established
`slack.channel.id` source-reference namespace so the temporary addition does not fork Object
identity or existing adapters.

Sanitized V1 tests prove selected-only requests, bot rejection, all three non-public kinds, typed
container/actor output, thread-parent overlap deduplication, stable configuration serialization and
the historical public digest. The sibling spammer's 21 conversation/two-token tests passed against
an isolated PostgreSQL container. Its first attempted run was explicitly non-green because the
cached test database at loopback port 5432 was absent; rerunning against the disposable port 55439
passed. A fresh historical spammer seed logged unrelated Jira actor warnings but produced the Slack
DM/MPIM corpus used by the gate.

The final live-local, provider-free V1 run selected one consenting synthetic user and exactly two
visible DM/MPIM conversations. It captured and sealed 373 normalized observations, replayed without
credentials, imported 373 canonical Evidence and nine Objects with 746 current bindings, reproduced
the import exactly, preflighted fixed five-item batches, and completed one scripted batch: five
routes published and 368 remained pending. No external model call or real provider/data was used.
The Slack mock listener and disposable database/container were stopped and removed afterward.

Lifecycle accounting: add the one typed configuration field and private-capture regression; modify
Slack acquisition/normalization, onboarding output, the opt-in spammer assertion, public snapshot
and records. Supersede and retire nothing. Preserve public-only authority/digest semantics, raw and
normalized custody, V2 import/grounding, fixed-count downstream batching, migrations, deployed-role
defaults and all live/production gates. Multi-user token aggregation, real company access,
authorization overlays, webhooks and production transport remain unimplemented.

## 2026-09-06 — Independent Slack and Notion roots gain bounded acquisition concurrency

TRIAL-6D began with failing barrier tests: neither connector accepted an acquisition-worker limit,
and two independent resource reads could not overlap. The smallest implementation adds a strict
one-to-16 worker field, defaulting to one. When explicitly raised, Slack captures different channel
histories concurrently and then different discovered reply threads concurrently; each individual
history/reply cursor chain stays sequential. Notion concurrently captures selected root trees,
while a shared claim set ensures overlapping selected trees capture each block resource once and
each claimed block's pagination and breadth-first traversal remain sequential.

The shared source HTTP attempt budget is now lock-protected, as are Slack's total message bound and
Notion's total block-page/block bounds. Completion order cannot affect the sealed manifest because
resources and receipts retain their stable resource identities and custody seals them canonically.
Default-one configurations omit the new operational field from the authority digest, preserving
existing capture semantics; choosing more workers is an explicit new authority configuration and
requires fresh custody. Four workers are recommended for the disposable large-corpus trial, subject
to provider rate limits and `Retry-After`.

Lifecycle accounting: add only the two bounded configuration fields and concurrency regressions;
modify the shared HTTP budget, Slack/Notion acquisition loops and trial records. Supersede, retire
or delete no runtime, contract, migration, fixture or proof artifact. Preserve sequential per-
resource checkpoints, sealed raw custody, normalization, V2 canonical import/grounding, fixed-count
Think batching, disabled deployed roles and every company-data/production gate. Kafka/S3 runtime,
distributed acquisition, continuous sync and provider throughput qualification remain deferred.

The focused 27-test HTTP/Slack/Notion gate passes. The expanded 124-test connector, onboarding and
source-trial gate passes 116 tests and skips eight PostgreSQL-dependent cases because the default
local server is unavailable. Repository Ruff checks, strict mypy across 178 source files,
architecture boundaries, public contract snapshots and diff hygiene pass. The 1,511-test repository
run remains explicitly non-green with the previously evidenced classes of unavailable checked-in
evaluation artifacts, no default PostgreSQL server and a missing local wheel build backend; none of
its failures are in the changed connector or trial paths, so it is not relabeled green.

## 2026-09-06 — Shared request pacing protects concurrent live-source acquisition

TRIAL-6E began with a failing concurrent fake-clock test because the shared HTTP helper had no
minimum request-start interval. The smallest change adds a strict zero-to-60-second millisecond
setting and one monotonic schedule protected by the existing request lock. Every worker and retry
using that client now shares the same pace; provider `Retry-After`, retry ceilings, request budgets,
timeouts and response bounds remain unchanged. Zero preserves historical digest semantics, while a
nonzero interval is authority-bound and requires fresh custody.

The live Notion rehearsal uses a 350 ms minimum interval and two acquisition workers. That targets
about 2.86 request starts per second below Notion's documented average connection limit while still
allowing independent page work to overlap during response latency. No provider was contacted and no
credential, schema, migration, normalized contract, Evidence/Object path, access behavior or Think
code changed. The connector suite, targeted Ruff/mypy, architecture and regenerated contract
snapshot gate pass; live-provider rate behavior remains an explicit rehearsal observation rather
than a production claim.
