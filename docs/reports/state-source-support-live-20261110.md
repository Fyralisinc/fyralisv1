# Real-model source-support and inquiry-value check

2026-11-10. Runtime `88247e06`, branch `codex/learning-from-people-20261109`.
**The source-assessment workflow completes, but the incident-scope precision requirement still fails.**

| Requirement | Actual result |
| --- | --- |
| Keep work context separate from incident identity | **Fail.** The initial State subject/question and primary inquiry assume Line 2. The Tuesday mismatch is later placed under that Line 2 State before its line is established. |
| Keep reported practice distinct from documented/approved procedure | **Pass in this case.** Noor's conditional grade-change check stays attributed to Maya, without verified procedure or approval. |
| Useful inquiries and consequential new knowledge | **Pass in this case.** The answer adds quantity/completion meaning, the conditional label check and Noor's reported role. The first follow-up neutrally asks which line and run was involved. |
| Incorporate explicit later correction | **Pass for the specific example.** State, inquiry working account and cited Ask identify Tuesday's example as Line 3 R17, while Complete status and formal readiness remain unknown. The original inquiry retains its Line 2 framing. |
| Native full loop and saved recovery | **Pass.** Report → native State → inquiry → separately simulated reply → native update → cited Ask → explicit correction → same inquiry → cited Ask → fresh NoModel replay. |

[Independent separate-context review](artifacts/state-source-support-live-20261110/final-value-review.json),
[actual State, inquiries, reply, correction and cited answers](artifacts/state-source-support-live-20261110/live-study.json),
and [bounded result](artifacts/state-source-support-live-20261110/study-summary.json).
The aggregate `semantic_value_passed=false` is the conjunction of these requirements. Useful
learning and successful later correction do not close the failed prevention requirement.

## What the new check actually did

The actual saved initial request contains the latest source-assessment guidance and excludes
both the employee's withheld notes and the later correction. The model used the native assessment
tool; this was not an omitted prompt, a bypassed stage or an old runtime.

For the Line 2 claim, its assessment reason says Maya explicitly ties the sometimes-unready run
to the complete marker **in her Packing Line 2 handover account**. That substitutes surrounding
work context for evidence of the incident's line. It marks the connection `supported`, so the
mechanical coverage/freshness gate accepts the assessment. The same author has approved its own
interpretation. The check is not an independent semantic verifier.

The maintained question asks what output-sheet completion conveys about **Packing Line 2**
readiness. The initial human question says Maya mentioned a **Packing Line 2 run**. After the
reply, the Tuesday event appears inside the Line 2 State account without established line identity.
The independent reviewer flags that association. The later R17 correction is incorporated and
the first follow-up is neutral, but the original persisted inquiry still targets Line 2.
[Original text, exact assessments and affected fields](artifacts/state-source-support-live-20261110/source-link-failure.json).

Actual native tool traces also show a permitted correction: a reply-intake assessment initially
cites an original outside that row's current basis, then retries with its issued basis inside the
same author contact. This demonstrates workable mechanical feedback, not semantic prevention.
[Author assessments](artifacts/state-source-support-live-20261110/source-assessments.json),
[native tool trace](artifacts/state-source-support-live-20261110/native-tool-trace.json).

## Bounds, preflight and cleanup

The user freshly instructed “test with live models.” The announced new allowance was one synthetic
manufacturing episode, at most **10 CLI model contacts, 25 minutes and a 3M reported-input-token
stopping threshold**, with the existing `gpt-6-sol` / medium profile, a 30MB observed-input-byte
limit and 240-second per-contact timeout. No earlier allowance was reopened.

Actual: **10 contacts, 1,846,052 reported input tokens, 545.851 seconds** of study execution.
All ten have reported usage; zero unknown and zero in flight. The ledger is closed with no
remaining contact. The loop and independent review finished within the limits; the negative
precision verdict was not caused by budget exhaustion.

Before any dispatch, all six fresh [native source-bound checks](artifacts/state-source-support-live-20261110/gates/native-proof.json)
and the fresh [374-case Learning audit](artifacts/state-source-support-live-20261110/gates/learning-audit.json)
pass. The existing runner checks them before allowance creation/reservation and every contact.
A cheap smoke separately proves stale prior proof is refused before allowance creation and saved
strict JSON receipts round-trip. The runtime, prompts, notes and acceptance rubric are unchanged
during the live study. No post-verdict variant or additional contact was attempted.

Fresh-process NoModel replay repeats all three completed inquiry reviews and reauthorizes both
exact saved answers. Seven native semantic/delivery table hashes remain identical.
[Cold recovery](artifacts/state-source-support-live-20261110/cold-replay.json).
The sole fresh empty database—no company-data copy—is archived and retired after exact OID and
zero-client checks. A final catalog query confirms it absent; no owned study copy remains.
[Retirement](artifacts/state-source-support-live-20261110/database-retirement.json).
Nine pinned earlier allowance/usage/result control files remain byte-identical. Original Alpen
and Work pauses, company sources, schemas, permissions and deployment remain untouched.

The [frozen study driver](artifacts/state-source-support-live-20261110/frozen-driver.py) reuses the
previous working study, with the fresh authorization/profile, already-proven strict JSON recovery,
unchanged-table checks and native checkpoint archiving. Raw calls, original receipts, native final
snapshots and checkpoints remain under `/Users/rachinkalakheti/fyralis-state-source-support-live-20261110-01`.
The preparation audit took additional time before the model allowance was opened.

## Remaining requirement

This is one synthetic case with real models and a separately prompted evaluator, not actual
employees, plant operation, a reliability estimate or measured operational improvement. The
semantic source-connection requirement remains open. Any follow-on implementation must address
the unsupported association in State ownership, question and answer—not merely add more positive
assessment labels. A later correction or qualified body does not erase an earlier false premise.
Another live study requires fresh bounded authority; these ten contacts are exhausted.

Current position and journey record this mixed result; learnings records the demonstrated
self-review limit. No runtime/prompt/schema change or architectural decision was made in this
qualification, and no human-agreed deferral/TODO change was introduced.
