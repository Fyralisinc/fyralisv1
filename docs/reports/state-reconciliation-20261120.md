# State reconciliation — 2026-11-20

Implemented on `codex/multimodal-ingestion-20261111`, preserving the existing dirty v36 work.
The live records-only Alpen run revises two existing questions and Ask uses both replacement
versions. Two fresh synthetic cases also update existing questions correctly. Important conditions
and decisions survive. Alpen's final answer remains too long at **1,481 words**; this does not
qualify concise presentation or production operation.

## Requirement and root cause

State already has a working add/revise/close lifecycle. A revision preserves question identity,
removes its predecessor from current membership and retains immutable history. An addition is a
new question and does not retire a related answer.

In the saved failure, the author added two focused questions and kept the selected old answers.
Inspection of the actual first Learning request reveals that the old July composite was **not
delivered to Learning at all**. Its only observed delivery was the later Ask contact. Seeing it in
Ask did not prove the author could compare it before adding another question. The missing
read and the active-set operation choice both matter. [Pinned request/event evidence](artifacts/state-reconciliation-20261120/saved-read-gap.json).

## Small implementation and affected paths

The existing shared formation instruction now requires authors to recover related prior answers
from a selective State view using available lookup/Search, compare their complete meaning and
choose the operation on the resulting active set. The same question uses its issued entry ID and
a complete revision. A genuinely independent unrepresented question can be added. Intentional
decomposition adds complete replacements and closes the composite together; useful historical
answers, unrelated knowledge and all material qualifications must survive. Age, length and a
newer related message do not justify closure.

The shared instruction reaches native author v13 and generic assimilation/reconciliation
v92/v130/v152. The native question-maintenance policy now explains explicit decomposition instead
of only prohibiting silent splits. The typed generic default and public snapshot retain their
existing shape and align with v92. Existing within-turn correction, scoped canonical repair,
source support, issuance, publication, storage and replay mechanisms remain in place.

No new store, migration, wire field, duplicate detector, classifier, reviewer, background job,
feature flag, ranking change, frontend change, deployment or Git publication. No runtime contract
was retired. Earlier reports, dirty work, original records and closed allowances are preserved.

## Executed native proof

The first focused regression fails on the missing shared instruction. The successful native
regression then ingests an initial report and an update through SharedIdentityBatchRunner/MCP:

1. Revise the existing format question while preserving its identity and support lineage.
2. Add independent rollout/recovery answers and close their composite in one publication.
3. Reject an unissued closure reference with actionable feedback, correct the original proposal
   explicitly and publish without changing its valid siblings. Nothing publishes while unsettled.
4. Keep the separate historical drill answer and all immutable original versions.
5. Reject a stale closed version selected by Product Ask, correct to current versions, save the
   complete qualified answers and cold-read them in a fresh process with models disabled.

`make test-qualified-findings PILOT_PYTHON=.venv/bin/python` passes 71 cases and producer mypy.
The mandatory exact-candidate `make test-learning-audit` passes 395 cases, architecture, contracts
and typing. Changed native/generic version-boundary checks pass. All three study fixtures also
complete native publication → actual v36 Ask → fresh-process replay with zero inference.
Focused Ruff and scoped whitespace checks pass. [Exact native receipts/logs](artifacts/state-reconciliation-20261120/proof.json).

Preservation witnesses were reviewed against the pre-edit **dirty candidate**, not only HEAD.
All 109 existing guarantee IDs and independent assertions remain; two new witnesses pin the
complete new test module and relevant policies. [Initial review](artifacts/state-reconciliation-20261120/preservation-review.json),
[typed default review](artifacts/state-reconciliation-20261120/default-pin-review.json),
[selective-read correction](artifacts/state-reconciliation-20261120/read-gap-review.json).

Two early audits were deliberately interrupted after finding the stale typed version default and
the saved-request read gap; neither is passing proof. Initial model-free harness attempts also
assumed the initial State view was complete, then decoded an incremental delta as a flat list.
The corrected harness uses the existing exact-question lookup and its actual upsert/required-review
contract. Original failure custody and cold checks remain; no model allowance was spent on setup.
The final successful gate is bound to the final source, fixtures, runner, model and limits.

## Bounded real-model result

Fresh authority from the user's implementation request; `gpt-6-sol`, medium, 180s/contact.
Ceilings: 12 CLI contacts, four per case, a 20-minute dispatch window, 20 MB input and a 2M
reported-input-token stop threshold. Missing/failed/stale/foreign proof is refused before allowance
creation/dispatch. No reviewer, semantic coaching retry or employee contact.

Actual: **six settled contacts, 253.0 seconds, 1,040,897 reported input tokens** (852,992 cached).
Every case uses one Learning contact and one Ask contact. No failed CLI tool call is observed.
Source-support staging initially remained unsettled and required normal assessment/amendment
inside those author contacts; this is not a claim of complete first-draft support assessments.
The new allowance is closed and re-entry refused. Earlier authority/closed/usage files remain exact.

| Case | Actual State changes | Observed meaning and final answer |
| --- | --- | --- |
| Alpen | Two revisions, zero additions/closures | Lookup recovers the old July question. The revised July and incident answers replace their predecessors in current Ask input and are selected. Explicit tag pinning, VK/database manual-upgrade constraints, conditional automation proposal, bulk-reset prerequisite and alternative, reset sequence, scoped recovery, readiness limits and latest September direction survive. Answer is 1,481 words: **concision fails**. |
| Redbank Steel, fresh synthetic | One revision, one independent addition | K3 replaces K2 for F7; the separate October K2 test history remains. Both dispatch requirements, rework-only alternative, bulk-restart prerequisite/two-job alternative and pilot scope survive. H61 clearance does not become verified shipment. 135 words. |
| Juniper Data, fresh synthetic | One revision, zero additions/closures | Three retries replaces the old once-only procedure; each requires receipt reconciliation and operator acknowledgment, with unmatched receipts quarantined. Bundle choice, both access requirements, open broader policy, test-versus-pilot progress and runbook's actual approval scope survive. Separate experimental history remains. 107 words. |

Alpen imports 549 exact archived originals in 67 complete selected Slack threads and ten saved
State answers, then sends eight selected existing originals through fresh normal ingestion.
Source content, locators, attribution and dates are preserved; this is a reconstruction with
fresh formation/session metadata, not replay of every historical learning event or proof that
all 549 records were analyzed. New-case records and rubric are frozen before first model output;
the final read-gap instruction came from the old saved Alpen request, with no change to those
model-visible records. [Manual source-based assessment](artifacts/state-reconciliation-20261120/quality.json).

No human question was issued. Steel creates one internal inquiry about whether H61's ambiguous
clearance establishes dispatch eligibility. It names the concrete release prerequisites; its
firsthand usefulness is not validated, and it must not be described as a delivered employee
question or a proven valuable human exchange. No other inquiry is created.

## Persistence, cleanup and limits

Actual Learning and Ask save/cold replay pass in every live case. Every selected State text is
emitted verbatim; final saved responses also recompile through the current typed parser. Revised
predecessors are absent from current issued State while original rows remain exact. Original
Evidence is unchanged. All 15 owned test databases, including failed-setup fixtures, are absent
after compact custody/canonical/cold checks and exact OID/client-safe retirement. No owned copy is
retained; no original company database or human pause was resumed.

Live autonomous **revision/addition** is observed. Complete add/close decomposition is proved by
the scripted native regression, not by an autonomous live close in these cases. This is a small
semantic qualification, not a broad reliability estimate. Alpen's remaining length comes from
the maintained broad historical questions and full-answer selection; correct version replacement
does not itself make those questions narrower. No further model call is authorized by this proof.

Records updated: current position, journey, decisions and reusable learnings. TODO receives no
empty edit: no new postponement agreement or existing TODO closure is asserted. Added/modified
items are listed above; removed now are only owned test copies and the ambiguous silent-split
instruction. Historical readers/artifacts remain intentionally; there is no temporary dual writer
or compatibility subsystem to clean up.
