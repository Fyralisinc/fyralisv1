# GitHub effective PR-overlay search core — 2026-09-17

## Result

GH-K11 proves the provider-free effective-view rule before changing persistence. A default-branch
selection queries exactly one default snapshot. An open-PR selection queries the exact base while
excluding every changed path, queries the exact head overlay only within those changed paths, and
returns head results before unchanged base results under one bounded per-question limit.

This gives the intended logical view:

```text
effective open-PR code = default base - changed paths + changed head paths
```

Deleted files are represented by excluding their paths from the base with no corresponding head
result. Replaced files cannot leak their base version. Unchanged files remain available from the
base without copying them into every PR overlay.

## Authority and integrity

The input is the trusted GH-K10 Evidence-selected snapshot result, not a branch or commit supplied
by the model. Request Evidence handles must match that selection. Every returned hit is strictly
revalidated and must match the selected Repository, commit, generation and side-specific path
constraint. Snapshot-reader substitution fails closed.

## Boundary

The existing PostgreSQL schema deliberately exposes one current generation per Repository and the
existing build receipt means `current`. Reusing that promotion path for a PR head would retire the
default graph. GH-K11 therefore changes no schema and activates no reader. It proves the effective
query behavior required to design the separate overlay store safely.

Still deferred are multi-snapshot persistence, building changed-file overlay graphs, explicit-
snapshot PostgreSQL reads, exact-symbol/structural effective merging, V2 MCP activation, provider
access, model calls and production operation.
