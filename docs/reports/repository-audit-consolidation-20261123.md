# Repository audit, consolidation and cleanup — 2026-11-23

## Outcome and boundary

Phase one created `codex/fyralisv1-consolidated` from
`codex/pilot-consolidation-20261120` (`464ca446ab8d86f88a247702694b11889b3b1681`), attached every
original branch tip as ancestry, and integrated the dirty WhatsApp operator-repair/disconnect work.
No original branch, worktree, PR, issue, migration, receipt or dirty file was deleted, rewritten or
closed during phase one. After review, the owner approved cleanup, explicitly retired the inactive
hybrid-ER proposal and supplied the committed WhatsApp successor `9b25b1e6`. That tip is now a
literal canonical ancestor, its two previously absent operator-repair changes are active, and phase
two has reduced both local and remote branch inventories to the requested five branches.

The audit refreshed origin without pruning. Before the canonical branch was pushed, origin exposed
31 branch refs plus its symbolic HEAD, the repository had four local branches, two worktrees, no
stashes, five open PRs and one open issue. The task's stated 31 remote branches was exact; the new
canonical branch raises the phase-one remote count to 32 until cleanup.

## Recovery and local work custody

At the phase-one capture, the original checkout was on `codex/whatsapp-gateway-integration` at
`29dbc766` with its tracked and untracked files unchanged. The owner subsequently committed that
work as `9b25b1e6`; the checkout is now clean at that tip. Phase-one recovery material is outside
the repository at `~/.local/share/fyralis/consolidation-20261123-phase1/`:

| Artifact | SHA-256 |
| --- | --- |
| `all-local-heads-and-tags.bundle` | `747ff783e12c06169cb976a964e369029c677a58b606fe1eeb9f154dd31b5d29` |
| `whatsapp-working-tree.patch` | `63caf8697e57e5989915ecd45fa189a7b7dfa0e9ecff711480297dccc7cf7a98` |
| `whatsapp-untracked.tar.gz` | `651f70be1f93137e1b7b0a5e7b708edf984ba8d55a519ab759a23b2935ae851e` |
| `whatsapp-working-tree-latest.patch` | `f83f83c910b0f62cbfb75d39ecf7daf4cbb163b375839c72506447a96375dfd8` |
| `whatsapp-untracked-latest.tar.gz` | `98eec0387c7c2ff8b7898aa57baf89ecb5c93624239b97ac0efd93bbe5cba40a` |

Local backup refs under `refs/codex-backup/20261123/` preserve the four original local tips. The
active dirty work adds migration 056, a stop-first operator repair/bootstrap/resume/launch/deliver
flow, encrypted one-time QR custody, paired-account continuity, terminal disconnect classification,
bounded reconnects, mandatory PostgreSQL gateway tests and CI wiring.

The `latest` pair captures a concurrent runbook/record refinement observed during the audit. Source
code and the untracked file inventory did not change; the newer documentation was reconciled into
the canonical records, with proof counts corrected to the checks executed here.

Before phase-two deletion, all local and remote refs were copied under
`refs/codex-backup/20261123-phase2/` and bundled at
`~/.local/share/fyralis/consolidation-20261123-phase2/pre-cleanup-all-refs.bundle` (SHA-256
`8ff990364a2afab51033b9aa40ce1d2ded8f2be0a87637e4b55e7597efe7646d`). `git bundle verify`
reports complete history. The removed checkout and branches are recoverable from that bundle.

## Selection and integration decisions

The pilot branch is the selected tree because its checked-in input receipt explicitly reconciles
manufacturing Ask (`1160d2b8`), founder product (`ae228130`), Goal-to-Work (`48b73198`) and the
design-partner/WhatsApp delta from `eff06942` through `29dbc766`. Its installed-release report also
records branch-specific conflict/path dispositions and an executable preservation inventory.

Nine ancestry-maximal divergent tips were joined with `ours` merge commits. The tree hash remained
`1e203a606398ca7b41aecc58b6f05f6fed69df64` across those merges, so no older implementation silently
overwrote the selected runtime. This preserves the complete commit graph while avoiding accidental
dual MCP/native acquisition and pre/post-redesign identity architectures. Active equivalents and
known history-only holdings are called out below.

## Original branch inventory and coverage

`Ancestor` means the original tip is a literal ancestor of the canonical branch. `Active` means its
meaningful behavior is also present in the selected working tree. `History` means complete commits
are reachable but that old runtime/fixture is deliberately not active.

| Original branch | Tip | Purpose / unique contribution | Canonical coverage |
| --- | --- | --- | --- |
| `origin/archive/2026-09-05/origin-main` | `85b2c13b` | First published source snapshot | Ancestor through every later line; history |
| `origin/main` / local `main` | `e376cb59` | Localized atomic semantic repair baseline | Ancestor; evolved active runtime |
| `origin/codex/localized-atomic-repair` | `e376cb59` | Alias of current main tip | Same object as main; ancestor |
| `origin/codex/evidence-first-learning` | `d4bd8282` | Evidence-first Rook Learning | Ancestor of later selected lines; evolved active Learning |
| `origin/codex/cloud-consolidated-20261028` | `9b4d76b1` | Cloud development/runtime proof | Ancestor of pilot; active/evidence evolved |
| `origin/codex/company-harness-20261023` | `48b73198` | Founder/company harness and hosted-pilot preparation | Pilot input; active Goal-to-Work successor |
| `origin/codex/company-harness-mcp-integration` | `cc3508c0` | Harness plus bounded MCP integration | Ancestor of native/design line; active behavior evolved |
| `origin/codex/fyralis-consolidated-20261030` | `e7dc98d8` | Consolidated Learning and audit records | Direct ancestor of pilot; active |
| `origin/codex/multimodal-ingestion-20261111` | `1160d2b8` | Media learning and manufacturing Ask | Direct pilot input/ancestor; active |
| `origin/codex/native-ingestion-restoration-base-v1` | `9dbd7967` | Pinned native-restoration base | Ancestor of native integration and WhatsApp |
| `origin/codex/native-ingestion-lane-a` | `1593448d` | Lane A native sources | Ancestor; active native successors |
| `origin/codex/native-ingestion-lane-b` | `990c42ef` | Lane B native sources | Ancestor; active native successors |
| `origin/codex/native-ingestion-shared-cleanup` | `e1e68f76` | Retired shared MCP acquisition ownership | Ancestor; cleanup remains active |
| `origin/codex/native-ingestion-phase4` | `194f023a` | Phase-four native handoff | Ancestor; active native successors |
| `origin/codex/native-bounded-source-canonical` | `4a999d21` | Provider-free all-source qualification | Ancestor; active tests/contracts evolved |
| `origin/codex/native-ingestion-integration-v1` | `eff06942` | Merged native onboarding and activation | Pilot WhatsApp delta base; active |
| `origin/codex/source-onboarding-admin-v1` | `d9191cbf` | Native source onboarding/admin | Ancestor; active onboarding evolved |
| `origin/codex/design-partner-ingestion-v1` / local | `53897a1b` | Design-partner onboarding and Slack app automation | Exact ancestor of WhatsApp input; active in pilot |
| `origin/codex/whatsapp-gateway-integration` / local | `9b25b1e6` | Durable WhatsApp text/media Ask and committed Baileys lifecycle hardening | Pilot input through `29dbc766`; successor merged after review; active files exact or deliberately newer |
| local `codex/whatsapp-intelligent-qa-complete` | `f34068d5` | Unpushed alternate QA completion commit | Tree-equivalent to `12295fad`; merge parent and active successor |
| `origin/codex/native-ingestion-live-testing` | `d4933e02` | Six-source live qualification and four repairs | Merge parent; repairs/replay fences selected in pilot, old qualifiers history |
| `origin/codex/pilot-consolidation-20261120` | `464ca446` | Installed manufacturing/founder/Work/native release | Canonical base; active |
| `origin/codex/real-source-qualification-readiness` | `8d8da3b2` | Disabled MCP-source live qualification runners | Merge parent; history only, superseded by dedicated native connectors |
| `origin/codex/telegram-mcp-qualification-v1` | `e8420145` | Telegram source-MCP shadow/live qualifier | Merge parent; history only, superseded by managed TDLib/native path |
| `origin/feature/ingestion-via-mcp` | `bb59a681` | Slack/Notion/GitHub MCP acquisition integration | Merge parent; history only, retired by native ownership |
| `origin/feature/mcp-github-ingestion` | `8a3aff4b` | GitHub MCP ingestion | Ancestor of `ingestion-via-mcp`; history |
| `origin/feature/notion-mcp-ingestion` | `fbbb8953` | Notion MCP ingestion | Ancestor of `ingestion-via-mcp`; history |
| `origin/feature/slack-mcp-ingestion` | `e4472f61` | Slack MCP ingestion | Ancestor of `ingestion-via-mcp`; history |
| `origin/feature/codex-cli-mcp-native-search` | `abb264d4` | In-session search and configurable limits | Merge parent; active search implementation evolved, retired evaluation files history |
| `origin/feature/zero-seed-entity-resolution` | `74d2d40d` | Zero-seed ER foundation | Ancestor of hybrid ER; history |
| `origin/feature/consolidated-hybrid-er` | `b551fa82` | Separate production hybrid-ER subsystem/workbench | Merge parent; complete history preserved, **not active after identity redesign** |
| `origin/qualification/github-pr-overlay-20260918` | `d434db47` | Disposable retry/overlay qualification fixture | Merge parent; fixture history only; later GitHub code/live qualification supersedes it |

All original remote tips and all four original local tips pass `git merge-base --is-ancestor`
against the canonical branch. The hybrid-ER experiment remains history-only: the later identity
redesign selected a different source-reference-first system, and automatic identity resolution
remains explicitly unqualified. The owner reviewed this disposition and declared that proposal no
longer needed, authorizing closure of PR #2 and deletion of its branch without reactivating a second
identity authority.

## Pull requests and issue review

No collaboration item was mutated in phase one. Phase two closed every listed item after approval.

| Item | Evidence and completed action |
| --- | --- |
| PR #19 — native ingestion live testing | Closed as integrated/superseded; its four reproduced repairs, replay fences and live receipts remain preserved. |
| PR #12 — real-source qualification readiness | Closed as superseded by dedicated native connectors, without making a production claim. |
| PR #3 — GitHub PR overlay fixture | Closed as completed disposable qualification scaffolding; later GitHub evidence remains active/preserved. |
| PR #1 — Codex MCP-native search | Closed as superseded by the evolved active bounded-search implementation. |
| PR #2 — consolidated hybrid ER | Closed by explicit owner direction as no longer needed; complete history remains in canonical ancestry and the recovery bundle. |
| Issue #21 — live webhook qualification | Closed as resolved qualification scaffolding; checked-in receipts and reports remain evidence. |

## Verification

| Requirement | Executed proof | Result / boundary |
| --- | --- | --- |
| Every original ref is retained | `git merge-base --is-ancestor` for every original local/remote tip | 31/31 remote and 4/4 local covered |
| History merges do not regress selected tree | Tree hash before/after nine custody merges | Identical `1e203a60…` |
| Consolidation guarantees and active wiring | `make consolidation-check` | Pass; 109 named guarantees plus 35 provider, 44 MCP and 42 composition entries checked |
| Public contracts | `make contracts` | Pass; no snapshot drift |
| Migration inventory/hash lock | `tests/deployment/test_migration_bundle.py` and fresh disposable migration | 277-file source/hash lock and reproducible wheel-byte test pass |
| WhatsApp Python persistence | Two PostgreSQL gateway tests plus migration test | 3 passed against configured PostgreSQL |
| WhatsApp TypeScript/build/PostgreSQL | Fresh disposable database, migration, `npm test` | 31 passed, zero skipped |
| Committed WhatsApp successor | Changed-path object comparison, focused operator-repair test and ancestry check | All existing runtime paths exact except two newly applied files; focused test 4/4 passed; `9b25b1e6` is an ancestor |
| Phase-two branch cleanup | Fresh remote/local inventories after deletion | Exactly the five requested branches locally and remotely; 27 obsolete remote branches and one obsolete local branch/worktree retired |
| Collaboration cleanup | Fresh GitHub open PR/issue queries | Zero open PRs and zero open issues after closing five PRs and issue #21 |
| Diff hygiene | `git diff --check` | Pass |

The deployment migration file produced four passing tests and one unrelated installed-wheel startup
failure: the wheel's declared runtime dependencies omit `websockets`, so the `fyralis version`
entrypoint fails before migration inspection. The exact migration-byte and reproducible-wheel test
passes. This pre-existing packaging dependency gap is not repaired by a branch-consolidation task
and remains an explicit verification gap.

No live provider, model, WhatsApp re-pair, external source, production database or deployment was
used. The checks prove provider-free component/integration behavior and commit/tree custody; they do
not establish live-model quality, production reliability or that the history-only hybrid-ER feature
is active.

## Phase-two cleanup completion

The owner approved cleanup and explicitly resolved the hybrid-ER hold. After a fresh fetch, every
deletion candidate was verified as an ancestor of `codex/fyralisv1-consolidated`, then captured in
the verified phase-two bundle. Twenty-seven obsolete remote branches were deleted. The clean
`codex/whatsapp-intelligent-qa-complete` worktree was removed and its local branch deleted. PRs #1,
#2, #3, #12 and #19 and issue #21 were closed with custody/supersession notes.

The repository now retains exactly `main`, `codex/pilot-consolidation-20261120`,
`codex/whatsapp-gateway-integration`, `codex/design-partner-ingestion-v1` and
`codex/fyralisv1-consolidated` both locally and remotely. No migration, receipt, historical commit
or active runtime path was deleted. The former branches remain recoverable from canonical ancestry,
phase-two backup refs and the verified bundle.
