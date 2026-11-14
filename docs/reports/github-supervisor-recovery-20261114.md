# GitHub supervised transport recovery — 2026-11-14

The internal supervisor-recovery blocker is fixed for known infrastructure faults. Qualification
now covers the actual supervisor, durable lifecycle, governed acquisition, real transports and
canonical delivery. It does not close production disaster recovery or all-provider readiness.

| Requirement | Affected paths | Executed proof |
| --- | --- | --- |
| Retry transient publication failures | Kafka confirmed raw/normalized publisher → narrow transport subtype → shared supervisor | Real broker stop/start recovers with the same publisher and unchanged acquisition cursor |
| Retry object transport failures | S3 closed-connection/unavailable errors → governed capture → supervisor | Real TCP interruption retries without advancing the cursor or requiring reauthorization |
| Retry database outages during discovery/work | Shared lifecycle/ledger reads, poll composition classifier and supervisor discovery scheduler | Real TCP outage prevents provider reads, then current lifecycle/checkpoints reload and processing resumes |
| Preserve credential/authority/integrity fences | Kafka auth/error callbacks, S3 error categories, provider errors, lifecycle guards | Focused tests preserve operator-action/rejection for auth, scope, digest, publication, protocol and unknown errors; nested causes do not change classification |
| Back off without blocking other generations | Per-installation/generation scheduler, discovery scheduler and CLI idle wrapper | Deterministic clock proves 1/2/4/8/16/30-second cap, reset on success, independent sources, disconnect cancellation and fresh successor scheduling |
| Complete recovered data delivery | Supervisor → governed runner → custody/confirmed Kafka → composed raw owner → normalized Kafka → Evidence owner | Two recovered governed captures plus 200 mixed work items produce 408 normalized deliveries and 404 canonical records; reverse replay preserves item/append counts |
| Preserve live deployment state | Rebuilt image, ingestion pod replacement, protected mounts and original stores | Generation 2 healthy, exact completed backfill window/cursor/version unchanged; predecessor remains disconnected with 123 captures |
| Verify live delivery after replacement | Actual GitHub-native signed replay through public ingress and pipeline | HTTP 204, third matching completed control, one marker revision; 22 marker normalized/raw/S3 lineage checks pass; total Evidence/append 45/45 |

Classification deliberately remains narrow. KafkaAdapterError still includes invalid requests and
publication metadata failures; only KafkaTransportUnavailable grants retries. Authentication and
authorization codes remain permanent even if a retryable flag is present. Global producer callbacks
must preserve authentication failure before the eventual message timeout. The existing superclass
is preserved for other broker consumers. Missing/denied/corrupt S3 data and unknown custody failures
remain permanent; only explicit unavailability, including the observed closed connection, retries.

Selected PostgreSQL connection/restart/capacity SQLSTATEs retry. Protocol violation, rejected
establishment, privilege and authentication do not. For an OperationalError without SQLSTATE, the
poll composition first authenticates a fresh connection with the same credentials. This permits
recovery of an established connection that drops while the server is reachable. If connect still
fails without SQLSTATE, bounded [libpq PQping](https://www.postgresql.org/docs/16/libpq-connect.html#LIBPQ-PQPING)
distinguishes unavailability from an accepting server rejecting the identity, without parsing text.
Real TCP-drop/recovered-server and PostgreSQL missing-principal checks prove both paths.

Retry state is process-local and scoped to exact installation/generation. Restart starts with an
immediate attempt under existing authority, leases, checkpoints and provider request/page budgets;
it never reactivates a disconnected generation. A persistent outage continues with capped delay.
No persisted lifecycle rewrite, schema, migration, credential refresh policy or new customer input
was introduced. Provider-specific API errors outside these infrastructure types remain fenced after
their existing adapter retry policy; this change is not blanket retry permission.

The supervised real-transport rehearsal uses synthetic provider responses and an injected monotonic
clock for deterministic scheduling. Live GitHub signed delivery is a separate proof track after
pod replacement; the live provider was not deliberately disconnected from S3/Kafka/PostgreSQL.
The final supervised load/replay path took 34.184 seconds, total harness time 78.639 seconds and peak
RSS 211,860 KiB. These are local serial measurements, not partner capacity or consumer-rebalance proof.

The first supervised rehearsal recovered transport but failed canonical delivery because the old
worker-only fixture reused a globally unique GitHub issue ID across two repositories. Canonical
conflict rejection correctly quarantined it. Corrected only those synthetic identities and retained
the failed database/log; no quarantine or historical receipt was deleted. The corrected rehearsal
requires every canonical outcome to succeed and preserves counts after reverse replay.

Focused checks pass for supervisor, transport classifier, poll composition, Kafka/S3 adapters,
GitHub activation and governed native runner. Four optional adapter integration checks were skipped;
the actual real-transport rehearsal above supplies distinct execution proof. Scoped Ruff, strict
source mypy, scoped harness mypy and diff checks pass. Relevant checks were repeated only after
their corresponding boundary changed; unrelated suites were not run.

Versioned proof:

- `artifacts/github-supervised-transport-recovery-20261114.json`
- `artifacts/github-post-supervisor-deployment-20261114.json`

The earlier `github-supervisor-outage-gap-20261114.json` remains unchanged as failure evidence.
The existing recovery harness now uses the supervisor and same publisher, superseding its former
worker-only/manual-publisher-recreation interpretation. Live roles run from `/app/scripts/` in the
rebuilt image; copied module launch paths were retired for this pod. The isolated fault-test broker
is stopped with data retained. No temporary compatibility owner remains to remove.
The signed replay receipt identifies the first corrected image. Final review then tightened only
SQLSTATE-less database probing; that final image passes a renewed supervised transport run, real
TCP-drop/recovered-server and rejected-identity gates, pod replacement and live healthy/checkpoint
checks. The signed webhook producer/consumer path did not change in that final adjustment.

Remaining gates: consumer-group offset/topic-policy restoration, production identity/retention and
backup orchestration, actual deployment/HA outage recovery and partner workload/SLO qualification.
Grounding is pending and Think disabled. Other providers' access/event-lifecycle qualifications
remain separate. This correction closes the named local infrastructure-supervision defect only.
