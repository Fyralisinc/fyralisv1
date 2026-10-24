# Explicit installation of the implemented company-work core

Updated 2026-10-24 for grounded admission, persisted planning, source-backed review, provider
responses and finite follow-ups. This is a host runbook, not a completed company installation.
The [implementation specification](fyralis-company-harness-implementation-spec-20261023.md) owns
the delivery gates; the [previous connected-loop checkpoint](../reports/company-harness-connected-loop-20261023.md)
records earlier evidence and its limits.

**The current human hold on real company APIs remains in force.** These wiring examples do not
activate accounts, send messages, start workers or authorize company effects. Use controlled
transports until that hold changes. Controlled workflow success does not establish authentic
Alpen participation, current provider freshness, sustained operation or adopted improvement.

## Prerequisites and ownership

Apply the versioned [migration manifest](../../migrations/manifest.json), including operational
external expectations/inbox (005), grounded admissions (006) and explicit follow-up timestamps
(007). Historical migrations and receipts remain intact. Supply:

- Current principal resolution and native ToolAuthority connection/grant readers.
- Exact installed resources, operation bindings, credential scopes and destination labels.
- A dedicated work-model lane, finite model/tool limits and an absolute deadline.
- Current company source readers, identity bindings and capture observation times.
- Host-issued grounded policies; exact recipes are optional.
- Exact review case/checklist/source locations and attributable reviewer identity.
- Authorized provider ingestion, expectation registration and explicit bounded polling hooks.

Connections describe availability; grants confer exact operation/resource authority. Provider
credentials and company grants are separate requirements. Neither model output, a demonstration,
source text nor a discovered conversation can install these dependencies or enlarge their scope.

## Ground ordinary instructions before admission

The [native directory](../../src/fyralis/app/company_work_grounding.py) reads authorized Objects,
identity-support Evidence, current source heads and host-reported capture observation times.
Its supported Jira path requires the exact untruncated typed V2 observation to reproduce the
native Evidence digest. Canonical source-reference bindings link Jira ownership to Slack people;
display-name similarity never establishes a cross-provider identity.

Install bounded `NativeWorkAccount` populations, Jira project IDs, native Slack recipient IDs,
`jira_observations`, `observed_at` and a positive `fresh_for`. `observed_at` represents actual
capture observation, not the time a local reader ran. Missing, stale, future or inaccessible source
custody yields no current candidate. Unsupported capture shapes require an exact adapter; the
current directory does not parse ownership from prose and does not accept the restricted Jira
adaptation that its supported intake cannot reproduce.

`CompanyReferenceResolver(candidates=directory.candidates, current=directory.current, ...)`
resolves case/person/destination slots. Explicit current-message identity mentions precede
evidenced contextual defaults; namesakes remain ambiguous. `NativeWorkAccount.direct_message_default`
is an explicit host/company setting, not an automatically inferred communication preference.

[GroundedWorkAdmission](../../src/fyralis/execution/grounding.py) selects one installed
`GroundedWorkPolicy`. Its `build` callback issues exact tools, resources, completion checks,
limits and deadline; its `authorize` callback rechecks current native authority and references.
New grounded policies require `planning_required=True`. The persisted admission binds principal,
original instruction digest, policy/version, references and exact request. Replaying an accepted
command recovers that request rather than rebuilding its deadline or replenishing its allowance.
Changing the instruction conflicts; changing or withdrawing its policy can deny continuation.

`WorkPreparer(current_optional_recipes, grounded=admission)` preserves host-owned recipes. One
matching recipe takes its explicit route; multiple matches ask for clarification; no matching
recipe uses grounded admission. `WorkPreparationNeeded.result` returns the original grounding
clarification/denial to ProductConversation without a second resolution. `.explain()` remains a
read-only inspection path and a fallback for older custom preparers.

## One composition path and explicit native readers

The factory runs after native Evidence/capability services exist and before Goal Next is wired.
Supply either `work_factory` or prebuilt `work`/`capability_execution`, never both. The names below
for policies, source readers, bindings, labels and authorizers are **host installation inputs**,
not defaults implemented by this snippet.

```python
def install_work(evidence, capabilities):
    admission = GroundedWorkAdmission(
        connect,
        policies=current_work_policies,
        resolve=resolve_current_company_context,
    )
    preparer = WorkPreparer(current_optional_recipes, grounded=admission)
    review = ReviewVerifier(evidence, installed_review_cases)
    dispatcher.register(review.source_binding(review_connection_id, review_case_labels))
    dispatcher.register(review.binding(review_connection_id, review_case_labels))
    work = WorkService(
        PostgresWorkStore(connect),
        WorkRunner(dispatcher, dedicated_work_model),
        authorize=preparer.authorize,
        prepare=preparer,
        labels=lambda p, r: admission.labels(p, r) if r.admission_id else recipe_labels(p, r),
    )
    execution = CapabilityExecutionService(
        connect,
        capabilities=capabilities,
        work=work,
        tools=dispatcher,
        authorize=authorize_binding_publication,
        read_demonstration=read_native_demonstration,
    )
    observer = ReviewEvidenceObserver(evidence, work)

    def authorize_input(principal, item):
        if item.key.startswith(("observation:", "history:observation:")):
            return observer.authorize_input(principal, item)
        if item.kind == "capability":
            return execution.authorize_input(principal, item)
        return authorize_installed_source_input(principal, item)

    def input_is_current(principal, item):
        if item.key.startswith(("observation:", "history:observation:")):
            return observer.input_is_current(principal, item)
        if item.kind == "capability":
            return execution.input_is_current(principal, item)
        return installed_source_input_is_current(principal, item)

    work.authorize_input = authorize_input
    work.input_is_current = input_is_current
    work.inputs = lambda p, r: (
        *execution.work_inputs(p, r),
        *initial_native_work_inputs(p, r),
    )
    events = WorkEventService(
        work,
        authorize_event=authorize_verified_provider_event,
        authorize_expectation=authorize_installed_expectation,
    )
    installed_work.update(observer=observer, events=events, review=review)
    return work, execution

app = compose_runtime(connect, semantic_model, work_factory=install_work)
```

The classes above are in `execution.grounding`, `execution.preparation`, `execution.events`,
`app.review_verification`, `app.review_observer` and `app.capability_execution`; existing work
store/runner/service and `compose_runtime` retain their current import paths. Register every tool
version once. Canonical capability publication and execution use the same native capability
store, work service and dispatcher. No separate ability store or executor is introduced.

The custom source-input authorizer must deny unknown input kinds/keys and re-read the exact
native original, version/digest, content and access label. Provider events supply native Evidence
inputs, never model-authored proof objects. A Goal input needs an exact authorized Goal/Next and
publication/version reader. Do not use a catch-all `True` to make an unsupported launch pass.

Publish capability step/tool bindings only after native capability and demonstration checks.
Retired/stale capabilities and withdrawn tools remain unavailable. Generated tools separately need
independent qualification, immutable artifact identity and trusted activation. The constrained
checker/Wasm path does not qualify arbitrary Python/shell or unrestricted provider wrappers.

## Persist the plan before execution

After a plan is accepted, the runner requires a step before accepting another plan. Explicit
steering or changed source inputs can require revision even before the first step. Historical
feedback is an audit trail; the current plan, revision flag and actual results determine what
remains to do. Replanning cannot replenish allowances.

When `request.maintenance` is present, `kind="complete"` records verified current readiness and
the runtime creates its own maintained wait. It does not terminate the mandate or prove future
success. Do not use a provider-response expectation merely as a maintenance timer.

New grounded work must first persist `WorkDecision(kind="plan", plan=WorkPlan(...))`. The plan has
a monotonic version, reason, at most 12 ordered steps, preceding-step dependencies, unknowns and
exactly the original completion keys. Invocation/wait decisions identify an existing `step_key`.
The runner rejects invocation, waiting and completion until a current plan exists. Planning uses
the same charged model allowance as execution and does not change admitted permissions or limits.

Steering, material observation changes, accepted provider responses and due follow-ups mark the
plan for revision. Prior plans remain in `WorkFrame.plan_history`; a revision cannot remove a
completion requirement. Existing saved receipts remain readable. Starting the runtime or creating
a worker does not plan or contact a model; only an explicit work tick/poll does.

Current-user controls delegate to `WorkService.control_intent`, preserving the original native
control command/version/wait on replay. Resume requires an explicit current instruction. Human
replies bind an active `human_decision` wait; they cannot satisfy an `external_event` wait.
Explicit work IDs in current commands work through the normal ProductConversation path. Shorthand
such as “stop it” requires its trusted `work_references` reader to resolve an authorized saved
receipt. The default browser composition does not install that reader; raw `message_context` or
source text cannot substitute for it, so unresolved shorthand asks for the exact work.

## Read and verify the actual review sources

[ReviewVerifier](../../src/fyralis/app/review_verification.py) installs a `ReviewCaseSources` map
with exact case/finding/repository/reviewer identities and distinct source item locations for
finding, executed test, packet and optional reviewer disposition. Host decoders produce the
corresponding `ReviewFindingFact`, `ReviewTestFact`, `ReviewPacketFact` and
`ReviewDispositionFact`. Test sources must be actual captured execution records; review sources
must retain the real reviewer's attribution. An arbitrary uploaded JSON assertion is insufficient.

- `alpen.review.source.read` v1 accepts an installed case ID and a role. It returns bounded
  typed `fact_json` and an exact source receipt, or `unknown` without a fact/receipt. Callers cannot
  choose arbitrary Evidence IDs or submit their own proof payload.
- `alpen.review.verify` v1 reads installed current heads and applies the supplied checklist,
  revision/repository identity, packet references and reviewer disposition checks. Completion
  requirements bind the fields appropriate to the instruction: readiness differs from acceptance.
  Both use `satisfied`/`unsatisfied`/`unknown`; adequacy remains `not_assessed`.
- Both bindings install `authorize_output` and `output_is_current`. Saved work reads reauthorize
  original receipt custody even after a newer head exists. Before model contact, after the model
  decision and again before an effect, work rechecks current inputs and non-invalidated result
  sources. Currentness failure blocks progress; it does not silently rewrite a receipt.

The verifier reports `basis="captured_source_heads"`. A current local head does not prove that
provider capture is complete or fresh. Changed execution/review facts require current reads and,
for maintained work, native observation/invalidation before replanning and repair.

## Exact Slack responses and finite follow-ups

Install [slack_work_bindings](../../src/fyralis/connectors/operations/slack_work.py) through the
same dispatcher and action journal. Discovery is bounded to installed native IDs. DM operations
are recipient-scoped; opening/posting are separate journaled effects. The adapter independently
verifies the actual conversation, authenticated actor and complete two-person membership.
`SlackDmRecord` retains recipient, verified conversation/members, native message ID and confirmed
message content. A discovered conversation does not enlarge a grant.

When work reaches an external wait, an installed host response adapter must:

1. Read the exact current frame and its confirmed originating write.
2. Construct a host-authorized `ExternalExpectation` with exact connection, conversation, thread,
   original native request, expected actors, wait key and expiry; call `events.register` with
   that frame's `expected_version`. DM conversation identity comes from the verified outgoing
   record, not model-supplied identity mapping.
3. Capture/authenticate the actual provider message and attachments, preserve native originals,
   and construct `ExternalEvent.inputs` through currently authorized Evidence readers.
4. Call `events.ingest`. The inbox deduplicates native event identity per tenant/connection and
   rejects changed native content. Receipt consumption, retained input custody and work wakeup
   commit atomically. A wrong-revision report remains data for correction, never completion.

Use `in_reply_to_id` only when the provider supplies that correlation. Slack thread replies
normally supply a thread root, not the exact child request they answer: pass `None` and require
one live expectation for the exact connection/conversation/thread/actor. Multiple live matches
remain ambiguous. Cancelled, expired and replaced waits cannot wake. Responses arriving during
queued/running follow-up work remain pending; `replay`/`retry_pending` recover them against a
later unique current wait without inventing a child reply identity. Saved source custody is
reauthorized on replay. Retrying receipt delivery is not resending a message.

Each new wait episode needs a fresh wait/expectation identity. A consumed or closed expectation
cannot be registered as a new current wait; its original-version registration remains replayable
for lost-response recovery. Do not answer an unchanged settled wait repeatedly in a host driver.

`follow_up_at=()` is the default. An installed policy may issue at most six unique, ordered,
timezone-aware future timestamps before expectation expiry. `wake_due(principal, limit=...)`
atomically settles each due ordinal once and wakes only an eligible external wait. It appends
due metadata, requests replanning and leaves the originating request unconsumed as source.
It neither sends a message nor manufactures a response. Later messages still use ordinary model
decisions, dispatcher checks and the original allowance; exhaustion stops before new contact.
Cancellation, expiry, revoked access, a human pause or unresolved action cannot be bypassed.
A send-only “ping” instruction does not acquire chasing authority from this feature.

## Explicit bounded observation and work

```python
observer, events = installed_work["observer"], installed_work["events"]

def before_poll(limit):
    for principal in current_installed_poll_principals(limit):
        events.retry_pending(principal, limit=limit)
        events.wake_due(principal, limit=limit)

worker = WorkWorker(
    app.work,
    principal=resolve_current_principal,
    before_poll=before_poll,
    observe=lambda p, work_id: observer.poll(p, work_id, installed_review_sources(p, work_id)),
)
# The authorized host invokes worker.run_once(limit=8) at its explicitly owned cadence.
```

The host owns the bounded principal population, cadence, lifetime and per-principal access-failure
handling; no subscription or scheduler is created here. `ReviewSource` installs exact finding and
native source locations plus a decoder. Observer polls read local native Evidence, with missing,
malformed or denied observations represented as unknown. They perform no provider fetches.
The existing capture consumer may invoke the observer when an installed source head changes.

Keep read authorization and currentness separate. Replaced observation inputs remain under
`history:observation:<digest>` and must retain their native authorizer. Historical inputs protect
saved derived results but cannot establish current readiness. Polling unchanged old Evidence does
not refresh its provider observation time. Maintain explicit population, source freshness,
repair limits, deadline and outage coverage. Uncertain writes use their original registered
reconciliation path, including stopped-work operator reconciliation; they are not blindly resent.

## Remaining installation and cleanup boundaries

The implemented components do not supply these installation facts automatically:

- Actual authorized company accounts, operation scopes, resources and destinations. Real APIs
  and company effects remain held; an integration suggestion is not an installed account.
- Current eligible Alpen case, repository/revision, checklist, preparer/reviewer and source
  locations. Historical Alpen records cannot appoint a current reviewer or grant a destination.
- A verified current capture path for Jira/Slack originals, attachments, CI executions, packet
  readback and real reviewer responses, including provider completeness/freshness and outages.
- Host policy builders/recheckers, source-input readers, event authenticity/custody checks and
  automatic expectation registration for each supported native wait. These callbacks must be
  installed for exact source/provider contracts; catalog presence does not implement them.
- Explicit worker/capture cadence, bounded principal resolution and authorized prior-receipt
  context for shorthand work controls. Construction starts none of these.
- Remaining provider families, matched activated host/client journey, independent repeated live
  behavior and actual process/CI adoption with measured improvement. Controlled mission proof
  does not close those gates.

End owned test registrations/processes and finite mandates after their gate. Preserve canonical,
failed/model/tool receipts and historical migrations. Retire owned proof databases using exact
OID/current-client/current-consumer checks. No compatibility flag, duplicate ability store or
second executor is needed by this installation path.
