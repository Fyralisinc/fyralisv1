# Architecture boundary

Fyralis v1 starts as a modular monolith: one deployable process and one PostgreSQL
database, but components communicate through small public Python contracts.

The core dependency order is:

```text
foundation -> evidence -> objects -> memory -> retrieval -> semantic_loop -> workflows -> app -> product
```

An arrow means “may be imported by the component to its right.” A core component may
depend on itself and anything earlier, never anything later. Cross-component imports
must use the target package's `__init__.py`; internal modules remain replaceable.

- `connectors` implement Evidence-facing ports.
- `providers` implement the Semantic Model port.
- `evaluation` sees public contracts, explicitly exported fakes and the composition root needed to
  run isolated qualification corpora; it never supplies canonical runtime authority.
- `app` is the core composition root and is the only component allowed to assemble all core parts.
- `product` renders authorized, user-facing projections through public core contracts. It owns no
  canonical company truth and is never imported by the core.

The authoritative machine-readable rule is `dependencies.json`, enforced by
`scripts/check_architecture.py`. Public wire-contract shape is separately locked by
`public_api_snapshot.json`.
