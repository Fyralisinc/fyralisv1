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
