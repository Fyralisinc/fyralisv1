# Full-system interaction audit — 2026-10-25

The human corrects the earlier incident-led scope: inspect the whole system and its supported
interactions, including components without a recent failure. The stopped Alpen runs, company APIs,
original data, frozen runtimes, allowances and pauses remain unchanged. No model call or run
continuation is authorized by this audit.

## Audit unit and coverage

Start with current source/composition, not the latest trace. Inventory all runtime packages,
public contracts, model dispatch entries, callable tools, workers, application/CLI/HTTP roots,
frontend API methods, migrations and current/saved codecs. Enumerate actual component edges and
supported alternatives; do not pretend every mathematical pair of components is a callable edge.
Record dynamic/unresolved bindings rather than silently omitting them.

For every actual interaction record:

- The product requirement, producer and exact payload; version/default/absence semantics; the
  consumer and its accepted operation/result variants; authority and data dependencies.
- Issuance, transport, decoding, compilation, admission, canonical effect, publication/readback,
  invalidation and durable recovery where applicable.
- Normal success, no change, partial/pending/blocked result, error/correction and terminal state;
  stale and concurrently changed inputs, revocation, replay and interruption at durable seams.
- Resource/cadence/lease/pause ownership and whether a downstream consumer can lawfully continue
  every legitimate producer disposition. Absence, unavailable, denied and unknown are distinct.
- Actual current wiring and intentional historical alternatives, plus inspected, executed,
  disproved and unverified evidence. Method presence, an import edge and a passing rejection are
  not workflow completion or semantic proof.

Inspect closed loops as well as adjacent edges: capture → assimilation → retrieval → Learning;
Goal → assessment → Next → decision/acceptance → observation → separate intake → reassessment;
capability → Request → gap → right person → answer → learning → capability revision → reassessment;
Request → Work → authorized action → receipt/outcome → improvement; source replacement/deletion or
access revocation → invalidation of every dependent current/saved product read.

## Work allocation

| Area | Audit responsibility |
| --- | --- |
| Evidence, normalized ingestion, native identity, State base, memory, Retrieval and foundational access | Root; include shared semantic compiler/writer/read interactions and connector handoffs |
| Every provider protocol, tool schema/SDK, compact/current/legacy codec, normalization, staged mutation and correction/recovery alternative | Protocol reviewer |
| Goals, inquiries, human answers, Learning, capabilities, Requests, Work/execution, authority/decision/outcome business loops | Domain reviewer |
| Composition roots, CLI/API/frontend contracts, workers/cadence, persistence/migrations, pause/budget/lease/cancel/replay, cross-domain authorization | Operations reviewer |

Root merges coverage against a complete source inventory. Shared files can have several boundary
owners; do not infer coverage merely because another reviewer listed the file. Recent failures
seed regression cases but do not define the inventory or acceptance criteria. Prior architecture,
cross-layer, system-soundness and product audits are comparison evidence, not current qualification.

## Execution and lifecycle

Add an audit-only source/edge/transition ledger, focused pure-code counterexamples and evidence
receipts, then a requirement → paths → proof → gaps report. Modify current/journey/learning records
only for material findings. No product source, schema, migration, connector configuration, frontend
implementation, scheduler or compatibility behavior is planned to change in this investigation.
No existing source/receipt/history is superseded, retired or deleted. Do not edit memories.

Begin with source inspection and no-provider pure probes. Where a concrete boundary needs native
execution, name its purpose and smallest gate first; use existing fixture machinery, never the
paused original or unfinished qualification as a mutating test target. No full Alpen copy or
provider dispatch is part of this plan. No broad suite for test-count confidence. A proposed fix
must separately identify all affected producers/consumers and cleanup before implementation.

This audit can account for every represented component, supported contract variant and named
transition. It must not claim enumeration of every natural-language input, arbitrary future
schedule or production outcome. Keep those limits explicit without using them to omit current
system paths or leave known incompatibilities unnamed.
