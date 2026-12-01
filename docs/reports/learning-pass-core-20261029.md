# Learning core reuse: implementation and bounded qualification — 2026-10-29

The approved implementation is complete on `codex/alpen-harness-live-loop-20261024` at the
existing dirty checkout based on `3bdd37ceb5c26fdd11249e066818440daf4e87d3`. No commit, merge,
runtime promotion or original Alpen continuation occurred. The resumed native gate passes;
representative acquisition profiles preserve exact outputs. A complete saved-choice Alpen
qualification stopped at its first provenance mismatch and remains **unqualified**.

## Requirement → affected paths → executed proof

| Requirement | Existing paths changed | Executed proof |
| --- | --- | --- |
| Do not build discarded startup context | BackgroundLearningWorker `_claim`, snapshot freezing, EvidenceLedger trigger visibility | Real worker fixture blocks bootstrap acquisition and compares exact cutoffs; existing fifth-batch/restart check passes. Actual isolated worker discovery equals captured64-entry discovery. |
| Prepare each selected question once | Public seed validation, native preparation, receipt completion, shared Goal input sealing | Two actual native passes each prepare once; later research revises prior learned knowledge without deleting its immutable version. Completed cold replay prepares zero questions and uses zero model sessions. |
| Share State acquisition without sharing question scope | Existing `search_many`, Learning `_execute_search` | Actual native ordinary/expanded scope tests plus12 saved Alpen questions: exact full serialized batched/serial equality on28,931 Evidence and10,275 State versions. |
| Resolve repeated lineage/history once | `_trajectory_rows`, `_load_trajectories`, bounded `_read_history_page` | Exact full real-Alpen trajectory equality;123→27 SQL and72→24 support calculations. Native continuation preserves all59 bodies, bounded candidate chunks and invisible-hole lookahead. |
| Reuse unchanged material projections | Existing LearningMaterialDelivery and native provider callbacks | New/unchanged membership assertions;4 saved Alpen questions/8 contexts produce exactly equal32 delivery/read results with3412→439 MaterialEntry constructions. |
| Share complete input authorization only within a fresh operation | CapabilityStore authorization boundary/get_many, Learning source/input unions, Answering feedback | Uncited source withdrawal rejects; restoration completes and cold replays. Shared references/checks deduplicate; conflicting canonical source bodies reject and corrected input succeeds. Individual question eligibility remains separate. |
| Fresh publication and readback | Capability publication, State/inquiry submission, canonical admission and writers | Actual mistaken request→explicit correction→two-capability/scientific publication→cold replay. Publication clears earlier authority; postcommit grouped readback is a separate fresh operation. |
| Preserve rollback, pending work and recovery | Journal writes, completed/observed seals, Goal feedback, pending publication and resource checkpoints | Native partial/lost-ack, postcommit fault/no-model-retry, pending review, budget checkpoint/resume and shared Goal Gap/Next checks pass. In-memory read context changes only after successful journal commit. |

The composed gate is `make test-learning-pass-core`: **36 passed, zero failures/errors/skips**,
122.420s. All52 consolidation guarantees pass, preserving the prior51. Its25 recorded source/test
hashes match before/after execution and the paused candidate. These are provider-free native
mechanics and work-count proofs, not fresh-model semantic or production qualification.

Integrated mypy passes the11 recorded source modules with `--follow-imports=silent`. Scoped Ruff
reports only two preexisting E501 lines in Answering, verified against the before snapshot; it is
not represented as an entirely clean repository lint result. Scoped diff/whitespace checks pass.

## Work removed; necessary checks retained

Removed discarded worker bootstrap, repeated selected-seed/Goal preparation, completion-time
question reconstruction, per-question independent State preparation inside one Search,
per-logical-entry history round trips, repeated support closures and source chronology queries,
whole-tail history candidate fetching, repeated unchanged material projections, repeated capability
readback authorization and duplicate input sealing/completion. Read-context journaling now computes
the serialized value/digest once per actual update, preserving the existing bytes and digest rules.

Retained exact principal, tenant, scope, purpose, snapshot/cutoff and version checks; current source
rights; complete uncited input privacy dependencies; source page and history receipts; independent
question limits and eligible references; required State/Goal/inquiry comparisons; canonical admission;
atomic effects/receipts; correction and durable recovery. Read authorization never spans model turns,
writes or failed nested operations. Receipt-only completion does not confer write authority: input
sealing and cold completed replay reload and freshly authorize their complete input closure.

One canonical trajectory query remains necessary. Search snapshots lack each entry's formation-effect
metadata, learning sequence, optional history membership and exact source chronology. Current head
metadata cannot substitute for an older retained entry's formation metadata. Some selected body/support
payload is reacquired in that same query; its incremental cost remains unmeasured. No additional
carrier/cache framework was added without evidence that this residual warrants it.

## Real-data performance and complete-attempt limit

On one isolated current-schema Alpen copy, all four captured three-question State batches preserve
exact full outputs. Batched acquisition totals **76 SQL /4 connections /13.570s**, versus
**228 SQL /12 connections /27.563s** serially. Fetched rows fall114,946→71,169. Batched-first/serial-second
order and warmed storage make these diagnostic timings, not a controlled whole-pass speedup.

The saved-context projection comparison measures0.1091→0.0185s for the stated32 results; the small
projection span does not explain the historical whole-pass latency. The trajectory comparison is
likewise narrow. Do not sum these nested/overlapping profiles into a complete Learning budget or
transfer the earlier assimilation45-second target to Learning.

Actual native initial Discovery and actual worker-issued Discovery exactly match the historical
October27 request:64 frontier entries and4 required subjects. That historical run used the1239
frontier; it is not evidence of Learning after a successful batch1240.

One bounded complete-pass attempt used the current feedback/maintenance/worker path, actual native
MCP tools and exactly captured decisions, with no real provider or old allowance. Native question
selection and its first material read match. At call3, `search_state_history`, exact comparison
stops after11.343s entry-to-stop: three snapshot/cutoff freeze-time fields and one Evidence
`recorded_at` differ from the historical source. All other returned fields, material and references
match at this boundary. This is historical replay provenance drift, not a demonstrated runtime
failure. Neither the comparator nor runtime checks were weakened and no second full attempt ran.
The stopped result does not qualify complete-pass publication, Goal callbacks, cold replay or latency.

The maintenance receipt also carries Goal Review `needs_attention/CodexCliProtocolError`. October27
records the identical reviewID/status/failure/null diagnostics. Current code returns that saved
failure before reviewer dispatch; it is an inherited unresolved review, not a new provider-disabled
failure. The original protocol error's cause is unproven in these receipts. This remains a separate
maintenance limitation, not a successful review or part of the Search timestamp mismatch.

## Replacement lifecycle and preserved resources

Modified seven existing runtime files relative to the recorded pre-work snapshots: scientific
Learning, CapabilityStore, Object State search, material delivery, native provider callbacks,
background worker and Answering feedback. The other four recorded source modules remain byte-equal.
Existing public single-record readers and historical receipt decoders remain supported; the grouped
reader is a convenience over the same existing core, not a second authority system. No exported
wire/journal contract, database schema/migration, configuration, dependency, frontend,
feature flag, persistent cache, reviewer, registry or service was added. No temporary dual writer
or compatibility path needs retirement. Existing unrelated dirty changes remain preserved.

Added focused work-count/native tests, the52nd consolidation obligation and its Makefile gate.
Retained failing before witnesses. The moved grouped postcommit readback fault seam is explicitly
mapped; its original committed-effect/no-retry/indeterminate-replay assertions remain.

One owned copy was necessary because the retained originals predate current search projections.
Source: `fyralis_subject_alpen_a3d31c9501424720` /OID590918131. Target:
`fyralis_learning_scale_156e8d7149174cff` /OID597621679. Only that copy received existing migrations.
Compact profiles, native mismatch and219,843-byte native journal custody survive. Exact targetOID
and no active clients were rechecked immediately before ordinary DROP; final catalog absence is
verified. No owned copy remains. Free space after retirement:25,277,939,712 bytes.

Alpen remains human-paused, company APIs/embeddings disabled, original data/frozen runtimes and old
budgets/allowances unchanged. No paid/model call, old allowance reset or worker continuation ran.
Final protection receipts cover four paused databases/97 table scopes,25 original-source scopes,
14,195 previously protected files and a further1,460-file recent frozen bundle check.

## Remaining unproven requirements

- Complete current-data Learning→capability/State publication→shared Goal callbacks→cold replay and
  complete operation timing. Native fixture success and narrow profiles do not substitute for it.
- Fresh-model discovery, semantic completeness, correction frequency and production operation.
- Incremental cost of the remaining selected-body/history payload overlap; it is neither proven
  harmless nor established as worth a larger refactor.

No comprehensive system-audit or production-readiness claim follows from this work. Current,
Journey, Decisions, Learnings and TODO records are updated; no memory file is changed.

Primary receipts live under `artifacts/learning-pass-core-20261029`: `native-gate-resumed.json`,
`authority-review-resumed.json`, `implementation-inventory-resumed.json`, acquisition closeout/review,
`material-alpen-saved-context-profile.json`, `state-search-alpen-readonly.json`,
`saved-discovery-native-preflight.json`, `saved-native-attempt-01/`, copy custody/retirement and
protection receipts. The approved lifecycle and proof sequence are in
[the implementation plan](../plans/learning-pass-core-20261029.md).
