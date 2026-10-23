# Review of the latest Fyralis audit fixes — 2026-10-22

Most structural repairs address their underlying requirement and should remain. I cannot endorse
every repair as fully generalized: this review reproduced an additional active-Goal owner-binding
failure, found brittle reference-error plumbing, and identified explicit limits in the Ask fixes.
No large architectural rewrite is justified by the findings.

## Scope and method

Reviewed all 33 incident identifiers F001–F033 against the preserved pre-audit snapshot and build23
`30f074b5f6eae4952a0686ef9b3b588b6f13e7bed0d83622a45d919b7da470c9`. Some identifiers describe an investigation or a known limit rather than a
separate implemented fix. The actual delta has 34 backend/script/migration files, source-date UI
and shared contract changes, and test/preview-fixture updates. Current working executable bytes
match the reviewed build. Existing unrelated dirty-checkout changes were not attributed to this audit.

I inspected requirements, producers, native decoding/admission, persistence/recovery, consumers,
shared policy and the existing proof records. I executed a focused database/provider-free
counterexample using the actual frozen Goal admission and canonical transition functions; the
source-count check executes the unchanged routing expressions and is not a live answer test.
I did not rerun broad suites, make paid calls, change application code, touch Alpen data or resume work.

## Findings

### R1 — The immutable-owner repair is incomplete for active Goals

At [the native Goal binder](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/semantic_loop/goal_admission.py:177), preserving the
existing owner when all prior originals are explicitly retained is restricted to closed Goals.
The owner should remain the identity of the same authorized pursuit when its participant metadata
is replaced. That invariant is independent of whether the pursuit is active or closed.

The executed counterexample creates a valid company-owned Goal using its configured company
fallback, then uses an authorized current context without that fallback, retaining every original
and correcting an unsupported participant. The closed case is admitted; the active case returns
`goal_object_not_grounded`. The [canonical transition validator](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/semantic_loop/goal_store.py:686)
accepts the equivalent active revision. A new ungrounded ADD remains rejected in the control.
This is a current native functional gap, not an observed production-data corruption or a paid live run.

Requirement -> affected paths: preserve the immutable owner of an authorized existing Goal separately
from replaceable participants and source-support mode; inspect the shared native binder, semantic
runtime caller and canonical transition controls. Recommended repair: express that invariant for the
relevant complete-basis revisions of either status while preserving ADD grounding, source visibility,
version, ownership, standing and closed-lifecycle rules. It needs active/closed, configured/unconfigured,
complete/incomplete basis and native correction/publication/replay checks before deployment.

### R2 — Corrective feedback still treats English error text as a program contract

[The shared provider](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/providers/codex_cli.py:2936) infers Evidence versus Object
repair choices from prefixes such as `Next `, `Goal gap ` and `Evidence references`. The F030 change
successfully broadens actionable feedback, but the coupling can silently break when wording changes.
This is demonstrated design coupling, not a newly reproduced failed live workflow.

Recommended cleanup: have the existing decoder return the reference kind, affected field and eligible
issued choices as structured issue data, then render the explanation once. Preserve exactly the same
issuance, admission, correction allowance and saved-history boundaries. No new repair framework is needed.

### R3 — The Ask repairs are bounded mechanisms and semantic mitigations

[Exact-source routing](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/answering/service.py:190) deliberately falls back to ordinary
discovery when more than three references are recognized. The number is the existing
[SearchRequest source-read limit](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/retrieval/types.py:756), not an arbitrary new
allowance. However, zero exact reads at four references means this repair is not a universal
explicit-source strategy. The complete question still reaches the model; this review does not claim
that every four-source answer fails. A later bounded strategy should retain explicit source intent,
make partial delivery visible and preserve the existing read/packet allowances.

The new ambiguity/premise instructions and the [reference-footer formatter](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/semantic_loop/citations.py:18)
are similarly limited. General principles such as preserving subject, scope and attribution belong
in shared guidance. An exact opening phrase and a growing list of footer spellings are not deep
semantic guarantees. Keep the narrowly safe historical presentation projection, avoid broad text
stripping, and address ambiguity/omission through the separately requested accuracy work. This review
has not resumed that work or latency optimization.

## What is already simple and fundamental

- One canonical authority decoder; one existing atomic current-document/ACL visibility predicate.
- Known original identifiers carried across reasoning boundaries, with fresh handles and current access.
- Durable rejected proposals and complete-input review digests retained through correction and recovery.
- Closed metadata updates separated from lifecycle reopening; signed historical shapes preserved exactly.
- Host-known trigger accounting bound in the schema instead of delegated to model bookkeeping.
- Canonical source dates propagated through API and UI, without changing source data.
- Sparse model projection and per-call snapshot reuse, without caches that replace authorization or truth.

These repairs add no new truth store, worker or production Python module. The sole new migration
replaces an existing function using existing tables. The two small historical serializers are justified
by signed-data preservation; extracting a generic compatibility subsystem would add indirection.
Shutdown draining correctly prevents concurrent recovery but retains its explicit unbounded-callback
cleanup limitation. Reported-at-completion CLI tokens likewise remain a stated accounting boundary.

## Every incident reviewed

| Incident | Area | Verdict | Underlying assessment |
| --- | --- | --- | --- |
| F001 | Current visibility and saved-input authorization | Keep | Use existing atomic document/ACL heads and one all-required support union. A shared invariant is repaired for all readers; no new cache or truth store. |
| F002 | Learning without Goal-maintenance authority | Keep | Zero means no Goal work. Positive bounds and independent Learning pauses remain intact. |
| F003 | CLI provenance | Keep | Describe the actually selected native intake capability instead of a stale method name. |
| F004 | Zero-call usage receipt | Keep | Initialize the existing usage snapshot once in a newly created invocation directory. Existing ledgers are never reset. |
| F005 | Historical Next field presence and digests | Keep | Preserve absent versus explicitly supplied defaults when decoding signed history; keep strict fresh-admission checks. The small serializers are justified compatibility, not a new subsystem. |
| F006 | Assessment versus user source-only intent | Keep | Select the native assessment contract by trusted request role rather than incidental wording in its generated question. |
| F007 | Question packet overflow | Keep, with a bounded projection | One bounded original-selection path plus whole-packet preflight prevents committing an unusable Search result. The explicit derived-rationale excerpt is a limit, not proof of semantic completeness. |
| F008 | Exact quotation correction | Keep | Use the existing verbatim quotation selectors and actionable correction; retain exact-text admission. |
| F009 | Opaque CLI in-flight token totals | Limit, not a completed fix | Reported-at-completion usage can exceed an invocation threshold in flight. Preserve usage and deny later dispatch; do not claim a hard in-flight token ceiling. |
| F010 | Reference-only footer formatting | Keep as a presentation mitigation | Reuse one restricted formatter for current release and authorized historical projection without rewriting signed history. It is not a general answer-quality solution. |
| F011 | Oversized and misleading native context | Keep | Project selected State and referenced identities while retaining the complete authorized host context, lookups and mandatory post-identity review. Omitted State is explicitly unknown, not empty. |
| F012 | Full repair lost rejected siblings | Keep | Send the existing rejected proposal with correction feedback so supported identities and siblings can be returned. No hidden fixture memory or extra repair engine. |
| F013 | Exhausted correction incorrectly retryable | Keep | A narrow terminal exception distinguishes a finished failed correction from an interrupted resumable candidate. |
| F014 | Unsupported requested quotation premise | Policy mitigation only | Generic premise-check guidance is appropriate; it does not deterministically guarantee semantic relevance. Keep the existing deferred quality boundary explicit. |
| F015 | Redundant reads and exact native source references | Keep | Pass already-delivered handles through existing callbacks; track issuance, reauthorize exact reads and reuse one fresh snapshot within a fixed-point turn. No cross-call truth cache. |
| F016 | Repeated history token work | Keep | Deduplicate identical words before case folding; the resulting token set and selection semantics stay unchanged. |
| F017 | Timeout races an active MCP callback | Keep with its stated shutdown limit | Drain the existing execution lock before recovery can continue. This protects durable state; it does not guarantee bounded cleanup for an indefinitely blocked callback. |
| F018 | Done ticket versus wider Goal achievement | Keep the final shared policy; semantic assurance remains bounded | The initially duplicated completion instruction was removed. Generation and review use the same scope principle, without a new judge or task-specific lifecycle rule. |
| F019 | JSON handles decoded as Python values | Keep | Use the existing JSON decoder at the actual JSON boundary; test lookup and restored lookup issuance. |
| F020 | Review bookkeeping and correction targets | Keep | Bind host-known trigger IDs in the existing schema and allow correction of every already-supported Goal-operation row. Do not ask a model to reinvent mechanical scope. |
| F021 | Participation updates on closed Goals | Keep the lifecycle rule | Reuse REVISE for metadata while preserving outcome, owner, standing, closure and support. The related owner-binding gap is recorded under F026. |
| F022 | Identical review rerun after context correction | Keep | Preserve the existing saved review through draft transitions and reuse it only when the complete review-input digest matches. Changed inputs still require review. |
| F023 | Selected Goal originals absent in Product Ask | Keep | Reuse the existing authorized Goal-original hydrator instead of depending on topical Search to rediscover known identifiers. |
| F024 | Original update date dropped by product/UI | Keep | Carry existing canonical update metadata through the shared API and source dialog; distinguish creation, update and capture across all source opens. |
| F025 | Replace an incorrect participant on a closed Goal | Keep the lifecycle rule | Reuse explicit complete-basis replacement rather than reopening work or rewriting history. The immutable-owner interaction is not fully generalized; see F026. |
| F026 | Owner disappears during explicit participant replacement | Confirmed incomplete repair | The complete-basis owner-preservation branch is closed-only. An equivalent active-Goal correction still fails native binding even though the canonical transition accepts it. Generalize the immutable-owner invariant across relevant Goal revisions. |
| F027 | Another reference-footer spelling | Presentation mitigation | Extending the same safe formatter is small, but repeated footer variants show why this is not a complete structured-output guarantee. Do not keep accumulating broad text-deletion rules. |
| F028 | Explicit and ambiguous source selection | Useful bounded repair; not universal | Exact source routing reuses native retrieval and its existing three-source limit. At four identifiers the router falls back to ordinary discovery. The raw question is preserved, so a wrong answer is not established by that branch alone; larger-source reliability remains unproved. |
| F029 | Completed research concealed shared Goal failure | Keep | Retain the completed research prefix while exposing the actual error for a dispatched incomplete Goal session; do not repeat inference or reset budgets. |
| F030 | Reference errors lacked usable choices | Works, but simplify its error contract | Named eligible choices improve correction. Selecting those choices by English error prefixes and phrase matching is brittle; structured reference-issue data would be the smaller durable contract. |
| F031 | Native Goal metadata named the Product model lane | Keep | Supply the existing Goal configuration separately so receipts describe the actual lane. No second router or model-policy change. |
| F032 | Dated authority decoder diverged in transactions | Keep | Reuse the canonical authority-record decoder inside the transaction rather than maintaining a second incomplete decoder. |
| F033 | Known originals lost between Gap, Next and Outcome | Keep | Carry canonical Evidence IDs, issue fresh authorized handles and reuse existing bounded hydration; scope observation discovery to the exact expectation. Do not reuse stale handles or add a second source store. |

## Test and fixture review

The UI changes to existing tests use the current controls, proper query/provider boundaries and
visible-region scoping. The old delegate-revocation assertion is replaced by separate delegate
acceptance/no-invented-rights and grantor-confirmed-revocation cases; positive revocation coverage
is preserved. Source dates cover absent, created-only, updated-only, equal and distinct timestamps.
The native owner tests are the important missed dimension: unbound ownership was parameterized
for closed Goals, without the equivalent active case. Passing those checks therefore did not establish
the invariant across the lifecycle. The new probe exposes that limitation without changing tests to
force a pass.

## Proof, preservation and next step

- [Executed component counterexample](/Users/rachinkalakheti/.local/share/fyralis/previews/fyralis-active-audit-20261022-01/proof/design-review-20261022-01-result.json).
- [Guarded reproduction script](/Users/rachinkalakheti/.local/share/fyralis/previews/fyralis-active-audit-20261022-01/proof/design-review-20261022-01-probe.py).
- Prior full-baseline and scoped final-build receipts remain historical evidence; they were not rerun or relabelled.
- Application source, migrations, tests, model policy, databases, ledgers, host and human pauses were not modified.
- This review writes only this report, current-position/journey notes and its private proof files.

Fix R1 first as a shared ownership invariant. R2 is a focused error-contract cleanup. R3 belongs with
the existing accuracy work and should not trigger a new router, model judge or framework. No new
deferral agreement is inferred; the newly reproduced functional gap is explicitly open. The prior
statement that no other functional blocker was known is superseded by this finding. The earlier
passed workflows and receipts remain valid for their named cases.


## Follow-up — 2026-10-22

The authorized R1/R2 repairs are now implemented, scoped-qualified and deployed on the local Alpen
host. See [the repair and preservation report](fyralis-goal-correction-20261022.md). The findings
above retain the evidence and recommendations as they stood during this read-only review. R3 and
its existing Ask accuracy/latency exclusions are unchanged.
