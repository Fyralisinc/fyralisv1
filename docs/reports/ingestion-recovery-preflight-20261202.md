# Identity-checked local ingestion recovery — December 2

Requirement: recover the original object store after Docker address reassignment without
forwarding storage credentials to another service, mutating source authority or weakening fences.
The read-only takeover observed the original retained container/mounts at a changed address;
the configured address belonged to the fresh-onboarding MinIO. Existing credentials returned403
there and200 at the original service. Poll also fenced generation2 HEALTHY→ACTION_REQUIRED.

Affected producers/consumers: the local recovery CLI produces endpoint/Kafka/database host patches;
GitHub code uses explicit Secret references while poll/raw/Evidence/webhook use envFrom. Existing
scanner covers both plus init containers. All four CLI namespace profiles now require trusted
prior identity evidence. All three current caller runbooks document it. Source lifecycle, custody,
normalization, canonical owners, publication, job leases and durable cache paths are preserved.

Added mandatory --object-store-identity, retaining the original full Docker ID and Mounts array.
Verify exact identity/mounts/running state before authenticating only to the proposed original
service, with existing explicit credentials, no ambient fallback, three-second connection/read
bounds and no SDK retry. Bucket HEAD is read-only. Recheck identity/address immediately before
apply. Failures return content-free guidance without provider exception contents. No failure
patches a Secret or restarts a workload. The receipt records preflight success without secrets.
This remains an explicit recovery command, not continuous reconciliation or an atomic transaction
across Docker/Kubernetes; movement after the final check remains an operational limitation.

Executed proof:

- Before implementation the new CLI regression failed because the identity contract was absent.
- Eleven focused tests pass: five retained helper laws and six CLI cases covering success,
  changed container ID, changed mounts, denied credentials, empty credential and address movement.
  Each failure makes zero mutation calls and then completes after explicit correction through the
  actual CLI apply branch; both envFrom/raw and explicit/code consumers restart. Second apply is
  a no-op. Docker/Kubernetes/S3 calls in these tests are substituted; no live restart is claimed.
- Real original-service HEAD/dry run passes, applied=false. Proposed changes include S3 endpoint
  and Kafka-proxy IP, affecting github-code/evidence/poll/raw/webhook. No database patch proposed.
- Scoped Ruff/format and whitespace checks pass. No unrelated application suites rerun.

Private receipts: production-foundation-20261201/identity-preflight-tests-20261202.xml and
identity-preflight-20261202.json under /home/sarthak/fyralis-live-qualification. The original
secret-bearing identity snapshot remains private. No tenant content or credentials enter Git.

Lifecycle: modified one existing script, its tests, three caller runbooks and learning records.
Retired name/address-only admission now; no deprecated bypass, second architecture or future
cleanup flag. Preserved historical receipts/migrations, provider credentials, source generations,
jobs, caches and closed-PR retirement. No runtime module, schema, migration, dependency, resource,
model, database copy, feature flag or deployment change. No data deleted. Rollback of the tool
must not silently restore unsafe admission; retain the new checks or stop using the older CLI.

Remaining: no live --apply, provider verification, source activation, model call or indexing
continuation executed. Native correction, final vectors/current-read audit and managed restart
remain OPEN. This component/provider-free plus live read-only preflight is not complete recovery,
unattended reboot safety, sustained operation or production qualification. Existing quantitative,
release, source-profile and external deferrals remain unchanged.

## Live transport correction — December 2, 13:00 Nepal time

Applied the verified existing CLI in fyralis-github after a fresh read-only check that generation2
was still ACTION_REQUIRED and installation enabled/pause flags were unchanged. The original named
PostgreSQL and Kafka dependencies were running. The trusted original S3 ID/mount/credential check
passed. Changed only transport-runtime FYRALIS_RAW_S3_ENDPOINT_URL and LOCAL_KAFKA_IP; replaced
code, poll, raw, Evidence and webhook deployments. A second real dry run authenticates successfully
and reports zero changes/restarts. All seven GitHub Deployments are Ready at the final observation.

Post-apply comparison proves every Secret field hash is unchanged except those two transport fields,
and every Deployment spec matches the before snapshot except its restart annotation. Code stays
2CPU/2GiB; Think/routes stay false. Lifecycle and installation flags are unchanged. Attempt35 and
its December1 timestamp, cache40,242 and56,735chunks/0vectors remain. The native worker reconciled
the fenced source by changing head visibility from true to false; this is correct current-authority
denial, not loss of the retained graph. No manual job/lifecycle SQL, new generation, activation,
provider verification or embedding inference was performed. Initial broker connection-refused lines
during startup are retained; Ready is not a sustained delivery/freshness claim.

Private evidence in the same production-foundation directory: transport-apply-before-20261202.json,
transport-apply-20261202.json, transport-noop-20261202.json and transport-after-20261202.json.
The before snapshot is private; do not commit its deployment configuration. No new database/copy,
image, schema or credentials. No historical data or evidence removed. Rollback to stale IPs is not
a safe recovery; if dependency checks regress, keep source admission fenced and reconcile verified
identity again. Native verification/canary/review/activation and full publication/restart remain
open, with explicit approval requested because activation resumes local model inference.

No executable repository behavior changed in this live step; the prior eleven focused checks are
reused. Scoped documentation review/whitespace checks suffice for these record updates.

## Authorized native source recovery — December 2

Human explicitly approved native verification/canary/review/activation and resumption of the
existing local embedding campaign at2CPU/2GiB, without paid calls, new consent or allowance changes.

The first authenticated HTTPS attempt correctly stopped before credential delivery because the
local localhost certificate expired November21. Retained the original certificate privately,
renewed only the certificate for30days with identical localhost/127.0.0.1 names and the same key,
verified public-key equality and unchanged Secret tls.key, updated the existing host trust file and
local-tls tls.crt, and replaced its sole Deployment consumer github-onboarding. No TLS verification
bypass, provider credential rotation, new listener service, image or source generation. The old
certificate is superseded for active use and preserved as evidence. A temporary loopback-only
port-forward was closed after recovery; no new unattended process was installed.

Using the existing operator bootstrap through verified TLS and actual hub/mounted source HTTP,
POST recover→canary→ready→activate each returned200 after native redirect. Generation2 advanced
ACTION_REQUIRED→SCOPE_SELECTED→CANARY_PASSED→READY→ACTIVE, then the managed supervisor recorded
HEALTHY. At each step selected scope, authority reference and secret reference matched the original.
No direct lifecycle/job SQL edits. The original expired attempt35 terminalized FAILED/lease_expired;
native attempt36 RUNNING renewed its lease. Current lexical head became visible again under fresh
authority, retaining56,735chunks; cache started at40,242 and published vectors remained zero.

Reused the reviewed default-only qualification class and closed-PR retirement proof, redirecting
helper output into new versioned private evidence rather than replacing older receipts. The exact
reviewed default commit and source flags match. All12 retained closed-PR snapshot views reject
lexical/semantic reads before inference; no retired PR work was resumed or cancelled in this step.
Worker has zero pod restarts, no observed OOM kill, and two inference threads at the original limits.
Native recovery is live-provider HTTP proof; it does not qualify all-source, production or model
search_code behavior. Full vector publication, exact chunk/input/vector current-read audit and
final managed restart remain OPEN. The existing managed worker continues the authorized campaign;
no completion finisher or automatic restart observer was launched.

Private evidence under production-foundation-20261201: native-recovery-result-20261202.json,
native-retirement-after-recovery-20261202.json, recovery-completion-finisher-memory.json,
expired-localhost-20261121.crt and localhost-renewed-20261202.crt. Recovery scripts contain no
embedded credentials; HTTP bodies and cookies were not retained. No database copies or historical
captures/receipts deleted. Current-source correction reuses the prior native regression witnesses;
no executable repository behavior changed, so unrelated suites were not rerun.

Bounded post-recovery observation at09:22:28UTC (15:07:28Nepal): cache advanced40,242→40,250,
attempt36 RUNNING with renewed lease and HEALTHY source. Current visible lexical head retains
56,735chunks/0publishedvectors. native-progress-result-20261202.json preserves timestamped samples.
This proves a new durable checkpoint, not complete publication or sustained throughput. Final
Secret-hash comparison permits only the two transport fields and tls.crt; provider credentials and
tls.key are unchanged. All seven Deployments Ready; native-recovery-preservation-20261202.json.
No new reusable engineering rule or design choice: existing expired-certificate and source-review
controls operated correctly, so decisions/learnings are unchanged in this operational closeout.
