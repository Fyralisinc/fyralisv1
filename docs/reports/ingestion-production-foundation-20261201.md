# Production foundation: baseline, operator boundary and GitHub recovery

Base: consolidated `3ae54d25`, including merged PR #25. This slice implements the approved
Phase 0 baseline and the single-operator authentication core; it does not close all production
phases. See [ordered plan](../plans/ingestion-production-closure-20261201.md).

## Requirement → affected paths → proof → gaps

### Phase 0

Define supported profiles and distinguish existing execution from missing/internal/external gates.
The plan inventories all 15 source families/17 capabilities and reconciles later Slack, Jira,
Discord and retrieval corrections with the historical v47 matrix. Merged implementation does not
mean production operation. Workload size, freshness, retention and RPO/RTO targets remain explicit
inputs to capacity/restore qualification; no performance or sustained-load claim is made here.

### Operator authentication

Violated requirement: the hub admitted a one-use bootstrap token into an unlimited in-memory
session, with no ordinary logout or re-login after expiration. Production operators need bounded,
revocable sessions and recovery without resetting connected sources.

Affected inventory: hub login issuance and session decoding; catalog/detail and all mounted source
reads/actions; source-owned CSRF checks; unauthenticated provider callbacks; runtime credential
selection; Helm values/schema/template; rendered deployment validator; native Jira composition;
the Miro test's internal CSRF reader; runbook and the named consolidation witness.

Added a salted PBKDF2-HMAC-SHA256 verifier using 600,000 iterations and the existing standard
library, with bounded input and a strict fixed format. Only the hash enters the deployment Secret.
Managed password login requires exact HTTPS origin and Secure cookies. Five admitted login
attempts per minute per process bound expensive checks. Session idle/absolute limits are 30 minutes
and 8 hours; successful login replaces prior sessions. CSRF/origin-protected logout revokes all
sessions. Restart invalidates cookies but allows ordinary re-login using the managed credential;
password rotation plus pod replacement revokes both old cookies and the compromised password.
Wrong-password feedback links to corrected login rather than requiring provider reconnection.

Runtime `admin_authentication=password` rejects missing/malformed hashes and mixed bootstrap
credentials before database/provider composition. The managed chart projects a password-hash
Secret and rejects old bootstrap configuration; the validator rejects a bootstrap downgrade.
Existing local qualification configurations retain the explicit `local_bootstrap` profile, now
with expiring sessions. No provider app/token/installation state is migrated by this change.

Executed: 74 focused checks pass, zero skipped. They cover the real hub handler, wrong password
→ corrected login → original action, idle/absolute expiry, logout, replacement login, restart,
password rotation, origin/CSRF and rate-limit recovery. A real loopback HTTPS server verifies its
certificate and completes mistaken/corrected password login and catalog read. Native PostgreSQL
Jira OAuth projection correction, selection, canary, activation and restart execute in both
authentication modes with original assertions retained. Miro composition and the Notion setup
chart profile remain covered. Existing stale/same-owner lease-recovery tests also pass.

Consolidation review: preserve every original assertion and original local-bootstrap input of
`pilot-source-oauth-projection-correction`; add a parameter exercising the same full flow with
production credentials. Only that reviewed test-body fingerprint changes. `make
consolidation-check` passes. No unrelated witness, fixture fingerprint or gate was removed.

The broader Helm file exposed two failures that reproduce on the unchanged parent: long release
name inspection assumes every valueFrom is secretKeyRef; malformed-environment mutation crashes
the existing GitHub bundle validator. These are not repaired or concealed here. Full release
validation remains open; the affected source-onboarding/Notion profile checks pass.

Limit: this is one deployment operator restricted to an operator network. It does not provide
enterprise SSO, MFA, employee identity, durable browser sessions or multiple replicas. Edge
connection/rate admission and actual cloud secret/identity qualification remain open. The running
local onboarding image is not upgraded by this slice; production mode is proved through native
composition and verified loopback TLS, not claimed as a deployed cloud control plane.

### Stale GitHub job

Violated operational requirement: an expired RUNNING lease and retained cache must resume through
the existing managed worker after dependency recovery, without job-table edits or weaker fences.

Affected paths: original MinIO container/data, transport Secret, both envFrom and explicit
secretKeyRef consumers (poll/raw/Evidence/webhook/code), readiness, native claim/reclamation,
embedding cache checkpoints and final publication. Existing reclamation already handles expired
leases; no scheduler repair or migration was necessary.

Observed original PostgreSQL reachable, but object endpoint pointed to MinIO's obsolete Docker IP.
Verified original container identity/mounts, changed only `FYRALIS_RAW_S3_ENDPOINT_URL` to that
container's current address, and replaced affected managed roles. The initial envFrom inventory
was extended to include the code role's explicit secretKeyRef before closing recovery. Private
before/after receipts preserve the inventory; provider credentials were not changed.

Executed live local result: code pod Ready at 2 CPUs / 2 GiB, inference threads=2. Attempt 34
terminalized as FAILED/lease_expired; native attempt 35 RUNNING with renewed lease. Cached inputs
grew from 40,042 to 40,130 at observation. Exact lifecycle/installation flags match the reviewed
default-only scope decision. Think and route release remain false. No direct queue/state SQL,
retry allowance increase, PR reopening or grant reauthorization occurred.

Full completion remains OPEN: current lexical head still has 56,735 chunks and zero published
vectors. Cache progress is not complete publication; retain the full input/vector/current-read
audit and final managed restart gate after completion. The existing managed worker continues;
no new unattended observer or model service was introduced.

Host networking also remains degraded: inotify limit reset to 128; kube-proxy fails and CoreDNS
is unready. Requested the previously used `sudo sysctl -w fs.inotify.max_user_instances=1024`
from the human because passwordless sudo is unavailable. Direct-IP indexing is progressing, but
that does not close provider DNS or reboot-safe networking. Existing onboarding crash-loop was
observed and remains a separate deployment recovery gap; its current JSON validates against this
candidate. No production-ready lab-health claim.

## Replacement and cleanup accounting

Added password verifier, bounded session lifecycle, baseline plan and focused regression inputs.
Modified hub/runtime/Helm/validator wiring, runbook and the reviewed witness. Superseded unlimited
sessions and production bootstrap Secret fields; deliberately preserved local bootstrap only for
local qualification, existing source connections, historical migrations/failed receipts and closed
PR retirement. No schema, migration, provider permission, package dependency, CPU/model pin or
Think change. Removed no historical data, captures, caches, jobs, receipts or database copies.
Temporary compatibility owner: ingestion team; remove local bootstrap only after local fixtures
and documented bootstrap users migrate to password mode and their native correction/restart
gates pass. No production chart path retains bootstrap authentication.

Private execution receipts: `/home/sarthak/fyralis-live-qualification/production-foundation-20261201`.
They include secret-bearing dependency snapshots and must never be committed. Scoped lint/format
and whitespace checks are required at closeout; cloud/provider-account gates remain deferred.

## December 2 handoff observation

After the human interrupted the turn and restarted the machine, the managed code pod is again
CrashLoopBackOff. Its latest failure is `RawObjectPermissionDenied` during object-store readiness.
Do not assume this is a real revoked credential or clear authority fences: re-verify the exact
original object-store endpoint/container, credentials and response after reboot first. Inotify
remains128. Durable job35 last updated December1 at15:20:43UTC; cache reached40,242 inputs.
Yesterday's recovery is an executed checkpoint, not reboot-safe recovery or complete publication.
No further runtime mutation occurred in the handoff turn.

Final admin rerun passes29 checks after content-free authentication audit logging was added;
the74-check native/Helm/lease suite and corrected chart downgrade mutation receipt remain retained.
The first downgrade test selected an unrelated Deployment and failed StopIteration; correcting
its exact role selection makes the actual onboarding downgrade rejection pass. Preserve the
failed receipt rather than substituting it for a product regression. Scoped Ruff/format and
whitespace checks pass. No enterprise identity or cloud qualification is implied.
