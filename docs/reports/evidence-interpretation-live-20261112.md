# Revised interpretation prompts pass three bounded real-model cases

Date: 2026-11-12. Branch: `codex/multimodal-ingestion-20261111`; runtime `ccce8864`.
No runtime or prompt changes during this study. CLI profile: `gpt-6-sol`, medium reasoning.

## Observed value

**Bill:** the same previously failing B-017/R-41 case now recognizes tonnes and metric tonnes as
equivalent. It states a **1.5-tonne reported difference**, preserves Maya's corrected 15.5 figure,
unseen-original qualification and unsettled hold, and issues **no question**. It does not verify
received quantity, a shortage, approval or payment. [Actual result](artifacts/evidence-interpretation-live-20261112/negative.json).

**Digital timing:** milliseconds/ms are interpreted consistently. Fyralis describes a **1.5 ms
arithmetic difference**, while leaving measurement boundaries, comparability, cause and a speed
improvement unknown. It issues **no redundant question** to Maya, who already identified T-08 and
said she could not provide it or explain the difference.
[Actual result](artifacts/evidence-interpretation-live-20261112/digital.json).

**Local company meaning:** rather than infer what Alpen's completion status means, Fyralis asks:

> For A-204, the tracker shows Monday issue completion and Thursday deployment. What happened
> between those points, if anything? If I have the release or timing wrong, please correct me.

The typed value case identifies missing intervening work, its importance for progress interpretation
and why Maya's participation makes one short question worthwhile.
[Actual question](artifacts/evidence-interpretation-live-20261112/actual-question.json).

A separate model employee, receiving only that question and private notes, reveals code/unit-test
completion, outstanding integration checks, a reserved Thursday partner test-environment window,
meeting coordination and subsequent deployment. Those facts were absent from the company prompts
before the reply. [Actual reply](artifacts/evidence-interpretation-live-20261112/employee-reply.json).

| Before | After native reply intake and Learning |
| --- | --- |
| Completion/deployment timestamps, no intervening explanation | Attributed implementation completion → wait for partner window → integration checks → deployment |
| Local meaning of completion unknown | Code/unit tests done distinguished from outstanding release acceptance |
| Similar A-197/A-201 gaps with no explanation | Their causes remain unknown; A-204 is not generalized into an approved rule |
| No operational account | Updated company State, the same inquiry and two bounded descriptive practice records |

[Before](artifacts/evidence-interpretation-live-20261112/positive-before.json),
[after](artifacts/evidence-interpretation-live-20261112/positive-after.json),
[reassessment](artifacts/evidence-interpretation-live-20261112/reassessment.json).
Calendar originals, approval and exact acceptance criteria remain unverified. **No follow-up
question** is issued. The colleague's cited answer explains the dependency and suggests separating
implementation, acceptance, window coordination and deployment milestones as an improvement
direction. No execution or approved procedure is implied.
[Follow-ups](artifacts/evidence-interpretation-live-20261112/followups.json),
[cited answer](artifacts/evidence-interpretation-live-20261112/released-answer.json).

## Native boundaries, authority and accounting

The user's “go for it” authorized this fresh synthetic test. Bounds: **8 CLI contacts, 900 seconds,
2M reported-input-token stop threshold, 20M input bytes**. The token threshold blocks new dispatch;
it is not a streaming hard ceiling. No previous allowance or human pause was reopened.

Before spending, all eight native qualification sections and `make test-learning-audit` (375 cases)
passed against identical sources. The actual study runner passed a provider-forbidden native
rehearsal. Eight actual-runner controls blocked missing/failed/stale proofs and changed sealed
resources before database or allowance construction. Every live dispatch rechecked current source
and runner/fixture fingerprints. All actual company prompts contain the general interpretation and
company-evidence rules; the old named-unit definition is absent.
[Qualification and exact local proof hashes](artifacts/evidence-interpretation-live-20261112/qualification.json),
[admission controls](artifacts/evidence-interpretation-live-20261112/pre-dispatch-controls.json).

The native intake initially assessed support using an inherited original outside the target's issued
originals. Feedback retained the draft; the model corrected the assessment using the issued reply
original and completed within **the same contact**. No runtime patch or extra model contact.
[Actual bounded correction](artifacts/evidence-interpretation-live-20261112/source-support-correction.json).
Fresh model-disabled composition replayed the processed reply and reauthorized the saved cited
answer, preserving identical State/inbox.
[Cold replay](artifacts/evidence-interpretation-live-20261112/cold-replay.json).

Actual: **7 contacts / 312.84 seconds / 1,481,332 input tokens**, including 1,219,072 cached;
11,530 output tokens and 2,059 reported reasoning tokens. Zero unknown, reserved or in-flight
usage. The lease is closed and the completed one-use runner cannot restart before database or
allowance construction. The raw budget snapshot retains one arithmetically unused contact;
that is not further spending authority. No eighth contact ran.
[Receipt](artifacts/evidence-interpretation-live-20261112/receipt.json),
[closure check](artifacts/evidence-interpretation-live-20261112/closure.json).
Prior receipts/ledgers are byte-identical. Both fresh owned synthetic databases were archived,
retired after exact OID/zero-client checks and finally verified absent; none is retained.
Final free space: 17,725,157,376 bytes.
[Retirement evidence](artifacts/evidence-interpretation-live-20261112/database-retirements.json).

## Scope and remaining gaps

This is an observed three-case semantic/contact pass, reviewed by the assistant against a sealed
rubric. The employee is another invocation of the same model; no independent human or extra model
judge was used. It demonstrates the original unit error corrected in this case, one cross-domain
interpretation case, and useful inquiry → answer → better understanding → cited reading/replay.
It does not estimate general error rates, real employee burden or operational improvement.
[Inspection and limits](artifacts/evidence-interpretation-live-20261112/assistant-review.json).

Initial source-backed State was authored using the existing native fixture. Fresh raw-source
assimilation and exhaustive coverage were not tested. The cited answer truthfully retains an
incomplete-canonical-coverage warning; cold reading explicitly preserves that limitation. No actual
plant, employee, phone, Slack workspace, company API or production deployment was used.
Full source-bound proofs and original model/tool/native receipts remain in the pinned local study
folder; compact results and fixtures are archived beside this report. The exact runner bytes are
retained as `source_text` in [study-source.json](artifacts/evidence-interpretation-live-20261112/study-source.json);
decode that field to restore the original source without changing its frozen fingerprint.

Records: current position and dated journey updated. No new architecture decision, runtime fix,
TODO status or reusable lesson beyond the already recorded interpretation/evidence distinction.
No additional tests or model calls after completion.
