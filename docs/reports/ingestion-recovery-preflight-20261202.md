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
