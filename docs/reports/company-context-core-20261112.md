# Complete context and current inquiry continuity

Date: 2026-11-12. Branch: `codex/multimodal-ingestion-20261111`; implementation base `490bc88a`.
Scope: the first implementation tranche, packets 0–2 of the
[company-understanding plan](../plans/company-understanding-reliability-20261112.md).
Provider-free mechanics pass. This is not a new live-model or production qualification.

## What changed

1. Learning can explicitly read a selected Slack conversation, including later replies, through
   the existing bounded reader. Default exact-message reads remain narrow. Both Learning MCP
   entry points expose the scope; the current CLI prompt explains when to use it (prompt v82).
2. The shared Alpen study requires explicit phase membership and a matching complete-context
   source check. It no longer imports only State support closures. Before a new continuation it
   captures and rechecks current native State, the same inquiry and bounded prior knowledge.
   Completed cold replay uses saved native commands without loading/restoring another packet.
3. A question stops being pending when the canonical inquiry settles or its remaining evidence
   need changes. The old question remains readable and can receive a late answer. A useful new
   question can use the outstanding slot; the earlier interruption still counts in daily limits.

The third change follows the canonical writer's exact condition; it adds no semantic inference to
inbox reads. Wording changes can supersede a condition, so this is not semantic duplicate detection
or proof that every replacement question is worthwhile.

## Requirement → affected paths → executed proof

| Requirement and reproduced failure | Affected native paths | Executed evidence |
| --- | --- | --- |
| Selected conversations must deliver later answers. Previously there was no conversation argument and exact roots returned one message. | Retrieval resolution, paging/cache identity, typed source pages, reauthorization, native Learning callbacks, CLI and both MCP registrations. | Synthetic reads reconstruct 14 messages in 6/6/2 pages; item stays one. Wrong-scope continuation is refused, then corrected successfully. Root/reply aliases share conversation identity. Private/unrelated/future records are excluded; revisions, current withdrawal/restoration and governed Slack deletion are checked. Both MCP entry points complete native settlement and model-disabled replay. |
| Complete qualification input must mean actual loaded originals; current continuation must reach the model. | Shared Alpen packet verification/import, current checkpoint, review and cold runner; dispatch source closure. | Incomplete/stale inputs fail before allowance construction. The shared native archive imports all 390 initial and four withheld originals with exact bodies/authors/locators/thread relation, traverses native intake, same-inquiry review, cited reading and fresh-process replay. The separate ordinary-source test rejects a stale checkpoint and proves updated State is delivered in the prepared Learning context. |
| Ordinary source updates must retire obsolete contact without closing a broader inquiry. The new regression initially left one obsolete question in the inbox. | Native identity/intake, canonical inquiry, human request list/card/control/issuance and current inbox projection. | An ordinary report changes State/account/next need, hides the obsolete question, rejects its stale snooze, and permits the useful new follow-up on the same open inquiry. An update retaining the need preserves its question. Original identity, late answer/idempotence, contact accounting, cited colleague answer and no-model replay pass. Existing focused correction, no-contact, decline, resolved-inquiry late-answer and access/recovery cases also pass. |

These are authored semantic fixtures using real native contracts, not autonomous judgments of
question usefulness. The shared archive exercise is explicitly **historical withholding**: its
initial historical seed is not a current-company baseline. Subsequent continuation uses its actual
current state. A current Alpen company-learning launch profile is not implemented here.

## Existing Alpen data

The retained failed-study database was probed with PostgreSQL-enforced read-only transactions and
provider process creation blocked. The new reader returns the exact archived membership/content
of the three motivating conversations: **4, 4 and 17 messages**, paged 4 / 4 / 6+6+5. Exact item
reads remain one. Reauthorization is exact. Eight relevant tables and the protected prior packet,
authority, model events, usage, budget and closure files are unchanged.
[Read-only receipt](artifacts/company-context-core-20261112/real-source-read.json).

The separate shared-runner native exercise used a fresh empty database, not a database copy.
It is retired after native receipts and fresh-process replay; the exact OID and absence were checked
without disconnecting clients. The earlier failed-study database remains in use for its unresolved
original proof/semantic comparison. No allowance, closed ledger, pause or original was changed.
[Shared native and retirement receipt](artifacts/company-context-core-20261112/shared-native.json).

## Verification and preservation

The focused retrieval/Learning/human lifecycle/provider selection checks pass. The newly extended
dual-MCP, governed deletion and current-source continuity cases pass after their final edits.
Contracts, architecture, `make consolidation-check` and scoped whitespace checks pass. Strict
typing passes for the changed contact services and source-page contract. Broader runtime typing
has one unchanged pre-existing MCP material-view error; a baseline shadow-file check reproduces
the same error. Ruff introduces no diagnostics; 38 pre-existing diagnostics remain in older modules.
Exact commands, source hashes and results are in the
[focused receipt](artifacts/company-context-core-20261112/focused-proof.json).

All consolidation behavior IDs, assertion/setup ASTs, incoming paths and test mappings remain.
Only reviewed input hashes and their review links advance; no assertions are deleted or weakened.
[Preservation review](artifacts/company-context-core-20261112/preservation-review.json).
This is not a fresh full dispatch proof: existing full native/audit proofs are stale after the
source change and must block new paid dispatch until refreshed. No live models were run.

## Lifecycle and remaining work

- Added: optional conversation scope on the existing page contract; one shared study-input helper;
  focused regressions. Modified: existing reader, Learning tools/prompt, contact projection and
  qualification wiring. No database schema, migration, queue, feature flag, configuration or UI change.
- Retired now: support-closure-only implicit input selection for new shared studies and dependence
  on a new archive/seed restore during completed cold replay. Deleted no historical records.
- Preserved: default item serialization/continuations, old saved requests, receipts, original
  answered-question identity, contact/recipient/access controls, spending owners and human pauses.
  The item scope is a permanent narrower operation, not a temporary compatibility path.
- Remaining: packets 3–7, particularly faithful uptake of delivered meaning, marginal question value,
  finite autonomous composition and customer operation. Fresh bounded model comparison must test
  those outcomes after full source-bound qualification and separate spending authority. Reading
  more context and hiding obsolete contact do not by themselves establish better model judgment.

Current/journey and the staged plan record this tranche; decisions/learnings record the reusable
scope and continuity choices. TODO is unchanged: no new postponement agreement or paused-work
resumption occurred.
