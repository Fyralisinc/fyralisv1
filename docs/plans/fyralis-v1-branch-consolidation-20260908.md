# Local branch consolidation — 2026-09-08

## Selected main

Local main fast-forwarded from `0cf25683` to `cb017922`, retaining all prior main commits.
This is the revised knowledge-preservation runtime (prompts 61/62, protocols 27/43), with
State embeddings, frozen identity exposure and accumulated dependency/repair fixes. Its `src`,
migrations and architecture are byte-identical to the baseline at `a9c2a323` used in the latest
paired checklist comparison. No experimental source-coverage checklist is activated.

Selection is relative to the completed experiments, not a production or complete-coherence
qualification. The paired comparison favors this baseline; it does not establish exhaustive
assertion preservation. See [paired results](../reports/coverage-paired-stories-results-20260908.md)
and [January diagnosis](../reports/january-cutoff-root-cause-20260908.md). These reports were copied
unchanged from the retained experiment; their original branch/path descriptions are historical.

## Retained active experiments

| Branch | Purpose | Worktree |
| --- | --- | --- |
| `codex/identity-demo-wip-20260908` | Exact checkpoint `31b984bb` of uncommitted identity, context, embedding and company-demo work formerly on main; integration and qualification remain separate | `/Users/rachinkalakheti/Documents/ChatGPT/fyralis-identity-demo` |
| `codex/coverage-paired-stories` | Latest checklist comparison, rejected candidate, evaluation harnesses and receipts at `a9c2a323` | `/Users/rachinkalakheti/Documents/ChatGPT/fyralis-knowledge-preservation` |
| `codex/fix-codex-prompt-cache` | Separate bounded cache experiment, no promotion at `570c09e5` | `/Users/rachinkalakheti/Documents/ChatGPT/fyralis-codex-prompt-cache` |

The company-demo task was idle at inventory. Its source now lives in the identity worktree;
its existing generated evidence remains at the original `fyralisv1/artifacts/` location. No
provider calls, database migrations, Rook restart or identity backfill occurred. Existing local
environment and virtualenv remain in the original checkout. Future identity work should use its
retained branch and explicitly account for these paths before resuming.

## Archived branch names

Archival means a local branch rename under `archive/2026-09-08/`, not deletion. Every tip is
verified unchanged, including divergent recovery commits. Existing September 5 archives remain.
Worktrees and their dirty files remain in place; no old worktree, stash, receipt or database was removed.

| Previous name | Archived name | Preserved tip |
| --- | --- | --- |
| `codex/assimilation-persisted-scope` | `archive/2026-09-08/codex/assimilation-persisted-scope` | `e2d3a5c4` |
| `codex/assimilation-source-coverage` | `archive/2026-09-08/codex/assimilation-source-coverage` | `667aa756` |
| `codex/assimilation-world-model-prompt` | `archive/2026-09-08/codex/assimilation-world-model-prompt` | `298a2c36` |
| `codex/changing-company-story` | `archive/2026-09-08/codex/changing-company-story` | `e8cce5cf` |
| `codex/knowledge-preservation` | `archive/2026-09-08/codex/knowledge-preservation` | `cb017922` |
| `codex/semantic-meaning-repair` | `archive/2026-09-08/codex/semantic-meaning-repair` | `7b74beda` |
| `codex/temporal-keep-recovery` | `archive/2026-09-08/codex/temporal-keep-recovery` | `06594018` |
| `codex/temporal-shape-recovery` | `archive/2026-09-08/codex/temporal-shape-recovery` | `ef1d064a` |
| `codex/temporal-trajectories` | `archive/2026-09-08/codex/temporal-trajectories` | `d837c8ad` |

## Recovery and lifecycle

Recovery directory: `/Users/rachinkalakheti/Documents/ChatGPT/fyralis-consolidation-20260908-160052`.
It contains a verified complete Git bundle, a supplemental identity-checkpoint bundle, before-ref
and stash inventories, per-worktree tracked patches and untracked-source archives, branch mappings,
preservation checks and validation logs. Large generated artifacts remain at their original paths;
they were not swept into checkpoint commits. Credentials were not copied into these source archives.

Added: identity checkpoint branch/worktree, recovery artifacts, this manifest and two historical
reports. Modified: main ref, archive branch names, current-position/decision/deferred-work records;
retain the existing `.env.openai` ignore rule. Superseded: multiple active assimilation branch names.
Retired: no runtime component by this consolidation; the checklist stays evaluation-only.
Deleted: no pre-existing files or refs. Preserved: all branch tips, old worktrees, stashes, migrations,
receipts and local credentials. Existing runtime/contracts/schemas/configuration/tests are imported
from the selected commit without a redesign. No remote refs were updated.

No new compatibility path or feature flag is added. Experimental branches have no automatic runtime
selection. Identity integration requires a separately reconciled merge and consumer checks; checklist
promotion requires evidence of a semantic improvement without admission regressions; prompt-cache
promotion requires a controlled benefit. There is no automatic deletion gate for historical evidence.

## Verification

Validation results are recorded at closeout below. Source equality against the paired baseline and
identity checkpoint file hashes pass. Every pre-existing non-main worktree retained its exact HEAD
and porcelain status after branch renames. The temporary candidate checkout is only for validation.

Closeout results on an isolated checkout of the exact selected commit:

- Runtime subset: **819 passed, 3 failed, 41 deselected** (app, evidence, Objects, providers,
  Retrieval, semantic loop, workflows and db; `-m 'not postgres'`). Two failures are stale
  reconciliation expectations: removed `support_capacity` context field and Evidence limit 16
  versus current 64. Third is missing historical CompanyYear receipt material in the clean
  validation checkout. No runtime behavior was patched or test expectation weakened here.
- Strict mypy: passes all 137 source files.
- Architecture: 7 existing cross-component import violations; not a clean architecture gate.
- Ruff: 4 existing line-length violations; not a clean lint gate.
- Full-suite attempts were interrupted after additional untracked historical-fixture dependencies
  became clear. Their logs are retained; neither attempt is claimed as a completed full-suite result.
- Git bundle verification, archive-tip checks, source equality and `git diff --check`: pass.
- No fresh live-model or PostgreSQL-marked qualification, deployment, provider call or remote push.

Records changed: journey (current selection/history), decisions (selection boundaries), todo
(retained integration and check debt), this manifest and a supersession pointer in the historical
manifest. `learnings.md` was deliberately unchanged: preserving dirty work and receipts follows
existing engineering lessons and introduces no new one. Copied reviewer/paired reports remain
byte-identical to the experimental branch. Temporary validation checkout is removed after saving
logs; its copied test corpora were disposable copies, not original run evidence.
