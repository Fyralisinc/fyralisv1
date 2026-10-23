# Document continuation and durable diagnostics — 2026-10-01

## Batch126 fresh live qualification complete — 2026-10-01

V42, frozen runtime fe0757df, completed batch126 with exact17/17 publication, one live
model invocation, zero repairs and zero tool rejections. Model gpt-6-sol/high unchanged.
Runner 371.126s; provider including tools 331.832s;
observed tool-window union 111.853s; host outside provider
39.294s. Final admission validation 0.244s;
final publication15.629s, including12.093s of refreshed context. The preparation cache was
not reused: three later Goal lookups changed the receipt inputs after resolve_and_read.
The earlierV37 fast path reused preparation in0.005s. Tool count 12.
V40 separately proved saved-proposal publication with zero calls in25.270s. V37–V41
failures/recovery attempts remain preserved. V38 acknowledged terminal failure and does not
count as semantic success. The original source database remains unchanged. Broad Alpen and
heartbeat remain paused; no batch127 started. No semantic quality review was performed.
No controlled whole-batch speedup claim: earlier126 live attempts failed,125 is a different batch.
591 initial tests, subsequent76 expiry tests,62 writer/diagnostic tests and78 EOF/provider/
database tests passed (overlapping suites, not additive); static gates pass.
See [report](../reports/document-continuation-20261001.md).

## Implemented boundary

The failed batch126 request used a section handle as if it addressed the parent document.
Native initial packets and deltas now carry the frozen document revision, title, heading,
section ordinal/count and explicit section-local offset scope. `read_document_sections`
accepts up to eight issued seeds and returns their authorized immediate neighbors without
Search/ranking or spending Search rounds. Sections are delivered in full, including when
an unchanged section had previously been shown only as a preview. Existing full sections
are not duplicated. An empty authorized neighbor set does not claim document completeness.

Neighbor membership is frozen and content-free in shared session recovery. Each request
freshly hydrates/authorizes those IDs; explicit SemanticRunRequest read handles preserve
model visibility and final citation admission. Dependent context is prepared once for a
batched continuation request. Trigger membership stays unchanged: reading a section queued
for a later batch does not publish that section's route. Provisional identity preparation
includes the read membership in its reuse signature.

Range errors now identify the exact read index, requested range, authorized length, section
scope and next action. Only a freshly authorized source discloses these bounds. The private
MCP receipt captures a defensive copy of arguments before validation/execution and a terminal
result before a qualification stop. A request ID joins these records to safe progress events;
all rejection paths count once per request, including result-shaped errors and SDK errors.
Raw request/response material stays in the opt-in private sink, not normal progress.

## Verification and corrective findings

The focused tests exercise a three-section document across separate batch membership, full
text delivery, citation admission, interruption/recovery, current revocation, same frozen
revision after a newer revision arrives, unchanged Search budget and exact route publication.
A real local MCP client/subprocess verifies saved invalid offsets 6500:16000 against length
3621, precise feedback, one rejection and termination before the client gets the rejection.
Existing successful calls and diagnostic sink failures remain covered.

Integration work caught two important gaps before live qualification: hydration alone did
not cross the model-visible Evidence boundary; a previously previewed section upgraded to
full delivery could still be classified as unread. Both now have regression assertions.
Fixture setup also needed ordinary document-outbox expansion, held identity routes, a signal
type and Goal capability before it could exercise the shared runtime. Expanded diagnostics
required existing receipt consumers to select event types rather than assume every record
was a successful tool result. The first failed broader gate is preserved.

Gate artifacts and the authorized isolated batch126 rerun are saved at:
`/Users/rachinkalakheti/fyralis-company-trial-alpen/document-continuation-qualification-20261001-37`.
The provider-free gate passed 591 distinct tests (591 broad,
86 final focused; overlapping cases counted once), including the final
preview-to-full admission correction. Mypy (235 source files), architecture, reviewed public
contract snapshot, Ruff and changed-file formatting pass. One isolated live batch126 is next.

## Lifecycle and proof limits

Added bounded continuation and explicit read membership; modified retrieval, native projection,
provider/MCP, shared recovery, visibility, tests and public contract snapshot. Superseded the
section/document ambiguity and generic range diagnostic. Removed duplicate rejection counting
and positional assumptions in private-receipt tests. Preserved ordinary section-local reads,
Search, existing recovery JSON, historical migrations, normalization, frozen batch plan and all
failed receipts. No schema migration, new configuration, model change or background worker.
No temporary dual contract was introduced. Runtime and evaluation consumers were searched;
existing file sinks accept the new lifecycle records, and legacy result event names remain.

Current/journey, this plan/report, decisions and reusable learnings change. TODO does not need
an edit: no new implementation work was deferred. Live mechanical success is not a review of
semantic answer quality. V36 failed before completion, so a successful rerun cannot establish
an end-to-end speedup over V36. Batch125 is a different-batch descriptive latency reference.

## Batch126 live follow-up and expiration consistency — 2026-10-01

V37 used one live model call and nine successful tools with zero repair/rejection. Section
continuation and prepared-context reuse worked (reuse 0.005 seconds), but publication
stopped on an Investigation catalog mismatch: initial context excluded a logically expired
row while final lookup included its still-open database row. Zero of 17 routes published.
Live runner time was 336.86s, provider including tools 306.49s, observed tool-window union
78.77s, and host outside provider 30.37s. No whole-batch speedup is established.
Retired the lifecycle-dependent `before_run` lookup switch; all lookups now project expiry,
and final publication reuses the checked preparation's expiration list. True unissued
catalog results remain errors with explicit IDs/counts. 76 focused unit/database tests
and static gates pass. V38 will replay the saved V37 proposal with provider calls forbidden.
No migration/configuration change; all failed receipts preserved; broad run stays paused.

Artifacts: `/Users/rachinkalakheti/fyralis-company-trial-alpen/document-continuation-qualification-20261001-37` and `catalog-expiration-replay-20261001-38`.

## 2026-10-01 — Complete projected expiration at the write boundary

V39 replay passed admission in 0.229s but failed at the writer, which returned projected
expiry in its receipt without applying it before novelty/backlog checks. The writer now
persists prepared expirations first in the same publication transaction. The real catalog
composition regression extends through writes, injected rollback and idempotent replay
for 0–51 active candidates plus one logically expired row. 55 writer/atomic/database tests
and seven lookup/diagnostic tests pass; typing and lint pass. Novelty feedback now states
missing review IDs and whether the novelty explanation is absent. No semantic outcomes or
source databases changed in V37–V39. V38 merely acknowledged a terminal failure and is
explicitly not success; V39 reconstructed the outcome-free checkpoint and preserved its
original attempt in the interruption archive. The next private replay uses the same guard.
No public retry policy, schema or config change; broad continuation stays paused.

## 2026-10-01 — Treat Evidence EOF as a read result

V40 revalidated the saved batch126 proposal with zero calls, exact17/17 publication and
0.235s final validation (25.27s recovery overall). Fresh V41 used document navigation but
then requested4200:12000 against a3621-character section. Precise new diagnostics captured
that request before qualification stopped:95.91s overall,68.20s provider, zero repairs.
Section metadata alone did not prevent numerical range mistakes. Native reads now return
an empty `end_of_record` result for valid nonnegative ranges past EOF, with exact bounds and
continuation guidance. Valid siblings continue; empty reads never earn citation credit.
Negative, reversed, invalid-type, unissued/revoked and revision-changed reads still reject.
No schema/model/config changes. Historical failure receipts and stricter-boundary evidence
remain preserved. Broad run paused; one fresh isolated batch126 latency attempt follows.

## Final proof artifacts and cleanup

Live receipts: `/Users/rachinkalakheti/fyralis-company-trial-alpen/document-continuation-qualification-20261001-42`. Runtime commit `fe0757df43ca42ee34e2bd81407f0e34589d2ed0`.
Removed fatal positive past-EOF rejection and the lifecycle-dependent before_run lookup switch. Canonical expiry now applies atomically before opening checks. Preserved normal reads/Search, invalid-range and authorization rejections, original normalization, schemas/migrations/configuration, all failed artifacts and paused databases. No temporary compatibility flag or deferred cleanup was added. Current/journey/report, decisions and reusable learnings updated; TODO unchanged because there is no new agreed deferral.
Token usage is recorded in timing-breakdown.json; provider dollar cost is unavailable. Provider time outside tool windows includes inference, transport and scheduling; nested host phases must not be added to tool/total time.
