# Outcome Feedback backend — 2026-09-17

Implemented on `codex/outcome-feedback`, based on `93c34ecd`. The delivery is the approved
on-demand backend: an accepted Next can carry a prospective expectation, an authorized client
can evaluate later observations, and subsequent Gap/Next reasoning receives bounded prior results.
The UI and automatic business execution are outside this delivery. No merge, deployment or company
DB migration occurred. Batch size remains 20; Learning remains every five completed batches.

## Delivered behavior

Action and Goal recommendations draft an expectation in the existing Next call, or give an explicit
reason that no meaningful expectation applies. The active wire is `goal-next-v5`; historical
receipts keep their old serialization and digest. Old accepted receipts remain readable; an old
unaccepted Action/Goal lacking the new fields must be resolved again before acceptance.

Acceptance freezes the expected parent benefit, observation basis, optional horizon, immediate
intended change, Goal/Gap pins, prediction/acceptance times and exact Next origin. Destination,
acceptance receipt and expectation commit atomically. Acceptance never calls the model and never
claims work happened. Action remains `recommendation_only`. New/reused child Goals retain their
existing declaration/relationship semantics.

Evaluation uses ordinary QA/Search with `goal-outcome-v1`. It separately describes execution,
immediate effect and parent benefit, with issued original Evidence. The parent-effect status is
the strategic verdict. Failed execution or an unachieved immediate mechanism cannot be presented
as a falsified downstream strategy. Missing observations remain inconclusive. Review disposition
sets the episode open, settled or cancelled; a later authorized assessment can reopen it.

Each command freezes its request before inference. Completed assessments are immutable; concurrent
completion cannot replace a newer head. A completed semantic journal recovers interrupted storage
without another model call. Indeterminate provider completion is exposed without blind retry.
Changed command parameters conflict. GET, acceptance and exact completed retries consume no model
calls. These paths still perform database authorization work.

Feedback is derived context, never original Evidence. Gap/Next receive at most four episodes from
16 candidate latest assessments for the Goal and its accepted children. Coverage is explicitly
incomplete. Flat, deduplicated original input closures retain uncited/private influences, including
prior assessments, Goal support, Objects and inquiries; the bound is 128 closures. Exceeding a
contract bound fails rather than silently dropping dependencies. Model prompts receive the bounded
summary, not the stored authorization receipt graph.

Publication uses existing source/Goal/State publisher fences and a shared Goal-feedback lock.
It invalidates relevant Gap generations and blocks acceptance of a Next drafted against older
feedback, even if no original Evidence changed. The existing Gap worker can select invalidated
parent views. The assessed Goal's normal refresh enqueue has a durable pending state; explicit
command replay repairs an interrupted follow-up. No new scheduler exists.

## External API

All routes are mounted on the existing authenticated Goal host. Principal, tenant, attribution and
grants come from server configuration, never request bodies.

| Route | Result |
| --- | --- |
| `GET /goals/{id}/expectations` | Authorized bounded list |
| `GET /goals/{id}/expectations/{eid}` | Frozen expectation and latest authorized assessment |
| `POST /goals/{id}/expectations/{eid}/evaluate` | Evaluate/recover an exact command |
| `GET /goals/{id}/expectations/{eid}/evaluations/{aid}` | Inspect a saved evaluation without inference |
| `GET /goals/{id}/expectations/{eid}/assessments` | Authorized bounded assessment history |
| `POST /goals/{id}/expectations/{eid}/observations` | Append attributed original report/correction |

Evaluation body:

```json
{"command_id":"review-001","expected_assessment_id":null}
```

For reassessment, supply the last assessment ID instead of null. Observation body:

```json
{
  "command_id":"observation-001",
  "expected_assessment_id":"<latest-assessment-id-or-null>",
  "text":"The original factual report, including dates and uncertainty.",
  "corrects_evidence_id":null
}
```

Use actual JSON null for an episode without an assessment. A correction supplies the accessible
original observation ID and a new command. Neither request can overwrite the prediction, previous
assessment or original report. Reports use the new explicit `human_goal_outcome.event.content`
signal type, retain authenticated Person attribution, and enter the normal identity/assimilation
outbox. The response says `awaiting_identity_and_assimilation`; it does not pretend State or
capability already changed. Named-document-only context rejects a broader source write when its
access restriction cannot be represented by a normal Evidence label.

`GoalHostPolicy` and `compose_runtime` have separate, default-denied evaluation and observation
grants. CLI options are `--outcome-owner-object-id` and
`--outcome-observation-owner-object-id`; attribution also requires `--goal-actor-object-id`.
Existing Gap refresh/worker permissions are separate and must be configured for follow-up.
GET/list never confers spending permission. List/history accept `limit` 1–100 (default 20), scan
at most 256 candidates, filter unauthorized records, expose no skipped count and mark coverage
incomplete. Cursors refer only to returned authorized IDs; these endpoints are bounded views,
not exhaustive exports.

## Authorization and historical reads

Every exposed assessment or feedback episode reauthorizes all original dependencies, including
uncited inputs. Revocation withholds the result and removes it from derived feedback/list output.
Historical mapping reconstruction has a narrow Retrieval entry point: it retains the frozen
snapshot/mappings while current Evidence/Object checks enforce today's access. This prevents an
unrelated document-entitlement generation change from destroying usable history. Ordinary Search,
QA replay and current-snapshot validation remain strict. Currentness is distinct from permission;
a readable older assessment may be marked historical.

## Proof and live cost

Final changed-file formatting/lint, type checking of 203 source files, architecture boundaries,
public contracts and diff checks pass.

Fifty focused tests passed (48 in the combined selection plus separate legacy and indeterminate
checks); the extended correction-flow rerun also passed. It carries a correction through normal
identity/State and reopens the assessment while retaining the original prediction and old result.
The final test receipts are under `artifacts/goal-outcome-integration-20260917-01/`. They cover
atomic acceptance/rollback, real PostgreSQL and Evidence Search, source discovery/identity/State,
HTTP, attributed reports and immutable corrections, exact replay, interrupted application and
source recovery, concurrent completion, stale Next rejection after feedback-only revision,
settled-to-open history, uncited private-input revocation and indeterminate completion. Focused
ordinary QA, Next, document snapshot and Learning/capability authority regressions are separate
from semantic quality. The source-flow test uses scripted decisions and synthetic source records;
its purpose is production-path wiring and recovery, not validation of model judgments.

The source-flow proof does not run a new full capability-learning campaign. It proves that the
human outcome source passes normal identity/assimilation and produces observed State. Existing
Learning cadence and capability-authority checks verify the maintained boundary. Outcomes never
write capability ratings directly, and no immediate rating update is promised before Learning runs.

The bounded live core used **12 physical calls, 167,797 reported input tokens and 8,489 output
tokens** (reported reasoning output: 3,050 tokens; zero cached input).
It tested completed execution with immediate improvement but no parent benefit, missing observations,
and failed execution leaving strategy untested. The main case also exercised Gap and a subsequent
factual Next. Acceptance used a prepared fixture, not the final production API. Source ingestion,
persistence, all concurrency/privacy cases and final integration were proved provider-free.

Raw live prose failed one semantic check: “no completion record” became “not yet completed.”
Structured fields preserved the uncertainty correctly. The release path now renders the admitted
structured fields as its single public assessment, rather than a separately generated paraphrase.
All three saved model assessments passed replay through that final projection with zero additional
model calls. This is a selected core semantic gate, not a claim of universal model reliability or
live qualification of the entire final application. Original failed prose remains preserved.

Evidence: `artifacts/goal-outcome-core-live-20260917-01/`,
`artifacts/goal-outcome-core-review-20260917-01/` and
`artifacts/goal-outcome-core-scripted-20260917-01/`. No paid rerun exceeded the approved allowance. Incremental overhead versus an identical
no-feedback control was not measured; the previous Next screen used a different fixture, so no
savings percentage is claimed.

## Failures and repairs

- Typed JSON parsing initially supplied Python lists to strict tuple contracts; JSON validation
  fixed the boundary. A fixture's missing focus Object and an incorrect error expectation were
  corrected without weakening admission.
- Duplicate free prose overstated absence; structured release removed that duplicate authority.
- Concurrent Next acceptance received an Outcome conflict; the adapter now preserves Next's
  established conflict contract.
- A publication authorization read opened a second connection while holding the Goal publication
  lock. Moving the read before the transaction removed the self-wait; the grant is still rechecked
  under the publication fence. The two blocked disposable tests were cancelled and rerun.
- Unrelated entitlement changes invalidated historical inputs. Historical mapping plus complete
  current authorization fixed the issue; a real uncited-input revocation test still denies access.
- Old host mocks lacked the new runtime field; those fixtures were updated. Formatting and legacy
  serialization test setup errors were repaired before the final checks. They were local development
  failures, not extra paid model invocations.

## Lifecycle and cleanup

Added two receipt tables in forward migration `051_goal_outcomes.sql`; it ran only in local
qualification/test databases. No historical migration or failed receipt was rewritten. Added narrow
outcome contracts/wire/service/store, original report ingestion, bounded feedback and authenticated
routes. Public exports and the contract snapshot include the new types.

Modified existing Next acceptance, Gap/Next context, QA release/authorization, host composition and
source catalog. Extracted shared human-report custody from clarification into one concrete helper,
preserving existing clarification source bytes and behavior. Reused existing publisher locks rather
than adding a second transaction framework. Removed the duplicated clarification custody code and
superseded active `goal-next-v4` generation with v5. Historical decoding intentionally remains;
there is no dual-write path, feature flag, new semantic index, outcome worker or business executor.
The evaluation fixture now exercises the production outcome contract and release, with no alternate
assessment interpreter. Saved runtime copies remain immutable provenance.

Automatic outcome scheduling and cross-Goal similarity retrieval remain the explicitly gated
follow-ons in `docs/learnings/todo.md`. Existing worker/grant configuration is an operational
prerequisite, not an implicit deployment. Original unrelated current/journey edits, cloud artifacts,
company databases, reports and runbooks remain preserved.

Documentation records updated: current position, dated journey, decisions (single structured
release and historical authorization), learnings (duplicate narrative and lock/authorization
failures), TODO (explicit follow-on gates), and the implementation plan's gate accounting.
The global consumer audit covered composition, provider schemas/parsing, admission, receipt
readers/writers, HTTP/CLI, migration manifest, signal catalog, evaluation adapters, tests and public
contract snapshot. No active `goal-next-v4` producer remains; its historical documentation and
proof bundles are intentionally retained.
