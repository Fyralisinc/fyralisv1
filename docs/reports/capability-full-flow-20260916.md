# Capability full-flow qualification — 2026-09-16

Authorized scope: sequential fail-fast repair, focused proof, then one isolated bounded live
source-to-answer/reassessment case. Preserve existing company databases, pilot processes,
prior receipts and unrelated dirty files. Do not merge or deploy before qualification passes.

Lifecycle before implementation: add one typed host-defect exception and a native-process abort
callback; modify the existing missing-signal-type check, Search/review gateway and process runner.
Update every injected native runner to carry the callback. Supersede ordinary repair feedback only
for that classified host defect; keep model-correctable validation errors repairable. No schemas,
migrations, background services, feature flags or temporary compatibility paths. Preserve historical
receipts and all existing migrations. Add targeted failure proof and a small qualification receipt.

## Implementation and focused proof

Missing visible-Evidence signal types now raise `SemanticHostDefect`, exported through the
existing semantic-loop package. Native Search and State review hold that failed tool response
until the provider process is terminated and the session closes. The transport checks the abort
callback at its existing one-second polling boundary and after completion; its existing process-
group cleanup handles termination. Ordinary validation errors retain their repair feedback.
The six-argument native runner contract is wired through all three provider entry points, existing
qualification/operational scripts and injected test runners. No old five-argument native path is
retained. Four-argument stateless scripts still use their existing path.

Focused selection: 41 tests covering the new faults, normal State review/Search and transport
diagnostics; 15 additional tests cover shared identity and native Learning hypothesis calls,
and three cover the actual native whole-pass gateway. All 59 unique selected tests passed.
The new subprocess tests prove both Search-refresh and State-review defects prevent the tool
response from reaching the client, terminate its PID, and surface the typed failure before timeout.
Five changed source modules passed mypy. Architecture and contract checks pass after fixing the
public import boundary; the stored public data-contract snapshot did not change. Targeted lint
and formatting checked the changed Python files. An initial formatting edit in the qualification
script caused a syntax error before any live process or database was created; it was corrected.

## Full-flow attempt

The new harness creates and preserves a uniquely named local PostgreSQL database and applies the
existing migrations. It imports twenty synthetic Slack-shaped observations as one frozen capture,
processes five two-record batches, invokes the normal Learning worker, declares a Goal, requests
an advisory with actual Evidence Search, then resumes the remaining five batches and checks
reassessment history, another advisory and replay. The latter records explicitly correct the earlier
claimed delivery outcomes rather than merely adding temporary unavailability.

`capability-full-flow-20260916-scripted-01` passed all mechanical gates with scripted responses.
It does not prove model judgment. The live attempt used the unchanged default model/medium
reasoning, per-process HTTP transport with retries disabled, at most 24 invocations, 90 seconds
per invocation, and a 200,000 reported-input threshold checked before the next invocation.
There is no in-flight token ceiling and no harness retry loop.

The live attempt **failed qualification at initial Learning**, after five source batches:
the text called its subject “deployment channel C1”, while source binding issued the Slack channel
“launches”. The model searched, opened/continued an identity inquiry and refused to attribute the
reported outcomes to an unestablished subject. No observed State was published, so the worker's
frontier was empty and it made zero Learning calls. The explicit no-capability gate stopped the
run. It had already exited before a subsequent manual stop request; no process was killed by that
request. The live Goal, advisory, correction and replay stages were not reached.

Usage: **8 invocations, 178,902 reported input tokens, 3,831 output tokens**, including 2,449
reasoning output tokens, zero cached input. The failed attempt, source capture, database name,
responses and source patch are preserved in `artifacts/capability-full-flow-20260916-live-01/`.
The saved source patch predates only the public-import/export cleanup; the live process loaded
the same failure semantics. The original ambiguous source was not rewritten.

## Correction and remaining gate

The next fixture explicitly states that deployment channel C1 means the Slack channel launches
with Slack channel ID C1. It adds source evidence for the identity relationship; it does not pre-bind
or force a model answer. `capability-full-flow-20260916-scripted-02` passed the complete harness
after this change with zero model calls. The corrected fixture has **not** been run live; another
campaign was not started or its budget enlarged. The live result exposed a weakness in the earlier
scripted fixture, whose model assumed this ownership relationship.

Remaining: live qualification of the corrected source, capability publication, explicit Goal-linked
advice, correction/reassessment and replay. No merge, deployment, company DB change or production
readiness claim. Removed now: the ordinary repair path for the classified metadata defect and the
old native runner callback shape. Preserved: model-correctable feedback and historical artifacts.
No temporary runtime cleanup is left. Current position, journey, decisions, learnings and TODO
records are updated for this outcome.

## Identity-corrected live rerun — 2026-09-16

Authorized by the user's “go”, `capability-full-flow-20260916-live-02` used committed runtime
`b0f8a452`, the corrected identity statement, a fresh local database, and unchanged 24-invocation /
200,000 reported-input / 90-second-per-invocation limits. Five initial batches completed and
published observed State, resolving the earlier identity blocker. The discovery response then
exposed a second qualification-fixture defect: its first frontier already contained audit corrections.

Database audit confirms five of the first ten trigger records were corrections. All twenty records
had been imported before processing, with identical route creation times from FrozenClock. The
planner correctly orders by `route.created_at, route.event_id`, so event-ID order interleaved positive
and correction records. Source-array order was never a phase guarantee. Moreover, all twenty
records were already available to Evidence Search. This invalidates a positive-only initial phase
and the earlier single-capture fixture's claim to prove newly arriving contrary evidence. It does
not invalidate storage/version/admission checks or the four independent stateless semantic probes.

The qualification process was interrupted during the first hypothesis call; existing transport
cleanup terminated the child process. All seven recorded provider PIDs were subsequently absent.
Six completed invocations report **110,512 input and 4,246 output tokens**, including 2,023 reasoning
output tokens, zero cached input. The seventh invocation was interrupted without usage; its
consumption is unknown and excluded from the reported totals. `manual-stop.json`, `phase-audit.json`,
the discovery response, database name, exact script and diagnostics preserve the result. Initial
capability publication, Goal/advisory, reassessment and replay were not reached live.

### Phase-isolation repair

Lifecycle: modify only the qualification script and existing advisory regression test. Replace the
single imported capture / assumed batch split with two separately sealed source captures. Use the
existing single-source importer, which audits newly supplied pending Evidence, and a fresh plan for
each phase. The company bootstrap importer remains unchanged; its all-pending guard is not disabled.
No runtime, contract, schema, migration, deployment or global-configuration change. Preserve all
prior failed receipts and databases; no temporary compatibility path.

Only ten positive/availability records enter the database before the first five batches. Assert ten
Evidence items, no correction text, and five planned batches before any model call. Import the ten
corrections only after the first advisory is released and replayed, then verify ten correction items
and another five-batch plan. The new scripted harness passes every gate, with phase-isolation
receipts in `capability-full-flow-20260916-scripted-03`. The updated existing advisory regression
also passes, including confidence revision/history, fresh answer, replay and uncited-input access
revocation. Targeted lint and formatting pass. No broad suite was run.

The phase-separated fixture is provider-free qualified only. No second paid campaign was launched
within this attempt. Live qualification, merge and deployment remain pending. Records updated:
current position, journey, reusable lesson and the qualification TODO. No architectural decision
changed; decisions.md requires no new entry. Removed now: the fixture's single-capture phase
assumption. Preserved: historical receipts and the unchanged runtime planner/importer behavior.

## Phase-separated live rerun — 2026-09-16

`capability-full-flow-20260916-live-03` ran committed runtime `9692a7d2` against preserved local
DB `fyralis_capability_e748774dfa00`, with the same HTTP/no-retry transport and unchanged budgets.
The saved script matches the manifest SHA256. Initial SQL checks confirmed ten Evidence records
and no correction material. All five initial ingestion batches completed.

Initial Learning completed and published strong/high-confidence capability for launches, bounded
to nine named release outcomes and explicitly distinguished from continuous availability. A separate
inquiry retained uncertainty about the reporter's measurement/repair responsibilities instead of
assigning that person the channel's capability. Manual review supports those judgments in this fixture.
Explicit Goal creation succeeded. Normal goal-linked QA performed one actual Evidence Search,
cited the source records, identified launches/C1, and correctly said the latest report showed it was
unavailable pending newer confirmation. Reauthorization and replay passed without another model call.
Only then were all ten correction records imported, as the phase-isolation receipt confirms.

One correction batch completed and revised an observed delivery claim. The next provider attempt
was blocked by the input-token allowance: call 12 began at 198,352 reported input tokens and ended
at 222,266. This is a pre-call threshold, not an in-flight ceiling. The outer controller reports
`TrialSourceImportError` / canary incomplete; its nested attempted call reports `RuntimeError`.
`think-later.json` counts two attempted provider calls, but only one launched; the global physical
counter and twelve saved requests are authoritative for actual invocations. No retry or budget
increase was made. Four correction batches remain, and reassessment plus updated advisory/replay
were not reached. This is partial live qualification, not a completed end-to-end lifecycle.

Final reported usage: **12 physical invocations, 222,266 input tokens, 11,577 output tokens**, including
4,549 reasoning output tokens; zero cached input. All twelve invocations reported usage.
Receipts, manual review and database are preserved. No runtime changes, additional tests, merge,
deployment, migration changes or company-database operations were made in this turn. Current,
journey and TODO records reflect the new proof boundary. Decisions and learnings need no new entry:
this attempt introduced no design decision or reusable lesson beyond the already documented
phase-isolation requirement and pre-call budget semantics. Nothing was removed; prior evidence is retained.
