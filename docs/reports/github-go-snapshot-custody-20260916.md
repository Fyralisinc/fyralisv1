# GH-J7-local Go snapshot custody issuer

Date: 2026-09-16

## Outcome

The disabled Go definition path now has one verified local route from an upstream custody receipt
and workspace to the GH-J6 snapshot admission. Provider-free security tests and a networkless exact
public replay pass. No provider request, private data, persistence, deployment, graph edge, model or
Think path was introduced.

## Custody contract

`GoRepositoryCustodyReceiptV1` contains no source body or credential. It binds:

- complete code-index generation;
- numeric Repository ID, canonical owner/name and exact commit;
- workspace-tree policy and workspace digest; and
- digest of the exact upstream custody receipt bytes.

The issuer validates the complete qualified Go generation and exact upstream receipt bytes before
touching the artifact store. It also requires current tenant/source/installation-generation and
Repository authority, rechecking it after copying, immediately before publication and before
return. The resulting GH-J6 snapshot binds the canonical custody receipt digest, so changing
upstream custody, workspace content or generation produces a different snapshot/cache identity.

## Publication behavior

The caller supplies an absolute non-link source workspace and a caller-owned mode-0700 store. The
issuer verifies the source, copies it without following links, verifies the source again and
verifies the copy. It exclusively writes canonical custody and snapshot metadata, flushes content
and permission changes, makes files mode 0400 and directories mode 0500, and publishes through an
atomic rename into the snapshot-ID path.

An exact retry verifies and returns the existing artifact. Changed inventory, metadata, content,
permissions or links fail closed. A source change during copying removes the temporary directory and
publishes nothing. Authority revocation during copying also publishes nothing. Active admission is
returned in memory; it is not persisted with immutable content because revocation has a separate
lifecycle.

## Exact public replay

- Repository: `alpenlabs/gnark` (`986979814`)
- Commit: `56ce84b08e0e53c3e6324fc51bf5220c7c1f224e`
- Upstream receipt SHA-256:
  `a119acc7074a7ac61d32d53d2628e7312daff99a27b1543f821754f84ec20c87`
- Canonical local custody receipt SHA-256:
  `5418be10ff1d5606b2d9b1882cd6ed546a3296fe769241892ba7dddd58457186`
- Workspace SHA-256:
  `921a39141f72b5ec27027ea2b6e60e8f8cd0b7256535cf8c63aa061d6a8a43d8`
- Snapshot:
  `gds_v1_4b0e40d1a6219ccdb689d1ac9dd63bb6ffed3774638c3b6ed711e61e9b3adeda`
- Result: 5/5 frozen definitions matched; supervised restart passed; zero analyzer-state entries
  remained after close.

## Limits and lifecycle

Atomic publication guarantees complete visibility, not production immutability. The owning OS user
can restore write permission. Production requires immutable/versioned artifact storage and a
durable governed admission/revocation writer. Hard cgroup limits, telemetry, multi-workspace
capacity, private/deployed use, Rust, durable graph relationships, models and Think remain closed.

This boundary adds one uncomposed issuer and no schema, migration, dependency, configuration,
background role or compatibility runtime. Historical receipts and policies remain unchanged.
