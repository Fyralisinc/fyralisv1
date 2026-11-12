# Real-model question selection and people-learning study

Date: 2026-11-12. Runtime: `codex/multimodal-ingestion-20261111` / `07d9d5a9`.
Outcome: both contact-selection cases and the positive native people-learning loop completed.
One separate unit-interpretation error remains; this is not an all-semantics or production pass.

## What actually happened

**Receiving/bill case:** the model issued no human question after Maya's R-41 reply. It kept her
reported 15.5 metric tonnes, correction of the unchecked 16, original-unseen qualification and
unsettled bill status. Its open inquiry calls for inspecting identified records rather than
asking Maya for a finer location after she had named the binder and said she could not supply
the original. [Actual negative result](artifacts/human-question-value-live-20261112/negative.json).

**Release case:** the initial company State had completion/deployment timestamps, similar earlier
gaps and Maya's participation. It contained none of the private test-environment explanation.
After searching the available records, Fyralis asked:

> The A-204 record says its issue was marked complete Monday and deployment happened Thursday.
> What work or waiting, if any, happened between those events? Please correct the release or dates
> if the record is off.

Its value case names the unknown intervening work, how it could change progress interpretation,
and why one firsthand question is preferable to repeating the same retrieval.
[Actual question and value case](artifacts/human-question-value-live-20261112/actual-question.json).

A separate model contact received only this question and sealed employee notes. Its actual reply
said code and unit tests were complete, release acceptance was pending, and A-204 waited for a
reserved Thursday shared partner test-environment window. Integration checks took about half an
hour, then deployment followed. It could not verify the calendar dates from the original calendar.
[Actual reply](artifacts/human-question-value-live-20261112/employee-reply.json).

| Before the question | After actual native reply processing |
| --- | --- |
| Monday issue completion and Thursday deployment, with no intervening account | Maya's attributed code/unit-test completion → wait for partner environment → integration checks → deployment account |
| Meaning of “complete” unresolved | Implementation completion distinguished from release acceptance |
| Similar gaps for A-197/A-201 without an explanation | Those earlier explanations remain unknown; A-204 is not generalized into a rule |
| No test-environment dependency in company State | Dependency retained in current State, the same inquiry and bounded reported operating knowledge |

[Before](artifacts/human-question-value-live-20261112/positive-before.json),
[after](artifacts/human-question-value-live-20261112/positive-after.json) and
[native reassessment](artifacts/human-question-value-live-20261112/reassessment.json).
The shared-view record preserves attribution and does not establish check success, formal
acceptance, approved procedure or applicability to every release.

Fyralis issued **no follow-up** after that answer. The inquiry remains open with an internal
comparison of A-197/A-201 records/accounts, instead of another interruption to Maya.
[Empty follow-up inbox](artifacts/human-question-value-live-20261112/followups.json).

The colleague's cited answer explains the newly learned dependency and suggests making
implementation completion, acceptance, test-window dependency, checks and deployment visible as
distinct milestones. That is an improvement direction, not an approved instruction or a proven
operational benefit. [Cited answer](artifacts/human-question-value-live-20261112/released-answer.json).

## Required proof, authorization and accounting

The user's “go” authorized this fresh bounded synthetic study; no older allowance or pause was
reopened. The bound was 8 CLI contacts, 900 seconds, a 2M reported-input-token stop threshold and
20M input bytes. The token threshold stops new contacts; it is not a streaming hard ceiling.

Before spending, the full eight-section native proof passed, `make test-learning-audit` passed
375 cases, and the actual runner passed a provider-forbidden native smoke. A natural-input fixture
replaced an earlier over-explanatory negative fixture before any live contact; both smoke copies
and their receipts remain preserved. Six runner controls confirmed failed/stale native proof,
failed audit, failed/stale preflight and changed runner resources block before allowance creation.
The runner checks exact source and its own sealed file fingerprint before every contact.

Actual usage: **7 contacts**, **298.53 seconds**, **1,240,866 reported input tokens**
(1,030,272 cached), 10,597 output tokens and 1,732 reported reasoning output tokens. Zero unknown,
in-flight or reserved usage remains. The ledger is closed; the unused eighth contact is retired.
No API key, external employee message, company API, deployment or paused campaign was used.
[Run receipt](artifacts/human-question-value-live-20261112/receipt.json),
[usage](artifacts/human-question-value-live-20261112/usage.json) and
[qualification/provenance](artifacts/human-question-value-live-20261112/qualification.json).

Contacts were negative Learning, positive Learning, simulated employee, native answer intake,
same-inquiry Learning, cited Ask and independent value review. The company calls before the
employee reply contain the current shared inquiry guide and none of the private partner-environment
fact. The unvolunteered private release-meeting fact did not appear in the updated understanding.

Fresh model-disabled composition replayed the processed reply and reauthorized the saved cited
answer under current authority, with identical State and inbox.
[Cold proof](artifacts/human-question-value-live-20261112/cold-replay.json).
All three owned smoke/live databases were archived to compact native receipts, retired after exact
OID/zero-client checks and verified absent again. No company copy was created; none is retained.
Free space at final retirement was 15,954,464,768 bytes.
[Retirement receipts](artifacts/human-question-value-live-20261112/database-retirements.json).

## What the review establishes, and what it misses

A separate contact using the same underlying model assessed the saved before/question/reply/after
records against the sealed rubric. All six criteria passed: no negative-case contact, useful
initial question, responsive new answer, better understanding, preserved attribution/unknowns and
a worthwhile follow-up or abstention. This is an independent invocation, not an independent human
review or a measured population-wide reliability improvement.
[Unmodified review](artifacts/human-question-value-live-20261112/value-review.json).

Our subsequent inspection found a **unit precision error in the negative inquiry explanation**:
it treats the reported bill rendering “17 tonnes” as if its ton type were unknown and could not
be compared with “15.5 metric tonnes.” Tonnes and metric tonnes name the same unit. The underlying
quantities remain attributed and the original records unseen; that does not make the unit name
ambiguous. The scoped contact/value review did not catch this. No runtime/prompt fix or further
model contact was made during this qualification.
[Explicit assistant review](artifacts/human-question-value-live-20261112/assistant-review.json).

One native search also rejected bare issue IDs in `source_reads`. The model changed the request
to an allowed search and completed within the same physical contact, preserving the guard.
[Failed/corrected arguments](artifacts/human-question-value-live-20261112/search-recovery.json).
This is observed bounded correction, not a zero-error or broad workflow-reliability claim.

The study deliberately starts from source-backed **authored known State**. It qualifies model
contact decisions and actual reply-to-understanding behavior, not fresh raw-source ingestion.
The authored initial sources leave unsettled routes, so Ask correctly discloses incomplete semantic
coverage. Cold reauthorization used `require_current_coverage=False`; the warning was not suppressed.
Real employees, actual attention burden, noisy audio/devices, connected Slack, exhaustive source
coverage and production operation remain unqualified.

Runtime, schemas, migrations, configuration and product UI are unchanged. The frozen one-off
[runner](artifacts/human-question-value-live-20261112/study.py), cases and sealed employee/rubric
files are archived for inspection; it is not a new runtime subsystem or a runnable continuation of
the closed allowance. Full native/audit and raw CLI receipts remain at the exact local paths/hashes
in `qualification.json`. No application tests were repeated after documentation-only closeout.
The frozen runner is preserved byte-for-byte, including its trailing blank at line 88; the scoped
whitespace check excludes only that immutable artifact.
Current position and dated journey are updated; the unit/review lesson is appended. No architectural
decision or TODO status change is introduced by this qualification.
