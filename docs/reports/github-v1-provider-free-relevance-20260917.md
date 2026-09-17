# GitHub V1 provider-free code relevance — 2026-09-17

## Result

GH-K9 replayed sanitized questions derived from the two qualified V1 pull-request reports against
the already-built private graph at commit `a20340c4d6bced681b869a20950f3a5fc494cd6f`. It made no
GitHub request, model call, State write or schema change.

The observed overlapping-span defect is corrected. New results return at most one of two
intersecting spans from the same Repository, generation and path, while non-overlapping spans in
that file remain eligible. The bounded lexical planner now retains the first meaningful subject,
one longest companion and their first adjacent pair. Repository/product scope words already fixed
by trusted authority do not displace the implementation subject. The planner still issues at most
three lexical queries per question.

## Exact V1 probe

The entity-resolution question returned two excerpts and 8,231 characters:

1. `src/fyralis/objects/resolution.py`; and
2. `tests/objects/test_resolution_contracts.py`.

The implementation module was first, so this Evidence-derived path case passes.

The MCP-search question returned three distinct script paths and 18,000 characters, down from five
unrelated paths and the full 30,000-character budget in the intermediate probe. It did not return a
provider implementation path. Inventory inspection showed that this is not primarily another
ranking defect:

- `src/fyralis/providers/codex_search_mcp.py` is absent from the authorized default-branch commit;
  it is part of the open pull request being described; and
- `src/fyralis/providers/codex_cli.py` is present but has zero graph chunks because it is the one
  previously recorded Tree-sitter-incomplete Python file.

No default-branch ranker can retrieve the absent pull-request implementation. Returning nearby
scripts is honest lexical fallback, not verification of the PR claim.

## Claim boundary

This proves the overlap and leading-subject corrections provider-free and establishes one passing
Evidence-derived implementation-path case. It does not establish MCP-claim coverage, PR-head
visibility, parser completeness, model quality uplift or production retrieval.

The next useful boundary is exact PR base/head composition using the already implemented sealed PR
custody and locator contracts. Retrieval must keep the default graph and each PR head as distinct
snapshots, infer the relevant PR only from trusted Evidence relationships, and never treat open-PR
code as merged default-branch truth. The `codex_cli.py` parser miss remains a separate observed
coverage defect; it should be fixed or given an explicitly partial fallback only with its own
determinism and provenance proof.
