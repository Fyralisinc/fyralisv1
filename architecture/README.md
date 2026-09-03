# Architecture boundary

Fyralis v1 starts as a modular monolith: one deployable process and one PostgreSQL
database, but components communicate through small public Python contracts.

The core dependency order is:

```text
foundation -> evidence -> objects -> memory -> retrieval -> semantic_loop
  -> workflows -> answering -> app
```

An arrow means “may be imported by the component to its right.” A core component may
depend on itself and anything earlier, never anything later. Cross-component imports
must use the target package's `__init__.py`; internal modules remain replaceable.

- `ingestion` owns normalized source contracts, trusted append-command derivation, and pure source
  adapters, and may import only public `foundation` and `evidence` contracts. Pure adapters perform
  no provider, transport, custody, persistence, Object, readiness, access-overlay, or Think work.
- `connectors` may import public `foundation`, `evidence`, and `ingestion` contracts. The preserved
  synthetic/document paths may remain Evidence-facing; any future `connectors.jira` package must
  emit through `ingestion` and may not import `evidence` directly.
- `providers` implement the Semantic Model port.
- `evaluation` sees public contracts, explicitly exported fakes and the composition root needed to
  run isolated qualification corpora; it never supplies canonical runtime authority.
- `app` is the composition root and is the only component allowed to assemble all parts.

The authoritative machine-readable rule is `dependencies.json`, enforced by
`scripts/check_architecture.py`. Public wire-contract shape is separately locked by
`public_api_snapshot.json`. Runtime source imports rooted at `fyraliscore`, `services`,
`lib.shared`, or `lib.observability` are rejected; documentation is outside that source scan.

PR 1A adds no core dependency edge. The `app` package owns the installed inspection/migration CLI
and reads the packaged release policy and byte-identical migration bundle. Repository build scripts
may depend on those public application contracts to construct and inspect artifacts; runtime core
packages do not depend on build tooling.

Release checks supplement the Python graph by rejecting donor distributions or local dependency
sources, forbidden wheel/image paths, deployment references, and SBOM components. The image build
context is generated locally with only the checked Dockerfile, the exact prebuilt wheel, and its
frozen hashed requirements. No donor repository path, package, image, mount, service, or dependency
is part of the PR 1A artifact.
