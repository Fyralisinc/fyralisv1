# Learning minimal contract: native failing gate and implementation map — 2026-10-29

The first deliverable is complete: **25 native-boundary checks run in41.01s;15 fail on the
intended requirements and10 controls pass, with0 setup/teardown errors and0 skips**. These are
ordinary failing assertions, not xfails or allowances. Runtime fixes are not implemented.
No model/company API call or full Alpen copy was made. Alpen remains paused.

This follows the [code/trace audit](learning-core-boundary-audit-20261029.md) and
[stage plan](../plans/learning-minimal-contract-gate-20261029.md). It replaces speculation about
these interactions with a small reproducible baseline. It does not establish comprehensive
coverage, a zero-repair rate, semantic completeness, production readiness or a Learning latency
budget. Several failures concern newly chosen simpler contracts; the historical policies they
replace were intentional. The lookup authorization and host-fault cases are correctness defects.

## Executed gate

`make test-learning-minimal-contract` first passes `consolidation-check`, then executes the seven
new modules. Make exits2 because pytest exits1 on the15 assertions. The static consolidation
check validates current targets/52 mappings; it does not execute all52 guarantees.

Receipts: [JUnit](../../artifacts/learning-minimal-contract-gate-20261029/native-gate-red.xml),
[full log](../../artifacts/learning-minimal-contract-gate-20261029/native-gate-red.log),
[case inventory and executed-source hashes](../../artifacts/learning-minimal-contract-gate-20261029/native-gate-red.json).
Three new modules were subsequently formatted without behavioral changes; the closeout records
their final hashes separately. No existing test body or guarantee fingerprint was changed.

| Requirement → actual boundary | Failing normal interaction | Passing control / successful tail |
| --- | --- | --- |
| Resolved source identity survives Search → source read → capability publication | Bare Jira key Search followed by complete URI paging still demands bare-key paging.1red. | Same spelling publishes first time; genuinely unfinished scope requires completion. The alias case follows today's redundant instruction, then publishes the unchanged command and cold-replays.2green. |
| First valid combined explanation/result applies once | Native SDK first combined submit returns `needs_effect`, forcing resubmission.1red. | Malformed native arguments preserve the saved account; explicit correction publishes learned knowledge and cold-replays. The red also completes its current resend tail.1green. |
| Select capability support; diagnose known bad support before expensive basis work | Pathless wrong-view feedback, basis authorization before known-invalid support rejection, and required quote retyping.3red. | Genuine raw Evidence wording paired with an issued State reference is rejected; replacing only the quote preserves the whole program/episode and publishes/replays. Reference-only red falls back to today's valid quote-bearing form before its final assertion.1green. |
| Reading acknowledged Learning input does not retry publication | Public `observed_input` reaches the actual Inquiry writer on a capacity-pending result.1red. | Read-only authorization denies withdrawn uncited evidence, succeeds after restoration and preserves strict completed-purpose rejection with no writer calls.1green. |
| Pending Inquiry registration does not stop unrelated frozen research | Actual fifth-batch worker stops after interval0→6 with interval6→12 available and capacity unchanged.1red. | A real budget checkpoint still pauses unfinished research, retains its claim/earlier acknowledged answer and prevents ordinary polling from starting another session.1green. |
| Trusted host faults abort; model input mistakes remain correctable | Four Goal SDK tools turn `SemanticHostDefect` into ordinary tool feedback; three material/history/source SDK tools do so for invalid trusted output.7red. | Existing prepare/Search host-abort controls stop the exact child. Bad model arguments receive ordinary feedback and a corrected call succeeds.3green. |
| Full-input authorization includes ordinary Inquiry lookup | An Inquiry created after preparation, discovered only through native lookup, is omitted from publication reauthorization; its sole source can become private without rejection.1red. | Initial Discovery-covered Inquiry withdrawal rejects; restoration permits publication and cold replay. The lookup red also completes publication/replay before asserting the missing denial.1green. |

The PostgreSQL fixtures use production stores/native callbacks with deterministic semantic
choices. The authoring, capability, identity and fault probes also cross the actual local MCP
SDK/server boundary. The worker/receipt/lookup probes exercise native callback/store boundaries;
they do not claim a paid model made these choices. A successful recovery tail does not make the
initial interaction pass. Assertions beyond the worker's failing second-interval boundary remain
unexecuted requirements, not success proof.

## Exact implementation map

The implementation should keep three existing responsibilities: resolved acquisition, durable
research acknowledgement, and explicit canonical publication/recovery. No new cache framework,
dependency registry, reviewer, service or schema table is established as necessary.

### 1. Carry resolved source identity; close lookup authorization

Producers: Retrieval's existing source resolver/page construction, native Search `source_reads`,
explicit source pages and Inquiry lookup deliveries. Consumers: Learning source progress,
material-read readiness, page reuse, saved context/digest and `_authorize_learning_contexts`.

- Use the existing resolver's scope identity for coverage/progress, not caller spelling. Keep raw
  locators as navigation/audit evidence. Do not collapse tenant, source instance, snapshot/revision,
  document root, section or comment. Do not canonicalize merely by basename/page ID.
- Recognize already acquired exact pages across accepted aliases without reacquisition or a new
  explanation. Preserve true unfinished cursor requirements under the current coverage policy.
- Include every `inquiry_lookup_deliveries.investigation_ids` in the existing centralized Inquiry
  authorization. Currently `lookup_investigations` records ordinary deliveries, but only a
  capability-need lookup creates `InquiryReadReceipt`; the reauthorizer omits ordinary IDs.
  Reuse `_inquiry_writers_visible` for full current/snapshot source checks. Do not treat citation
  selection or semantic relevance as a privacy exemption.
- Carry equivalent identity through standalone native reads and saved recovery. Historical raw
  contexts/receipts are immutable; decoding/normalization must not rewrite acknowledged digests.

Owners: `retrieval/postgres.py`, `providers/codex_cli.py` acquisition delivery, and
`semantic_loop/scientific_learning.py` read/progress/authorization. Root/section normalization also
involves the existing offline importer/document resolver; its multi-section PostgreSQL gate is
still required before changing that separate path.

First gate: `test_learning_source_identity_contract.py` and
`test_learning_lookup_input_contract.py`. Lane map:
[identity proof](../../artifacts/learning-minimal-contract-gate-20261029/identity-proof.md).
Retain fresh rights checks on publication/replay and exact page membership, not just output size.

### 2. Use the existing host-abort mechanism consistently

Producer: trusted Goal callbacks or Learning reader output. Consumer: registered MCP response
validation → existing `_abort_host_defect` latch → transport poll → exact child termination.

`CodexSearchMcpServer._register_goal_reasoning.invoke` must route typed host defects to the latch
before ordinary exception handling. Material/history/source response validation must use the
same trusted-output conversion already present for prepare/Search. Preserve malformed model
arguments as bounded ordinary input errors; do not invite correction of broken host data.

First gate: all10 cases in `test_learning_native_host_fault_contract.py`. The
[14-actor inventory](../../artifacts/learning-minimal-contract-gate-20261029/fault-contract-change-map.json)
distinguishes7 failing probes,2 passing host controls and5 code-inspected actors without direct
fault probes. This protocol test proves no database transaction or postcommit recovery behavior.

### 3. Make the applicable authoring contract available before the first proposal

Producers: `learning_wire.py`, `_register_learning_pass` schemas, issued Learning handles and
`codex_cli.py` question preparation. Consumers: explain/submit/capability-publish callbacks,
context-aware decoders, native scientific submission and its existing atomic writer.

- Return the selected question's applicable rules/choices during preparation. Prune known-invalid
  alternatives rather than moving an entire duplicated generic rule packet earlier.
- Retire the `publication_delivered` first-result ritual. Reuse combined account/effect submission,
  saving the account before effect validation. Preserve explicit checkpoints as an option.
- Capability-first publication also needs the same optional account path; otherwise removing the
  scientific resend alone leaves a compulsory separate explanation tool call.
- Align advertised SDK schema, native decoder and canonical effect requirements. Keep strict
  extra-field rejection, target/owner bindings and contextual review requirements.

First gate: `test_learning_first_attempt_contract.py`. The
[handoff](../../artifacts/learning-minimal-contract-gate-20261029/authoring-handoff.json) maps the old
`test_learning_combined_submission.py` first-account ritual to the new one-submit assertion.
Preserve its account-save, pre/post-ack, postwrite and cold-recovery assertions. Do not remove the
old test or refresh a manifest fingerprint without that explicit behavior replacement.
Upfront contextual-schema fidelity and capability-first combined success need additional focused
tests when the concrete contract is selected; today's first-submit red does not prove them.

### 4. Bind capability metadata and support from issued records

Producers: capability native schema, handles and operation decoder. Consumers:
`publish_capabilities`, pure capability validation, `capability_store`, scientific capability
review, Goal assessment/Gap and composition/readback. Preserve exact selected record versions.

- Introduce the smallest capability-only support shape: `{entry_version_id: S1}`, with an optional
  legacy exact quote checked when supplied. Do not weaken scientific `LearningObservation`, accept
  raw Evidence wording as State wording, or fabricate a quote by copying an unbounded State body.
- Diagnose a wrong legacy quote at its exact field path/reference/support view before expensive
  basis work. This is cheap input validation, not a substitute for fresh admission authority.
- For revise/episode/retire, select an exact existing `CapabilityReference` `(id,version)` and bind
  immutable provider/expected version from that issued record. Never rebind to the latest DB head.
  Create still needs semantic definition/provider input. Preserve concurrent-version rejection.
- Audit every `.quote` consumer and saved JSON decoder before changing support. Old quote-bearing
  versions/receipts must replay unchanged. No relational migration is currently proposed; JSON
  compatibility/versioning still needs an explicit decision and executable old/new decoder gate.

First gate: `test_learning_capability_authoring_contract.py`; detailed
[wire/consumer map](../../artifacts/learning-minimal-contract-gate-20261029/capability-contract-map.md).
Operation-specific target edits, stale-CAS correction, long-State support, old/new receipt
compatibility, withdrawn new reference-only support and rollback are not implemented/proved here.
Support references prove provenance identity, not semantic entailment of a capability claim.

### 5. Make Learning-input reads receipt-only; keep recovery explicit

Existing `_observed_input_digest` already verifies acknowledged attempts, saved issued contexts,
digests and the complete uncited authorization closure. Reuse it through `_sealed_input`.
Remove writer-capable `_finish_native_pass` from public `observed_input`, `completed_input` and
Goal `before_goal_start` query preparation. Completed-purpose input must still require canonical
completion; it cannot claim a pending effect is published.

Keep `_finish_native_pass` semantics for actual execution and explicit recovery. Its other callers
include end-of-pass execution, pending replay, budget checkpoint recovery and publication-review
resume. Changing the function globally would remove necessary recovery.

Consumers: Goal shared-session prerequisites, `app.compose` Learning input authorizer, Answering
feedback reauthorization, `CapabilityInquiryService.review/_issued`, worker receipt reads and
explicit standalone/manual execution. Preserve purpose routing, ACL withdrawal checks and
provider-free replay. Full inventory:
[receipt/read map](../../artifacts/learning-minimal-contract-gate-20261029/receipt-read-map.md).
First gate: `test_learning_receipt_read_contract.py`; actual shared Goal callback and explicit
lost-ack recovery remain affected follow-on gates, not newly executed proof here.

### 6. Let acknowledged pending publication coexist with bounded research progress

Reuse existing journals, seed acknowledgements, frozen frontier intervals and pending obligations.
Do not add a second queue/status store, lift quotas or mark a pending Inquiry completed.

- `_complete_seed` may release only that seed's frozen intake claim after validated durable
  acknowledgement, through existing `learning_pending.acknowledge_seed`. Unfinished research and
  newly arrived/concurrent intake remain held/preserved.
- Worker `_execute` may advance research progress while retaining pending publication IDs through
  the existing bounded next-pass recipe. Keep real budget/indeterminate pauses and no-progress stops.
- Ordinary `_claim_seed` must skip acknowledged publication waiters without preventing explicit
  recovery of that seed. Later Discovery must see pending questions read-only from journals so
  continuing research does not rediscover duplicate questions or invent canonical Inquiry IDs.
- `resume_failed` must find pending obligations from earlier passes after a later pass completes.
  CLI watch classification must distinguish that state from fatal/unacknowledged failure.

First gate: `test_learning_pending_progress_contract.py`; exact owners and currently unexecuted
post-failure assertions:
[worker proof/map](../../artifacts/learning-minimal-contract-gate-20261029/pending-progress-proof.md).
Claim release/concurrency, pending orientation, standalone selection, earlier-pass exact-once
recovery and CLI behavior require their narrow gates when implemented. A passing budget control
does not qualify those successful continuation paths.

## Remaining design/proof boundaries

The six maps above are not the whole audit implemented. Preserve the audit's other unresolved
boundaries in the implementation scope:

- Bounded positive claims versus exhaustive conclusions: starting a page scan must not silently
  assert exhaustive coverage. Current cursors/prose cannot mechanically infer semantic absence.
  Design the smallest explicit typed distinction and contradiction/coverage gate first; do not
  delete all completeness checks or add a relevance reviewer.
- Working explanation versus current proposal: remove Search-count freshness rituals without
  dropping fresh source rights, actual State/version dependencies, necessary Goal comparisons or
  admission. Empty/irrelevant reads should not require repeated prose; relevant contradiction and
  withdrawn support must still affect acceptance/correction. No per-evidence verdict is required.
- Standalone native source/history continuation must actually be registered/enabled when issued
  in feedback. Generic Notion root/section recovery still needs its isolated PostgreSQL witness.
- New operation/support interfaces need old-record replay, read-only dependency/CAS/rollback and
  postcommit/lost-ack proofs. Queries and acknowledged progress must not accidentally acquire
  write/recovery ownership. Eligible declared-Goal Next remains unexercised by the prior live run.
- After the small gates pass, run affected existing safeguards and the composed native
  read → correction → publication → Goal callback → cold replay gate. Narrow existing-data
  profiling must precede any whole-operation latency claim. This41s test-suite duration is not
  an Alpen operation measurement. Only then use a fresh isolated real-model qualification under
  explicit current authority, with company APIs off and original pauses/budgets/frozen data intact.

## Replacement lifecycle and preservation

Added: seven test modules, one scoped Make target, this plan/report and versioned proof receipts.
Modified runtime paths/contracts/schemas/migrations/configuration/dependencies/frontend: **none**.
Superseded/retired/deleted runtime machinery: **none yet**. The map names the source-spelling
coverage split, schema-unlock resend, mandatory capability quote/metadata echo, activity freshness,
read-triggered recovery and worker publication stop to replace deliberately during implementation.
Fresh permission/CAS/admission/atomicity, historical migrations/receipts, budgets and human pauses
are preserved. There is no temporary runtime flag or dual architecture to clean up in this stage.

All fixture databases are owned tiny test databases, not full Alpen copies. Existing teardown
rechecks exact OID and active clients, uses ordinary DROP and verifies absence; no teardown errors
occurred. Final catalog/provenance checks and immutable-source/receipt hashes are in
`artifacts/learning-minimal-contract-gate-20261029/closeout.json`. No unrelated database is retired.
Original data is protected by using fixture-only connections, not by claiming this stage performed
another full original-data hash sweep.

Records: Current and Journey gain this executable baseline. The audit's existing Learning lesson
already covers the finding; no duplicate lesson is added. No runtime architectural choice is
implemented, so Decisions is unchanged by this stage. No new postponement agreement is made,
so TODO is unchanged. The next work is the mapped implementation, not another expensive run.
