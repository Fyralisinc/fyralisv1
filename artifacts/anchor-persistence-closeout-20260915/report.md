# Anchor captured-correction persistence and merge readiness — 2026-09-15

## Result

PASS for the mechanical persistence gate. The captured model correction completed through native
MCP review, canonical parsing, compilation, normal runtime admission and PostgreSQL storage on a
fresh clone. Exactly one State-entry revision and one Object-state effect were created. Repeating
the same run made no provider call and changed no database table.

No fresh model or embedding calls occurred. This does not qualify autonomous semantic judgment,
Search-dependent recovery, identity resolution, the other known Rook stale answers, or a new full run.

## Persisted change and preservation

Database: `fyralis_anchor_persist_44e42fa5a2`.
Entry: `olste_b7ad730749fa8e319bd7e0a3958ec78d`, Anchor's role/acceptance answer for Harbor.
Entry version11 →12; Object State version13 →14. New version:
`olstev_8ae95887258c31131236cb191c4cb3f2`.

The new answer is byte-identical to the accepted proposal captured in the previous diagnostic run.
Its final sentence now records that the separate Harbor rollback dependency passed on August5,
while Anchor acceptance alone did not authorize customer-feed enablement. Earlier qualifications
remain, including30/30, zero observed duplicate rows, single-region scope, the July27 injector-setup
failure and the uncertainty around serialized epoch/publish decisions.

All prior State-entry versions and Object-state effects are byte-for-byte preserved. Every other
active entry on Anchor is unchanged; no other Object received a new effect. The question identity,
predecessor link and grounded Object links are preserved. The public authorized store reader exposes
all31 earlier establishing sources plus the2 newly cited sources, for33 in total.

The complete-run database, source recovery database and failed diagnostic database were fingerprinted
before and after and remain unchanged. The same-run replay returns the same successful State receipt,
invokes no runner, and leaves every table in the clone unchanged.

## Recorded-proposal method

The clone was copied from `fyralis_rook_recovery_7d231a6e3e`, preserving the old run ID and clock only
inside this new database so the request and rendered prompt/schema exactly match the frozen diagnostic
input. Current runtime bytes match the previously tested candidate byte-for-byte. This explicit
reproduction uses candidate native promptv80; local main77c95458 still has native promptv78.

A scripted provider runner uses real local MCP and the exact captured public tool arguments:
reject the original malformed Object handle, stage the model's already-corrected submission, then
apply its previously accepted amendments. Only host-issued draft digests are rebased. No proposal
text, evidence selection, expected answer or new semantic decision is supplied to a model. There
is no external provider subprocess. One scripted runner invocation exercises the initial runtime;
a forbidden runner verifies that successful replay makes none. Semantic journal call count1 reflects
that scripted adapter interaction and is not a paid/model-call count.

## Harness correction, preserved as evidence

The first script successfully persisted the correction, then failed its own assertion that older
sources must be copied into the new row's `basis_evidence_ids`. That assumption was incorrect.
The existing contract stores new direct basis on each version and follows explicit `extend`
predecessors for inherited support. The separate support-edge table is for corroboration-only
operations, which this proposal did not request.

The original script, console, failure and result receipts are preserved unchanged. `verify_v2.py`
uses the production public `load_version` reader to inspect the full support closure and then checks
replay. `verification-v2.json` records the successful corrected verification; it does not rewrite
the original failed assertion or alter the saved State. No product runtime fix was required here.

## Integration checks and test adaptation

The broader app/reconciliation/routing/prompt/delivery run initially reported181passed and2failed.
Both failures were scripted no-change paths in `test_shared_state_readiness.py` that skipped the
newly introduced source-check review. The script already staged/settled changed answers, but only
when `changed` was true. It now reviews either path once existing State is visible, asserts the
no-change packet contains a source check with zero proposals, and provides a scoped unchanged-date
acknowledgment. Original identity readiness, no-extra-State and replay assertions remain intact.
All4 parameterized readiness cases pass afterward; the other181 already passed. No runtime weakening
or review regrouping was introduced, and this is not reported as a single clean183-case execution.

The prior390-provider-test receipt applies to the exact same runtime bytes; source equality is
recorded in `prior-provider-test-applicability.json`. Scoped Ruff passes, mypy passes for9 source
files, public contracts pass, and git diff whitespace checks pass. This is targeted integration
qualification, not a repository-wide full suite or a fresh live-model run.

## Merge-readiness assessment

No remaining mechanical blocker was found for integration of the scoped branch changes:

- Native reconciliation dispatch carries required lineage review rather than choosing the old path.
- Perspective policy and source-driven no-change review remain in the existing continuous conversation.
- Already-authorized current grounded Object links survive context projection and compact delivery;
  one focused cross-owner candidate can enter the bounded shortlist after exact-ticket matches.
- Optional diagnostic receipts retain public submitted review arguments without model-visible changes.
- Retained response Object handles are validated before draft creation, preserving final validation.

Compatibility stays explicit: absent grounded-link fields remain readable and omitted when empty.
Catalog membership remains required; the change does not grant new identity or write authority.
Public contract snapshot changes are intentional. No schema or migration changes are introduced.
Code paths checked include State projection, reconciliation request/renderer, ordinary and shared
State-review adapters, normalization, source-review construction, final parsing and the application
composition/persistence/replay path. The affected app scripted consumer is now aligned.

The branch is mechanically ready for a scoped commit and integration, with the semantic no-change
failure clearly documented. This is not a claim that stale-State recovery is solved. User explicitly
deferred smaller review packets and consolidation of duplicate source/entry checks; those remain
unchanged. There is no need to rerun238 records for this mechanical gate. No commit, merge or push
was performed in this turn.

A later commit must include the intended source changes, public snapshot and currently untracked
focused tests/reports; unrelated experiment directories must not be swept in with `git add .`.

## Lifecycle closeout and artifacts

Added this isolated replay/evaluation bundle and updated one scripted app test plus journey/learnings.
No runtime code was changed this turn. No paths, migrations, databases or receipts were deleted;
no new compatibility path or feature flag was added. The stale scripted no-change bypass assumption
was removed. Review regrouping remains explicitly deferred in todo.md. No new architectural decision
or deferral was made, so decisions.md and todo.md need no additional edits in this turn.

Primary proof: `verification-v2.json`, `verified-entry-v2.json`, `outcome.json`, `replay-v2.json`,
`tool-results.jsonl` and complete before/after/replay fingerprints. Initial failed assertion:
`failure.json`, `result.json`, `console.txt`. Test receipts: `integration-tests.txt`,
`readiness-tests-corrected.txt`, `lint.txt`, `types.txt`, `contracts.txt`.
