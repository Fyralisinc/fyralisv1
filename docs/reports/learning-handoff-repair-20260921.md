# Learning retrieval and handoff repair — 2026-09-21

Authorized scope: fix the preceding retrieval trace and four controlled handoff findings.
This changes current local runtime; no deployment, operational migration, batch-size change,
or paused-Alpen restart. Historical tests and failed runs are preserved.

## Implemented

- Complete meaningful lexical query terms replace the eight-longest-word selection. Short names
  and acronyms survive. Rarity among eligible candidates ranks name-like terms; lowercase queries
  fall back to all terms. This is a casing heuristic, not semantic entity recognition.
- Fusion prefers broad content rank (lexical or vector) before structural breadth. Several Object
  pathways no longer displace a strong text match merely because they repeat the same candidate.
- Learning carries issued source anchors across Search rounds, checking snapshot equality and
  reauthorizing prior contexts. Its actual `search_question` handoff has a regression test.
- Explicit `Read/Open/Fetch/Show <locator-or-issue-key>` resolves an authorized exact record;
  missing targets fail rather than silently returning unrelated sources. Ordinary discovery
  questions still use retrieval. No external URI fetching or permission bypass is introduced.
- Generic “observed later” no longer assigns an event date to a hard evidence-time constraint.
  Explicit source-time language still works.
- Slack replies expose their existing thread-parent locator. Search expands one authorized root
  immediately after a delivered reply within the same budgets; unavailable, private or future
  roots are not included. Parent expansion is not recursive.

Versions: Learning v34, unchanged prompt42, compiler `deterministic-query-v4`, fusion
`integer-rrf-v5`. Migration073 advances only the Learning allowlist. The public contract snapshot
includes the optional parent reference and source-parent retrieval reason. No new table, worker,
configuration flag or dual runtime path.

## Executable core

`artifacts/learning-handoff-repair-20260921/core-gate.json` replays the three original frozen
questions at their original budgets over the unchanged 574-source corpus. The decisive root
`slack://alpen-export/C08Q9PYC86S/1787610157.187289` is delivered in rounds two and three.
Round one's smaller output still omits it; its reply retains the exact parent reference.
The short `Fluid Koshi` query recovers it at eight results / 8,000 characters.
Exact locator, issued-handle follow-up, parent read and paired event-date checks pass.
No model calls or original database writes are involved in this gate.

Keeping query words alone did not pass: structural ranking still buried the record. Restoring
content ranking recovered the short query, but the original questions required thread-root
continuity too. The intermediate pre-parent output is retained under `pre-parent-core/`.
This is why the acceptance criterion is delivered evidence under original budgets, not a
passing token-preservation unit test.

178 focused tests pass: 154 Retrieval/scientific-Learning checks (`final-tests.xml`) and
24 provider material/transport/core checks (`provider-tests.xml`), including
cross-tenant/private/future exact-read exclusion, private/future parent exclusion, vector-only
content priority, Learning source handoff, raw-source versus observed-State authority, and replay.
Ruff, mypy for 13 affected modules, architecture, public contracts and diff checks pass.
Initial regression development failures are retained separately; final tests contain zero failures.

## Live qualification

Frozen isolated run:
`/Users/rachinkalakheti/fyralis-company-trial-alpen/learning-handoff-repair-20260921-01`.
Cloned the original credit-link baseline into `fyralis_learning_handoff_repair_20260921_01`;
574 original sources and 33 observed State versions, no new intake. Full source/migration hashes
are frozen and match the checkout. Same broad borrowing-to-card question, same prompt42,
model `gpt-5.6-sol:medium`, 12-call maximum including normal repairs, 4M input-token ceiling,
three Search rounds. This is a pinned-question qualification, not autonomous question discovery.

Completed in four calls / three Searches, 294,991 reported input tokens. The decisive original
message was delivered in **all three live rounds**. The second model response explicitly corrected
the prior applicability uncertainty: the original Slack record names Koshi as affected by Fluid's
withdrawal. The final assessment retains that source-only distinction and connects the changed
borrowing prerequisite to KOSHI-112's required smart-debt card funding. The saved inquiry ranks
that mechanism alongside unfinished Rain funding, endpoint configuration and SDK continuity.
It does not assert a proven current failure or a completed replacement.

The existing inquiry `inv_f9aefc70bb6469c468de9fe1d7d360b5` advanced, with the final explanation
saved exactly as `working_state`, the decisive root in its persisted Evidence basis, and concrete
compatibility/funding/operation tests in `next_needed`. No new synthesized State was published;
all 33 observed versions are byte-equivalent in the before/after export. Seed and frontier replay
used zero calls. Input hashes and all 355 frozen runtime/migration files verify against disk and
the current checkout. See `artifacts/learning-handoff-repair-20260921/live-verification.json`.

**Bounded verdict:** retrieval, use of the previously missed connection, and inquiry persistence
pass. All Searches remain truncated. This does not establish that the changed dependency is still
blocking the current product, demonstrate the entire demo-to-mainnet causal chain, prove causal
failure, or establish autonomous discovery/founder surprise. No answer-specific prompt hint or
quality-based retry was used.

## Lifecycle and limits

Removed now: longest-eight selection/constants; empty anchors on subsequent source Search;
lexical fallback for explicit exact reads; generic observed/arrived/received time-role triggers;
missing Slack parent projection; structural-breadth-first fusion.
Preserved: access/tenant/snapshot checks, overall budgets, State publication rules, historical
migrations, receipts and failures. No temporary compatibility branch or cleanup deferral.
Current/journey/decision/lesson records and the lifecycle plan are updated. TODO is unchanged:
this work introduces no agreed postponement.

The casing/rarity and fusion changes are qualified on this corpus plus focused regressions;
no cross-corpus ranking-quality or production-scale performance claim is made. Source retrieval
can support a provisional explanation without turning raw Evidence into an observed-State quote.
Founder surprise and fully autonomous hidden-pattern discovery require their own evidence.
