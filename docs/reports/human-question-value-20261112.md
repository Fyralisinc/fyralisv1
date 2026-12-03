# Human questions must earn attention

Date: 2026-11-12. Branch: `codex/multimodal-ingestion-20261111`.
Baseline: `cce7e842`. Provider-free implementation; autonomous selectivity remains unqualified.

## Requirement and reproduced failures

An unresolved inquiry is not sufficient reason to interrupt someone. Each proposed question needs
a specific incremental understanding benefit, its significance, a relevant recipient and a reason
to ask now despite available records, earlier replies, answer effort and stated limitations.
Useful explanatory discovery remains eligible without a Goal, incident or financial return.

The saved [actual follow-up](artifacts/media-elicitation-finish-20261112/followups.json) asked for a
finer R-41 locator after Maya had named the receiving binder and said she could not supply the
original. Grounding/routing/condition checks accepted this without an incremental-value case.
The new focused regression first failed because the old authoring schema considered that question
valid. This reproduces the missing admission requirement, not a new live semantic judgment.

The successful correction/abstention scenario then exposed a second lifecycle failure: a no-contact
review left an earlier follow-up in the inbox. Its focused regression failed on the nonempty inbox
after correction. Both failures are now executable regression assertions.

## Smallest change and affected paths

- **Add:** `HumanQuestionValue` within the existing question: `expected_understanding`,
  `why_it_matters`, `why_ask_now`. Existing `routing_reason` explains why this person can answer.
  Each value field is bounded and nonblank. These are authored judgments, not semantic proof.
- **Modify producers:** shared Learning instructions for discovery, standalone/batched hypotheses
  and native effects; current native effect schema requires value when a question is supplied.
  Prompt v79 and effect wire v14 identify the change. Scientific Learning runtime remains v51.
- **Modify consumers:** canonical submission decoding, native/standalone publication validation
  and new interaction issuance reject missing value with actionable feedback. The same native
  question can be corrected to a justified question or an open inquiry without human contact.
- **Modify projection/recovery:** targeted `review` and ordinary `capture_pass` retire obsolete
  open/snoozed contacts when the current canonical inquiry writer chooses no question. Existing
  `last_effect_run`, a shared row lock and exact originating principal fence the update; stale
  review replay and another origin cannot withdraw newer contact. Inquiry/source history remains.
- **Preserve attention accounting:** superseded revision-1 rows were blocked before issuance;
  superseded rows at later revisions were previously open. Count the latter against existing
  daily and verbatim-repeat limits so withdrawing a question does not refund employee attention.
- **Update current authored producers:** ordinary/precision, plant/capability, operations,
  configured Work-gap and mechanical Alpen fixtures carry explicit scenario value. Historical
  saved outputs remain unchanged. The new cases join the existing native qualification runner.

No new database table, migration, queue, worker, configuration, model contact, UI, external message
or company-data copy. The existing model makes the contact decision in its existing call; no
scoring/critic service or sector-specific logic is introduced.

## Replacement and preservation

New authoring supersedes questions justified only by unresolved conditions. A persisted legacy
question can still decode and roundtrip exactly, be read/answered under current authority and
replay an already issued interaction. The optional read field is intentional historical decoding,
not a second active authoring policy. Current authoring and new issuance require value; old
receipts are never backfilled. No compatibility flag or temporary dual-write path is added.

Old source-bound dispatch proofs become stale as intended. The focused receipt below is explicitly
not a full dispatch proof and cannot authorize inference. Closed allowances, paused Alpen/Work,
historical evidence, migrations and previous failed/successful study receipts stay intact.

The public API snapshot adds only the value contract and its optional historical-read field.
Consolidation mappings retain every guarantee, witness body, assertion and rejection requirement;
only reviewed changed-input file hashes are refreshed. Nothing is deleted or retired from the
historical record. Runtime additions are limited to the question contract/admission and existing
interaction projection; no postponed subsystem cleanup is introduced.

## Executed proof and remaining limits

The executable focused gate covers:

1. Missing/blank value rejected by schema/decoder; explicit correction keeps attributed R-41
   knowledge and the open inquiry without a question. A justified explanatory question roundtrips
   through the declared canonical consumer without a Goal/capability request.
2. Native company inquiry → authorized question → save-only reply → native intake → same inquiry
   update → useful follow-up or no contact. An initial native publication mistake receives feedback
   and completes after explicit correction in the same authored session.
3. Correction after abstention, current-writer withdrawal of an older follow-up, origin/stale-writer
   controls, retained contact accounting, cited colleague reading and model-disabled cold replay.
4. Existing ordinary/capability/operations/Work-gap, media/Slack, precision, source-support, attention
   and provider-contract cases affected by the shared question type and fixture producers.

Results and source closure are recorded in
[focused-proof.json](artifacts/human-question-value-20261112/focused-proof.json),
[test output](artifacts/human-question-value-20261112/focused.log) and
[contract/architecture/type/lint checks](artifacts/human-question-value-20261112/static-checks.json).
All 98 affected-path checks passed in 232.415 seconds with identical before/after source closure.
Public contracts, architecture, typing of the four affected owner modules and focused lint pass.
`make consolidation-check` also passed before the affected gate; an exact manifest comparison
confirmed only reviewed file hashes changed, with all witness/assertion obligations retained.

Semantic choices in these native tests are authored. Required fields and passing mechanics cannot
establish that a model's justification is persuasive or that real employee burden is reduced.
Fresh bounded real-model selection, real employees/devices, connected Slack and production remain
unqualified. No paid calls were run or allowance reopened. A future live run requires current full
source-bound native/Learning admission plus separate spending authority.

Test databases are fresh synthetic fixtures, not company copies. Their fixture checks exact OID and
active clients before DROP and verifies absence. No owned study database is retained by this change.

Records: current position and dated journey entry, one behavioral decision and one reusable lesson.
No TODO status changes: no new postponement was agreed and existing production qualifications stay open.
