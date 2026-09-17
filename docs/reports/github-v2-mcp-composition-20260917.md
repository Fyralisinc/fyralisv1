# GitHub V2 MCP composition — 2026-09-17

## Result

GH-K14 adds a provider-free `search_code_v2` mode to the private loopback MCP. Each question cites
opaque Evidence handle tokens from the current frozen turn. A trusted resolver maps those handles
to canonical Evidence before the existing selector chooses one default snapshot or one explicitly
unmerged PR effective view. Unknown handles and all model-supplied source overrides fail closed.

The result combines bounded lexical, exact-symbol and one-hop structural context while preserving
base/head path boundaries, overlap removal, exact provenance and global excerpt/character budgets.
Selection is rechecked after retrieval. V1 and V2 executors are mutually exclusive and share the
same call counter. Content-free V2 receipts contain counts and digests, not questions, handles,
canonical Evidence IDs or source text.

A disposable PostgreSQL 16/pgvector 0.8.6 proof returned the changed file only from the head and an
unchanged file only from the base. Focused MCP tests proved nested schema validation, strict
top-level and nested unknown-field rejection, budget enforcement and provider configuration.

## Boundary

No external model or GitHub call occurred. No Think run, production activation, schema, migration
or dependency changed. Legacy V1 remains temporarily available only when explicitly injected and
is tracked for removal under TODO-20260917-088. Live provider-schema acceptance and quality remain
separately authorized gates.
