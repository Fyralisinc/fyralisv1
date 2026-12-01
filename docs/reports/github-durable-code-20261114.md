# Durable native GitHub code acquisition and managed scheduling — 2026-11-14

Status: **bounded acquisition and managed default/PR core qualified locally; representative live
completion remains blocked**. Think and route release remain disabled. Domain/Cloudflare remains
human-deferred. No provider write, model call/download, permission increase or ceiling increase.

The [sanitized receipt](artifacts/github-durable-code-20261114.json) and
[v5 source matrix](artifacts/design-partner-source-readiness-20261114-prethink-v5.json) supersede
current-position claims in v4, preserving all historical proof. All-source Phase 4 remains active;
this is not design-partner or cloud-production closure.

## Requirement, affected paths and replacement lifecycle

An approved repository must be recoverable across bounded native acquisition ticks, then enter
the existing immutable snapshot/durable code-index pipeline. Default and PR scheduling must use
current source authority, remain derived context and preserve the sole canonical Evidence owner.
The previous one-shot repository-wide request budget violated representative acquisition needs.

Inventory before implementation included App JWT/installation-token issuance and refresh,
default-branch/tree/blob producers, PR metadata and changed-file pagination, source lifecycle and
poll supervision, raw object custody, snapshot staging/custody, durable index jobs/leases/attempts,
CocoIndex/minimal-tree/lexical readers, overlay registration/retirement, native role composition,
database grants/RLS, release inventory and local Kubernetes/Helm wiring. Shared typed transport
errors affect both new acquisition and the existing GitHub polling supervisor, so both are updated.

- Added three acquisition tables, durable per-request checkpoints, a source-scoped scheduler and
  the native `code-index` role. Added separate local code bucket/database login/Secret/Deployment.
  Three forward migrations bring the bundle to 226; all 223 historical SQL hashes are preserved.
- Modified existing code worker shutdown recovery, code intake branch role, GitHub HTTP/token
  transient classification, shared supervisor retry deadlines and safe permanent-error logging.
  Updated grants, release role policy, default-off Helm catalog and exact-role tests/fixtures.
- Superseded one-shot capture **for managed runtime use**. The managed role imports only the durable
  acquirer; explicit native/trial helpers remain supported explicit APIs. Owner: ingestion/root;
  remove these only after supported explicit consumers migrate and managed lifecycle/recovery
  parity is proved. No parallel automatic writer or new canonical publication path was introduced.
- Preserved existing snapshot/index/lease/overlay/canonical owners, historical migrations, failed
  responses/receipts, older reports and explicit readers. No public canonical event schema changed.
  Nothing historical was deleted. Applied 009 is preserved; receipt integrity is corrected by 010.
- UI is unchanged. Cloud activation, pinned model runtime and advanced overlay identity remain
  unimplemented/unqualified, explicitly tracked as open work rather than compatibility promises.

## Implemented behavior

Each tick has a fresh HTTP request budget, including retries. Each provider response is sealed
under a deterministic raw V3 object key before a row-locked checkpoint commits. A crash between
object seal and transaction commit reuses the sealed bytes without another provider GET. Tasks,
files and response digests live in PostgreSQL; local staging is disposable. Tenant/source/generation
and current authority are checked before scheduling, reads, materialization and job handoff.
An old generation waiting for a scheduling lock cannot supersede its successor.

The walk uses exact nonrecursive Git trees, verifies commit/tree/blob identities and retains
existing response/file/inventory ceilings. It can exceed 1,000 total requests across ticks without
raising any single-tick budget. Materialization verifies immutable references and bytes; transient
failure removes temporary staging. Explicit audited retry preserves the failed acquisition/raw
receipt and allocates a new acquisition identity instead of overwriting bad sealed bytes.

Scheduling refreshes approved default branches and uses only the latest **complete** open-PR
inventory. Incomplete inventory cannot imply closure or fall back to an older complete cycle.
PR heads must belong to the selected repository; changed paths include rename origins, and final
head/base are reverified. Changed/closed revisions are superseded. The existing custody/index
handoff is idempotent across enqueue-before-checkpoint failure. Complete PR jobs register overlays
only after native canonical PR Evidence and current authorization resolve; complete closure retires
them. Code remains retrieval context, not independent Evidence/State authority.

Transport/provider-limit errors defer with the provider retry deadline. Credential, authority and
unclassified content failures remain fenced. Owned index jobs interrupted during graceful shutdown
are requeued with the interrupted attempt retained; leases fence stale workers after hard failure.
Only exact index transport failure classes automatically retry. No restart clears source fences.

## Executed proof and limits

| Requirement | Affected path | Executed proof | Qualification limit |
| --- | --- | --- | --- |
| Bounded durable acquisition | HTTP → raw seal → PostgreSQL task/file checkpoint → staging | 1,018 loopback-provider requests; 1,003 files; more than 100 ticks; at most ten requests/tick; worker recreated at tick 50; exact complete materialization | Provider-free HTTP and in-memory raw store with actual PostgreSQL |
| Crash/replay and correction | Seal/commit, enqueue/checkpoint, failed capture, index attempt | No repeated GET after seal crash; same job after handoff crash; explicit correction succeeds; transient recovery and shutdown/restart complete | Fault-injected component/integration proof |
| Managed default/PR path | Scheduler → snapshot → durable worker → overlay | Actual CocoIndex lexical chunks/minimal tree; PR through native normalization/canonical grounding/sole authorization then overlay registration and complete-inventory retirement | Fake S3/loopback provider; single ordinary PR lifecycle |
| Authority/security | Native role, current source checks, nonowner grants/RLS | Tenant isolation, revocation between ticks, predecessor lock fence, source-scoped claims, canonical route UPDATE denied | Local service principal; not employee ACL or target IAM/KMS |
| Live acquisition | Current App → selected repository → raw S3 | Four committed real-provider responses; next tree sealed but rejected for 3,453,577-byte file exceeding 1,000,000-byte limit | No completed live snapshot, code index or PR overlay |
| Actual deployed recovery | `github-code` Kubernetes replacement | New ready pod UID; same failed acquisition/four references/source fence; pod database user nonowner with no route UPDATE | Failure-state preservation, **not** positive live cursor continuation |
| Release/contracts | Migration bundle/wheel/CLI and Helm role catalog | 10 selected release/packaging checks; two pinned-Helm/default checks; scoped Ruff/mypy | Local image, not signed target-cloud production release |

The final seven-module affected suite passed **121 tests in 102.64s**. Those tests include the
bounded acquisition, index worker, managed scheduler and shared transport/auth/supervisor boundary.
No unrelated suites, Think execution or live model proof is implied.

Initial fresh-schema proof caught duplicate RLS policy creation; the fresh/upgrade RLS migration
now creates policies conditionally. Partial receipt CHECKs admitted SQL UNKNOWN, so applied 009
was preserved and forward 010 plus rejection tests added. Frozen-clock replay exposed ambiguous
equal-time acquisition ordering; deterministic status ordering prevents duplicate retry jobs.
Predecessor scheduling now rechecks authority after waiting for its lock. An early PR test caught
the missing actual capture-digest handoff; positive native PR proof now covers it. The dev-specific
Docker ignore whitelist and ten-second native readiness probe corrected image/probe failures.
These failed approaches remain recorded rather than being treated as successful evidence.

## Actual deployment and current blockers

Applied 226 migrations after a protected database backup. Added the `github-code` Deployment and
loaded `managed-code-v4`; updated only the poll role container to that image for the shared retry
fix. Other role/proxy images remain intact. The code pod receives only its nonowner DB URI, exact
App private-key projection, selected object-store settings/credentials and onboarding config. It
receives no Kafka, webhook, model or Kubernetes API credential. Local MinIO credentials are still
broad local test credentials; this is not cloud least-privilege proof.

The live acquisition stopped on a legitimate oversized file. Do not ask customers to delete files,
silently omit them or increase budgets: deliberate bounded exclusion/full-metadata coverage is
remaining engineering work. Four committed references and the rejected raw tree remain intact.

Separately, generation 2 transitioned from healthy to `ACTION_REQUIRED` during this work. The old
supervisor did not persist the cause, so causality is unknown. Read-only App administration and
metadata-only discovery match installation 181840899 and repository 1353755231. This does not
authorize a forced reset or stale-snapshot acquisition. The fence remains; no new App installation
or consent requirement has been established. Future permanent supervisor failures now log their
safe class, but this cannot reconstruct the historical cause. Verified source recovery is open.

Canonical Evidence remains 47 items with unchanged aggregate SHA256
`5a831cf6ed04f51e72d6f7607035e7f3a3c39bf74d41db2da4fa8c10e6dc249b`;
all 47 routes remain pending; code jobs remain zero. Current-source admission is fenced, so older
live eligibility proof must not be described as currently active. Seven local Deployments are ready.

Remaining internal gates: resolve file coverage and verified source recovery; complete real-provider
capture/index and positive pod continuation; qualify PR shared-head/reopen/base-change identity
(the inherited overlay head-generation key does not cover these); pinned Jina plus locked runtime;
employee-current-access retrieval; target-cloud Helm config/mounts/egress, IAM/KMS and release;
code-bucket/database-role/Secret restore and representative resource/load/monitoring qualification.
The older collaboration backup proof does not cover this newly added code adjunct. Model artifacts
and cloud account are deployment inputs; no GitHub approval blocker is established by this run.
Domain/Cloudflare remains deferred. All-source readiness and final completion PR merge remain open.

Updated journey/current position, decisions, TODO, reusable learnings, completion plan, local runbook
and versioned matrix/receipt. Removed no historical migrations, failed evidence or supported explicit
API. The one-shot path is absent from managed composition; its explicit consumer cleanup remains
owned and gated as described above.
