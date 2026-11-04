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

Define and prove sparse Goal relationships and Routes with one shared Goal example before adding
persistence. Gap remains a versioned natural-language question/answer synthesis; it has no fixed
structured-condition schema. Attention, notifications, and command interpretation remain product
work after that core gate. Route scenarios and bounded delegation are implemented below.

### Goal graph core gate — complete

The first executable graph gate is intentionally pure: active `required_for` and `contributes_to`
relationships form one sparse DAG; an active Route contributes its requirement edges; closed
relationships and alternative/rejected/superseded Routes do not alter current structure. A Route is
planning context only and cannot establish company State, capability, completion, or evidence.

### Durable graph store — complete

Migration 052 adds immutable versions for relations and Routes, plus a principal-scoped idempotency
journal. The store checks every named Goal through the existing access-scoped Goal reader, pages
large Route requirement lists at its established 32-Goal bound, returns only graph endpoints the
reader can see, and revalidates the complete active DAG inside the write transaction. It does not
repurpose `goal_child_origins`, mutate Goal State, call a model, create a worker, or derive Gap
meaning yet.

Focused PostgreSQL proof covers clean/replay migration application, current graph reads, exact
idempotent replay, optimistic-version conflict, and cycle rejection at the persistence boundary.
The store retains old graph versions as audit history; a historical graph reader and product command
transport are the next explicitly authorized slice.

### Product graph commands — complete

The product host now accepts authenticated `PUT /goals/{goal}/relations/{relation}` and
`PUT /goals/{goal}/routes/{route}` commands. The path must match the complete declared record;
the host derives the principal from its bearer credential and accepts neither owner scope nor
authorization from JSON. Focus includes the access-filtered current graph. Product read authority
and graph-edit authority remain separate server-owned scopes.

The provider-free host proof declares two Goals through the existing external Goal command, writes
their dependency through the new command, and reads it back through Focus. This does not introduce
structured Gap fields: the approved Gap design keeps its versioned question/answer synthesis as
the canonical current understanding.

### Review queue — complete

`GET /company/review-queue` is a bounded, authorization-filtered projection of active Goals whose
current Gap is unassessed, stale, or unavailable. It is deliberately a mechanical review queue, not
the future Attention engine: it does not rank importance, guess who must act, derive priority from
job titles, create notifications, or call a model. It gives the UX an immediately usable, truthful
work surface while semantic attention and authority-backed Waiting-on-You remain later work.

### Company projection — complete

`GET /company/projection` returns the Goal index and review queue together from one bounded,
frozen index read. This is the initial product-semantic read for a company overview; it does not
rename the review queue to Attention or conceal that semantic prioritization and notifications
remain unimplemented. Explicit authority, Decisions, Waiting-on-You, Route scenarios, and bounded
delegation are implemented below.

### Authority core — complete

Migration 053 adds immutable, versioned authority bindings. A binding names a canonical Person,
one bounded set of Goals, one product action scope, a validity interval, a revocation state, and
visible Evidence that supports the authority. It is never inferred from a title. Focused PostgreSQL
proof rejects missing Goal/Evidence/Person references and proves idempotent replay. Waiting-on-You,
delegation, notification recipients, and decision commits may consume this authority, but none is
created merely by storing a binding.

### External authority command — complete

The product host now accepts authenticated `PUT /goals/{goal}/authority/{binding}` declarations.
The path Goal must appear in the binding and the path binding identifier must exactly match it. The
server derives the principal from the bearer credential and requires separately configured authority
edit scope for every named Goal; the request cannot grant itself permission. The store then verifies
the target Goals, supporting Evidence, and canonical Person subject through the existing
access-scoped stores before writing a versioned, idempotent record. This adds no inferred authority,
no Waiting-on-You item, notification, decision, or delegation behavior.

### Decision and Waiting-on-You core gate — complete

An open Decision now names a bounded Goal set, explicit choice options, its blocking reason,
supporting Evidence, and the exact authority binding and scope required from one Person. A derived
Waiting-on-You item exists only while that Decision is open and its referenced binding is active,
matches its decision/approval/delegation scope, and covers every named Goal. Closing, revoking,
expiring, or mismatching any one of those inputs removes the item; titles, job roles, risks, and
notifications cannot create it. The core deliberately has no persistence or command yet: a later
commit must atomically store the selected option and resolve the derived item with any separately
authorized State or Goal/Route changes. It must not introduce a generic task queue or pretend a
status edit is a business decision.

### Durable Decision store — complete

Migration 054 adds immutable Decision versions and a principal-scoped idempotency journal. The store
checks every referenced Goal and supporting Evidence through the existing access-scoped readers,
then enforces optimistic versioning and exact replay. It stores no State, Route, Gap, Attention, or
notification effect, and it does not expose a command until the application can select and recheck
the named active authority binding before writing or committing a Decision.

### Product Decision and Waiting-on-You flow — complete

The product host now accepts `PUT /goals/{goal}/decisions/{decision}`, returns the configured
actor's current queue from `GET /waiting-on-you`, and commits one declared option through
`POST /decisions/{decision}/commit`. Creation requires every related Goal to be active, visible,
and covered by the host's separate Decision scope. The named authority binding must be the current
visible version, active at the operation time, scope-compatible, and broad enough for every related
Goal. The request cannot supply its actor or permissions.

Authority writes and Decision writes/commits share a short tenant transaction lock. A commit stores
the chosen option, trusted actor, and timestamp as a new immutable Decision version; because the
Waiting-on-You queue is derived from current open versions, the decision record and queue removal
become visible atomically. Revocation or expiry also removes the item without rewriting the
Decision, and exact commit retries return the original committed version. This phase does not mutate
State, Route, Gap, Attention, or notifications: the current Decision options contain descriptions,
not authorized mutation programs, so applying business changes would invent execution semantics.

### Route Scenario lifecycle — complete

Migration 055 adds immutable Scenario versions and principal-scoped command receipts. A Scenario is
one explicit, bounded set of proposed Route replacements with the exact live Route version each
proposal was based on. Draft creation and comparison never mutate the current graph. Comparison
returns the current and proposed Routes plus the current authorized Goal Gaps affected by them, so
the product can show an alternative and its known consequences without creating a second company
truth store or claiming simulated company State.

Only the creating actor may edit, accept, or reject a Scenario. Acceptance takes the same tenant
graph transaction lock as ordinary Route writes, rechecks every expected Route version, validates
the complete resulting graph, publishes all proposed Route versions, and records the accepted
Scenario version in one transaction. A stale base rejects the whole command. Exact retries return
the original receipt. Rejection records history and changes no Route. Accepted Route rows retain the
Scenario identifier that produced them. Existing Route history, failed receipts, and direct Route
commands remain supported; no compatibility writer, worker, model call, State mutation, or Gap
refresh is introduced.

### Bounded Delegation lifecycle — complete

Migration 056 adds immutable Delegation versions and principal-scoped command receipts. An
Authority binding opts into delegation with `delegable=true`; existing bindings remain
non-delegable by default. Its named Person may propose a child Delegation with the same scope, a
subset of the parent's Goals and a validity interval contained by the parent. The named delegate
must explicitly accept it. The delegator may revoke a proposed or accepted Delegation, including
after the parent becomes inactive, so stale records can always be closed.

An accepted Delegation participates in the existing Waiting-on-You and Decision commit paths only
while both it and its exact parent Authority are current, active and delegable. It never survives
parent revocation, expiry, replacement with `delegable=false`, or narrowed Goal coverage. A delegated
commit atomically rechecks both records and stores the trusted delegate plus the Delegation id on
the immutable Decision version. Delegations cannot name another Delegation as a parent, so this
first contract cannot recursively broaden authority. It grants no Route, State, Goal, Gap,
notification, or generic execution permission outside the matching Decision scope.

Provider-free product proof covers draft isolation, comparison, stale-base rejection, atomic Route
publication, rejection, command replay, owner-only edits, broader-scope rejection, wrong-actor
acceptance, delegated Waiting-on-You, delegated commit attribution, parent revocation/restoration,
child revocation, access-policy denial, and zero model requests. Migrations 055 and 056 are additive;
no prior schema, receipt, authority, Decision, or graph version is retired.
