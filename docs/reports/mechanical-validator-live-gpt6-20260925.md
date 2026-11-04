# Mechanical validator live screen and repair audit

2026-09-25. All calls use `gpt-6-sol` at high reasoning, on isolated local
PostgreSQL clones of `fyralis_alpen_fallback_preflight_20260924_01`. The import
receipt, corpus digest and first 19 plus next 22 Evidence membership match the
saved v8 screen. Production Alpen v114 remains paused.

## Failed attempts preserved

### v9: required-null identity field trapped the model

Batch one settled its first draft, proposed both Turnkey pursuits and an Alpen
distribution Goal, then voluntarily removed a Cash App State row that repeated
its Turnkey integration report. The stage had already returned settled:true;
the host requested no repair and the amendment records no model rationale.
This is a model self-edit, not a demonstrated validator defect.

Batch two submitted one State update with no identity work and omitted
identity_batch. The parser rejected the equivalent omission of a nullable
field. The model tried to add that sibling through root and nested path
amendments, but the path editor accepted only response and source_reviews
roots. Complete restaging was also blocked by the pending rejected proposal.
This was a system design defect. The attempt was interrupted with all 22 routes
still pending; its saved draft and trace were preserved. After the fix, recovery
read that draft, applied one identity_batch root amendment and published it.
The semantic outcome remained inadequate: one second-batch State update and
no Goal revision. Its 41 published routes and 10 State effects do not qualify
source coverage.

Fix: normalize a State-only shared envelope to identity_batch:null and allow
that root in scoped path amendments. Supplied identity still goes through the
trusted identity service. Focused staging/recovery regressions pass.

### v10: a fresh prompt began with an imperative repair task

The clean v10 screen published a sparse first batch: one State update and no
Goals. Its second call read a nonexistent draft and returned natural-language
text in reviewed_draft, asking for the rejected draft and error. No second
batch draft existed, so finalization failed mechanically.

The rendered prompt began with “Repair only the cited mechanical admission
error.” The simplified repair guidance had been included unconditionally by
the legacy belief-reconciliation renderer. The v9/v10 traces show nonexistent
draft reads and v10's terminal request for missing repair context. This is a
prompt composition bug introduced by the validator edit. It explains the
repair-task behavior; the exact cause of every omitted source is not proven.

Fix: fresh belief reconciliation receives reference semantics without a repair
task. Repair guidance is added only for actual correction codes. A regression
checks both renderings. Native fresh contract v11 and inline prompt v128 mark
the corrected runtime. The v9/v10 databases, requests, tool traces and failures
remain untouched.

## v11: self-correction blocked and distinct State owners capped

The first stage settled immediately with 16 State owners, 27 entries and four
Goals: both Turnkey pursuits, Alpen distribution and the ServiceFramework
refactor. Publication wrote 19 routes and 16 State effects. Five batch Evidence
records remained uncited. The first-stage success did not establish identity
accuracy or source coverage.

Every subsequent repair was inspected:

| Event | Cause | Disposition |
| --- | --- | --- |
| Identity root amendment rejected | Identity was already accepted and the State amendment route required identity first | Clarified the explicit correction-tool path |
| Three apply_identity_decisions rejections | Host reused the immutable initial command for changed decisions | System defect: append a separate correction receipt and advance the frozen session |
| Identity root reverted to null | Model cleared the blocked amendment; original wrong binding remained | Workaround only; failed trace preserved |
| 17-owner State amendment rejected twice, including an empty retry | Host capped all State owners at 16 | System defect: remove this cross-owner veto, retain per-owner bounds |
| State restored to 16 owners | Model merged separate platform State to satisfy the cap | Failed correction preserved; publication does not qualify this distinction |

Exact transcript inspection confirms the occurrence error: whole-token `our`
occurrence 3 is Michael describing Turnkey's full stack, while occurrence 4 is
David describing Alpen's differentiators. The model initially bound occurrence
3 to Alpen Labs, then proposed the correct Turnkey binding plus occurrence 4
for Alpen Labs. The initial error was the model's; the repeated rejected
self-correction was caused by our host. A new immutable command can update the
source binding using the identity service's existing supersession mechanism.
No Object merge or destructive history rewrite is needed.

Four focused PostgreSQL checks prove issued-target rejection, invalid correction
retry, original receipt preservation, creation-reference continuity,
idempotence, interruption after correction commit, staged draft refresh and
17 distinct State owners. Provider-free proof is not live quality proof.

## v12 corrected screen

Native contract v12, inline prompt v129 and State prompt v118 are frozen with
runtime file hashes. The first 19 and next 22 source membership and corpus digest
match v11 and the prior control. The production run remains paused.

The v12 preflight SHA-256 is
`8e40ff5bacebcb6df6450135755b0428d04a7847f74c501132f4c92bdb470134`.
First-batch durable readback: 19 published routes, 18 State effects/owners,
33 entries and four Goals. Both Turnkey pursuits and the Alpen distribution
pursuit are present, with tentative scope and timing retained. Morpho Midnight
has its own planned-deployment State. Alpen's prospect State retains the
source-supported words “wallet infrastructure.” Whole-token `our` occurrence 1
binds to Turnkey and David's `us` occurrence 1 binds to Alpen Labs; source
inspection confirms both. Five batch Evidence records are uncited, so full
material coverage is not claimed.

The stage settled on its first submission, including 18 distinct owners above
the removed cap. No identity or State validation rejection occurred. The model
voluntarily amended all 33 `consequence` fields from a generic rationale to
specific explanations after the stage was already settled. This changed no
State statement, owner, source basis or Goal. Both stage and amendment passed;
there is no evidence of a validator-induced repair. No host fix is inferred
from that editorial self-edit.

First-call CLI elapsed time was 373.2 seconds, with one physical model call,
two shared Searches, 570,741 reported input tokens (491,392 cached), 10,958
output tokens and 4,345 reasoning tokens. These are bounded screen measurements,
not a production throughput or latency improvement claim.

Continuation published all next 22 routes, with 16 State effects and 29 entry
versions. It revised Alpen's distribution Goal and added a Morpho ecosystem
deployment pursuit reported by David. Both Turnkey Goals remain. Total: 41
published routes, 34 State effects, 62 entry versions and five distinct Goals
across six Goal versions. Seven second-batch Evidence records are uncited. One
current State cites issued Search Evidence outside the 41-source trigger set;
that source has not been independently assimilated. No full coverage claim.

The second call took 353.6 CLI seconds and had one initial identity rejection,
followed by a corrected joint stage and no State/Goal repair. It reported
562,591 input tokens (476,800 cached), 10,241 output tokens and 3,712 reasoning
tokens. That rejection was audited rather than attributed to the model alone.

## 2026-09-26 — Native author reference mismatch

S10 proposed a plural `we` attribution to its issued Slack Person with
author_fallback:true. The host rejected it with “author fallback requires a
plural match to the issued author.” The model retained the State report and
changed the group identity to unresolved; its second stage settled.

The source's structured author_locator is `slack:user:U07QQCKMC1G`. Its Person
was already registered under source-scoped `slack.user.id/U07QQCKMC1G`. However,
identity context, identity service, Retrieval, State/Goal readback and human
Goal paths consume `author/slack:user:U07QQCKMC1G`. The import never wrote that
canonical key. The packet showed the Person as an exact candidate but omitted
author_candidate, hiding a known authenticated author. This is a producer/reader
contract bug; relaxing authenticated-author validation would not fix it.

Both source_trial and the separate Jira importer now register the canonical
author key on the same Person while preserving native user-ID keys. Six generic
import checks and eight Jira checks pass, covering replay, source/tenant scope,
same-object reference mapping and native-author fallback. An explicit operator
script repairs old native references before a new snapshot. A pristine old-import
clone added 117 missing keys to the same 117 People; rerun added zero and kept
registry version 3055. A join verifies zero unmatched or misassigned keys. No
schema migration, destructive merge or lexical author inference is used.

An isolated clone of the completed v12 screen repaired only S10's canonical
author key through the registry API. Read-only validation of the original
rejected proposal now passes, and the native prompt exposes its author_candidate.
A `gpt-6-sol`/high single-source live reassessment settled without repair in
42.6 seconds, using one physical call (115,361 input tokens, 96,896 cached,
589 output and 175 reasoning). The model kept the already-current State
unchanged and submitted no new identity proposal. Thus the live reassessment
proves clean staging and no extra repair on this source; the exact original
author-fallback acceptance is the mechanical source-based check, not a new live
binding demonstration. Replay used no additional model call.

The small qualification script initially failed after durable publication while
serializing its call-record dataclass as a Pydantic model. Fixed reporting and
read back the completed route through replay, preserving the original CLI
trace and canonical receipts; the result receipt identifies that replay. Its
metadata file also reflects replay of the same exact reference command. This
reporting failure did not change State/Goal or source/identity history.

## Closeout and limits

125 focused checks pass: 111 State/shared-session checks plus six generic and
eight Jira import checks. Changed-file Ruff and scoped mypy pass. Canonical
handles, exact source spans, authenticated-author fallback, Evidence access,
Goal owner/basis visibility and snapshot/commit fences remain. Removed now:
nullable-root dead ends, fresh repair-task framing, semantic prose vetoes,
duplicate Goal phrase/time review and the cross-owner State cap. Replaced the
blocked native binding correction path with append-only receipts and recovery.
Native user-ID keys remain actively needed by connector binding; generic author
keys serve generic readers. Legacy identity replay and pinned historical repair
projection compatibility remain under their recorded cleanup gates. Failed
bundles, migrations and paused Alpen v114 remain preserved.

New imports carry canonical author references. Older imports require the
operator repair before freezing a fresh snapshot; this advances registry
versions and must not be applied inside an active pinned batch. Only isolated
clones were repaired here. The bounded pursuit/repair gate passes with that
proof boundary; independent source coverage, later company correction/Retrieval,
production readiness and throughput remain unqualified.

## Artifact locations

- v9: `/Users/rachinkalakheti/fyralis-company-trial-alpen/qualification-20260925-mechanical-validator-v9/`
- v10: `/Users/rachinkalakheti/fyralis-company-trial-alpen/qualification-20260925-mechanical-validator-v10/`
- v11: `/Users/rachinkalakheti/fyralis-company-trial-alpen/qualification-20260925-mechanical-validator-v11/`
- v12: `/Users/rachinkalakheti/fyralis-company-trial-alpen/qualification-20260925-mechanical-validator-v12/`
- Author fix: `/Users/rachinkalakheti/fyralis-company-trial-alpen/qualification-20260925-mechanical-validator-author/`

The v11 preflight SHA-256 is
`c3fb838db196cc25c719feb0ff27fd2993a0186092d44a60e7ffe966e4f80090`.
