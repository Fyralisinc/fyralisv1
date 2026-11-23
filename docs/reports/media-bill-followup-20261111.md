# Media follow-up and clarification — 2026-11-11

Implementation is on `codex/multimodal-ingestion-20261111`, following the user's approval of
the fresh synthetic bill/voice case. The fresh bounded real-model episode
completed through correction, cited Ask and model-disabled recovery. The earlier allowance stays closed.

## Requirement and smallest change

Follow-ups must use the question actually answered, acknowledge new knowledge and request one
concrete missing detail or obtainable artifact. Consequential ambiguity in machine speech needs
qualified attribution or targeted clarification even when confidence flags are clear. An explicit
correction must update current understanding and its next evidence need, retaining original media.

The earlier real study preserved important uncertainty but substantially repeated its unresolved
question. Inspection of the saved fifth request found the reply sources and inquiry account, but
no exact employee-facing question. Local Whisper also confidently misspelled `Noor` as `Nor`.
These observations are preserved in [the prior study](media-company-quality-20261111.md).

The existing targeted review need now carries optional `answered_question`, copied from the
authorized issued question identified by the reply. This includes media, typed replies and linked
corrections, for ordinary and capability inquiries. The current inquiry working account and the
complete latest contribution sources remain the other inputs; no second history store is added.
Historical requests omit the optional field and preserve their frozen bytes. New request data is
validated against its typed need before dispatch. A newer follow-up never replaces the original
question that a correction addresses.

Shared Learning prompts ask for brief acknowledgement and one actionable next evidence step;
unknown answers can change source/person or wait. Shared intake/Learning/Ask precision guidance
explicitly handles confident speech mistakes, forbids silent substitution from company context,
and distinguishes a human correction from the original fallible reading. These instructions guide
model judgment; they are not a deterministic semantic guarantee.

## Lifecycle inventory

| Category | Change and preservation |
| --- | --- |
| Runtime and producers | `HumanInquiryService.process_answer` supplies the exact issued question; its ordinary/capability typed needs carry it through existing native Learning. Voluntary reports and Slack source groups have no answered question and keep their existing route. |
| Consumers and prompts | Discovery, standalone/batched/native Learning receive the same need and revised people-learning guidance. Intake, correction and cited Ask receive revised shared claim-precision guidance. Prompt versions advance; tool protocols stay unchanged. |
| Persistence/recovery | Existing frozen request JSON stores the optional value. No table or migration changes. Completed native v7 receipts replay with current authority; unfinished v7 work remains held for explicit reassessment. |
| Contracts/configuration | Public snapshot reflects the optional need field and current prompt default. Native author v8 replaces v7 for new work; v7 remains an intentional historical reader, with positive/revoked/restored/pending checks. No feature flag or dual-write path. |
| Tests/proof | Additive assertions traverse reply, new follow-up, original-question correction, cited read and cold replay. Model-facing policy is checked across supported producers. Existing source-bound native and full Learning gates remain mandatory. |
| UI/storage | No frontend, HTTP upload contract, transcription backend, raw-custody or queue change. Existing media capture, source viewing, drafts, correction and permissions are reused. |
| Cleanup | Retire only the new owned synthetic database after compact native/model custody and exact OID/client checks. Previous receipts, originals, closed allowances, company data and human pauses remain intact. |

## Fresh bounded episode

The existing driver uses one coherent synthetic contribution: a voice note about bill B-017,
the bill photo and a mixed PDF showing that same bill. The later sealed employee account identifies
a receiving note and corrects/clarifies the received quantity and checker spelling. The initial
State is a declared controlled fixture, not an autonomous bootstrap result. Employee replies are
fixed synthetic source packets; this cannot establish actual employee elicitation.

The approved fresh limits are 8 model contacts, 20 minutes, a 3M reported-input-token stop
threshold, 20M input bytes, 60 audio seconds, 1 image and 2 PDF pages. Codex CLI owns vision and
company reasoning; pinned offline Whisper owns voice. No API key/fallback, live Slack, actual
phone, real company data, deployment or company-pause change is in scope. Token usage is reported
after inference and may cross the stop threshold; preserve actual usage and block later dispatch.

The acceptance rubric is frozen separately from model inputs: grounded inquiry, complementary
voice/bill knowledge, one concrete follow-up, qualified machine names/numbers, correction applied
to current understanding, source-cited answer and model-disabled reauthorization/original replay.
The full driver must smoke through actual boundaries with provider processes blocked before the
paid run; fabricated control judgments are mechanical proof only. A new focused regression also
reproduced unconditional retirement of a failed episode. The driver now closes its allowance and
retains that owned database for missing proof; successful episodes archive and retire it only after
cold recovery. The first audit was deliberately stopped after 288 passing checks to make this
runner correction before any paid call; it is preserved and is not an admission receipt. The final
scenario omits a needless receiving date so synthetic capture chronology cannot imply a future
receipt. Fresh exact-source gates are required for this final runner.

## Executed proof and remaining gaps

The focused regression failed before the patch because the native review had no answered-question
field. Additive actual-flow checks now pass for ordinary, media and capability replies; capability
continuation addresses the newer question, while a correction to an older reply retains its original
question. Correction, cited reading, authority withdrawal/restoration and model-disabled replay pass
through the existing native harness. Emitted guidance reaches every supported precision-policy
producer. The contract checks preserve omitted historical wire and reject a question without reply
Evidence. The completed prior-v7 native reader and unfinished hold pass their explicit regression.

All eight sections of the final source-bound native gate pass. The exact-source full Learning audit
passes 375 checks in 575.70 test seconds (607.21 seconds including its other prerequisites), with
source unchanged. The runner preflight passes four controls, including real owned-database retention
on an incomplete episode. The complete authored driver also reaches correction, cited answer and
cold recovery with zero physical provider contacts. These are mechanical proofs, not semantic
quality scores. The existing frontend smoke remains in the required native gate; no new browser or
actual-device claim is made.

## Actual live value and limits

**The targeted full loop completed.** The initial real question asked what specifically needed
checking on B-017, quoting Maya's bill-checking responsibility and leaving approval authority
unknown. The supplied voice was responsive to that question: possible received-versus-billed
quantity explains the hold, while the image/PDF supply amounts absent from the voice.

After media intake and same-inquiry review, current State distinguishes billed 17 tonnes / USD 770
from a fallible heard 16-tonne receipt. It explicitly calls “Nor” an unverified transcript name and
keeps payment, approval and actual receipt unestablished. The next employee-facing question is:

> For bill B-017, where can I find the receiving note that shows the quantity delivered?

The actual question also allows correction if the bill is wrong. This advances from “what needs
checking” to a concrete missing original. Its working account acknowledges new knowledge, but the
question does **not** explicitly acknowledge the learned detail, so that part of the prompt-quality
rubric is partial.

The later linked correction supplies R-41 and spells Noor. Native intake and targeted Learning
update the same inquiry `inv_510319b546d589665416afe3b2e6702f`: Maya now reports reading 16 tonnes
in R-41 against 17 billed, and the one-tonne difference remains unsettled. The original receiving
note is not falsely presented as supplied or independently verified. Current understanding retains
the bill amounts and separates the initial bill check from Noor's reported mismatch comparison,
with conditions and explicit exclusions for approval, payment and hold release. It identifies useful
next evidence: original R-41, the discrepancy/hold disposition, and the decision role that can release
it. The corrected cited answer makes these distinctions and points back to the photo, PDF page 2,
voice and correction. This is meaningful company-understanding gain beyond storing a transcript.

There is a remaining unit-precision limitation: Whisper rendered the intended “tonnes” as “tons,”
and the pre-correction State used “tonnes” without explicitly qualifying that normalization. The
later correction explicitly supplies 16 tonnes; this episode does not prove robust ambiguous-unit
preservation. Confidence still flags zero unclear segments despite the name error.

The saved Ask also **discloses incomplete canonical coverage**: Evidence watermark 11, semantic
watermark 0, bounded lexical/section selection and incomplete reconciliation. It is a source-cited
answer within that disclosed scope, not exhaustive ingestion/Memory or a corpus-wide absence claim.
The saved Ask configuration retains default `scripted` metadata labels; the actual CLI host,
request and usage receipts establish the real model used. This study does not qualify those labels
as backend identity provenance.

[Initial question](artifacts/media-bill-followup-20261111/question.json),
[follow-up](artifacts/media-bill-followup-20261111/followups-after-media.json),
[after media](artifacts/media-bill-followup-20261111/after-media.json),
[after correction](artifacts/media-bill-followup-20261111/after-correction.json),
[corrected same inquiry](artifacts/media-bill-followup-20261111/corrected-status.json),
[cited answer and coverage](artifacts/media-bill-followup-20261111/released-answer.json),
[manual rubric](artifacts/media-bill-followup-20261111/manual-value-review.json).

## Bound, recovery and cleanup

All 8 approved contacts settled in **438.74 seconds (7 minutes 19 seconds)**, totaling
**1,688,759 reported input tokens**, including 1,387,136 cached input, and 15,103 output tokens.
No threshold overshoot, unknown usage or call in flight remains. Voice used 18.85 seconds of local
transcription, with 1 photo and 2 PDF pages. The shared ledger is closed; no ninth contact or new
allowance was created.

| Contact | Purpose | Reported input tokens |
| --- | --- | ---: |
|1|Generate inquiry|351,893|
|2|Read photo|15,267|
|3|Read mixed PDF|16,832|
|4|Native media intake|212,755|
|5|Same-inquiry review|347,198|
|6|Native correction intake|261,711|
|7|Same-inquiry correction review|461,193|
|8|Cited Ask|21,910|

Cold composition blocks all models, finds no pending worker item, reauthorizes the saved answer,
verifies all original bytes and leaves provider usage unchanged. The successful owned database
was archived, exact OID/client checked, retired and verified absent. Both saved authored-control
episode databases are also absent; no owned episode copy remains. Failed-retention regression
controls clean up their copies only after explicitly proving retention in test teardown.
Originals, all prompts/tool events, native journals and the closed ledger remain in the private
local bundle pinned by its [hash manifest](artifacts/media-bill-followup-20261111/raw-bundle-manifest.json).
No company database copy, human pause, actual Slack/phone or deployment was touched.

[Closed receipt](artifacts/media-bill-followup-20261111/receipt.json),
[per-contact usage](artifacts/media-bill-followup-20261111/per-contact-usage.json),
[current request provenance](artifacts/media-bill-followup-20261111/request-provenance.json),
[database retirement](artifacts/media-bill-followup-20261111/database-retirement.json),
[final cleanup](artifacts/media-bill-followup-20261111/cleanup.json).

The implementation and this targeted synthetic loop are complete. Actual employee elicitation,
noisy/other-language unit fidelity, phone capture, real Slack and production reliability remain
unqualified; fixed synthetic replies cannot establish how a real worker would respond. No universal
accuracy claim follows from a successful episode or passing prompt checks.

Records updated: current position, dated journey, material decision and reusable lesson. No new
human-agreed deferral or completed tracked TODO was identified, so `todo.md` is unchanged. Removed
from current authoring: prior prompt versions; their historical readers and receipts are retained
intentionally. No table, migration, UI, worker or temporary compatibility flag was added or removed.
