# Company-harness integration migration compatibility

The ingestion branch originally carried
`semantic_runs/026_inline_search_replay.sql`. The company-harness migration lineage already
contains the byte-identical migration as `semantic_runs/036_inline_search_replay.sql`.

The combined runtime keeps the company-harness lineage as the active, prefix-compatible migration
history. The duplicate ingestion-branch bytes are preserved here as historical merge evidence and
are deliberately absent from the active migration manifest so PostgreSQL does not execute the same
`ALTER TABLE` twice.

The archived file's SHA-256 is
`1f1c445f58cbab15798cfba11e8d1605abcf9bde245fc93c132f26c6ca09b86c`.
