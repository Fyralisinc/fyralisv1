# Architecture boundary

Fyralis v1 is a modular monolith: one codebase, release artifact, and PostgreSQL database, with
components communicating through small public Python contracts. PR 1B defines separate
fail-closed process boundaries for eventual role isolation; it does not make those roles runnable.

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

PR 1A/1B add no core dependency edge. The `app` package owns the installed
inspection/migration/role CLI, the closed role catalog, strict environment settings, and the
fail-closed role-process boundary. Repository build and deployment checks may depend on those public
application contracts to construct, inspect, render, and validate artifacts; runtime core packages
do not depend on build tooling. Assimilation and reconciliation are the catalog's only
Think-bearing roles, matching the existing workflow composition; PR 1B adds no separate Think
process and does not change workflow or model behavior.

Release checks supplement the Python graph by rejecting donor distributions or local dependency
sources, forbidden wheel/image paths, deployment references, Helm CRDs/override escape hatches, and
SBOM components. The image build
context is generated locally with only the checked Dockerfile, the exact prebuilt wheel, and its
frozen hashed requirements. No donor repository path, package, image, mount, service, or dependency
is part of the PR 1A artifact. The PR 1B Helm schema and rendered-manifest validator additionally
lock one digest, release/role identity, deterministic Secret references, exact commands/probes,
credential classes, resource and connection ceilings, hardened Pod shape, and default-deny network
shape. This remains structural proof only; cluster admission, CNI/IAM enforcement, database grants,
and runnable role composition are later gates.
