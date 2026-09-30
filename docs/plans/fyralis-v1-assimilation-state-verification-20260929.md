# Assimilation state and transition verification

## Batch-107 corrected finding — 2026-09-29

The first diagnosis used manifest position instead of the source card's
Evidence ID. The actual S3 source has one exact occurrence in P2; the model
selected P1. The minimal runtime correction is to let the locator use that
unique occurrence across the same issued delivered source when the selected
passage or ordinal fails. Add a positive wrong-passage case and retain negative
tests for repeated, absent and hidden-range mentions. Remove the prompt,
target-packet and absent-surface edit additions built from the mistaken
diagnosis. Preserve their commits and V25–V27 failed bundles and databases.
No persistence, migration, configuration, schema or compatibility path changes.
Replay V24's saved first proposal provider-free in an isolated clone, require
exact 14/14 publication, then continue frozen batches 108–114 with the usual
one-call stop rule.

## Batch-105 live finding — 2026-09-29

The first V22 call surfaced one existing State entry after identity resolution.
The host correctly stopped publication and selected four State and three Goal
rows for review. The review prompt nevertheless included the entire prior
proposal. Modify only the provider's review-packet construction to send those
selected rows, the new context and their cited Evidence; retain the complete
proposal internally for patching and final admission. Add a regression that
excludes unrelated rows from review input. No persistence, migration, model
policy, repair output contract or compatibility path changes. Preserve V22 and
all prior receipts. Resume from an isolated database clone after focused tests
and merge. A later semantic review call is legitimate; mechanical acceptance
is not an authorized substitute.

2026-09-29. User requests a systematic mechanical gate that prevents avoidable
Alpen stops. The live run and its monitor remain paused. The verification
boundary is the active native shared assimilation flow and its real consumers:
Evidence/identity, State, Goals, Investigation lookup, validator, transaction,
durable checkpoint, replay and provider adapter. Open-ended language and future
provider behavior cannot be exhaustively enumerated; finite contract states,
boundary values and fault transitions can be checked without provider calls.

## State inventory and expected behavior

| Family | States to exercise | Required behavior |
| --- | --- | --- |
| Input | empty, unique, duplicate, reordered, changed membership | Valid frozen membership runs once; invalid or changed membership rejects before inference |
| Identity | exact match, ambiguity, creation, unresolved, issued/unissued references, cross-source references | Host resolves only mechanically established references; ambiguity stays explicit; rejection identifies editable rows |
| Context | empty/present, below/at/above budget, late direct/indirect State, new Goals, repeated lookup | Delivered authority is retained; new semantic context gets localized review; preview and final admission agree |
| Catalogs | 0/1/19/20/21/49/50/51+, scoped match/no match, expiry, restricted support | All pages and completeness agree across catalog, lookup and admission; no credit for hidden or unread candidates |
| Proposal | valid, invalid identity/State/Goal/inquiry, multiple errors, no change | Invalid work publishes nothing and keeps exact diagnostics; valid work publishes atomically |
| Repair | local edits, no edit, invalid edit, full-repair request, exhausted allowance | Unselected decisions remain unchanged; full validator runs; semantic edits require model judgment |
| Checkpoint | no draft, candidate, rejected, final, incompatible selectors/config | Resume only compatible frozen work; saved candidate is reused without inference |
| Publication | failure before/after identity, State, Goal, receipt, acknowledgement | Roll back the complete transaction; retry/replay cannot duplicate effects or falsely publish routes |
| Ownership/access | active/expired/replaced lease, source revocation, restricted context | Reauthorize current access and fence writes; no stale owner publication |
| Provider/runtime | unavailable, timeout, schema error, frozen artifact mismatch | Preserve diagnostics and pending work; provider-free verification cannot invoke a provider |

## Executable work and lifecycle

- Add a repeatable pytest gate over the active contracts, real PostgreSQL
  cross-boundary scenarios, systematic boundary values and recovery faults.
- Add a provider-free checkpoint replay command with explicit fresh clone,
  immutable input receipts, and exact publication/duplicate-replay checks.
- Modify only runtime defects demonstrated by these checks, starting with the
  20/50 Investigation review mismatch. Update affected producers/consumers.
- Retire misleading tests that bypass the dependency behavior under test.
- Preserve all failed bundles/databases/receipts and current semantic rules.
- No new product schema, migration, background process, configuration flag,
  model, prompt expansion or compatibility path is planned.
- No cleanup is deferred. Record a new scope decision before introducing any
  additional runtime behavior.

## Gates and claim limits

1. Inventory existing executable coverage and gaps before adding tests.
2. Exercise real catalog/lookup/admission composition at threshold crossings,
   and publication/recovery transitions with injected failures.
3. Replay saved proposals from preserved historical failures on isolated
   clones with every model entry point forbidden. Record known semantic
   review requirements separately from mechanical failures.
4. Run the relevant existing suite, static checks, then remaining current
   tests to detect wider regression. Record results and exact code commit.
5. Merge proven corrections to local main. Keep the Alpen worker paused.

Passing means the enumerated mechanical states and saved cases met explicit
invariants. It does not prove autonomous semantic quality or guarantee zero
future failures. No model answer quality review is part of this gate.

## Findings and expanded lifecycle (2026-09-29)

The broad baseline exposed committed integration gaps outside the narrow native
repair tests. The gate therefore also repairs current CLI/test call sites for
the retired SharedIdentitySessions constructor argument, restores the already
implemented question-state helper missing from the committed package, updates
document routing to use migration 009's partial uniqueness predicate, and removes
obsolete exploratory keyword arguments from Learning provider calls. These are
existing contracts, not new product behavior. No migration or configuration
change is needed. Public package exports replace cross-component private imports.
The existing architecture checker gains a static check for missing local modules,
including lazy imports. Previously untracked PostgreSQL ownership/recovery tests
are brought into the committed gate. Tests that asserted retired prompt fields
are updated to exercise the current contract; underlying safety checks remain.

Local review is bounded by the exact set of affected saved rows rather than an
unrelated limit of eight. Schema and host use that same set, with duplicate and
unselected edits rejected. A Goal ADD reviewed against newly visible same-owner
Goals may remain an ADD or revise a revealed Goal. The model retains this semantic
choice; sibling preservation and full admission still apply.

A saved-checkpoint replay utility creates its own unique local database clone,
forbids all inference entry points, records exact route publication and duplicate
replay, and verifies the source checkpoint is unchanged. It preserves every clone
and report, including failed verification attempts. This is qualification tooling,
not a new production recovery mode. No live worker or automation is resumed.

The broader type check found two more partial integrations: the standalone
Learning adapter referenced Search fields absent from its one-round contract,
and the shared batch runner exposed an unused `rebased` mode whose required
workspace module was never committed. Restore the Learning adapter's existing
single-round contract and remove the incomplete alternative mode and its sole
provider entry point. No current caller, script, test or frozen native run selects
that mode. Native saved-batch contract strings remain unchanged. Historical Git
and receipts preserve the experiment; no alternate recovery interpretation is
introduced. The EvidenceOutbox protocol is brought into agreement with its
already implemented release operation. Type checking joins the provider-free gate.

The actual multi-question Learning MCP test exposed another incomplete wire:
`finish_learning_explanation` requires an `explain` callback and request fields
that do not exist in the committed Learning core. Retire that unusable tool,
its prerequisite, prompt references and whitelist entry; provide the existing
submission schema directly. Type the preparation callback with the actual
`NativeLearningQuestion` contract so static checking covers it. Preserve the
current scientific admission, Search allowance, question receipts and original
explanation experiment in Git and the separate dirty checkout. No new persistence
or alternative Learning semantics is introduced to patch this integration gap.

The same Learning contract audit retires unsupported `rationale` and
`source_reads` arguments from both native Learning tools and their prompts.
The committed host accepts a tuple of questions and one Search round. The
adapter callbacks now carry that exact type; the actual MCP test checks its
advertised input fields and completes both question submissions. This restores
the existing core; it does not claim source-search or explanation persistence.

Exact Object lookup already loaded candidate State in the host but omitted the
model-facing delta. Add the existing context refresh to that MCP return and
state the merge instruction in its tool description. Repeated lookup sends no
duplicate State. A real MCP regression proves both update and no-change decisions
see prior State before identity publication and complete in one scripted call.

Test lifecycle: migration counts now match the 119 preserved SQL files; historical
upgrade tests retain an empty historical schema instead of using the current
schema template. Existing tests are reconciled with the already implemented
v75 compact envelope, signal catalog v11, content-first fusion v5, broad Evidence
support and unbounded State statements. Retired lexical/source-type heuristics
are not reinstated. Tests of saved historic repair scopes inject the historic
diagnostic explicitly while current authority and publication tests use the real
validator. No live answer interpretation is performed.
