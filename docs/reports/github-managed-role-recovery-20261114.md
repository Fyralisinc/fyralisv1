# GitHub managed role recovery — 2026-11-14

Local ingestion now has Kubernetes-owned processes instead of a sleeping pod with exec-owned
workers. This advances the local deployment-supervision gate; it does not establish production HA
or complete the all-source onboarding plan. Think remains disabled and grounding remains pending.

| Requirement | Affected paths | Executed proof |
| --- | --- | --- |
| Replace exec ownership | Local ingestion manifest → four role Deployments → existing production compositions | Poll, raw normalizer, Evidence coordinator and webhook API run directly as managed container PID 1; old `ingestion` pod removed |
| Restart a crashed role | Kubelet → same pod → exact role composition | SIGKILL of each role's container task produces exit 137 followed by automatic container restart and readiness, without an exec worker launch |
| Replace lost pods | Deployments → new pod UIDs → mounted authority/state and existing groups | All four pods deleted and automatically replaced; all four replacements become ready |
| Clean termination | Role SIGTERM → consumer/server cleanup → native sidecar SIGTERM | Updated image requires all eight worker/proxy exit codes to be zero, with proxy completion after its worker; actual retained pod status supplies the audit |
| Recover queued work | Consumers scaled to zero → confirmed raw publications and custody-first signed ingress → managed consumers restored | Three archived non-empty work-page duplicates remain behind saved raw positions, then drain through normalization/canonical delivery; signed controls complete |
| Keep ingress independent of pod identity | Host TLS router → kind node port → webhook Service → replacement pod | Local signed replay returns 204 before and after full replacement; its post-replacement control completes without restarting a pod-specific forward |
| Preserve data and authority | Durable acquisition/lifecycle, consumer groups and sole canonical owner | Backfill windows/cursors/versions/completion unchanged; canonical items/appends remain 45/45; predecessor stays disconnected with 123 captures and successor stays healthy; no new quarantine |
| Acquire after replacement | New managed poller → approved real GitHub scope → custody → managed consumers | Two fresh completed captures after the replacement poll pod was created; one lineage verifies S3/raw Kafka/normalized Kafka digests and canonical Evidence presence |

Deployments use one replica and Recreate updates. Recreate controls rollout overlap, while ordinary
pod deletion can leave a terminating predecessor beside a new pod. Existing durable leases/fences
and Kafka group coordination remain necessary. The poller's owner ID now comes from the pod UID;
replacement pods do not reuse a fixed worker identity. Kafka group IDs and all source-generation
authority are preserved. Artifacts/config/App credentials mount read-only; no service-account token
or onboarding bootstrap token is passed to ingestion. A per-pod native proxy supports this local
broker's localhost advertised listener. The Service's plaintext node port is restricted to the
development Docker-network use case, not a public production security configuration.

Readiness marks successful composition and entry into the processing loop; it is not a freshness
signal or a complete hung-process detector. Container exits and pod deletion are covered. Node loss,
zone loss, saturated workloads and all varieties of runtime stall are not qualified by these checks.

Failed approaches are retained rather than rewritten:

- Initial proxy limits of 128 MiB caused four OOMKilled/137 startups because the socket proxy imports
  the complete application launcher. Current requests/limits are 256/512 MiB; fresh managed startup
  and subsequent replacements pass. Workers retain 1 GiB limits.
- The first replay harness searched for `github_webhook`; the native producer issues
  `github_webhook_wakeup`. No test payload was published before that failure; the harness restored
  its scaled consumers in `finally`. Corrected selection uses the actual archived native capture.
- The first managed image's proxy was Python PID 1 without SIGTERM handling and exhausted the grace
  period. The updated request loop handles SIGTERM/SIGINT and closes the listener; a focused
  regression plus actual exit-status audit gate this correction.
- Reading CRI status after pod replacement raced container garbage collection. The qualifier now
  temporarily adds `fyralis.local/qualification` finalizers to the four old pods, allowing kubelet
  termination while retaining API exit status. It removes only its own marker in `finally`, then
  verifies controller replacement. Owner: local qualifier; cleanup gate: exit metadata recorded and
  all markers removed before closeout. No runtime finalizer or compatibility path remains.

Inventory/lifecycle: replaced the local sleep-pod manifest with four Deployments and one Service;
changed the existing role launcher only for loop-entry readiness and proxy shutdown; parameterized
the existing host TLS router's webhook upstream; added a bounded local restart/replay qualifier and
three focused readiness/shutdown tests. Retired the old exec pod and its host webhook forward. Kept
the launcher, existing production compositions, consumer groups, lifecycle/credential authority,
state/Secret/PVC stores, historical artifacts and migrations. Production Helm/release templates,
canonical contracts/writers, schemas, OAuth/provider settings and acquisition budgets are unchanged.
No second ingestion owner or new compatibility architecture is retained. The local test uses no
model calls and creates no new provider content.

The [sanitized receipt](artifacts/github-managed-role-recovery-20261114.json) records image identity,
private proof locations, restart/replacement/exit metadata, delivery counts and final source state.
Three focused checks, affected-script Ruff/mypy and diff checks pass; actual Kubernetes execution
provides the workload proof. No unrelated application, frontend or Helm suites were run.

Remaining gates:

- **Local public ingress:** the old temporary Cloudflare URL returns 530. Local TLS → Service →
  custody → canonical control proof passes, but there is no fresh provider-origin webhook claim in
  this run. A working stable ingress and matching App callback/webhook configuration are required.
  Current GitHub installation scope needs no new authorization for the local role migration.
- **Production engineering/qualification:** signed release/Helm rollout on the selected target,
  workload identities/least-privilege DB and transport grants, TLS/ACL/IAM, stable managed ingress,
  multi-node activation-artifact storage, role progress/lag alerts and hung-worker handling, sizing,
  node/zone failover, production retention/backups/PITR and partner workload/RPO/RTO/SLO tests.
  The single-node kind PVC, local proxies, plaintext transport and host router are not that design.
- **Existing internal gaps:** empty-array DLQ classification and the local pgvector/release-version
  mismatch remain recorded in the preceding restore report. Other-source lifecycle qualifications
  and grounding remain separate. Phase 4 and the overall production Phase 6 exit remain open.

See [the local runbook](../../deploy/local/github/README.md) for operation, backup quiescence and
failure recovery commands. Managed roles remain running on the original approved scope and stores.
