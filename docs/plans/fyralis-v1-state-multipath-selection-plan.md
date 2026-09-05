# Per-signal multi-path State selection

Status: implemented on `codex/recorded-run-demo`; focused provider-free qualification complete.
Shared prompt v47 / State-only v50; response protocols unchanged. No live qualification.

## Authorized scope

Implement the user's multi-path retrieval/rank-agreement proposal on the isolated demo branch.
No live calls, scale run, demo restart, embeddings, global State index or heavy suite. Reuse the
already-authorized frozen State candidates and current PostgreSQL loaders. This gate improves
selection from that candidate set, not discovery of arbitrary unrelated State across the tenant.

## Executable core

- Treat each trigger Evidence item as a separate retrieval need, using its own text and bound
  Objects. Do not manufacture overlap by pooling the entire batch's words and Objects.
- Independently rank exact owner, explicit non-owner relationship, and question/answer lexical
  matches. Strip resolved Object names/aliases before text matching so identity alone cannot
  manufacture a lexical vote. Question/answer matches are one lexical family, not two votes.
- Protect entries whose support contains the previous Evidence being corrected. Keep existing
  synthesized governing inputs mandatory because admission requires their complete lineage;
  remove the blanket mandatory treatment of all indirectly affected observed entries.
- Extract the existing distinct-pathway breadth plus reciprocal-rank score into one shared pure
  function. Evidence/Proposition fusion must remain numerically identical. State remains outside
  CandidateDomain and general Evidence/Search authority; do not masquerade State as Evidence.
- Fuse within each signal, then round-robin/deduplicate across signals. Select up to the existing
  24-entry working-set allowance and 12,000 characters of dimension/answer text. This is a local
  optional-State text budget, not the full rendered prompt limit. Exact correction/governing
  inputs survive even if they exceed the nominal budget; stop adding optional entries then, and
  retain the existing fail-closed full-prompt guard (200,000 in the assimilation runner).
- A single pathway remains eligible; no mandatory intersection or invented semantic guarantee.
  Entries matching no pathway are not used to fill spare slots. Omitted entries do not become an
  unbounded catalog: they are absent from model context and preserved in the full frozen snapshot.
- Require review only of selected observed entries. Trusted finalization must reject guessed
  hidden entry handles. Keep the complete snapshot for atomic effects, unchanged-entry retention,
  duplicate-question checks and replay; never apply deltas to a truncated stored State.
- Question-mode retrieval, exact support/authority rules, Learning orchestration and optional
  historical reconciliation adapter stay intact. Catalog parsing remains supported for explicit
  callers/historical contracts, but this active selector no longer produces catalog entries.

## Replacement and lifecycle inventory

- Modify: State router/internal result types, runtime need construction and issued-entry check;
  extract shared score without changing existing Evidence fusion outputs. Update generic prompt
  guidance/version to describe partial selected State, default config/public snapshot and focused
  tests. No native-source-specific instruction or benchmark label enters runtime policy.
- Retire: combined-batch lexicographic ranking, deterministic unrelated fill, automatic detailed
  status for all related entries, and rendering every losing candidate in the catalog.
- Preserve: loader/access SQL, 200,000-character runner change, removal of the aggregate read cap,
  per-Object write caps, complete frozen State journal, response schema/protocol, migrations,
  persistence, old receipts/databases/assays and other worktrees. No new public State domain,
  table, index, service, model, CLI flag or temporary compatibility mechanism.
- Documentation: supersede DEC-20260901-247's presentation-only selection and the corresponding
  plan section by dated amendments; record the measured selection gate separately from model
  quality. The frozen material-claim v2 assay remains pinned to its old prompt and is not silently
  refrozen or claimed qualified by this change.

## Focused proof

Prove cross-path agreement, one lexical-family vote, identity-only double-vote suppression,
per-signal isolation, exact correction protection, stable ordering, shared-entry deduplication,
single-path recall, count/text packing and no-match omission. Reuse integration fixtures to prove
selected-only prompt/review, hidden-handle rejection, preservation of omitted siblings and
duplicate-question checks, cross-owner mutations, access, repair, replay and unchanged question
behavior. Run focused fusion/selector/provider/contract/runtime checks and targeted lint/types.
No semantic precision or paraphrase-generalization claim follows from scripted tests. No broad
suite: the user explicitly requested proportional validation and no heavy tests.

## Closeout

The router now emits per-entry, per-signal pathway/rank decisions and selected/omitted membership.
These decisions are inspectable internal results, not a new persisted receipt schema. The runtime
continues journaling the full frozen snapshot and exact selected model request for replay.
The shared score extraction leaves Evidence/Proposition fusion arithmetic unchanged.

Eighty-three focused checks pass in 17.32 seconds, plus three narrow compatibility checks for
the optional reconciliation adapter and synthesized-State writer. Ruff and strict source mypy
pass; the public snapshot differs only in five copies of the default prompt version. The guarded
mutation integration proves a selected revision preserves omitted siblings byte-for-byte, a
guessed hidden CLOSE is rejected, a normalized duplicate of an omitted question is rejected, and
a valid repair/replay performs no extra writes/calls. A wider-view fixture selects two of thirty
synthetic candidates (one match plus one mandatory governing input) without emitting a catalog;
that is a fixture result, not a measured live precision improvement.

Initial test scaffolding was corrected to use the State-only prompt/protocol pair, to distinguish
the replay marker from the original outcome, and to assert the specific rejection in the
attempt journal rather than the terminal `semantic_repair_exhausted` wrapper. Runtime authority
was not weakened to satisfy those checks. No old run/assay receipt was rewritten.

Limits: no embeddings or global State discovery; all candidates are still loaded through existing
Object/reference readers before selection. Single-path matches remain eligible, lexical matching
can miss paraphrases, and rank agreement is not proof of semantic relevance. Protected correction/
governing inputs may exceed the nominal working-set budget; the full prompt guard remains the
fail-closed boundary. Names/metadata, triggers, instructions and bounded historical context still
have their own prompt cost. Independent precision/recall review and any live run remain separate
qualification gates. No new temporary runtime path or deferred implementation cleanup remains.
