# Goal-gap semantic core qualification

G1 passed all four frozen cases on 2026-09-16. The gate used the existing production selected-Goal
question service and real Retrieval/Search, with original relevant Evidence absent from each initial
packet. It added no runtime or persistence behavior before qualification.

Immutable receipts: `artifacts/goal-gap-core-20260916-01`. Each case has the frozen source,
semantic requests, exact provider prompts and schemas, process output, answer, usage, mechanical
checks and a separately written semantic adjudication. The campaign's `frozen-cases.json` was written
before its first provider call. Source identity and prompt differences from local main are recorded
in `provenance-comparison.json`; local main was `17783168ee6be1f757e1ecc76908802f3bb3be40`.

The candidate includes the earlier Goal implementation and intentionally differs from main. Every
runtime source matched the pre-gap source manifest. Cases 2–4 ran from the extracted immutable
candidate at `/tmp/fyralis-gap-g1-frozen-20260916-01` so subsequent implementation could proceed in
parallel without changing qualification bytes. The preserved source archive is
`artifacts/goal-gap-baseline-20260916-01/candidate-source.tar.gz`.

| Frozen case | Critical result |
| --- | --- |
| Unknown blocker | Search discovers the required, unissued export certificate; timing remains unknown; passing tests and Legal approval do not establish launch. |
| Revised target | Current October 15 intent and original September 30 history remain distinct from contingent forecast, failed mandatory drill and unchanged customer promise. |
| Revenue uncertainty | Actual $3.2m, forecast $4.6m and projected $0.4m shortfall are distinguished; no unsupported conversion cause is asserted. |
| Qualitative intent | Increased usage and a small interview sample do not establish findability/trust; no numerical threshold or deadline is invented. |

Every answer proposed at most three material supporting questions. Every case made one Search,
newly retrieved omitted Evidence, and cited it. The target case's question “Did the October 2 drill
pass?” uses past tense for a future check as of September 16; its gap facts remain correct. This
wording observation led to explicit prospective-check guidance in the later proposal carrier.

Cost: **8 physical calls**, zero repairs, **100,652 input tokens**, **5,141 output tokens**; reported
cache tokens zero. Four fresh PostgreSQL databases are preserved and named in case configurations.
The overall authorized campaign's remaining 16 calls are reserved for integrated qualification.

Proof boundary: canonical Goal, identity and declaration-only State were fixture-created. These
receipts qualify gap synthesis, bounded useful questions, original Evidence discovery and honest
coverage on these cases. They do not qualify source ingestion, durable inquiry evolution, automatic
refresh, uncited-private-input protection, API release, or production operation. The answers retain
incomplete-processing coverage because fixture setup deliberately did not run source assimilation.

## Subsequent provider carrier

The separate implementation adds optional typed `AnswerCall` / `AnswerOutcome.goal_gap` metadata,
maximum three supporting inquiry proposals, and an optional Evidence-backed future review hint.
The branch is exposed only for explicit gap requests. Unknown handles, malformed metadata or
unissued inquiry IDs reject this branch with a deterministic digest while preserving a valid answer.
Original detailed Evidence is required for proposal bases; State support handles alone are not enough.
Ordinary answer wire schema, prompt and empty-field serialization remain unchanged.

`GoalGapInquiryProposal` supports opening or reusing an inquiry. It does not imply that omitted
inquiries are resolved. Trusted runtime/application admission owns all subsequent effects, date
policy, canonical reference binding and visibility checks. There is no model-side write capability.
The carrier was verified with provider-free contract/parser regressions; it is newer than the live G1
receipts and must pass the integrated live gate before a live-qualified claim.

## Provider-free integration and privacy boundary

The new typed carrier passed 458 provider/tool-contract regressions. Six direct typed-admission
cases additionally verify that disabled metadata, unissued references and past review dates reject
only the proposal branch. Eighteen ASGI cases include a real disposable PostgreSQL flow through
queued refresh, bounded Search/QA, released current view/history and command replay; reads and
polling do not start inference.

The integrated-story stub establishes automatic identity and State/Goal from a normalized source,
then appends a new normalized Procurement source without manually binding it or first assimilating
it. The initial gap packet omits its certificate fact. Actual Search discovers the original, the
answer cites it, a typed supporting inquiry is separately admitted, and the composed worker
publishes a current gap. Exact completed refresh replay makes no new model call. This is
provider-free evidence; the remaining live integrated campaign has not run at this point.

A concrete privacy defect surfaced during this work: Investigation activation/lookup and Learning's
open-question list previously relied on compartment labels, which omit document-specific grants.
Their read paths now check the complete seed and accumulated working-state Evidence under current
and, when supplied, frozen authorization. The writer's novelty/deduplication/supersession boundaries
also check complete support, and every production caller supplies trusted Principal/snapshot.
Missing Principal is retained only for historical nondocument direct fixture writers; document
support is denied without one. Eight document-grant cases verify seed/state privacy, revocation,
pre-grant snapshot denial, and hidden-candidate reuse denial. The affected Investigation/runtime/
Scientific Learning/native Learning regression set passed 123 tests. Saved-activation recovery
reauthorization is tracked separately by the core agent.
