# GitHub explicit snapshot PostgreSQL reader — 2026-09-17

## Result

GH-K12B3 completes the provider-free lexical data path from registered PR overlays to the GH-K11
effective-view core. The reader can query only either the exact visible current default generation
or an exact ready head with an active registration whose retained base is still the current default.
Default reads may exclude changed paths but cannot use head include paths. Overlay reads require a
nonempty include set wholly contained in the registered changed-path manifest and cannot exclude
other paths.

Every call revalidates tenant/source/installation generation, Repository, commit and generation.
It holds a shared lock on the exact Repository-head or active registration authority row while
reading chunks and re-reads the injected authority after the transaction. Closure/retirement,
access narrowing, installation change, default-head advance, generation substitution and unsafe
path constraints therefore fail closed.

## Proof and boundary

A disposable pinned PostgreSQL 16/pgvector 0.8.6 run proved direct default/head reads, effective
`base - changed + head` composition, exclusion of the old version of a replaced file, retention of
unchanged base files, authority-change rejection and denial after retirement/default advance.

The reader remains uncomposed. Exact-symbol and structural effective retrieval, V2 MCP exposure,
provider calls, model use, Think changes and production activation remain later gates.
