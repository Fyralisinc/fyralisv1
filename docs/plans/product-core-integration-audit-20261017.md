# Product and core integration audit — 2026-10-17

## Status

Audit completed without runtime fixes. See the
[report](../reports/product-core-integration-audit-20261017.md) for twelve prioritized findings,
journey coverage, native/client reproductions, live read-only inventory and proposed repair order.
The remaining semantic, operational and production qualifications are explicit in that report.

## Requirement

Audit the whole current product against the rapidly changing core. Distinguish a missing core
capability, an unwired existing capability, a mismatched contract or meaning, incomplete saved
data, runtime publication drift, and a qualification gap. Trace user-visible promises to their
producers and back through durable reads; a populated synthetic screen is not backend proof.

## Scope and method

Inventory frontend interactions, hooks and API methods; product/browser transport and auth;
core services and composition; persistence and change/recovery paths; active real and synthetic
hosts. Cover Home/personal relevance and priorities, company catalog and goal detail, status and
Next, decisions, sources/Ask, changes/notifications, graph/scenarios/authority/delegation, goals
and human feedback, outcomes/capabilities, sessions, invalidation and operational maintenance.

Read current code and relevant decisions/incidents first. Use targeted, read-only active-runtime
inspection and provider-free contract probes to confirm concrete findings. Where controlled
mutation is necessary, use isolated existing test fixtures rather than the Alpen preview. Do not
run paid calls, resume paused work, alter allowances, send messages, or mutate company records.
Do not repair findings during the audit. Do not retest unrelated infrastructure for reassurance.

## Lifecycle

- Add an audit report and compact diagnostic receipts, including a coverage matrix, prioritized
  evidence, root boundaries, smallest proposed fixes and explicit unverified areas.
- Modify TODO for the user's shared-blocker/follow-through deferral; current/journey for the audit
  result. Update decisions/learnings only if the audit establishes a material choice or lesson.
- Preserve all frontend/backend runtime code, API contracts, schemas, migrations, configuration,
  source/preview databases, running hosts, model ledgers, human pauses, tests and historical proofs.
- No runtime replacement, deletion, compatibility layer, feature flag, worker or rollout is added.
  Existing product limitations remain open for separately scoped remediation.

## Closeout

For each material finding report the founder requirement, current producer/consumer/active wiring,
reproduced or inspected evidence, practical consequence and smallest fix. Clearly separate current
checkout, frozen deployed preview, authored simulator, provider-free tests, live semantic quality
and production operation. Report coverage limits instead of claiming exhaustive semantic proof.
