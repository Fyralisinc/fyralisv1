# Explicit installation of the implemented company-work core

This is a host runbook for the implemented core, not a claim that the full tool inventory or a
company installation is complete. Current implementation/proof boundaries are in the
[connected-loop report](../reports/company-harness-connected-loop-20261023.md).

## Prerequisites

Apply the existing versioned migration manifest. Supply the host's current principal resolver,
native ToolAuthority connection/grant readers, operation-specific credentials/bindings, a dedicated
work-model lane and a current finite template source. No browser or model input can install these.
The connection list identifies availability; exact operation/resource grants confer authority.
Provider credentials must actually have the required scopes, separately from company grants.

Every new Ask template declares resource IDs, tool versions, deterministic completion checks,
finite model/tool limits and an absolute deadline. Route it to an exact installed case/provider
with host-owned `matches`; ambiguity leaves a proposal. Keep accepted template identity stable
across response recovery; do not silently increase allowances or reconstruct a new deadline when
retrying an accepted command. A template change can revoke continuation. Source text and an
inferred procedure never create a template or permission.

## One composition path

The factory runs after the native Evidence and capability services exist, before Goal Next is
wired. Supply either this factory or prebuilt `work`/`capability_execution`, never both. This avoids
constructing a second application just to obtain its capability store. Creating the runtime starts
no worker, scheduler, provider connection or model call.

```python
def install_work(evidence, capabilities):
    preparer = WorkPreparer(current_templates)
    work = WorkService(
        PostgresWorkStore(connect),
        WorkRunner(dispatcher, dedicated_work_model),
        authorize=preparer.authorize,
        prepare=preparer,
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
    work.inputs = execution.work_inputs
    work.authorize_input = lambda p, i: (
        observer.authorize_input(p, i)
        if i.key.startswith(("observation:", "history:observation:"))
        else execution.authorize_input(p, i)
    )
    work.input_is_current = lambda p, i: (
        observer.input_is_current(p, i)
        if i.key.startswith(("observation:", "history:observation:"))
        else True
    )
    installed_observers.append(observer)
    return work, execution

app = compose_runtime(connect, semantic_model, work_factory=install_work)
```

The referenced bindings/grant readers/model/templates/authorizers are explicit installation
inputs. They are not defaults supplied by this example. Canonical capability input already checks
its current version, definition and exact binding through its native reader. An additional native
Goal input must have its own exact authorized reader: validate current Goal/Next identity, version
and content. The example deliberately denies unsupported input kinds; do not replace that with a
catch-all `True` to make Goal launch pass. Goal launch, work and controls use this same service.

Publish exact step/tool bindings only after native capability and demonstration authorization.
Retired/stale capabilities or withdrawn tools stay unavailable. A generated tool separately needs
independent fixtures, immutable artifact identity and trusted activation; binding publication is
not that qualification gate.

## Explicit bounded observation and work

```python
observer = installed_observers[0]
worker = WorkWorker(
    app.work,
    principal=resolve_current_principal,
    observe=lambda p, work_id: observer.poll(p, work_id, installed_review_sources(p, work_id)),
)
worker.run_once(limit=8)
```

Host invocation owns cadence and lifetime. Each model/tool reservation is charged before contact.
Observations are native Evidence reads and start no remote calls. Source installations specify
exact native identities and a decoder; malformed/missing/denied observations are unknown. The
worker polls eligible queued/running/expired waits and observes before execution. An existing
source event consumer can call `observer.poll` when that exact installed head changes. No new
unattended scheduler or generic event subscription is installed by this code.

Keep read authorization and currentness distinct: `authorize_input` protects source custody;
`input_is_current` stops stale observations before model contact and again at dispatch. Historical
receipts remain readable when their source remains authorized. Resolve a currentness failure by
native observation, not by widening grants or altering a receipt. Never blindly retry an uncertain
write; use the original action's registered read reconciliation, including explicit operator
reconciliation after cancellation.

When a current observation is replaced, its native source input is retained under
`history:observation:<digest>`. That input protects the authorization of saved derived results; it
cannot establish current readiness. Both active and historical keys must reach the same native
read authorizer. Withdrawing an older supporting source must not become readable by replacing its
current observation. Native gate covers withdrawal/restoration after replacement and stop.

A poll of unchanged old Evidence does not establish current provider freshness. Until an actual
capture-completeness/freshness adapter is installed and qualified, stable evidence can age to
unknown/attention. Do not manufacture a new observed time to keep a condition green. Maintain
explicit population, repair limits, deadlines and source outage coverage in any activated mandate.

## Activation and cleanup boundary

Before real use, qualify the exact company resource/recipient, credential behavior, positive
correction and independent readback, matched host/client journey and stop/reconciliation path.
An available integration suggestion is not an installed account. Never infer a current reviewer
or destination permission from old Alpen records. Real messages require their actual authorized
purpose and destination.

End owned test registrations/processes and finite mandates after their gate. Preserve canonical,
failed/model/tool receipts and historical migrations. Retire owned proof databases using the
repository's exact OID/current-consumer rules. Do not close adoption/value requirements from a
proposed CI patch or controlled successful run. No compatibility flag or duplicate executor needs
retirement in this installation path.
