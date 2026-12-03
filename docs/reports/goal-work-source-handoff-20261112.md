# Goal-to-Work source-reference handoff — 2026-11-12

Requirement: one-off workflow authoring must cite issued references, receive actionable feedback
for a mistaken source and complete through native Work within the existing single correction.
Company accounts remain disconnected. No model requests, frontend work or full-gate rerun.

The focused regression reproduced the actual `instruction` alias: native handoff rejected it,
but its generic feedback did not name the invalid or accepted references. The actual preceding
trial also consumed its one correction on outcome text before discovering the source error.

Changed only two runtime files. `providers/workflow_authoring.py` now explains the existing
Goal-only contract: copy the exact instruction outcome, cite the current draft ID for instruction
context, and use exact disclosed example/Goal evidence IDs for originals. Correction uses the new
revision's draft ID. Ordinary authoring remains governed by its existing source policy.
`app/goal_pursuit.py` retains the exact source allowlist, lists invalid and accepted references in
feedback, and reports outcome/source violations together before consuming the existing correction.
No aliases are accepted or rewritten. Limits, authority, compilation and execution are unchanged.

Affected paths reviewed: both typed request producers (Goal pursuit and ordinary workflow authoring),
Codex authoring serialization/decoding, one-off admission, revisioned proposal receipts, compilation,
preparation and Work dispatch/readback. Only the Goal-specific guidance/feedback needed modification.
No request/response schema, public snapshot, migration, configuration, retry budget or executor change.
No compatibility path was added or retired; historical proposals/failed model bundles remain evidence.

Executed proof: the original source-only regression failed first. The focused final suite passes16
checks in98.52 seconds: real authoring adapter with simulated replies; source-only and combined
source/outcome correction into completed native Work; valid original evidence retained; old failed
proposal retained; second invalid source stops with no Work/effect; stable readback allowance.
Provider contract checks preserve native identity and ordinary authoring behavior. Scoped mypy
passes for both changed runtime modules. Changed executable/test code passes lint; five unrelated
preexisting authoring-module diagnostics match the saved baseline. Formatting and scoped diff pass.
An initial default mypy invocation reported imported-module errors outside these files; focused
`--follow-imports=silent` checks both affected modules without changing unrelated infrastructure.

Evidence: `artifacts/goal-work-source-handoff-20261112/{red.log,focused.log,junit.xml,types.log,
verification.json}`. All37 original DB identities, authentication and closed-ledger hashes remain
unchanged; fixture-owned synthetic databases were retired. Zero paid or company contacts.
The earlier full-source proof correctly becomes stale after this patch and blocks dispatch. It was
not refreshed. Live-model correction and full Goal completion remain unverified; earlier allowances
stay closed and frontend testing stays deferred.

Records: current position and dated journey updated, reusable correction lesson recorded and native
source-repair TODO closed. No new architectural decision was needed: this makes the existing
issuance/outcome contract explicit. Nothing was deleted beyond fixture-owned databases; no temporary
runtime path or additional cleanup was introduced.


## Subsequent native refresh and preserved model budget — 2026-11-12

The separately requested full native refresh passed131 checks with zero skips/failures, unchanged
source/runtime/catalog and current log/JUnit hashes. It ran from06:07:54 to06:31:29 UTC onNov13
(Nov12 local). Receipt: `artifacts/goal-work-source-handoff-20261112/remaining-6/core/proof.json`.
No additional runtime change or test suite was introduced for this refresh.

Before paid dispatch, the fresh-case lower bound is8 requests: initial assessment, Next, authoring,
write, independent verification, Work completion, effect evaluation and reassessment. That excludes
Search, planning, inspection, correction and additional interventions. The authorized6 cannot prove
full completion. The user chose to preserve all six instead of partial verification. The prepared
runner now rejects paid mode before constructing a model host; that hold is checked after the
passing gate too. No adapter preparation or model trial ran; no new model/company contacts.

`remaining-6/final-verification.json` verifies all6 requests/640 execution seconds/27 trial tools
unspent,18 prior known charges and their original history unchanged, authentication and all37
original database identities preserved, and no fixture databases left. Free space16,372,469,760 bytes.
Native scripted completion is qualified; actual-model completion remains unverified. Company
accounts stay disconnected and frontend deferred. The pending trial artifacts retain their history
and explicit hold; no old allowance is reopened. Current position, dated journey, plan status and
qualification TODO were updated; no new runtime behavior required a decision or reusable-lesson edit.
