# Architecture boundary

Fyralis v1 is a modular monolith: one codebase, release artifact, and PostgreSQL database, with
components communicating through small public Python contracts. PR 1B defines separate
fail-closed process boundaries for eventual role isolation; it does not make those roles runnable.

The core dependency order is:

```text
foundation -> evidence -> objects -> memory -> retrieval -> semantic_loop
  -> workflows -> answering -> execution -> app -> product
```

An arrow means “may be imported by the component to its right.” A core component may
depend on itself and anything earlier, never anything later. Cross-component imports
must use the target package's `__init__.py`; internal modules remain replaceable.

- `ingestion` owns normalized source contracts, trusted append-command derivation, and pure source
  adapters, and may import only public `foundation` and `evidence` contracts. Pure adapters perform
  no provider, transport, custody, persistence, Object, readiness, access-overlay, or Think work.
- `connectors` may import public `foundation`, `evidence`, and `ingestion` contracts. The preserved
  synthetic/document paths may remain Evidence-facing. The PR 2A-local `connectors.jira` package is
  an acquisition-only, literal-loopback library: it may import public `foundation`, does not import
  `evidence`, and emits acquired provider pages rather than normalized envelopes or candidates.
  The later normalizer must emit through public `ingestion`; only the app composition root may join
  acquisition to later transport/runtime layers.
- `providers` implement the Semantic Model port.
- `evaluation` sees public contracts, explicitly exported fakes and the composition root needed to
  run isolated qualification corpora; it never supplies canonical runtime authority.
- `app` is the composition root and is the only component allowed to assemble all parts.

The authoritative machine-readable rule is `dependencies.json`, enforced by
`scripts/check_architecture.py`. Public wire-contract shape is separately locked by
`public_api_snapshot.json`. Runtime source imports rooted at `fyraliscore`, `services`,
`lib.shared`, or `lib.observability` are rejected; documentation is outside that source scan.

The generic code-extraction migration keeps the same boundary. CX-0 exposes a public,
source-independent blob/chunk contract from `fyralis.code_index`. CX-1 adds one lazy, networkless
CocoIndex Core adapter and an optional `code-index` package extra. CX-2 adds an exact identity-gated
profile to the existing generation service, but no deployed configuration selects it. CX-3 qualifies
that opt-in profile on the exact retained Alpen tree: 885/926 selected files,
deterministic cached replay, zero dangling graph references and 6/6 frozen lexical probes under
local resource bounds. CX-4 selects it only in the explicit disabled company-trial composition;
composition receipts carry the extraction profile and diagnostic capability. Architecture rules
reject `cocoindex` imports outside that exact adapter file. CocoIndex may
never supply tenant, Repository, commit, access, generation, Evidence or model authority; those
remain Fyralis-owned contracts and checks.

CX-5 enforces one active generic application profile: app modules and the company-trial composition
cannot import the legacy owned-profile selection/grammar/chunk-policy constants. The owned
Python/Rust/Go analyzers and grammar packages remain intentional code-index internals because the
selected CocoIndex profile uses them for exact symbol/relationship enrichment. Dormant SCIP, Go
semantic and exact-baseline qualification profiles are explicit specialized owners, not active
generic application alternatives.

PR 1A through PR 1C add no core dependency edge. The `app` package owns the installed
inspection/migration/role CLI, the closed role catalog, strict environment settings, and the
fail-closed role-process boundary. PR 1C keeps migration-ledger verification and the proposed
database-access policy in `fyralis.app`: neither is an ingestion or semantic-core dependency. The
access policy operates only on the existing nine-schema inventory, creates no schema, role, or
credential, and requires its six login roles to be pre-created and secret-managed. Repository build,
deployment, and local recovery checks may depend on those public application contracts to construct,
inspect, render, and validate artifacts; runtime core packages do not depend on build tooling.
Assimilation and reconciliation are the catalog's only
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

PR 1C separates the ordinary release render from a one-shot migration-attempt render. The latter
binds an attempt ID and installed migration-set digest to its Job/Pod and a narrowly selected
NetworkPolicy while requiring every workload and global gate off. That policy is specifically one
in-cluster namespace/pod-label TCP/5432 shape; DNS, managed/external database paths, and CNI
enforcement remain unproved. Migration application takes the same transaction-scoped advisory lock
before ledger DDL, rejects unknown identities, changed checksums, duplicates, and per-component
non-prefix history, and applies unchanged historical SQL. Release manifest v1 remains the N/N-1 wire
shape; exact wheel and source-tree digests bind the packaged access policy, while runtime release
inspection v2 validates and reports it directly.

The locally accepted access-matrix default is closed-world process-role ACL enforcement, not tenant
authorization.
Application revokes PUBLIC and mapped-role database/schema/relation/function/column ACLs, then grants
the exact matrix. Unsafe or missing roles, memberships, custom default ACLs, unlisted grantees
(including remaining column ACLs), wrong ownership, unapproved schemas, and unexpected
relation/function inventory fail closed. Because the current schema has no governing RLS contract
for these roles, assimilation/reconciliation retain database-wide visibility in the local
proof. Tenant isolation, real pools, production grants, and runtime-role execution remain later
database/security gates. The recovery module likewise exposes safe local primitives and a canonical
receipt used by disposable PostgreSQL tests; it deliberately has no arbitrary production target
entry point. Target-cluster admission, DNS/CNI/IAM/topology, production backup custody/PITR, named
operational approvals, and runnable workloads remain outside this architecture claim.

PR 2A-local adds no graph edge, runtime composition, command, dependency, deployment value, Secret,
or credential flow. Its process-memory lease/checkpoint store and synthetic page-digest capture
acknowledgement exist only to prove local ordering and resumability. They are not durable custody;
PR 2B must replace them before a real provider cursor can advance. Literal loopback-only base URLs,
disabled environment-proxy handling, rejected redirects, numeric project allowlists, response/body
bounds, and redacted diagnostics keep the provider-free HTTP harness from becoming an implicit live
connector. The existing `connectors/jira -> evidence` and donor-import guards apply to every new
file in that subtree.

PR 2B-local adds provider-neutral raw-custody contracts under `connectors.runtime`; it still adds no
graph edge or deployed composition. The raw broker message contains only a digest-bound immutable
object reference and trusted capture authority, never raw content, normalized content, Evidence, or
Think work. Memory object/broker implementations are deterministic test support, not runtime
storage. A matching object receipt and confirmed broker receipt are both revalidated before the
Jira process-local cursor can commit.
