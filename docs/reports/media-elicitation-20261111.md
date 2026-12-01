# Raw media, exact units and responsive inquiries — 2026-11-11

Branch: `codex/multimodal-ingestion-20261111`, following the user's “go” on the three-step
follow-on: precise units and acknowledgement, investigate incomplete-processing coverage, and
test a simulated employee answering the actual inquiry from private facts. The fresh approved
study is limited to 8 model contacts, 20 minutes and a 3M reported-input-token stop threshold.
Previous allowances remain closed. The live trial stopped after four contacts on a report-owner lookup defect. That defect is now repaired natively; the live employee/answer stages remain unexecuted.

## Requirement, cause and smallest change

The [previous study](media-bill-followup-20261111.md) completed the targeted learning loop but
normalized an unconfirmed speech unit, omitted acknowledgement in its question, and reported
unsettled processing despite having completed its selected contribution. Inspecting current
coverage code and a native reproducer shows that the warning was truthful: the old helper wrote
State directly while its original Evidence route remained unpublished. Do not suppress or relax
coverage warnings. The new runner registers only company/person identities, asserts empty State
and complete processing coverage, then saves actual originals and runs native media intake and
discovery. It requires settled coverage after both contributions, retaining retrieval limitations.

Shared claim-precision guidance now preserves the exact quantity/unit rendering and explicitly
forbids equating “tons” with “tonnes” or inferring a conversion from a nearby bill. The native
author's existing source assessment checks units against originals. The existing people-learning
guidance requires a short attributed acknowledgement inside `human_question.question` itself,
followed by one concrete question; an acknowledgement in working notes does not satisfy it.
These are model instructions, not a deterministic semantic oracle.

The complete provider-forbidden smoke caught a real runtime handoff defect before spending:
`process_answer` copied the initial multi-source need and replaced its primary Evidence ID but
left its old media membership when a subsequent answer was plain text. Typed validation correctly
rejected the inconsistent group before review. The first repair explicitly clears inherited
membership for a current singleton text source; grouped media continues to carry its own exact
membership. Existing saved requests replay from their original frozen need.

The native regression traverses raw media → first inquiry → actual-question reply → native intake
and review → cited answer → cold recovery. It asserts the latest source ID, exact answered
question, cleared prior media members and settled coverage. A second authored proof resumes the
**same saved failed reply**, completes its missing review and model-disabled cited reading, then
archives and retires the owned database. This is successful correction/recovery, not rejection-only
containment. No paid contact occurred during either control.

The live study then exposed a second existing assumption: `review_report` loaded only the company
or a declared subject, while correct native authoring stored the role under Maya and the bill facts
under B-017. No company-owned State existed, so the report became `needs_context` before inquiry
creation. The initial authored fixture forced company ownership and therefore missed this.

The repaired selector discovers bounded State owners supported by the exact authorized contribution,
loads their current visible State using the existing reader, and retains the reporting company as
context and authority scope. Explicitly selected subjects keep their existing narrow path. Actual
subject ownership is never rewritten into company ownership. A new person-owned regression fails
on the original code and completes through reply/cited/cold flow after repair. A read-only check
against the retained real-model data now prepares a valid typed need with all three relevant State
versions and the company/Maya/bill focus; it changes neither the held journal nor company knowledge.
This is preparation proof, not a generated live question or a completed live review.

## Lifecycle inventory

| Category | Added, changed and preserved |
| --- | --- |
| Application | Shared `process_answer` membership reset for singleton replies plus evidence-grounded current-owner selection in `review_report`; both retain declared reporting scope. Existing grouped media, authorization, publication, processing ownership and corrections remain. |
| Prompts | Exact-unit guidance in shared intake/Learning/Ask policy and native source assessment; visible acknowledgement in people-learning guidance. Current prompt/native versions advance; tool protocols do not change. |
| Historical recovery | Previous native v8 joins the existing intentional completed-reader compatibility list. Complete/revoked/restored replay and unfinished holds remain explicit. No frozen request or historical source is rewritten. |
| Contracts/storage | Only current prompt defaults in the public snapshot change. No new public contract, table, migration, queue, worker, feature flag or UI. Existing needs and human answers are reused. |
| Proof runner | Retire active seeded-State/prewritten-reply scenario in favour of raw-report discovery and a separate simulated employee. SHA-bind originals, private notes, acceptance rubric, runner and finite limits. Initial/final source-processing coverage and exact model configuration are captured. |
| Producers/consumers | Direct upload/media report → native shared intake → targeted discovery → issued inquiry → ordinary authenticated text answer → native answer intake/review → cited Ask/current-authority cold replay. Shared prompt emission checks also cover the other active authors/readers. |
| Cleanup | Preserve failed controls, original files, private/model/tool/native receipts and old closed ledgers. Retire completed owned synthetic copies only after missing proof and exact OID/client checks; failed paid proof remains inspectable. No company data copy or human pause changes. |

The consolidation review retains all 107 guarantee IDs and every substantive assertion. Only
reviewed input hashes/current version pins change; historical assertion coverage is not removed.

## Fresh study design

The company model starts with no prewritten State. Maya's authenticated caption identifies her
bill-checking role and a B-017 report; actual voice/photo/mixed PDF supply the business information.
The initial recording reports an unchecked quantity and uncertain approval. Bill amounts remain
absent from the caption. Duplicate photo/PDF views remain one underlying bill.

After native processing generates a question, a separate CLI turn receives **only that actual
question and sealed simulated employee facts**. It does not receive company State, a desired
answer or an expected next question. It answers directly, may correct a relevant earlier account,
and must say when it does not know. The company's models receive private facts only through the
submitted answer. This is a model employee simulation, not actual employee elicitation.

Reuse the same finite shared ledger: photo, PDF, initial native intake, discovery, employee reply,
answer native intake, same-inquiry review, cited Ask — eight intended contacts. Offline pinned
Whisper handles the recording; no API key or fallback is introduced. Other profile limits remain
20M input bytes, 60 audio seconds, 1 image and 2 PDF pages. A reported-input stop threshold may
be crossed by a just-completed call; preserve actual usage and block further dispatch.

Acceptance is frozen before spending: source-only native discovery, unit uncertainty, a short
acknowledgement plus one useful question, a responsive answer containing useful private knowledge,
better attributed company understanding/directions, cited reading and model-disabled replay.
Questions, replies, readings, before/after knowledge, directions and coverage are compared with
the frozen originals/rubric by the coding assistant, without adding a ninth judge contact.

## Executed evidence and remaining gaps

Focused prompt/zero-State checks failed before the changes; the stale-group full-loop regression
also failed before its repair. The current provider-forbidden runner completes all boundaries and
the exact saved failed source can complete its review and cold read after repair. The runner now passes eight controls, including complete company-owned and person-owned workflows. The final native gate passes all eight sections; the exact-source Learning audit passes 375 checks in 555.98 test seconds (586.23 seconds including prerequisites), with source unchanged.

## Actual bounded live outcome — partial

The study started from **empty State** and real raw originals. CLI vision read both visual inputs;
offline Whisper read the recording. Two native author contacts then completed actual source intake,
including permitted tool-argument correction. Native State is correctly owned by Maya and the bill:

- Maya's reported role and relationship to this captured contribution.
- The bill's 17 tonnes, USD 40 rate, USD 680 limestone amount, USD 90 freight and USD 770 total, with
  source/date/payment/approval qualifications and duplicate-view disclosure.
- The fallible voice account, with the name “Nor” unverified and **“16 tons” explicitly not yet
  comparable as the same unit as the bill's 17 tonnes**. No one-tonne difference is asserted.

This is a useful observed unit-precision gain. All source routes are published and native batches
complete. However, the owner-selection defect stopped the report at `needs_context`; there is no
Learning batch or issued human question. The private R-41/15.5-metric-tonne facts never reached a
company model or State. The simulated employee, revised question acknowledgement, later knowledge
gain, cited Ask and cold live replay were **not executed**. No semantic success is inferred from
native control results.

Actual usage is **4 CLI contacts / 707,173 reported input tokens / 216.50 seconds** (3m36s), with
587,776 cached input and 8,312 output tokens. There are 0 unknown, 0 reserved and 0 in-flight calls;
the original ledger is closed. The original 8-contact cap is not retroactively enlarged. Further
paid execution requires fresh authority; no new allowance is opened by native repairs or proof.

## Custody and next execution boundary

Originals, raw provider/tool events, native records and the closed ledger remain in the local
`model-run-01` bundle, linked by the compact hash manifest. Its synthetic database
`fyralis_human_live_d2ce1960c447` (OID 652569071) is deliberately retained because required live
inquiry/answer/cold proof is unfinished. No company database was copied or changed. The earlier
failed authored control completed its exact saved-reply repair/cold proof and was retired after
OID/client checks. Test-only failure controls retire their owned copies in explicit teardown.

The next concrete model work is to review this same saved report using the repaired selector,
ask the simulated employee its actual question, process that answer, reassess and produce the
cited answer/cold proof. The live intake used two contacts where the original eight-stage estimate
allowed one; a further allowance must be explicit and bounded, preserving the four original
contacts/ledger. Re-reading the originals or repeating their completed intake is unnecessary.

Real employees,
phone recording, actual Slack, plant noise/languages, exhaustive source coverage and production
operation remain outside this synthetic study. Passing instructions/tests or one episode cannot
guarantee lower error incidence or zero semantic mistakes.


[Source-current native proof](artifacts/media-elicitation-20261111/native-proof.json),
[Learning audit](artifacts/media-elicitation-20261111/learning-audit.json),
[runner preflight](artifacts/media-elicitation-20261111/runner-preflight.json),
[closed live receipt](artifacts/media-elicitation-20261111/receipt.json),
[actual native data at hold](artifacts/media-elicitation-20261111/native-at-hold.json),
[manual value review](artifacts/media-elicitation-20261111/manual-value-review.json),
[read-only retained-case selector check](artifacts/media-elicitation-20261111/retained-case-owner-check.json),
[usage](artifacts/media-elicitation-20261111/per-contact-usage.json),
[resource custody](artifacts/media-elicitation-20261111/cleanup.json).

Current position, dated journey, material decision and reusable lesson are updated. `todo.md` is
unchanged: no new human-agreed deferral or completed tracked TODO was identified. Removed from the
active proof path: direct State seeding and a prewritten employee reply. Historical source versions,
receipts, sources, original budgets, human pauses and the old proof remain. No runtime table,
migration, queue, worker, frontend or feature flag was added. This is implementation completion and
native qualification; live inquiry/employee/answer qualification is explicitly unfinished.


## 2026-11-12 — Authorized continuation completed

The saved case subsequently completed its real inquiry, generated employee answer, updated
understanding, cited Ask and cold proof with five additional contacts. The original ledger and this
partial-closeout evidence remain unchanged; the retained database was retired after the missing
proof succeeded. [Actual completed loop, aggregate bounds and remaining limits](media-elicitation-finish-20261112.md).
