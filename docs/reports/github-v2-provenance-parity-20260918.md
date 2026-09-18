# GitHub V2 source-free provenance parity — 2026-09-18

## Result

GH-K17 closes the audit defect found by the bounded GH-K16 live run. A successful
`search_code_v2` call now writes one atomic `github-code-context-use-v3` journal record containing
the existing semantic-run, provider-attempt and tool-call identity plus exact source-free
provenance for every returned excerpt.

Each excerpt record contains only Repository ID, exact commit, graph generation, path, line range
and content digest. Questions, Evidence handles, source text, relationships and credentials are not
copied into the journal. Before writing, the MCP boundary validates the V2 result version, canonical
Repository inventory, request/result digests, excerpt identities, line ranges, content digests and
total character accounting. Invalid provenance rejects the tool call and writes no success receipt.

## Compatibility and lifecycle

- `search_code_v2` changes from aggregate `github-code-context-use-v2` records to the strict V3
  audit record.
- Historical V2 records remain valid evidence of earlier calls and are not rewritten.
- V1 `search_code` behavior and `github-code-context-use-v1` records are unchanged in this boundary.
- No database schema, migration, dependency, model prompt, Evidence, State or retrieval behavior
  changed.
- No GitHub request, model call, Think execution or production activation occurred.

The V3 number belongs only to the code-context use-receipt schema. The model-facing tool remains
`search_code_v2`, and this is not a Fyralis product or normalized-envelope version.

## Evidence

- Provider tests prove exact run/attempt/call binding and exact per-excerpt provenance.
- Negative tests prove malformed commit provenance is rejected before any success receipt.
- Tests prove source text and Evidence handles are absent from the serialized journal record.
- Existing V1 receipt snapshots remain unchanged.
- The complete GitHub/provider regression set passes against disposable PostgreSQL.
- Architecture, public-contract snapshot, focused Ruff and focused mypy checks pass.

This provider-free result satisfies the provenance prerequisite discovered in GH-K16. Final V1
producer/consumer removal remains a separate cleanup boundary so historical artifacts and readers
can be preserved deliberately.
