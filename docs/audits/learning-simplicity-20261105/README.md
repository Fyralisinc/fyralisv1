# Learning simplicity audit

As-is audit of `codex/fyralis-consolidated-20261030`, including its dirty source, dated 2026-11-05/06. This package proposes changes; it implements none. Frontend is excluded. No reviewer, model calls, database copy, native recovery, allowance change or runtime promotion was used for this audit.

**Finding:** Learning has substantial accidental complexity, especially in coordination and representation. The same research question is represented and coordinated by the worker, scientific loop, provider, MCP delivery layer and several journals. The model must also navigate delivery, reference eligibility, correction and submission mechanics. These are credible simplification targets. The evidence does **not** justify deleting authorization, provenance, partial-result recovery, fair maintenance or usage accounting.

The simplest credible target uses the existing worker and journals: claim useful work → issue one authorized question → research through a small interface → finalize an explicit outcome → checkpoint unfinished work → expose freshly authorized results to Goal/Ask. Physical invocation/usage settlement remains a separate obligation. This is a proposed consolidation of existing owners, not a proposal for another framework.

The most consequential structural cost is **too many coordinated, model-mediated steps around that core**. A tool step can cost both native work and another conversational gap. Therefore optimizing one database helper cannot be expected to remove the whole delay. The other growth mechanism is provenance over prior research inputs: later outputs can depend on earlier question/publication contexts, making authorization traverse a deeper graph. Under today's full-input authority contract those dependencies are real; reducing their creation requires changing the actual information flow, not simply ignoring them at replay.

## Read this package

1. [Purpose and smallest sufficient system](01-purpose-and-minimal-system.md): product outcome, invariants, formal model and before/after example.
2. [Components, interactions and ownership](02-components-and-interactions.md): current architecture, allowed data flow, stores, state machines and failure responsibility.
3. [Complexity removal register](03-removal-register.md): eighteen concrete findings, evidence strength, exact code boundaries, what to remove, what to retain and deletion gates.
4. [Micro-level change map](04-micro-map-and-gates.md): function/field/store/consumer mappings, existing regression anchors and a minimal implementation order.
5. [Coverage and evidence](05-coverage-and-evidence.md): exact scope, source custody, static limits, current versus frozen runtime, and reproducible audit checks.
6. [Module catalogue](modules/README.md): every one of the 727 selected functions, its declared inputs/outputs, reconstructed behavior, calls, SQL relation candidates, error sites and applicable findings; 157 selected classes and their 778 declared fields. Instance-state assignments are separately indexed. This is explanation and metadata, not a copy of source bodies.
7. [Declared contract connections](CONTRACTS.md): type-by-type links to input/return contracts and containing fields, kept distinct from actual runtime authority/wiring.

The package includes its compact [evidence index](evidence/README.md). The earlier backend reconstruction supplied source-matched semantic explanations for unchanged functions; current changes are identified explicitly. The audit does not pretend a static call-name match proves runtime reachability or that every shared file belongs exclusively to Learning.

The explanatory narrative, function accounts and metadata are included in this folder. Links to source files, older proof reports and prior dossiers are provenance pointers that resolve in the original checkout; their complete source bodies are deliberately not included. The accompanying ZIP contains only this audit folder, not the repository or company source data.

## Decisions this audit supports

| Decision | Conclusion |
| --- | --- |
| Remove repeated historical payload work from normal control | Yes; preserve exact failure history outside the normal control projection. Some source repair already exists but is unpromoted. |
| Reduce model-facing coordination duties | Yes; host deterministic bookkeeping, issue exact legal choices, retain semantic judgment and explicit evidence selection. |
| Consolidate execution and recovery ownership | Yes, after migrating the actual callers and preserving saved-history readers and replay guarantees. |
| Stop rebuilding the same dependency graph at every small read | Reuse immutable dependency structure and batch current checks; never reuse an old permission verdict across a material boundary. |
| Delete separate Evidence, observed State, learned explanations, capabilities and unknowns | No. They assert different things and have different authority. Reduce adapters/copies between them instead. |
| Delete transport/usage settlement because a question committed | No. A committed result does not establish usage or safe process exit. |
| Replace four useful questions with one by fiat | Not established. Four is a maximum, not a required quota; the semantic overlap of the sampled questions has not been proved. |
| Promise a latency percentage or bug-free rewrite | Unsupported. The proposed smaller protocol must prove complete operation and semantic value on matched data. |

## Current operational boundary

The original Alpen run remains **capacity-held at ACK2880**, grant033, eight physical invocations/seven reported/one unknown/zero in flight. Its native unfinished-boundary blocker remains. Later Alpen1255+ stays paused. Runtime27 is unchanged; source candidate28 remains unpromoted after its complete-operation speed gate failed. Historical failures, all99 ledger files, authorization/profile/snapshot and the seven old apps are preserved.

The outstanding integrated backlog10393 → fresh111 versions through10504 → Goal/Ask proof is not completed by this audit. No proposed simplification authorizes resumption, a retry, a new copy or spending.
