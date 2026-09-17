# Product foundation: Goal Index and Focus

Authorized: begin the backend work needed for the full product UX, starting with the smallest
user-visible slice that reuses the declared Goal and Gap runtime.

## Current scope

Add `fyralis.product` after `fyralis.app` in the enforced dependency order. The product package owns
read projections and product transport. It depends only on public contracts and cannot be imported
by the company-model core. The first projection surface is an authenticated Goal Index and Goal Focus:

- `GET /goals` returns a bounded, frozen page of Goals in a server-configured owner scope.
- `GET /goals/{id}/focus` returns one current Goal, its authorized current Gap, and its Goal history.
- `POST /goals` remains the existing external declared-Goal command; product reads do not create,
  revise, assess, or otherwise invoke a model.

`ProductGoalApiHttpApp` is an outer transport that delegates legacy Goal routes to the existing
`GoalApiHttpApp`. This preserves the core host's dependency boundary. It reuses exactly the same
bearer authentication and trusted `GoalHostPolicy`; a new explicit product owner scope grants
product reading. The runtime must separately supply the policy as its Gap read authorizer. Gap
refresh authority remains independent.

## Lifecycle accounting

Add the product package, product projection contracts, product transport, a distinct Gap read
authorizer, and a server-owned product Goal owner scope. Modify core composition only to wire the
separate read authorizer and modify the architecture dependency list to make the product boundary
enforceable. No Goal, Evidence, Object, State, Gap, outcome, or Learning meaning changes.

There is no migration, new background worker, cache, feature flag, dual writer, separate company
truth store, model invocation, or configuration default change. Existing Goal HTTP routes, Gap
refresh behavior, manual Goal creation, histories, migrations, failed receipts, and operational
batch-20/five-batch Learning settings are preserved. Nothing is retired in this phase.

Focused provider-free proof covers declaration through the new product host, index, Focus,
history, explicit server scope denial, core-host compatibility, lint, typing, and architecture
boundaries. This is not a multiuser, live-model, production-host, or company-database qualification.

## Cleanup gate

The legacy Goal host remains an explicitly supported operator transport. Retire it only after a
production product host has equivalent authenticated command, Gap, Next, outcome, and worker
operations, and focused compatibility tests show no remaining active consumer. Preserve its
historical receipts and migrations permanently.

## Next authorized slice

Define and prove structured Gap conditions, sparse Goal relationships, and Routes with one shared
Goal example before adding persistence. These are core semantic extensions; Attention, notifications,
scenarios, delegation, and command interpretation remain product work after that core gate.
