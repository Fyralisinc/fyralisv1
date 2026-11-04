# Search Object scope repair — 2026-09-07

User authorized repairing scope. Natural-language Object matches identify relevant Objects, but do
not prove complete question scope. Treat exact unambiguous names as soft anchors; retain explicit
issued Object handles and caller-provided hard_object_handles as hard constraints. Reuse the existing
precision-to-recall program lattice. No abbreviation heuristics, registry edits or embeddings.

Lifecycle: modify query compilation and tests; retire automatic name-to-hard-scope promotion.
Advance compiler identity v2 to v3 in compiler and RetrievalSnapshot defaults; regenerate public API
snapshot. Historical payloads/migrations/artifacts remain readable, but old compiler snapshots may
not execute a fresh Search under the new compiler. Existing version rejection supplies this boundary;
no dual runtime or migration. No changes to prompts, ACL enforcement, fusion, budgets or configuration.
Inspect query/program/store/runtime callers and test trusted filters, ambiguous names, full/elided
comparisons, frozen snapshots and access restrictions. Add a retained-snapshot read-only diagnostic
outside original bundles, explicitly marking new compiler identity rather than claiming old replay.
No live model calls or corpus rerun. Record scope correctness separately from ranking/completeness.
