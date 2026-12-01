# Goal-to-Work assumption closure — 2026-11-13

Implementation follows the [approved fixed-scope plan](../plans/goal-work-assumption-closure-20261113.md).
Synthetic native qualification only: no model requests, company accounts disconnected and frontend
deferred. The source-bound v4 gate passes all 251 selected checks on 2026-11-14, with no failures or skips.
[Native proof](../../artifacts/goal-work-assumption-closure-20261113/core-v4-20261114/proof.json)
and [final preservation receipt](../../artifacts/goal-work-assumption-closure-20261113/after.json)
validate the current checkout; this is native qualification, not actual-model qualification.

## Requirement → affected paths → proof

| Requirement | Smallest change to existing paths | Executable acceptance |
| --- | --- | --- |
| Current instructions alone may admit Work or a whole Goal | ProductConversation checks the current directive before native admission, including a mistaken model interpretation | Questions, quotations and hypotheticals issue no Work/pursuit; direct instructions retain their existing route |
| A correction must retain both the human answer and the complete compiler findings | GoalPursuitCoordinator merges clarification with durable feedback, puts the answer first in bounded summaries and clears transient feedback after the current proposal | Native pre-Work question → HTTP Ask reply → correction → same Work → canonical Goal closure; a later Next receives no stale correction |
| Factual reconciliation must not silently become extra permission | Existing Next and authoring guidance distinguishes factual checks, factual questions and discretionary human choices; Next contract is v15 | Native no-requester and requester variants both execute; admitted requirements remain enforced. Semantic necessity still needs actual-model qualification |
| Chat must deliver the exact native reply, without inventing authority | Shared reply contracts; Ask freezes an authorized question target before interpretation; native Work/Goal APIs validate version, question, choice and basis | Typed roundtrip, actual HTTP replies, revision then fresh approval, duplicate replay, changed/stale/late reply rejection, client target injection and quoted approvals |
| Every admitted human wait must have an explicit disposition in the trial caller | Shared runner accepts a synthetic participant for pre-Work questions, Work text/requester decisions, owner choices and external reports; unanswered waits are held | Shared-driver requester continuation, named choice followed by separate exact action approval, correlated external report and duplicate delivery |
| A known physical response settles its own reservation exactly once | One HTTP usage decoder, per-contact reservation/settlement, atomic accounting authority and reconstructable usage projection | Concurrent duplicate, conflict, malformed/unknown usage, both HTTP paths, fresh-process receipt recovery and checkpoint/projection crash windows |
| Persisted state must support actual continuation, not just readback | Reconstruct the full synthetic host with the existing native stores and stable bindings | Held requester case resumes in a fresh process to 18→18→0; committed write with lost response replays without another write or charge |
| Earlier closure, authority, composition and attribution guarantees must survive | Expand the existing source-bound gate; preserve its earlier selected tests | One combined native gate, unchanged source manifest, no skips, exact before/after database catalog and dispatch rejection for absent/stale/foreign proof |

The abstract Goal remains the business outcome. Work derives and executes an intervention; a
completed intervention is not itself achievement. Independent measurement and fresh assessment
still decide achievement, while Outcome separately decides causal credit. No new planner, engine,
truth store, scheduler or bypass was added.

## Exact implementation inventory

- **Admission/replies:** `product/conversation.py`, `product/ask.py`, `answering/types.py`,
  `semantic_loop/types.py`, `semantic_loop/runtime.py`, `semantic_loop/prompts.py`,
  `providers/message_wire.py`, `execution/service.py` and `app/goal_pursuit.py`.
  Optional reply metadata is omitted when absent. ProductAskRequest does not accept a host target.
  Historical successful Goal replies may replay under authorized reads even after closure; fresh
  replies still require current execution authority and the exact live question.
- **Planning/correction:** `app/goal_next.py`, `providers/goal_next_wire.py` and
  `providers/workflow_authoring.py`. Complete compiler feedback remains durable; it does not leak
  into the next intervention. Human guards already admitted to a method are never stripped.
- **Runner:** `scripts/goal_work_trial.py`. Native handoff identities may precede Work issuance;
  only that handoff phase permits an assigned-but-unissued Work ID. Other missing Work is an error.
  Participant callbacks deliver through native interfaces and must actually advance the record.
  Company approval and requester choice remain separate authorities.
- **Accounting:** `providers/conversation_usage.py`, `providers/pursuit_dispatch.py` and
  `scripts/serve_company_preview.py`. `accounting.json` is the single atomic authority;
  `usage.json` is retained as a reconstructable projection for existing readers. Unknown contacts
  keep their reservation across restart. Conflicting receipts block rather than overwrite known
  usage. Legacy spent hosts without the new accounting snapshot require explicit reconciliation;
  they are not automatically imported or granted continuation.
- **Maintained proof:** three new product test files, maintained incident/requester helpers and
  captured draft JSON under `tests/support`; relevant conversation/decision/Ask/authoring/provider
  tests; public API snapshot; `scripts/qualify_goal_work_loop.py` v4. Test helpers no longer depend
  on importing historical artifact scripts. Earlier gate nodes remain selected.

No SQL schemas/migrations, external configuration, connectors, frontend, flags or background jobs
changed. Existing grants, closure rules, physical request limits, human pauses and unknown-effect
recovery remain authoritative. Historical proof and failed-run bundles are preserved.

## Proof and limitations

Focused receipts are under
[`artifacts/goal-work-assumption-closure-20261113`](../../artifacts/goal-work-assumption-closure-20261113).
They include the initial failing admission regression, positive HTTP correction, full-host restart,
lost-response effect recovery, named-choice/approval separation, external report correlation,
18→18→0 and 18→0 contrast cases, and accounting crash-window checks. Earlier failed setup attempts
remain evidence, not passing qualification. The external-report fixture uses a strict local provider
adapter over the real WorkEventService and independent business evaluator, with no company contact.

The final type check covers 12 changed source modules. Contract snapshot validation passes. Scoped
lint has no changed-code findings; unchanged existing style findings remain recorded separately in
`lint-scope.json`. These checks do not claim repository-wide lint cleanliness.

Two stale assertions were deliberately replaced rather than silently discarded:

1. A failed response projection cannot roll back an already durable cancellation. Baseline replay
   reproduces that existing behavior. The replacement proves exactly one cancellation command and
   same-command recovery without another model request, tool call or effect; cancellation policy
   was not changed.
2. Message decoding intentionally retains a typed invalid passage for scoped native repair. The
   replacement verifies verbatim enforcement at the native finalizer before Work issuance, while
   retaining parser type/coherence assertions. Parser rejection was not the actual contract.

A final review concern about completed-Goal Ask reads did not reproduce: the actual HTTP check
passes because canonical closure changes the Goal version. The regression is retained and no
runtime patch was made for that concern. The first combined gate was deliberately interrupted
to run this check; its incomplete receipt remains failed. Two interrupted owned fixture databases
were retired only after exact OID/client checks; the original catalog was restored before the
final combined gate. See `closed-goal-before.log` and `interrupted-core-cleanup.json`.

The overnight `core-final` attempt is also not a pass: macOS sleep interrupted the run for hours,
and two native assessments reported expired Goal Gap leases. Power events, the failed receipt and
cleanup remain preserved. Native 15-minute leases were not weakened. The unchanged source is being
rerun under a command-scoped `caffeinate -i` process; this adds no persistent configuration or
runtime policy. A restart omitted `PYTHONPATH=src:.`; the fresh-process test rejected that launch.
The launch was corrected after a passing child-import smoke check. That failed receipt remains
in `core-20261114`, with cleanup in `launch-correction-cleanup.json`. Final acceptance requires
an independent current-source receipt. The following attempt exposed a 180-second child-test
limit while the recovered Goal was already approved and executing its second intervention.
`recovery-timeout-checkpoint.json` preserves that progress. Only this new test's subprocess bound
was raised to 360 seconds for the four-shard SQL gate; runtime deadlines, model/tool budgets,
assertions and lease policy remain unchanged. Its focused positive rerun passes in `recovery-timeout-after.log`. Final combined acceptance
uses `core-v4-20261114/proof.json`; earlier incomplete/failed attempts remain preserved.

No autonomous semantic claim follows from scripted native choices. In particular, prompt guidance
about necessary human choices and the newly added reply proposals have not been tested with the
actual model in this change. Browser interaction, real people, company connectors and production
operation remain unqualified. A passing core receipt is required by the runner before any future
model contact, but never grants spending authority or resumes a held trial.

## Preservation and cleanup

The read-only [accounting reconciliation](../../artifacts/goal-work-assumption-closure-20261113/accounting-reconciliation.json)
retains all 27 known physical charges and 666,408 known input tokens from the two affected HTTP
hosts. Derived residual reservation is zero for those known contacts; original files are unchanged.
This is a separate derived receipt, not an archive rewrite, import, refund or execution grant.
Recent known charges remain 63. The remaining 5 requests / 550 seconds / 21 tools stay CLOSED.

Final closeout verifies all 2,692 frozen historical artifact hashes and all 39 original database
name/OID identities against `before.json`, with zero active clients on both retained held synthetic
trial databases. All owned native test databases are absent after OID/client/final-absence cleanup.
`after.json` records free space, source changes and the current use of both retained owned trials. Historical migrations, held databases, failed evidence and dirty work remain.

Removed now: competing HTTP settlement logic, feedback replacement/leakage, incomplete reply/wait
handling and the two obsolete assertion expectations above. Deliberately retained: the single native
executor/coordinator, readable historical records and usage projection. Separate future work is
actual-model qualification under new explicit authority, then frontend/company qualification.

## Executed final acceptance

`core-v4-20261114/proof.json` passes 251/251 checks, no failures/skips, with unchanged source
manifest and exact database inventory. The normal runner validates that source-bound proof before
provider construction/dispatch; native passing proof grants no execution allowance. Final validation
also confirms the original branch/HEAD, immutable historical receipts and closed allowance. The
focused recovery rerun and combined run both complete the same native Goal without a repeated
committed write or charge. No further application tests were run after this gate.

Current/journey/learning/decision/TODO records and the approved plan are updated meaningfully.
No remaining temporary implementation path or owned test database needs retirement. Deliberately
retained usage projection, historical readers and held paid-trial databases keep their documented
purpose. Actual-model semantic qualification, frontend and company operation remain separate.
