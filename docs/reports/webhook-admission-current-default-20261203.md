# Webhook admission and current-default indexing — December 3

Requirement: incomplete declared HTTP input must not reach a provider handler, acquire raw custody,
wake acquisition or return a successful acknowledgement. Correct framing of the same request must
complete through the native boundary. Connection/thread and TLS/header/body input reads must be
bounded, preserving signature, authorization, replay, custody and publication controls.

The native RED returned 204 for incomplete declared requests on all 8 configured route shapes.
Those handlers had already run. Application body bounds and signatures alone did not establish
complete HTTP framing. The candidate now returns 400 with content-free resend instructions before
dispatch; resending the exact original body with complete framing succeeds on every route shape.

## Affected owners and lifecycle

The only managed HTTP producer is build_webhook_ingress_server_v1, consumed by
compose_environment_source_webhook_role_process. That composition binds Ashby, Figma, GitHub,
Fireflies, Grafana, HiBob and Slack exact routes, plus the explicit Notion setup nonce prefix.
WebhookIngressV1 performs exact/nonce routing and bounded headers/body handling. Source handlers
then verify provider signatures/current authority, seal raw objects, confirm transport where
required and/or issue native acquisition wakes before acknowledgement. Notion configured signals
remain audit/control only; this change does not make them canonical content.

The builder now reuses BoundedIngestionHttpServer, the existing operator/broker admission owner:
8 active handlers, 10 seconds absolute input admission, excess connections closed before parsing.
Complete header/body input cancels the admission timer before application/provider work, leaving
existing handler/custody budgets unchanged; the slot remains held until response completion. An
incomplete body returns 400/text instructions before the application, preserving the original bytes
for explicitly corrected retry. Existing signature/header duplication, response framing/size,
method/path, approved internal wildcard and external TLS ownership rules remain unchanged. No
TLS listener or configurable admission policy is introduced for the internal webhook server.

Modified: shared webhook builder, focused HTTP/native tests, the existing admission Make target,
reviewed Makefile input fingerprints, runbook and learning records. Added: this proof report and
private failure/resource receipts. Superseded: direct unbounded ThreadingHTTPServer construction
in the webhook builder. The shared implementation itself is unchanged; operator/broker behavior
and prior assertions are retained. No compatibility alias or duplicate server path remains here.
No schema, migration, dependencies, source grants/generations, application settings, credentials,
provider code, deployment, worker budget or paused-run state changed. No full company database
copy, retention/deletion operation or unattended scheduler was introduced.

Remaining native listener inventory: GitHub probes, standalone trial/Telegram builders and local
qualification HTTPS router do not inherit this change. No blanket HTTP/public-edge qualification
is claimed. Raw normalization, canonical/pre-Think publication and current-read fences remain
owned by their existing unchanged components; no Think or route release is enabled.

## Executed proof

- 36 focused component/composition checks pass, zero skips: the complete webhook ingress and managed
 webhook composition files plus the two new webhook header/body trickle cases in the shared admission
 test. All 8 route-shape corrections execute through real sockets; the Notion case uses the actual
 opt-in nonce-prefix matcher. After strengthening that binding, those8 correction cases pass again.
- 3 native nonowner PostgreSQL cases pass, zero skips: both configured Notion metadata profiles and
 the actual optional runtime/bootstrap/public nonce/custody composition. A signed partial body
 returns 400 with no raw write; the configured nonce path also preserves its exact acquisition cursor
 before correction. The same signed body then completes raw custody/native wake and safe replay.
 Cold handler reconstruction, signature/tenant/entity rejection, pause/successor/late-authority
 controls and approved protected configuration remain intact. Actual managed environment composition
 also executes the unchanged nonce route through the real server/factory with fixture transports.
-Connection cap, absolute header/body trickle expiry and released-capacity corrected success use
 the unchanged shared owner. Existing ACK-after-handler, secret-free 503, challenge response, duplicate
 headers and path/response bounds remain asserted. Provider semantics are not requalified by these
 shared socket tests; no unrelated source-handler or frontend suites were run.

The native fixture creates only empty isolated PostgreSQL databases and least-privilege roles.
Its identity/client checks retire each owned database/role; final catalog has no fyralis_test_* or
fyralis_pr1c_* database. Raw/Kafka transports in proof are in-memory substitutes, not live S3/Kafka
or provider acceptance. An initial private launcher assumed a password field in the existing
passwordless local DSN and stopped before creating a test database. The corrected launcher retains
that existing authentication mode rather than changing credentials. Failed RED/setup receipts and
historical data remain preserved. No skip is counted as proof.

make test-ingestion-http-admission adds the four affected webhook/native test files; all old recipe
bytes and selectors survive. Exact removal of those four added lines reconstructs Makefile at
3d479054 byte-for-byte. The 168 full-Makefile input records across 14 existing guarantees are reviewed:
only their Makefile hash/review fields change, and all other manifest fields/bytes are preserved.
The affected IDs are the same 14 listed in [the prior admission review](jira-broker-admission-20261203.md);
the new review receipt lists each ID. Test bodies/parameters/assertions/fixtures and guarantee
membership were not refreshed. Static consolidation and scoped Ruff/format/whitespace pass. make -n
verifies selector wiring; the larger aggregate was not redundantly rerun. Prior operator/broker
receipts remain valid because their runtime owner is unchanged and original cases are retained.

Private receipts under /home/sarthak/fyralis-live-qualification/production-foundation-20261201:
webhook-admission-red-20261203.xml, webhook-admission-component-20261203.xml,
webhook-admission-route-correction-20261203.xml, webhook-admission-native-20261203.xml,
webhook-admission-makefile-review-20261203.json and webhook-admission-consolidation-20261203.txt.
The component/provider-free native framing/correction gate passes. The candidate is not deployed,
public-edge/load qualified or a complete production readiness result.

## Current-default indexing: confirmed memory failure

The existing versioned current-default checker refused qualification at its unchanged zero-restart
gate. At 04:43:43 UTC the model job had reclaimed attempt 2, cache 58,130 and no published vectors.
Kubernetes reported the previous termination as Error/137 and the new container's memory.events
had no OOM. This was initially retained as unclassified; the bounded kernel-journal read supplies
the missing cause, rather than inferring OOM from the exit code.

At 04:38:13 UTC (10:23:13 Nepal), the kernel records a parent-pod memory cgroup OOM killing fyralis,
with the exact terminated container ID from Kubernetes. A second kernel interval is retained for
04:46:48 UTC. The parent cgroup survives child container restart: at 04:51:14 UTC it reports memory.max
2,147,483,648, memory.peak 2,148,098,048, oom_kill 4 and oom_group_kill 2. Those event counts are not four
worker restarts; Kubernetes reports 2 restarts. Current-container counters reset and cannot dismiss
this retained parent/kernel evidence. First attempt failed natively as lease_expired; attempt 2 was
still recorded RUNNING at that observation after the second physical termination.

Current visible lexical head remains 85,181 chunks/0 published vectors, with 58,130 global cached inputs
and no observed cache advance during these samples. No percentage or inference/publication progress
is claimed from those cache/lease counts. All 56 explicit local Think/release settings remain false;
code limits remain 2 CPU/2 GiB. No restart, allowance increase, policy change, model/branch repin or
manual job-table edit was performed during this turn. Native automatic attempt recovery preserves
its history, but does not qualify sustained operation.

The actual image is code-lease-recovery-v1, image ID beginning 559ea0ff3d32. Reading files through the
node runtime, without launching an extra process inside the constrained worker, proves the active
service.py and embedding.py match repository bytes. Their hashes are respectively
f2feb8b7111b419b97ff58490ab14363a203a4ee5f34d0e3eac04e7ddbaa3abc and
c0a7e30b8bc3e4bc8ce7e26e7651f057030dbfcdf8b2c83dc9f1624a50cdc993.
This failure is not explained by an obsolete service/embedder copy. Existing streaming digest/cache
reconstruction and single-input model execution are already present; do not repeat those historical
repairs or silently reduce model length/coverage, change identities or increase resources.

Affected memory operation: native current-default claim/custody materialization, cached/new graph
reconstruction, canonical graph/input preparation, cache matching, pinned model execution and
checkpoints, atomic graph/vector promotion and fresh-authority native reads/restart. The kernel
locates the resource failure, not its precise allocation stage. Repository code retains raw inventory,
typed graph and canonical embedding inputs before inference, but this inspection is not stage
attribution. Profile the retained 85,181-chunk operation at its actual owner before an allocation
repair, then prove the same successful complete operation under the same 2 CPU/2 GiB limits. A helper
memory reduction, tiny fixture, cache growth or passing component count cannot close that gate.
No memory optimization patch or performance qualification is claimed here.

Evidence: current-default-restart-observation-20261203.json,
current-default-kernel-memory-20261203.txt, current-default-second-kernel-memory-20261203.txt and
webhook-turn-github-memory-proof-20261203.json. The older pending preflight and failed attempt
receipts remain historical evidence; the new finding supersedes any assumption of healthy sustained
indexing or unclassified current restart. Earlier December 2 exits are not retrospectively classified
without matching kernel evidence.

## Remaining gates

Current-default 2 GiB memory repair and complete vector/input/native-read/restart qualification remain
OPEN. Other listeners, exact candidate rollout, representative load, restore failure domains,
retention/backfill decisions and cloud/provider/account acceptance remain separate open work.
Agreed 15-minute freshness, zero loss after durable acknowledgement and one-hour recovery are targets,
not passed by these component checks. Think/model search, employee serving and route release remain
disabled/deferred. Historical migrations, captures, caches, grants and failed receipts are preserved.
