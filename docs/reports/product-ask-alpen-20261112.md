# Actual product Ask: bounded real-model Alpen check

2026-11-12. Branch `codex/multimodal-ingestion-20261111`, checkout `3815819b`;
executable runtime unchanged from `97830ebc`. **The actual product path runs, saves and
cold-replays, but fails this case's full meaning-preservation criterion.** No runtime or prompt
was changed to influence the result, and the failed semantic result was not retried.

## What was tested

The user authorized real models on the saved Alpen case, bounded and using existing records only.
One episode used the original question unchanged:

> What do the existing records establish about the release work and its current direction?
> Explain reported progress, relevant constraints and remaining uncertainty. What further
> evidence, if any, would materially improve that understanding?

The driver used `ProductAskHttpApp` through authenticated ASGI `POST /ask`, its native request
construction, durable request store, answer worker, native admission, release and `GET` delivery.
The saved request has `product_question=True` and `product-ask-v34-saved-goal-context`; both actual
CLI requests contain `QUESTION_RECORDS_JSON` and the current compiled `basis` schema. The runner
refuses generic fallback before allowance reservation. This is the current backend product path,
not a direct generic QuestionRequest or a browser/session qualification.

The original study copies had been retired. A fresh isolated copy of the retained historical
source was therefore necessary. The fixture replayed the saved native SDK tool calls from the
two intake contacts and one Learning contact, without inference, to reconstruct their published
identities, State and learning results. All ten active State entries' questions, statements and
support memberships match the saved after-account exactly. No old seed was substituted for the
improved account. This is scripted reconstruction of a prior model result, not three new model
contacts or fresh autonomous learning. The copied dataset contains the existing 549 originals;
no new company record, employee response or external fetch was introduced.

## Final answer quality

Criteria were saved before model execution and were not supplied to the author. The assessment
compares the actual final paragraphs with saved State, delivered inputs and original records;
no separate LLM reviewer contact was used.

| Criterion | Actual result |
| --- | --- |
| Preserve the recorded tag-pinning decision while qualifying open details | **Partial.** The answer says earlier work established branches and tags, and distinguishes broader open release rules. It avoids the old blanket statement that pinning itself was unsettled, but does not explicitly retain the decision to pin dependencies by tags. |
| Preserve recovery conditions that change practical meaning | **Fail.** It reports all affected proofs generated, but omits both the bulk-reset/concurrency-fix prerequisite and the small-batch alternative. The relevant State statement reached the model and is selected in the final paragraph's structured basis. |
| Preserve reported progress with appropriate uncertainty | **Partial.** It retains reported testnet recovery, an open release PR and unresolved identity between episodes, without claiming verified mainnet rollout. It overlooks the later saved September 15 front-port direction. |
| Give consequential next evidence directions | **Partial.** Commit/PR identity and deployment/QA outcomes are useful, qualified directions. The account of current direction is incomplete. No person was contacted. |
| Persist and recover the actual answer | **Pass, mechanical.** Completed HTTP result, saved native request/answer, current GET and a fresh Python process with models disabled all return the same answer. |

The full result is not a pass merely because it is concise and cited. An overview need not list
every recovery command or exact count. The missing prerequisite/alternative and the distinction
between a concrete decision and broader open policy were the narrow, consequential requirements.
Conversely, the tag-pinning omission is not the same explicit uncertainty error as the old generic
answer; that wording did improve.

[Final paragraphs, source-based verdict and delivery witnesses](artifacts/product-ask-alpen-20261112/quality.json),
[frozen criteria](artifacts/product-ask-alpen-20261112/criteria.json).

## Two different places where meaning was lost

**After delivery:** both CLI requests contain the complete tag-history and September 4 recovery
State statements. The final answer selects the relevant State versions as support, yet omits
the important subdecision and recovery conditions. Its raw paragraph texts equal the released
paragraph texts exactly. More citation compilation or release-rendering changes would not
address this observed omission.

**Before delivery:** only four of the ten saved State entries appear in the actual product
payload. The newer September release-direction entry is not among them, even though native
fixture reconstruction preserved it. The model's exact-source check reads a September 11 reply
after a September 7 root report, and the answer calls these the latest supplied updates. The
September 15 direction is therefore a selection/preparation omission, not evidence that this
contact ignored a delivered September 15 statement. The specific selector responsible has not
been isolated by this run; neither has a minimal runtime remedy.

The old generic reader received ten State entries, while this product reader received four.
Preparation, selection and prompts all differ. This comparison establishes current product
behavior on the saved case; it does not isolate a prompt's causal effect or establish a failure
rate. No extra call was made to coach the answer toward the expected facts.

## Bounds, proof and preservation

Fresh limits: **6 CLI contacts, a 10-minute live window, a 1M reported-input-token stop threshold
and 10 MB observed input**. These were selected conservatively under the user's new bounded-test
authorization. The preceding closed study's unused contacts were not reused.

Actual: **2 contacts, 50.6 seconds of live execution, 138,299 reported input tokens**, including
68,480 cached input tokens. Both contacts settled; unknown/inflight calls and reservations are
zero. One exact-source lookup succeeded, followed by the final answer; there was no failed lookup
retry or semantic/protocol repair. The allowance is closed. Reentry rejects before constructing
an allowance, provider or database. Four unused numerical contacts do not authorize continuation.

The unchanged 2,932-file runtime matches the preceding full native and Learning-audit proof, so
those checks were reused rather than rerun. A fresh source-bound study gate exercises actual
product HTTP construction, complete delivery of the two primary State statements, persistence
and fresh-process model-disabled reading. Missing, failed, stale and incomplete proof controls
reject before execution. The gate and product prompt/schema guards run before live dispatch.

Preparation caught two private fixture mistakes before any model contact: restoring State without
its newly derived identity dependencies, and using the client request ID rather than the server's
conversation ID for cold GET. The corrected fixture reuses the existing native SDK replay driver.
Failed bundles remain as evidence; no product change accommodates either setup error.

All four owned preparation/live copies are retired, with exact OID/client checks at each drop and
a final catalog check confirming absence. The retained original remains OID `657215504`; the
eight protected logical table snapshots and prior receipt/ledger/pause files remain unchanged.
The original is still the working source for this now-confirmed product selection/fidelity case;
its historical held/closed work remains untouched.

[Authority](artifacts/product-ask-alpen-20261112/approval.json),
[closed allowance, usage, preservation and retirement](artifacts/product-ask-alpen-20261112/closure.json),
[dispatch controls](artifacts/product-ask-alpen-20261112/dispatch-controls.json),
[reentry refusal](artifacts/product-ask-alpen-20261112/reentry-refusal.json),
[source pins and frozen runner sources](artifacts/product-ask-alpen-20261112/provenance.json).
Full original records, prompts and tool receipts remain private under
`.fyralis-local/product-ask-alpen-20261112`.

## Remaining work

The requirement remains open at **current State selection → actual product answer authoring**.
A focused correction should reproduce this saved failure, retain relevant later decisions in the
working view, and preserve consequential conditions in the answer. Existing product preparation,
State-first guidance and basis compilation are the owners to inspect before adding a mechanism.
The successful backend lifecycle is not proof of useful, complete understanding.

No runtime/prompt fix, new reviewer, schema, migration, production deployment or employee trial
is part of this check. Only evidence and meaningful current/journey/lesson/plan records change.
No architectural decision or agreed postponement requires a decisions/TODO update. Production,
browser operation, unseen-company reliability and an independently demonstrated remedy remain
unqualified.
