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
