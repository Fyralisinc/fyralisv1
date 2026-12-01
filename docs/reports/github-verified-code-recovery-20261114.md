# Verified GitHub recovery and explicit code coverage — 2026-11-14

Status: **verified source recovery, explicit file coverage and positive live acquisition restart
gates pass; full repository blob backfill/index qualification is still in progress**. Think and
route release remain disabled. Domain/Cloudflare remains deferred. No new App, provider data write,
model call/download, permission increase or acquisition-ceiling increase was needed.

See the [versioned receipt](artifacts/github-verified-code-recovery-20261114.json) and
[v6 matrix](artifacts/design-partner-source-readiness-20261114-prethink-v6.json). They replace the
previous current-state claim that GitHub remains ACTION_REQUIRED, while preserving that failure
and the [earlier report](github-durable-code-20261114.md). All-source Phase 4 remains open; these
gates do not certify a completed code index, embeddings, cloud deployment or design-partner use.

## Requirement and affected-path inventory

Recover only the currently reviewed GitHub installation after fresh provider verification, fresh
bounded work capture and explicit approval. Never treat metadata discovery, a pod restart or a SQL
state edit as reauthorization. Preserve the old failure and do not resume a human-paused generation.
For large files, retain exact bounded metadata instead of silently omitting paths, downloading beyond
limits or rejecting every otherwise usable repository. Prove successful correction through native
boundaries, and exercise real acquisition checkpoints across Kubernetes replacement.

Affected producers and consumers reviewed before implementation:

- Issuance/authority: App JWT discovery, installation identity/owner/read permissions/events,
  exact installation-token permissions/repository discovery, mounted key/verifier references,
  persisted disabled/enabled authority, latest generation and lifecycle transition CAS.
- Approval/publication: source-owned bridge, guided wrapper, authenticated Sources/CSRF routes,
  canary custody/cache, canary review/activation, poll/raw/webhook/current-access/pre-Think readers.
- Code: native repository/branch/tree/blob producers; durable file/request/checkpoint rows;
  materialization, upstream receipt, immutable snapshot/index-job handoff; PR scope interpretation;
  CocoIndex and lexical/minimal-tree consumers. Code remains derived context, not canonical Evidence.
- Recovery/operations: all seven active lifecycle-reading role images, native code role's nonowner
  grant/RLS policy, Kubernetes replacement, migration bundle/hash/wheel contracts and private proof.

Added a private in-process local code readiness endpoint, one nullable exclusion column and its integrity constraints in forward migration
`retrieval/011_github_code_coverage.sql`, plus recovery methods/forms and fresh recovery-canary
namespaces. Modified bounded acquisition/coverage custody and its blob transport decoder. Bundle
count is 227; every one of the 226 historical SQL hashes is unchanged. No new canonical schema,
queue, index owner, model credential, Helm activation, provider webhook or public endpoint was added.

Superseded the unconditional oversized-file rejection for **new durable policy-bound captures**
and JSON/Base64-only blob acquisition for **new managed reads**. Preserved strict legacy captures,
all failed/superseded receipts, old canary custody, applied SQL, SDK JSON defaults and supported
explicit one-shot APIs. Old sealed JSON/Base64 blobs remain verified/readable alongside new raw
responses; this is intentional immutable-custody decoding, not a second automatic producer.
Nothing historical was deleted. Owner: ingestion/root; explicit helper retirement remains under
the prior consumer-migration/parity gate in TODO.

## Verified recovery behavior

`ACTION_REQUIRED` can return only to `SCOPE_SELECTED`, never directly to active. This is offered
only for a previously active/healthy generation with a configured fresh verifier. Failures from
paused or incomplete setup retain their disconnect/reconnect path. The bridge checks exact saved
active/disabled authority and reviewed scope, discovers the current App installation and verifies
identity, owner, permission/event contract, then obtains a fresh scoped token and repository
inventory. Changed installation identity requires successor reconnect. Any failure preserves the
fence. Persistence rejects stale transitions; recovery checks the latest generation too.

Successful verification clears the old canary count. A recovery-specific directory named by its
persisted review sequence prevents reuse of the original cached sample, while allowing restart
within this new bounded attempt. A fresh canary, review and activation are still required. The
normal administrator authentication, Origin, CSRF and installation-generation checks protect the
new `/sources/github/setup/recover` action. The onboarding page also explains metadata-only file
exclusions and links directly to GitHub's file-access documentation.

Executed the actual authenticated HTTP flow inside the deployed onboarding pod:
`recover → GitHub scope saved → canary → GitHub canary passed → ready → GitHub is ready → activate`.
The same generation 2, installation 181840899 and repository 1353755231 were retained. Fresh canary
count is three. The native poll role marked generation 2 healthy. Its old unexplained transition
remains in history; fresh successful verification does **not** reconstruct or establish its cause.
No direct lifecycle SQL reset, provider uninstall, App recreation or new consent occurred.

## Explicit file coverage and transport

The durable coverage policy inventories every supported regular-file path, Git blob SHA and
declared byte size within the existing repository/PR scope and resource/byte ceilings. Files
above 1,000,000 bytes are recorded with `file_too_large`; no blob request is scheduled for them.
Their sizes still count toward the existing 2,000,000,000-byte total inventory ceiling. Malformed
sizes, truncated trees, unsafe paths and unsupported modes remain failures, not exclusions.
Repositories with no content within the ceiling cannot publish an empty successful snapshot.

Completed content acquisition seals a versioned coverage manifest containing the policy digest,
repository/commit/tree/scope, full file metadata/exclusions and exact sealed response references.
Its digest feeds the existing upstream custody receipt and snapshot/job handoff. Materialized bytes
exclude oversized paths; no fake file, placeholder content or fabricated content hash is created.
The full inventory and content snapshot are distinct. PR manifests explicitly say `changed_paths`;
they cannot claim complete repository content. Acquired-file counts also differ from syntax-selected
indexed-file counts. The final manifest remains unsealed until this live acquisition completes.

The real inventory also contains an 850,849-byte file: its Base64 representation alone exceeds the
unchanged 1,048,576-byte HTTP ceiling despite fitting the index ceiling. GitHub supports
`application/vnd.github.raw+json` for blob reads under the existing Contents read permission.
New managed blob requests use it, restricted to exact repository/blob paths, without changing the
other JSON endpoints or budgets. Both exact raw bytes and historical JSON/Base64 responses must
match the expected size and Git blob SHA before checkpointing/materialization.
See [GitHub's Get a blob contract](https://docs.github.com/en/rest/git/blobs?apiVersion=2022-11-28#get-a-blob).

The complete real metadata walk contains **4,778 files / 91,483,760 declared bytes**, with two
oversized exclusions totaling 4,833,235 bytes. All 588 tree requests completed. The excluded files
have no blob tasks. There are 4,016 distinct eligible blob tasks, shared across repeated file hashes.
The managed role is acquiring these bodies; metadata completeness is not body/index completeness.

## Executed proof and remaining gaps

| Requirement | Affected boundary | Executed proof | Remaining qualification |
| --- | --- | --- | --- |
| Verified recovery | Authenticated HTTP → fresh App/scope reads → new canary → approval → durable lifecycle | Real provider flow reaches healthy generation 2; fake-provider/native PostgreSQL tests reject suspended/changed installations, expired credentials and removed scope, then complete after correction and restart | Original failure cause remains unknown; target-cloud admin/session/log custody not qualified |
| Preserve fences | Lifecycle/bridge eligibility and CAS | Paused origin, wrong authority and stale generation cannot recover; canary/approval cannot be skipped | No broader employee ACL/cloud claim |
| Explicit coverage | Tree metadata → file rows/exclusion → raw manifest → snapshot/job | Mixed oversized/in-limit capture survives restart; original strict failure explicitly retried under policy reaches actual CocoIndex/index completion; negative sizes/boolean sizes/over-total inventory still reject | Full real body capture/final coverage manifest/index are still running |
| Size-safe transport | Exact blob GET → raw custody → Git verification → staging | 850,849 raw bytes pass within the 1 MiB ceiling; old Base64 fixtures/custody replay still work; actual 850,849-byte managed S3 body digest/Git SHA verified | Full remaining body backfill/index pending |
| Actual metadata restart | Native code pod → PostgreSQL checkpoint | Forced pod replacement advances the same acquisition from 4 to 6 responses and retains every earlier reference | Metadata proof alone is not code-content/index proof |
| Actual body restart | Native code pod → raw S3 body → PostgreSQL checkpoint | Forced replacement advances from 26 to 36 blobs; all 36 actual S3 body digests and Git SHAs verified | Full remaining blob backfill and final snapshot/index/replay pending |

Scoped checks: 68 affected tests passed in 109.96s; the later 31-test boundary selection passed in
50.08s after PR/recovery eligibility corrections; three explicit metadata-bound tests and four
final UI policy/native recovery tests pass. Selections overlap and must not be added as a unique
total. Ten migration/release/wheel checks passed in 35.64s. Ruff and mypy seven affected source
files pass. The corrected reviewed-scope removal case also passes (1 selected test); its failed
inventory now removes selected repository 501 rather than unselected 902. No all-source or model/Think qualification is inferred from these checks.

The first updated acquisition test correctly failed its old five-write assertion: the sixth write
is now the explicit immutable coverage manifest. The correction test initially expected the
scheduler to swallow a permanent legacy-policy failure; the real runtime catches it after durable
failure persistence, so the fixture now checks that boundary before explicit retry. Preserve these
lessons rather than treating a rejection assertion as successful correction. Positive native
correction, actual index completion for the bounded fixture and actual provider restarts are separate
proofs.

## Deployment and current position

All lifecycle-reading roles were updated to v5 before any recovery transition; old readers would
reject the new transition during restore. The code role now uses v8 (v6 introduced raw blob transport; v8 corrects running-process
readiness), and onboarding v7 includes the coverage explanation. Unchanged Kafka proxy containers retain v2.
The code role uses the same nonowner DB login/Secret/private-key-only projection and separate code
bucket; no Kafka, webhook, model or Kubernetes API credential was added. The local qualification
tick setting returns from one request to the existing native default of ten, still within the
unchanged 1,000-request ceiling; the five-second role cadence is unchanged. Seven Deployments are
ready. These are development images, not signed target-cloud release proof. The authenticated tests
consumed a one-use local bootstrap; onboarding was restarted afterward to leave the existing
bootstrap available again. Its credential value was neither changed nor emitted. Local operator
sessions are process-bound, so reopening the UI after rollout requires that existing bootstrap.

Canonical custody remains 47 Evidence items and 47 pending routes, with aggregate SHA256
`5a831cf6ed04f51e72d6f7607035e7f3a3c39bf74d41db2da4fa8c10e6dc249b` unchanged.
Forty-three items again pass the current native authority function; the four superseded revisions
remain fenced. This is a read check, not route release or Think execution. The new acquisition
retains its predecessor's failed receipt and committed raw references; its latest progress is in
the versioned receipt/private run. Zero live code jobs existed at the recorded snapshot because
all eligible bodies must finish before handoff. Backfill remains under Kubernetes supervision.

Next: observe full body completion, inspect sealed coverage/snapshot custody, qualify actual
CocoIndex/lexical/minimal-tree delivery and replay. The actual 850,849-byte raw blob has now been
verified from managed S3 custody: 850,849 raw bytes versus 1,134,468 Base64 bytes, with exact
Git SHA and custody digest; no additional GitHub request was required. Full backfill is running
work, not an external approval blocker. Unchanged-head refresh still starts a new bounded
acquisition after the existing five-minute interval; avoiding unnecessary full reacquisition, and branch-revert/current-head qualification,
remain internal follow-on work. Live PR lifecycle/advanced overlay identity, pinned Jina
runtime/artifact/resource qualification, employee-current-access retrieval, target-cloud Helm/IAM/
KMS/admin/monitoring and new code bucket/login/Secret restore remain open. Domain/Cloudflare stays
deferred. The earlier collaboration restore proof does not qualify the new code adjunct. No overall
design-partner claim or completion PR merge is justified yet.


## Long-running readiness regression and correction

Final live review caught false-unready code status: the pod had zero restarts and acquisition was
still advancing, but a fresh native CLI import took 10.0459 seconds; the full successful probe took
10.8978 seconds, exceeding its ten-second Kubernetes timeout. This repeats the earlier import/
probe failure family; simply increasing that timeout again would not address the startup overhead.

The local launcher now serves `/ready` on private pod port 8799 by invoking the **running**
`RoleProcess.probe(ProbeKind.READY)`. It uses the existing current database/raw-bucket/code-bucket
checks and shutdown callback. Only the code startup/readiness hooks changed to HTTP. No Service,
public route, provider call, credential, schema or source-authorization behavior changed. Removed
code's ready-file producer and repeated CLI import path; other roles' existing markers and the
operator CLI are deliberately preserved. The health endpoint emits only ready/not-ready, returns
503 on dependency failure/exception, and closes with the worker. A stale marker cannot make it ready.

A scoped regression test proves false/error→503 and recovery→200 with listener cleanup. On the real
v8 pod, four native checks took 25–32 ms during body acquisition; checkpoints advanced 2,430→2,443,
Kubernetes marked the pod ready, and restart count remained zero. All seven Deployments are ready.
This is a measured local window, not an SLO or lower-failure-incidence claim. The target-cloud
signed-release/Helm health/configuration composition remains unqualified and must carry a worker-
owned probe rather than reintroduce repeated heavyweight CLI startup.
