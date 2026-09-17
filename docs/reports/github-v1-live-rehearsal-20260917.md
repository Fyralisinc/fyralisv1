# GitHub V1 live read and provider-free rehearsal — 2026-09-17

## Result

The previously authorized read-only GitHub App scope successfully qualified the private
`Fyralisinc/fyralisv1` Repository, imported its current work Evidence, grounded the Repository and
actors, built an exact-default-commit Level-1 graph, froze one Think batch and completed one
provider-free scripted batch. No GitHub write or external model call occurred.

The rehearsal also found and corrected a code-context retrieval defect before model spend. The
first probe allowed large weak matches for one question to consume the shared character budget.
The corrected implementation gives questions round-robin candidate coverage, caps each excerpt at
6,000 characters, prioritizes production/source paths over tests and preserves exact
Repository/commit/generation checks.

## Frozen scope and receipts

- Repository ID: `1353755231`
- Exact default-branch commit: `a20340c4d6bced681b869a20950f3a5fc494cd6f`
- Complete provider tree: 2,622 blobs, 305 trees, zero gitlinks, not truncated
- Work corpus: two open pull requests normalized to four Evidence items, including two separate
  provider-lifecycle facts
- Qualification receipt SHA-256:
  `869799403f004849f29f874d6436685fd4901a21cbe7f1dfb54b40a68568d6b1`
- Work import receipt SHA-256:
  `9bd3d4606ff160fb91080b67e126a97c11535335cf45bed347ee92e23999ef32`
- Composition receipt SHA-256:
  `5b511069d322f8843895e62494947f16e8c44dd85989acabdb5cde1b72302a18`
- Think preflight receipt SHA-256:
  `c9e646330da2823cb48c00915c472d5be9e78f599176ba0557fab2237db22637`
- Preflight: four ready Evidence items, one batch, maximum five physical calls
- Scripted result: one completed batch and zero external model calls

Protected raw, normalized and composition artifacts remain outside the repository under
`/home/sarthak/fyralis-github-live/`.

## Graph and retrieval observations

The graph contains 8,247 chunks, 7,632 symbols and 36,764 edges. It selected 616 files and parsed
615. The one incomplete file is `src/fyralis/providers/codex_cli.py`: Python's own parser accepts
the exact file, while the pinned Tree-sitter grammar reports errors around an unusually indented
parenthesized import. The immutable qualified snapshot was not changed, and graph completeness is
therefore correctly reported as false.

The original two-question probe returned two weak large files for the first question and no excerpt
for the second. After correction, both questions receive bounded coverage. A PR-derived question
about entity-resolution ambiguity now returns `src/fyralis/objects/resolution.py` first. Its final
one-question local probe returned ten bounded excerpts within the existing 30,000-character total
budget in approximately 10.3 seconds, down from approximately 18 seconds before query bounding.

## Claim boundary

This proves the live read-only acquisition and provider-free one-Repository company lane against a
real private Repository. It does not prove live-model quality, natural code-tool selection,
production operation, provider pagination under large work history, complete Tree-sitter coverage,
PR-head code visibility, multi-Repository live behavior or precise Rust/Go call/impact semantics.
The open pull requests describe branch changes that may not exist in the default-branch graph;
exact PR base/head custody remains the correct branch-specific path.
