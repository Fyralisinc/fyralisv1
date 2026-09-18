# GitHub CocoIndex retained-private-snapshot rehearsal — 2026-09-18

## Scope and authority

This provider-free rehearsal reused the retained artifacts from the prior explicit authorization for
private Repository `Fyralisinc/fyralisv1` (Repository ID `1353755231`) through installation
`162190117`. The exact default-branch commit was
`a20340c4d6bced681b869a20950f3a5fc494cd6f`. No new GitHub request, credential use, external model
call, GitHub write, production deployment or Think activation occurred.

The final local database was freshly migrated and disposable. Receipts live outside the Repository
under `/home/sarthak/fyralis-github-live/cocoindex-rehearsal-20260918-v4` with private permissions.
They contain identifiers, counts and digests, not source text or credentials.

## Failures retained during qualification

1. The first composition attempt stopped during PostgreSQL edge insertion because the local root
   filesystem had no free space. No success receipt was emitted. Cleanup removed only disposable
   Docker build cache and unreferenced image layers, recovering about 5.2 GB; running services,
   volumes, credentials, source and evidence artifacts were not removed.
2. A later complete build reported one failed selected file even though CocoIndex had produced its
   generic chunks. The optional Python symbol analyzer rejected syntax in
   `src/fyralis/providers/codex_cli.py` that CPython accepted. Tests now specify that optional
   symbol/relationship enrichment cannot redefine generic extraction success. The cache-policy
   identity was versioned so the old result cannot be reused.
3. The CPython diagnostic created one untracked `.pyc` file in the retained checkout. That file was
   deleted, the affected run was rejected, and the final proof used another fresh database after
   confirming a clean checkout.

## Final composition result

| Measure | Result |
|---|---:|
| Retained GitHub Evidence | 6 |
| Repository files | 2,622 |
| Selected syntax-aware files | 2,324 |
| Parsed/published files | 2,324 |
| Excluded files | 298 |
| Failed files | 0 |
| Generic chunks | 33,667 |
| Enriched symbols | 7,632 |
| Graph edges | 121,223 |
| Extraction profile | `cocoindex_core_v1` |
| Syntax diagnostics available | no |
| External model calls | 0 |

The content-free graph digest is
`3588a3f8f73618f11be6d53d753c1d9c434011373338dd6dccb3db5a8fabe82e`.
Zero failed files means all selected files published generic chunks. It does not mean every file was
syntax-clean or received symbols.

## Retrieval and downstream handoff

The access-checked service returned five bounded lexical locations for `retry`. A separate exact-
symbol lookup resolved `EvidenceCandidate` to `src/fyralis/evidence/types.py`; source text was not
logged in this report.

Think preflight froze one batch containing all six imported Evidence IDs. The scripted no-change
provider processed that batch successfully in one physical call, with zero external model calls,
zero retryable batches and zero State effects. This validates the local Evidence-to-Think handoff,
not semantic quality.

## Claim boundary

CX-6 proves the selected CocoIndex profile can compose one retained private exact snapshot into the
existing access-checked graph and scripted downstream path. It does not prove current GitHub API
behavior, customer-scale production SLOs, complete symbol enrichment, live-model uplift, production
recovery, deployed operation or production readiness.
