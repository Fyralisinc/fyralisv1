# GitHub native code intake and pre-Think derived-index qualification — 2026-11-14

Status: **provider-free core qualified; managed/live code gate remains open**. The collaboration
pre-Think reference from `ea790cca` remains intact. Think and route release stay disabled;
domain/Cloudflare remains human-deferred. No paid/model call, model download, allowance increase,
provider write or production activation occurred.

[Sanitized receipt](artifacts/github-code-prethink-20261114.json) and
[v4 source matrix](artifacts/design-partner-source-readiness-20261114-prethink-v4.json) retain these
limits. This step does not mark code indexing, embeddings, the all-source backbone or design-partner
production readiness complete.

## Requirement, inventory and lifecycle

Approved GitHub contents must become exact, recoverable retrieval context through snapshot custody,
CocoIndex chunking, a minimal code tree and optional complete vectors. Derived work must not block
canonical collaboration intake or create independent Evidence/State authority. A repository owner
must not be able to enqueue another tenant/source's capture or relabel mutable staging as an exact
provider commit.

Affected paths reviewed before changing behavior:

- Provider authority/issuance: customer-owned App, selected repository contents permission, existing
  installation-token minting, current immutable typed authority and durable connection lifecycle.
- Producers: default-branch inspection, native Git tree/blob acquisition, historical explicit
  checkout/trial builders and existing immutable code-snapshot custody.
- Consumers: `CodeIndexWorker`, `CodeIndexServiceV1`, CocoIndex adapter, embedding checkpoints,
  repository heads, lexical/semantic readers, explicit snapshot readers and PR overlay lifecycle.
- Durable recovery: existing code jobs, attempts, controls, renewable leases, snapshot resolver,
  complete-only promotion and expected-head fencing. No new queue or canonical writer is added.
- Active wiring: existing managed poll/raw/Evidence/pre-Think roles handle collaboration, not this
  new code acquisition path. No managed code scheduler currently imports this intake helper. The
  older explicit trial commands remain explicit commands, not automatic activation behavior.

Added native bounded code capture, a current managed code-authority reader, a custody-to-job intake
helper and focused checks. Modified default-branch commit/tree handling and the existing worker's
optional embedding injection and source scoping. Superseded the incorrect commit-SHA/tree-SHA
comparison. Retired that comparison now; no old fallback comparison remains.

No schema/migration, dependency/lockfile, frontend/onboarding, deployment manifest, credential,
permission, normalized envelope, Evidence producer, Think or release policy changes. Historical
receipts, failed runs, migrations, generic code service and explicit trial/PR retrieval contracts
remain intact. The optional unscoped worker default preserves existing generic callers; new managed
source callers must bind a source, as the positive native-to-index test does. Integration/root owns
final managed role wiring and retirement of any obsolete explicit-only path after the supported
runtime has equivalent lifecycle/recovery proof. This does not authorize activating a paused run.

## Implemented behavior

GitHub's branch response identifies a commit and its distinct tree. Inspection now requests that
exact tree SHA and checks the returned tree SHA; the commit remains the index identity. The fixture
uses different values, preventing the prior false provider contract from returning unnoticed.
Provider references: [Git trees](https://docs.github.com/en/rest/git/trees) and
[Git blobs](https://docs.github.com/en/rest/git/blobs).

`capture_github_default_code_v1` uses the existing read-only HTTP client, request budget and authority
checks. It derives repository/default-branch/commit/tree identities, seals every accepted response
and a response manifest through a required caller-owned custody callback, validates regular-file
modes, safe NFC paths, complete trees, sizes, base64 and Git blob SHA-1, then returns a source-bound
capture receipt. It never follows provider-supplied URLs, executes a checkout or writes to GitHub.
Unsupported symlinks/submodules, truncated trees and over-budget content fail explicitly. Private
staging is not completion or a checkpoint. Duplicate blobs reuse private staged bytes rather than
accumulating an entire repository in memory.

A live failure justified a typed oversized-response error and a bounded nonrecursive subtree
fallback. It shares the original request budget, including the rejected oversized response and
retries. During the walk, known blobs plus requests already spent can reject an impossible capture
before finishing metadata discovery. No limit is increased. A truncated subtree still rejects.

The capture's workspace digest comes from verified provider blobs. The intake helper passes that
immutable digest to existing custody; it does not manufacture a fresh receipt from mutable staging.
Custody must succeed before the deterministic durable job is enqueued. Tenant/source/connector and
installation generation are checked. Current managed authority has no legacy/trial fallback and
reads runtime enable/pause, latest lifecycle generation/state and the verified provider scope.

The durable worker now receives an optional embedding model and rejects missing/mismatched model
configuration before enqueue. Lexical jobs never call an injected model. Vector identities are
separate generations; existing service validation/checkpoints and complete-only publication remain
in force. A vector failure leaves the complete lexical head readable. Source-scoped enqueue/claim
prevents one managed worker from consuming another source's jobs.

CocoIndex is the chunking/extraction library, **not the embedding model**. The retained selected
embedding model is the checksum-pinned local Jina ONNX model. No alternate model was introduced.

## Executed proof

The primary provider-free test crosses a loopback native HTTP fixture, exact response custody,
Git-verified staging, existing `S3CodeObjectStore`/resolver with a **fake S3 client**, actual disposable
PostgreSQL jobs/service, CocoIndex extraction, lexical retrieval and a vector upgrade using a
**deterministic embedding double**. This is neither actual S3 transport nor live/pinned-model proof.

It proves the relational minimal tree: repository head → exact generation/commit → file membership,
with file → chunk containment edges. A snapshot is represented by the existing generation; no
redundant snapshot-node schema is added. It also proves mutated staging is rejected, explicit
restoration of the original bytes completes custody/build, cross-source capture is rejected,
failed vector build preserves lexical availability, explicit retry succeeds, semantic reads work,
restart/re-enqueue does not repeat embeddings, and the code path creates zero canonical Evidence.
Managed lifecycle pause and wrong-tenant reads reject/disable code authority. A healthy
collaboration source without approved contents capability does not grant code authority. Existing durable-worker
checks exercise lease recovery, cancellation, revoked scope and late older-job completion.

Executed scopes, without adding overlapping counts together:

- Four affected acquisition/worker/pipeline modules: 47 passed before the final source-scope and
  early-budget additions.
- Durable-worker and pipeline PostgreSQL modules after source scoping: 12 passed.
- Final positive source-scoped native-to-tree/vector test: 1 passed, 2 deselected.
- Native snapshot module before the final request-boundary parameterization: 9 passed.
- Final oversized-tree correction at exact request budgets: 2 passed, 8 deselected. At five requests
  it rejects before blobs; at six the same native fixture completes. A separate corrected request
  test proves three-request rejection followed by explicit four-request completion.
- Final managed code-authority permission/pause/tenant checks: 2 passed, 2 deselected.
- Scoped Ruff, mypy over three source entrypoints and final diff/whitespace checks pass.

No unrelated frontend/model/application-wide suite was run. PostgreSQL proofs use the existing local
test server; they do not certify the release pgvector pin, a dedicated non-owner code role or cloud.

## Fresh live provider observations and blockers

Using the current read-only generation-2 App, selected repository `1353755231`, existing Kubernetes
Secret and freshly minted installation token, repository and branch reads succeeded. Commit and tree
SHAs differ, confirming the corrected provider contract. Key/token bytes stayed in memory; accepted
source responses were retained privately with restricted permissions, not printed or committed.

The first recursive tree response exceeded the existing **1,048,576-byte** ceiling. The initial
failed receipt remains in `code-prethink-sz8bh3nv`. After bounded subtree fallback was added, the
first walk observed more than 2,900 blobs. The operator stopped it because complete capture could
not fit the existing 1,000-request ceiling. Its 356 sealed objects remain in `code-prethink-7nnkzhbg`;
its retrospective stopped observation is labelled separately from a runtime completion receipt.

After adding early rejection, a fresh final attempt retained 91 response receipts (90 distinct
objects), observed a **partial** inventory of 1,077 entries/981 blob paths/980 unique blobs, and
rejected because known blob work plus spent requests exceeded 1,000. Full tree coverage is not
claimed. It wrote no blob staging, code snapshot or live code job. The final protected receipt is
`/home/sarthak/.local/share/fyralis-qualification/code-prethink-inbg521h/receipt.json`; its hash is in
the committed sanitized artifact. Earlier failed attempts remain preserved.

This is an **internal acquisition gap**, not an App-consent or enterprise-plan blocker. A useful
representative repository needs durable multi-tick tree/blob acquisition with the existing per-tick
ceilings, resumable custody/provenance and stale-authority fencing. Raising the limit or labelling
partial inventory a successful snapshot is not the correction implemented here.

CocoIndex 1.0.23 and NumPy 2.5.3 are installed. ONNX Runtime and Tokenizers are absent, and no pinned
Jina model artifact was found in the searched local cache/share/tmp roots. No artifact was downloaded
or model invoked. The existing locked optional runtime and verified artifact must be provided and
resource-qualified; the deterministic double cannot establish vector quality or throughput.

Read-only closeout observed 47 live Evidence items, zero live code jobs, generation 1 disconnected,
generation 2 healthy and all six existing Kubernetes Deployments ready. No deployment was replaced
or live route claimed in this step. No new canonical-delivery/webhook qualification is claimed.

## Remaining closure gates

1. Durable, restartable bounded provider tree/blob acquisition, including source provenance,
   backfill/live overlap, unchanged-blob reuse, commit advance and interruption recovery.
2. Approved activation/live refresh → derived scheduling → supervised code jobs, dedicated
   source-scoped role, exact release/DB/secret/storage configuration and real S3 recovery.
3. Managed PR-head snapshot/overlay creation and retirement from complete current open-work inventory.
4. Locked local embedding runtime/artifact injection and representative complete-only vector upgrade,
   checkpoint/restart/resource qualification under unchanged ceilings.
5. Exact Evidence-selected code retrieval through final pre-Think composition with current provider
   and employee access, concurrent revocation, reconnect and tenant isolation.

These remain internal integration/qualification work. No additional App authorization is currently
needed. Target cloud/model-artifact provisioning is a deployment input; domain/Cloudflare remains
explicitly deferred. The overall completion PR must remain open until its wider gates close.
