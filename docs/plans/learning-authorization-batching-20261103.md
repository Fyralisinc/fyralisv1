# Learning authorization batching — 2026-11-03

Requirement: reduce complete host work on retained Alpen data by batching the same original
source and State authorization requirements across recursive research dependencies. Preserve
current permission checks, input membership, receipt integrity, correction, publication and
recovery. Remain on the consolidated branch; no reviewer, later Alpen batch or scheduler change.

## Active ownership and affected paths

`PostgresScientificLearningLoop._authorize_learning_contexts` owns one complete fresh Learning
input check. Its callers include discovery reauthorization, observed/completed Learning input
verification for Ask/Goals, capability publication basis checks, question restoration, completed
pass replay and pending publication visibility. Nested capability dependencies re-enter that owner.
The operation may collect their source/State requirements together, but must finish every required
fresh check before exposing its authorized result. A failure must clear speculative success.

The following are active exact readers and must remain callable immediately outside that owner:

- `_authorize_learning_state_versions`: whole-pass checkpoint frontier validation, exact material
  authorization/binding, history reads and completed input verification.
- `_authorize_source_contexts`: Search anchor validation and the source-search context authorizer.
- `_authorize_source_searches_many`: source-page validation and source-context traversal with
  separate historical/current purpose.
- `PostgresCapabilityStore.authorization_boundary`: operation-local authorization/record reuse;
  nested failure invalidation and fresh publication/readback boundaries remain authoritative.

These readers are not legacy. The obsolete behavior being replaced is issuing their database
batches separately for every recursive research context within the same fresh operation.

## Replacement and cleanup lifecycle

| Category | Change |
| --- | --- |
| Added | Operation-local collection of the existing source/State checks, focused recursive-work and failure tests, retained-data full host measurements. |
| Modified | The complete Learning authorization owner and its routing of recursive requirements; native proof and preservation mappings affected by that code. |
| Superseded | Per-recursive-context source exposure and State batches inside that complete operation. |
| Removed now | The replaced sequential work path. Do not retain a legacy mode, runtime switch or dual implementation. |
| Preserved | Active direct readers above, full original and uncited input membership, principal/snapshot/purpose separation, distinct fresh publication/readback checks, historical receipts and frozen runtimes. |
| Contracts/schema/migrations/configuration | No canonical schema, migration, wire contract, model effort, deadline, request budget, queue policy or feature flag change. |
| Proof artifacts | Add versioned before/after receipts; preserve earlier failed, diagnostic and held-run evidence. |
| Documentation | Record the active owner here and in the active-path guide; mark the actual legacy entry points below at their definitions. |

No temporary compatibility path is required by batching. Any source cleanup beyond the named
replacement must follow the actual consumer and saved-recovery inventory.

## Legacy code retained for later deletion

Owner for these entries: **Learning/provider maintainers**. The current pilot worker invokes
`run_pass_with_tools`; these explicit legacy routes are never an automatic fallback for it.
Existing provider lifecycle classification is `scientific_hypothesis_and_legacy` /
`qualification_only` in `architecture/runtime_paths.json`.

| Retained code | Current consumers/reason | Exact deletion gate |
| --- | --- | --- |
| `run_frontier_once`, `run_next_seed` | Explicit standalone evaluation/assay routes, including `fyralis_evaluation/companyyear.py`, `scientific_learning_world_model.py`, retained-shadow/reference-repair/correction scripts and their regression fixtures. They reject adoption of a native whole-pass frontier/seed. | Migrate or explicitly retire every source/script/evaluation caller; map substantive assertions to current replacements; prove saved standalone discovery, correction and replay still work or are deliberately retired. Search all producers/consumers again and remove the corresponding provider qualification contracts together. |
| `run_seed_batch` | Compatibility wrapper over `run_next_seed`; called by the two evaluation modules above and `test_scientific_learning_seed_batch_runtime.py` / `test_companyyear_learning_seed_batch.py`. | Both evaluation callers and named assertions have current replacements or explicit retirement evidence; no remaining executable caller; preserve their historical receipts. |
| `run_next_seed_with_tools`, `_run_native_question` | Older single-seed native protocol and saved standalone publication/recovery. Current fixtures include native Learning runtime, standalone source/read contracts, pending recovery and publication review/host abort. `_prepare_native_question` is also shared with the current whole-pass path and is **not** part of this deletion set. | No retained standalone native journal or pending publication requires this route, and every affected correction/publication/recovery assertion has an identified whole-pass replacement or explicit retirement; qualify cold replay before removing the old provider method and contract. |
| `goal_wire.parse_assessed` | Existing historical Goal receipt decoder; already recorded under `historical_readers` in the lifecycle inventory. | Its existing inventory gate: no retained assessed receipt or explicit decoder consumer requires it, with successful current/historical cold replay before removal. |

Use the source marker `LEGACY_QUALIFICATION_ONLY` or `LEGACY_NATIVE_RECOVERY` at these definitions,
with this plan as the owner/consumer/removal-gate reference. Labels document real retained code;
they do not authorize deletion of historical migrations, failed bundles, receipts or frozen code.

## Proof and stopping rule

Start with a failing recursive batch-count regression. Prove unchanged successful results and
complete input coverage; principal/snapshot/historical purpose isolation; cited and uncited source
withdrawal, restoration and explicit correction; failed-boundary invalidation; successful native
publication and provider-forbidden cold replay. Run the preservation gate before the affected native
checks. Use the same retained data for complete host before/after measurements and report what was
actually timed, including rendering, schemas and handoff/save where executed. Internal helper or
read-only diagnostic timings alone are not complete publication or live-model latency proof.

Stop once these affected checks pass. Record unexecuted full-flow/live gates explicitly. Keep
held/unknown ledgers unchanged, do not retry ambiguous publication, and keep Alpen paused.
