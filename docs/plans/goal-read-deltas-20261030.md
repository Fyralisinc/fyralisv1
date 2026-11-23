# Ordinary Goal changes and explicit restore — 2026-10-30

Latest status: reinstated after the user clarified the request was the next Learning cycle. The rollback below was an interim misunderstanding; preserve its history. The tested changes/restore API is current again.

Status: reverted at the user's request. Restore the prior default-delta/refresh=true contract;
preserve this plan and its failed live qualification as history. See the
[rollback proof](../reports/goal-read-deltas-revert-20261030.md). The text below records the earlier
implementation scope, not the current API.

Authorized implementation: ordinary Goal reads use existing deltas; preserve explicit full restore;
prove native correction, publication and cold replay. No paid/model/company calls, Alpen resume,
original data, old frozen runtime, budget or pause change. The earlier two-conversation design is
deferred; do not implement handoff, additional contacts or changed resource limits.

Requirement: an ordinary read must not resend unchanged context/catalog/schema/guidance, while a
lost receiver can recover the complete bounded current view and source-read progress. Relevant
changed material and phase schemas must still arrive. Fresh authority, native citation/read/version
checks, correction and atomic Goal writers remain the owners of admission and recovery.

Evidence: ordinary reads already use ReconciliationDelta. The saved Alpen pass chose the ambiguous
refresh=true full-restore flag six times. Replace that flag with view=changes|restore, default
changes, and explicit restore-only guidance. This improves the contract, not a promise that every
model will choose correctly or the complete workflow will fit2M tokens.

Affected producers/consumers: codex_search_mcp registration/schema and argument dispatch;
codex_cli shared Goal-tool callbacks, packet generation/instructions; both existing Goal-only and
combined Learning provider roots consume that one implementation. Native SDK/direct-tool test
actors using the old flag must migrate deliberately. Current scripts using {} remain unchanged.
Search/submit continue returning deltas, including changed Gap/Next schema and fresh read checks.

Lifecycle: modify the two provider files, active explicit-restore actors and focused tests; add
native default/schema/restore assertions and fresh-process replay coverage. Retire current
refresh spelling rather than keep a second live contract. Preserve historical traces, bundles and
frozen runtimes; do not rewrite saved counterfactual scripts. Review any changed consolidation
witnesses and map the retained assertions before updating fingerprints. No new cache, dependency
registry, service, reviewer, schema/migration, config/budget, frontend, background job or canonical
data change. New fixtures are empty synthetic test databases, not Alpen copies, owned and retired
by existing exact-OID/client-checked teardown; record their final absence.

Fail-fast gate: schema defaults to changes, invalid view fails without advancing delivery; unchanged
reads omit deltas/schema/guidance; Search changes reconstruct the fresh authorized view; explicit
restore after erased receiver reconstructs the same view and retains read progress. Existing body,
identity/revision/permission mutation cases must retain their rejection and successful reread.
Then actual MCP native citation/schema correction → Gap/Next publication → fresh-process replay
with no provider and write-rejecting SQL boundary, exact result and canonical fingerprints.

Run make consolidation-check before affected native tests. Execute only changed view, continuity,
packet-fit and native Goal-flow tests. Record requirement → affected paths → executed proof → gaps.
No paid test or token-reduction claim follows. Complete-operation2M affordability and live model's
unnecessary-restore frequency remain unproven.
