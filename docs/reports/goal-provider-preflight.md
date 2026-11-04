# Goal provider preflight — 2026-09-16

This is a read-only provider/contract investigation before G0 qualification. No runtime changes
or additional model calls were performed for this report. Baseline local main is
`17783168ee6be1f757e1ecc76908802f3bb3be40`.

## Current G0 evidence and its limits

The running receipt is `artifacts/goal-g0-20260916-01`. Its configuration records hashes matching
local main for prompts.py, codex_cli.py, belief_reconciliation.py, types.py and compose.py.
Independent byte comparisons also matched answering/service.py, semantic_loop/runtime.py,
providers/state_review_session.py and providers/codex_transport.py. The actual saved requests
are ordinary Question-mode calls with allowed Search/answer/abstain, followed by answer/abstain
when the one-round Search budget is exhausted. The selected Question configuration uses
`semantic-state-backed-answering-v73-material-uncertainty` and `capability-calls-v38`.
The composition's State prompt/protocol are not the prompt used for these Question calls.

The first completed pair correctly distinguishes target, forecast and customer promise in both
lanes. Both preserve target history, Legal approval and unverified rollback readiness. Both
perform one real Search and two physical semantic calls. This demonstrates the view's
compatibility with existing authorized answering, not a comparative answer-quality advantage.

Exact saved requests show that each first-pair bootstrap already contains all five original
Evidence records and five guided State entries copied verbatim from those sources. After Search,
all five records remain visible. The second case likewise starts with all three records and three
State entries. Search was executed through the real path, but these cases do not demonstrate
discovery of previously unseen material. The receipt correctly calls itself guided State and
identity, not ingestion. It must not be reported as full source-to-identity-to-assimilation proof.

Other limitations: the caller supplies the selected owner and desired outcome; the fixture assigns
all case Evidence as Goal support; there is no inference, owner authority admission, persistent
identity, lifecycle revision, automatic assimilation or correction behavior here. Source accounts
coexist verbatim in guided State instead of passing production reconciliation. The model correctly
reports incomplete semantic coverage (semantic watermark zero). The frozen questions explicitly
ask for Search and provide the distinctions being assessed, so this is a focused feasibility screen.

G0 can support a narrow compatibility claim if all cases pass semantic adjudication. Passing it
alone cannot establish that persistence is necessary or improves answers. The accepted plan's
value/necessity condition needs explicit adjudication, ideally a longitudinal pursuit identity or
selection/history case, before treating the screen as justification for all later layers.

## Provider integration inventory after G0

| Surface | Required integration |
| --- | --- |
| semantic_loop/belief_reconciliation.py | Goal request context, sibling output, canonical compilation, trigger accounting and explicit rejected-group disposition |
| providers/codex_cli.py | Goal guidance, rendered context, constrained schema, separately parsed branch; ordinary/native/shared invocation paths |
| providers/goal_wire.py (proposed) | Small schema/render/parse helpers only; no new provider conversation |
| providers/identity_wire.py | Goal catalog deltas keyed by issued handle |
| belief_reconciliation.resolve_initial_state | Map accepted local Object references in ADD owner/grounding; never remap citations or Goal handles |
| providers/state_review_session.py | Preserve complete staged envelope and frozen digest; Goal branch remains untouched by State amendments |
| semantic_loop/question_review.py | Already deep-copies response siblings; prove preservation instead of adding new review machinery |
| providers/belief_reference_repair.py | Existing reference-only repair must continue preserving the Goal sibling bytes |
| app/shared_identity_batch.py | Root-owned capability wiring currently hardcodes Search/Object State; select explicit Goal capability intentionally |
| semantic_loop/types.py, runtime.py, journal.py, postgres.py | Root-owned Goal capability, calls, issued context, journaled disposition and recovery |
| app/compose.py and current command | Root-owned supported composition; avoid two accidental runtime architectures |

Native schema is frozen before identity/Search can issue additional context. Goal references need
dynamic handle syntax with final membership checked against the current authorized request, just
as existing State handles do. The response is `response.finalize.goal_updates`, alongside objects,
not a second conversation. Existing State review freezes the entire envelope and context; Goal
parsing happens separately after review so malformed Goal fields cannot poison valid State.
Malformed whole JSON or invalid State remains a protocol failure.

A typed host-only Goal rejection must preserve the submitted-branch digest and a bounded error
code. Rejected-only output is not a successful no-change; valid State plus rejected Goal records
both outcomes. Accepted Goal basis contributes to trigger accounting. Only explicit rejected-group
handling may leave remaining trigger interpretation unresolved; do not silently invent no-change.

Terminal identity acceptance can expose previously unseen existing Goals, just as it can expose
existing State. This needs the existing terminal repair guard so the model cannot ADD a duplicate
Goal without ever seeing its predecessor. Transport remains the single existing native protocol;
render `goal_contract_version: goal-v1` and retain exact prompt/schema receipt hashes.

## Focused tests planned after G0

1. Goal-only success compiles and accounts its Evidence without a false no-change.
2. State plus Goal succeeds with independent meanings and shared Evidence.
3. Malformed Goal shape/unissued owner, Goal or Evidence handle rejects only the Goal group.
4. Missing enabled Goal branch produces explicit rejection; disabled legacy wire is unchanged.
5. Native schema accepts syntactically valid newly issued handles, final parser rejects unissued ones.
6. Stage/amend/finish preserves Goal proposals and binds them to the frozen digest.
7. Shared identity maps only accepted local Object references for ADD owner and grounding.
8. Newly exposed Goal context at terminal identity acceptance triggers review/repair.
9. Exact replay preserves the same Goal disposition and never regenerates frozen State siblings.
10. Compiling no-change alongside a valid Goal does not lose executable Goal effects.

Runtime/schema implementation remains gated on the root's G0 decision. Existing SQL, failed
receipts and original databases are preserved.

## Subsequent read-only adjudication

The completed conflicting-owner pair also preserves both owners and the failed drill without
inventing a company resolution. The baseline maintenance answer correctly distinguishes one
passing day from full-period success and missing measurements from threshold violations. These
continue to support compatibility, with no demonstrated baseline quality deficit. Synthetic source
metadata uses a common September 16 timestamp even when maintenance prose describes December;
this is not a temporal-production qualification. A follow-up discovery screen is being prepared
separately; it must retain its own receipt and outcome rather than overwrite this screen.

## Discovery gap closed independently

`artifacts/goal-g0-discovery-20260916-01` subsequently passed its separate screen. Independently
re-rendering both saved SemanticTurnRequests with the current local-main provider yielded exact
prompt bytes and structurally identical response schemas for both physical calls. The initial
packet omitted the required readiness Evidence; real Search retrieved it and the released answer
cited it. The answer preserved the September 30 target and promise, October 15 forecast, Legal
approval, failed rollback prerequisite, and consequential unknowns. This closes the retrieval
feasibility gap while retaining the guided identity and no comparative uplift limitations.

## Implemented provider checks

After the root accepted G0, provider/compiler wiring was implemented. The complete provider folder
plus belief reconciliation compiler tests passed 439 tests. Focused additional tests cover the flat
transport and accepted local Object mapping. No second extraction conversation or State review
subsystem was added. Full native/ordinary State wire is unchanged when Goal capability and context
are absent; Goal output remains a frozen response sibling. Runtime recovery/storage proof belongs
to its separate gate, and live lifecycle results are recorded separately.
