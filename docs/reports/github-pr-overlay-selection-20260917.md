# GitHub PR overlay selection core — 2026-09-17

## Result

GH-K10 implements the smallest provider-free core required before storing or serving pull-request
head overlays. A versioned V2 code-search request pairs each focused question with Evidence handles
issued in the same frozen Think turn. A trusted selector maps those handles to exactly one
Repository and, when applicable, exactly one open-PR head overlay.

The active MCP `search_code` tool remains on V1. No overlay graph is persisted or exposed to a
model in this boundary.

## Selection behavior

- Non-PR Evidence selects the exact registered default-branch commit and generation.
- PR Evidence selects the exact head commit/generation and labels it
  `pull_request_head_overlay`, `unmerged=true`.
- The overlay must match the default snapshot's tenant, source, installation generation,
  Repository, base commit and base generation.
- Every cited Evidence handle must belong to the frozen issued-Evidence map.
- One question may cite several Evidence items only when they resolve to one Repository and no more
  than one PR overlay.
- Current GitHub access, code authority and principal compartments are checked before selection and
  authority identity is re-read before return.
- Unknown handles, mixed Repositories, mixed PRs, stale bases, installation substitution, unsafe
  paths and access narrowing fail closed.

## Claim boundary

This proves request and selection semantics only. It does not build incremental changed-file
graphs, retain multiple snapshots in PostgreSQL, validate a live PR head, modify model prompts,
activate the V2 MCP schema or call a provider/model. The next boundary must persist default and
overlay snapshots without allowing a PR head to replace the default Repository head, then prove
effective base-minus-replaced-plus-head retrieval provider-free.
