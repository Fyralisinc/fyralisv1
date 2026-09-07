# Transitive dependency reconsideration — 2026-09-07

Observed new lifecycle failure: Juniper Launch moves twice. Safety Review updates, while Evidence
Freeze and Archive Export retain their original current deadlines. Frozen model requests2/3 expose
both stale entries as visible_support_only. Embeddings found them. Runtime load_referenced_active
is called once with direct_state_ids, so only first-hop relationships become affected_existing.

Smallest repair: iterate the existing access-checked referenced-entry loader over newly reached
owner IDs until no new owners are reached. Keep roots direct, discovered existing entries affected,
and terminate cycles with visited owners. Existing source-grounded relationships select candidates,
not proven causal edges: the model must still choose KEEP/REVISE/SUPPORT/CLOSE based on Evidence.
No embedding similarity score grants write authority. No indirect ADD. Normal trigger/basis,
snapshot, access, quote and atomic admission remain unchanged.

Lifecycle inventory: modify runtime candidate expansion and focused tests; add a preserved failure
analysis and checkpoint-only live repair assay if needed. No prompts, State contracts, migration,
schema, config flags, graph store, reviewer or queue. Supersede the single-hop runtime call; preserve
the existing loader API and all historical receipts. No temporary compatibility path or deferral.

Prove multi-hop reachability, cycle termination, disconnected preservation, access filtering and
original source-based write authority. Use the frozen initial and change dumps from the failing
three-hop case in fresh clones. Resume new unprocessed changes from the initial checkpoint rather
than rebuilding initial State. Do not edit the failed run's database/receipts or change gold.
Also inspect every intermediate checkpoint in the remaining five cases; compare saved State and
answers separately. Test current source with actual embeddings; report exact physical call counts.

Regression investigation also found relevance routing omitted reached entries without embedding
hits. Affected_existing and referenced_close_only entries must be hard-required detailed context.
This modifies runtime routing inputs, not the routing algorithm or its authority contract. Cycle
coverage includes a later-discovered second entry on an already visited owner; merge these entries
while expanding each owner's outgoing candidate search only once. The prior single-hop call and
soft relevance treatment of affected entries are both superseded.

Checkpoint runner accepts exactly one case and a saved initial dump, restores into a fresh database,
and skips only its initial stage. Provider-free checkpoint preflight uses exact retained original
embedding vectors; a missing vector fails rather than fabricating one. Live still uses the actual
embedding transport. This adds no production resume abstraction or configuration.

The first checkpoint live rerun exposed independent one-hop enforcement in admission. Preserve that
failed two-call/two-embedding abstention. Extend revision/closure admission to re-derive the grounded
path from the original frozen issued observed entries. Exclude the target owner's self-reference
from indirect authorization; retain mandatory current-trigger citation and original exact basis
validation at admission and persistence. No new permission field or trusted model claim. A test
injects a downstream affected target without the intervening entry; admission must reject the
whole write. This adds admission.py to the modification inventory. SUPPORT retains its original
corroboration semantics; no indirect support weakening is required by the observed failure.
