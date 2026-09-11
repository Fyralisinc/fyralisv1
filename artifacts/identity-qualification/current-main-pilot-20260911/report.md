# Current-main identity integration and fresh Rook pilot — 2026-09-11

## Outcome

Integrated the existing identity implementation and fixes onto local main d4bd8282 in the isolated branch codex/identity-current-main. All 433 focused provider-free tests pass. The fresh chronological eleven-record pilot completes with unchanged full replay and zero replay model calls. Semantic coverage improves on the named comparison cases, but does not pass a complete-coverage gate: S005 is incorrectly treated as no-change, and other omissions remain. No main merge, commit, push, 25-record expansion or production deployment was performed.

## Prompt provenance and default

The pilot used semantic-object-state-only-v74-related-updates, capability-calls-v55 and the compatible current-main runtime. The shared prompts.py bytes exactly match main (SHA256 3d6f7a4b30e98d2ffe69fdcf64fbe47e55a5b8113b37ca48c70eb540ec87da06). The provider additionally carries integrated identity/reference/fallback guidance; its exact hash, rendered prompts and runtime hashes are recorded. The runner checks main commit and prompt bytes before creating its database or making model calls. User preference to use the latest prompt by default was saved as an explicit memory update and recorded in decisions.md. Older prompts are reserved for explicitly scoped comparisons.

This is not a prompt-only randomized comparison: main's State selection, ownership, contracts and provider behavior also changed, and identity calls were fresh. Improvements cannot be causally assigned to one prompt sentence.

## Integration and lifecycle

Added the source-only identity adapter, discovery/context/service, provider identity transport, registry and source-support operations, seven missing identity migrations, tests, fixture and qualification artifacts. Kept main's current semantic prompt, contextual ownership, transitive State selection, source-author handling, State-discovery v2 and operation schema. Integrated typed source references alongside source authors, overlap-proven excerpt union, conservative discovery, company ownership orientation, closure uncertainty handling and operation-level repair routing. Main already contained the historical State/Object version fix.

Removed the obsolete belief-shaped semantic-repair fields and path. Did not import the donor's older State prompt, old owner-binding restrictions, old embedding implementation or duplicate State-discovery merge function. No temporary flags or dual runtime paths remain. The inventory lists affected runtime files, public snapshot and dependency wiring. Existing migrations and all prior databases, worktrees and failed receipts are preserved. No production configuration changed.

Integration checks caught and fixed: missing principal propagation into State discovery; cached and fresh source-derived identity visibility; no-op Evidence merges reordering bindings; company fallback closure requiring a referent link; reserved citation-marker Investigation repair needing the existing constrained path. Tests now distinguish source-local reference alternatives from resolved membership and use genuinely invalid citation markers for repair controls instead of assuming uncertainty itself is invalid.

Directory replay fix: directory registration now precedes native author binding; ordinary message authors still bind before model resolution. A provider-free test compares every Object table across replay, including command receipts and outbox. Live replay confirms this fixes the N001:author mutation observed in the previous run.

## Live execution

Fresh database named in attempt-1/receipt.json. Same first eleven public Rook source records, chronological order, company-only seed, native employee directory and parent/reply context. 11 identity calls, 14 semantic calls, approximately 24.46 minutes of model-call wall span. Eight records write State; N001 and S003 legitimately make no State change; S005 also returns no-change but fails semantic review. One repair on S002 for an unauthorized person attribution, no dropped operations, no transport failures. Two Search calls, on N002 and S005. Final registry: 41 Objects; final State: 20 active entries and 25 versions. Runtime hashes stayed unchanged throughout.

Replay all eleven ingestion and semantic commands: every objects/evidence/semantic_runs base-table hash unchanged, no identity or semantic calls. Raw before/after rows, hashes, exact requests/responses and database dump are preserved.

## Semantic comparison against prior v50 attempt 7

Now retained in active State:
- Anchor supplies replay/checkpoint recovery; Lens supplies reproducible capture and run manifest; Loom remains conditional on tail behavior and is not contractual.
- Open retention/deletion wording and permission to retain customer traces for debugging.
- Explicit REL-17 qualification: SDK iterator issue, not streaming-engine data loss.
- Alex's current console paused-state wiring and misleading freshness label.
- Architecture sponsorship, conditional July 24 planning rather than release authorization, and pending rollback acceptance.

Remaining or regressed gaps:
- S005 asks for actual policy rather than worker-TTL inference, disclaims Mei's backup ownership and says she can stop future replay-job selection. The model searches, then says the unresolved item/policy does not justify consequential State or an Investigation. None of those useful distinctions is retained. The company fallback is present in the final request; this is model interpretation/selection, not a missing fallback field or validator rejection. The previous v50 fresh run retained these distinctions.
- The standup's non-UTC timestamps and retain-offset requirement, and the adapter's compile status, are absent from final State.
- REL-17's explicit Alex Morgan assignment and In Progress status are omitted, despite better incident-scope coverage.
- Some independently changing facts are still fused; source meaning is occasionally awkwardly assigned (the freshness UI requirement is owned by the feed). Morgan remains unresolved in one scheduling entry even though a customer Object exists. These are unresolved quality observations, not reasons to alter identity to force a match.

The N002 Search returned two Evidence records and S005 returned five. Search activity is proven, but it did not rescue S005; no causal Search benefit or source-to-answer success is claimed. This pilot did not run Learning, embeddings or QA. Missing meaning remains in Evidence; later answer recovery was not tested. No numeric claim-level semantic score is claimed.

## Next bounded step

Keep the integrated latest-main baseline. Investigate S005's preserved request/response to distinguish why the model overlooked safe narrow claims from whether its identity/context projection made those claims unnecessarily difficult. Preserve both comparison runs. Do not claim complete semantic qualification or expand merely because every execution outcome completed.

## Verification

433 tests pass across identity, source ingestion, provider projections, registry/read visibility, retrieval, State discovery, contextual ownership, transitive dependencies, admission, repair/replay and migrations. Mypy passes all 145 source files; source/changed-test lint, architecture and public contract checks pass. This is bounded local and live-pilot proof, not production qualification. journey.md, decisions.md, learnings.md and todo.md updated with actual boundaries.
