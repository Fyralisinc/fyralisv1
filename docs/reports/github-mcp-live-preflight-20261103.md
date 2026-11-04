# GitHub stock-MCP live preflight — 2026-11-03

> Historical evidence copied from `feature/ingestion-via-mcp`. The V3 convergence port did not
> repeat this provider read and does not inherit a live-qualification claim from this report.

This is a bounded selected-repository preflight, not the GHM-8 cutover or production proof.

## Qualified authority

- official `github-mcp-server` v2.0.2 OCI index digest
  `sha256:ffced0d76e77428532a2ced185516992d77fd146d69eec2f244e6237d1a97796`;
- source commit `eb47a99`;
- modern MCP protocol with catalog digest
  `905d261538d440cf75e509a9229516ff5018f18f38215e95c404f208c2722e5f`;
- exactly eight exposed read tools, read-only mode and loopback binding;
- selected-repository GitHub App installation authority for repository ID `1353755231`;
- no credential was written to configuration, custody, logs, PostgreSQL or this report.

The official `repos` resource templates were enabled while all additional repository tools were
explicitly excluded. This retains the exact eight-tool catalog and permits commit-pinned
`resources/read` for files that the file tool returns only as links.

## Work result

One complete initial cycle sealed 13 resources with manifest digest
`c5664b0b4ba3e81a98bb972ba8c147b68f97af5c07881986e8fa665a2d038853`.
The observed repository had zero open issues and three open pull requests. The cycle produced six
current source items: authored-content and provider-lifecycle Evidence for each pull request. Child
issue comments, reviews and inline review-comment resources reached terminal custody even when
their result sets were empty. Poll absence created no deletion fact.

## Default-code result

The exact default-branch commit was
`e376cb59abce8a81739a0f30899e61be0169cc9b`. A complete nonrecursive tree walk derived the actual
root tree SHA `79ff2227ead554f7d23b2c8ff000d9bf20af6c8d` from canonical Git tree bytes and verified every
subtree against its parent entry. The materializer accounted for 4,778 regular files and verified
every returned byte sequence against its Git blob SHA before snapshot promotion.

The existing code pipeline promoted generation
`gix_v1_eae02a4e4092fc760d090ea551d887b57e1623cbf1f018eb304ce2dec8174bd2` with:

- workspace/archive digest `aba97cd94097cec066e5f3b4b29c042fb35a13692ffce57a67d9dc6d94135dad`;
- graph digest `b6e64d06e51dc249e876a2a1caf217da6ad173f698b536cd9d8a7f90d0c2b4e6`;
- 4,778 inventory rows;
- 56,735 chunks;
- 15,347 symbols; and
- 213,015 edges.

A second run reused exact custodied calls, performed only one fresh moving-ref resolution, derived
the same root tree, archive and graph identities, and returned the same current generation.

Focused MCP/GitHub, architecture, migration/release and strict static suites pass. Database-backed
code-index and overlay suites also pass against a disposable 94-migration PostgreSQL database, and
the wheel builds. The repository-wide suite still reports 120 unrelated retained-evaluation or
environment failures, led by absent historical evaluation bundles and the unavailable required
PostgreSQL 16 client; no GitHub/MCP test appears in its failed-test cache. This preflight therefore
does not claim a clean repository-wide suite.

## Failures retained and corrected

The first implementation used `get_file_contents` for every sub-one-MiB file. The Python MCP SDK's
SSE decoder ended large single events without a response. Direct standard Streamable HTTP JSON-RPC
parsing removed that client-only ceiling. The stock repository resource returned one binary spool
as text and changed invalid UTF-8 bytes, so the qualified split now uses the file tool below one MiB
and the official repository resource at or above one MiB. Git blob verification remains mandatory
on both paths and caught the corruption before snapshot promotion.

The stock tree result echoes the requested commit SHA in its root `sha` field. Fyralis no longer
treats that value as a root-tree identity; it derives the Git tree object SHA from the complete
entry set and verifies every child tree recursively.

Interrupted attempts and their raw observations remain retained. Only exchanges used by a complete
verified materialization are eligible for normalized status; custody by itself is not a semantic
success claim.

## Remaining final gate

This preflight does not prove native/MCP shadow parity, live PR overlay composition, alias migration
against an existing native corpus, rollback, soak, native producer removal, representative scale or
production operation. Those remain the final GHM-8/GHM-9 gate. Native acquisition stays preserved
for bounded shadow and rollback and is not an MCP fallback.
