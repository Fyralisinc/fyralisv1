# GitHub qualification — 2026-11-14

Candidate parent: `1223590d`; branch: `codex/design-partner-ingestion-v1`.

## Current live delivery result

Latest supervisor correction: known S3/Kafka/PostgreSQL outages now retry automatically under
current authority with capped backoff, while credentials/authority/integrity errors remain fenced.
The supervised real-transport capture-to-canonical rehearsal passes. A rebuilt ingestion pod then
passes actual signed GitHub replay and 22 marker lineage checks, preserving one canonical marker
revision, generation 1 fencing and generation 2's bounded checkpoint. See
`github-supervisor-recovery-20261114.md`; earlier blocker receipts below remain historical.

Deployment recovery update: actual local database/files and broker/object restoration now pass a
combined marker lineage audit, and a bounded synthetic 200-item mixed-shape load passes duplicate/
reverse replay. Automatic outage recovery remains an internal blocker: the actual supervisor
permanently makes transport failures ACTION_REQUIRED. See
`github-deployment-recovery-20261114.md` for executed boundaries, receipts, preserved failures and
the internal/external gap matrix. These tests do not close production readiness.

Latest replacement-App live update: administrator issue 21 edit with marker
`FYRALIS-G2-LIVE-20261114-A7D3` produced issues/edited delivery GUID
`23177e00-e000-11f1-8a68-9c1c951828ef`, HTTP 204, for the reviewed successor installation/repository.
Authenticated App callback readback matches the public ingress URL, JSON and TLS verification.
One native replay request returned 202 and its actual provider delivery returned 204. This uses
the [official App webhook delivery API](https://docs.github.com/en/rest/apps/webhooks).

The raw normalizer was abruptly stopped with SIGKILL before requesting that replay. The original
edit was already canonical; its initial success is separate from the crash test. While stopped,
an independent bounded 12-record raw Kafka tail found the two event messages at offsets 59 and 61,
read their actual S3 objects and verified digests. Completed controls stayed at three. Restarting
the same consumer group completed replay: total controls became four, with two completed receipts
matching this GUID. Four marker receipts passed normalized Kafka, raw Kafka generation and S3
lineage checks. The marker has exactly one canonical revision after replay; total Evidence/append
counts are 45/45. The historical quarantine remains one. This qualifies queued-event recovery after
an abrupt worker exit, not an instruction-boundary crash, whole-cluster outage or broker loss.
See `artifacts/github-live-successor-webhook-20261114.json`.

| Current GitHub boundary | Executed state | Remaining limit |
| --- | --- | --- |
| Organization-owned guided App, discovery, explicit repository selection, canary and activation | Live-qualified for one reviewed repository, successor generation 2 | Broader company/enterprise coverage is not implied |
| Kubernetes credential projection, rotation and onboarding replacement | Qualified in local kind; real App authorization also succeeds | Development topology is not production identity/security qualification |
| Bounded backfill, custody, normalization and canonical pre-Think persistence | Live-qualified through actual S3/Kafka/PostgreSQL | Grounding pending; Think disabled |
| Replacement App signed edit and duplicate replay | Live-qualified, marker lineage verified, one canonical marker revision | Additional event families/access changes not live-qualified |
| Revocation, reconnect and old-generation fence | Live provider revocation and successor browser authorization/delivery; native predecessor fences pass | Signed old-provider-event redelivery not tested |
| Recovery | Graceful poll restart preserves checkpoint; abrupt raw-worker exit queues/replays correctly | Target transport/cluster outages, backup/restore, instruction-boundary crashes and representative load remain open |

Latest successor activation result: generation 2 is HEALTHY and its initial bounded backfill is
complete. The audit verified all 25 successor captures in its snapshot against actual S3 bytes and
raw Kafka digests, plus all 376 normalized Kafka receipt digests. Exactly 57 normalized deliveries
trace to successor raw offsets and resolve to 43 persisted canonical Evidence items. Total Evidence/
append counts remain 43/43 across reconnect; existing work did not duplicate canonical state.
Outcomes remain EVIDENCE_STORED_PENDING_GROUNDING. See
`artifacts/github-live-successor-20261114.json`.

The poll process had stopped during onboarding because shared lifecycle loading straddled a
concurrent transition: snapshot and receipt queries used different READ COMMITTED views. A read-only
REPEATABLE READ load now preserves the pair without weakening integrity validation. Eight focused
real-PostgreSQL persistence/connected onboarding checks pass, including forced interleaving and
stale-writer rejection; Ruff and scoped mypy pass. The local image was rebuilt/loaded, onboarding
replaced, and poll/webhook owners restarted with corrected code. Public health and restored native
onboarding generation 2 HEALTHY/HTTP 200 pass.

Graceful poll restart preserved the exact completed historical cursor/version/window. Native
activation-binding and webhook-handler calls with the real persisted predecessor artifact reject
before credential reads; predecessor activation rejects too. Generation 1 remains DISCONNECTED
with 123 completed captures. Webhook fencing used a diagnostic native request, not provider-signed
redelivery. Replacement-App signed-webhook delivery, full-cluster/crash recovery and grounding remain
unqualified; the historical control quarantine remains preserved. Earlier stage results follow.

Latest successor result: generation 2 is CANARY_PASSED with one explicitly selected repository and
three work items. Actual local review-custody readback verifies one page, SHA-256
`8aaecf8f878af10ca8d1146366bc6c340c44f583a1efd661b005cc3d639c473f`.
Its reviewed artifact is disabled and its active artifact is absent. Generation 1 remains
DISCONNECTED. Administrator installation/selection/canary now pass; approval, activation and resumed
raw-to-canonical delivery remain pending. No content or credentials are included in this receipt.

Successor authorization update: generation 2 App creation succeeded. Immediate verification exposed
delayed mounted Secret projection and read the retired predecessor key; the mount later contained a
valid successor PEM/context. Fresh native discovery reached GitHub but found no matching completed
installation. The administrator must finish organization installation before repository selection.
The checkout now gates discovery on matching mounted registration and gives retry feedback; the
connected delayed-projection test completes the flow after correction. This feedback change awaits
the next service image build/restart; the existing session is preserved for installation.

Latest lifecycle result: the exact reviewed live installation was revoked through the GitHub App
API. A scheduled bounded read transitioned generation 1 to action-required. Binding discovery then
stopped the poll role, and the open onboarding runtime retained stale active state. Corrected both
boundaries and passed ten focused activation/onboarding/webhook checks, including real PostgreSQL
reconnect/restart proof; Ruff and scoped mypy pass. Existing active-authority rejection is preserved.

Native backend cleanup retried uninstall (provider installation already absent), permanently
disconnected generation 1, retired both mounted credentials and allocated generation 2 in setup
with empty scope. The App registration and historical receipts remain. Replacement polling is idle;
repeat database inspection remains 123 completed captures and 43 Evidence items. This is live
revocation plus native cleanup/allocation, not a completed browser reconnect. Fresh administrator
authorization, successor canary/activation and resumed canonical delivery remain open. The rebuilt
development image is loaded and onboarding was replaced successfully; public health passes.
See `artifacts/github-live-revocation-20261114.json`.

Live update completed: administrator-created issue #21 carried marker
`FYRALIS-LIVE-20261114-7C92`. GitHub reports the `issues/opened` delivery GUID
`72d4c4bc-dffa-11f1-9fd2-0866f969fc80` received HTTP 204. Verified signature custody and REST
reconciliation ran through the public webhook route. The event's normalized audit control exposed
a missing consumer schema registration: the canonical coordinator quarantined it as
`invalid_control_record` even though the producer correctly declared it non-canonical.

The coordinator now strictly validates `GitHubWebhookControlV1` on the GitHub control topic.
The shared producer contract pins schema/disposition/canonical-ineligible literals, digest/capture
formats, supported events and positive repository IDs. Focused worker tests prove successful audit
completion without invoking an Evidence coordinator, plus quarantine for malformed or
canonical-eligible controls. Source authority and signature gates are unchanged.

After deploying that correction, requested two GitHub-native redeliveries of the same event.
Both were accepted by the provider (202) and produced `CONTROL_COMPLETE` receipts. The historical
quarantine remains immutable; it was not deleted or rewritten. Four actual normalized deliveries
referencing the marker matched their S3 raw lineage and actual Kafka wire digests. Canonical marker
revision count remained exactly one after duplicate delivery; total Evidence items are 43 and the
source remains healthy. This proves live update and webhook-to-canonical operation after correction,
not absence of the earlier failure or lower long-run failure incidence. Grounding is pending.
See `artifacts/github-live-webhook-20261114.json` for the sanitized receipt.

Live-update preflight: authenticated `GET /app/hook/config` confirms the configured URL matches
the local public `/webhooks/github` endpoint, content type is JSON and TLS verification is enabled.
Before the requested test edit, the database baseline is 49 completed poll captures, 104 normalized
delivery receipts, 41 Evidence items and zero pipeline control receipts. An unsigned diagnostic
request is rejected with HTTP 503; this is containment only, not valid-signature proof or correct
authentication-error status classification. The planned disposable issue marker is
`FYRALIS-LIVE-20261114-7C92`. No GitHub content mutation has been made by the agent.

The administrator activated generation 1. Native polling reached HEALTHY and completed its initial
seven-day backfill checkpoint. A repeatable-read audit snapshot verified all 25 completed captures
against actual S3 bytes/digests and actual Kafka messages at their acknowledged partition/offset.
All 53 persisted normalized-delivery receipts matched the wire digests at their Kafka offsets.
PostgreSQL contains 41 Evidence items and 41 append receipts; all normalized receipts report
`EVIDENCE_STORED_PENDING_GROUNDING`, with zero quarantined deliveries and no incomplete initial
backfill resources. These are actual authorized repository records, not synthetic provider input.

The local raw normalizer and Evidence coordinator were gracefully terminated and restarted, keeping
consumer groups and database state. Evidence and append counts remained 41/41 immediately after
restart. The full post-restart audit also passed with the same 25 captures, 53 normalized records
and 41/41 Evidence/append counts. The implementation is `scripts/verify_local_github_delivery.py`;
its output contains only state/counts and checks raw/normalized bytes in memory without printing
source content.
The sanitized receipt is `artifacts/github-live-delivery-20261114.json`.

This proves live raw custody, normalization and canonical Evidence persistence for the observed
snapshot. Subsequent stages above establish signed live updates and revocation. Successor delivery,
grounding completion, Think quality and full-cluster crash recovery remain open. The processes and
networking are the development qualification topology described in the local runbook.

## Preserved earlier qualification stages

Activation preparation: administrator reached READY; all four local ingestion compositions are
prepared, database/S3/Kafka preflight passes, and the public webhook path reaches its separate
service. The selected source remains disabled until the administrator activates it. A production
work-budget composition defect was corrected with a concrete single-repository regression. No
live canonical or actual signed-provider-webhook completion is claimed yet.

Current live result: the administrator completed organization App installation and selected one
repository. Native verification and a real bounded work canary succeeded. Read-only inspection of
the running Kubernetes pod confirmed generation 1 is `canary_passed`, `enabled=false`, with one
custodied response containing exactly three work items and an incomplete historical cursor.
Receipt readback verified raw bytes; SHA-256:
`913512e9ff9dadd0f5dca60269fa9a3df5c8860f777c8e44626740679c5aa0ef`.
No work titles, bodies, tokens or private keys are included in this report. Raw content stays on
the local qualification PVC. Approval, activation, live-source S3/Kafka normalization/canonical
delivery and actual provider webhook delivery remain pending. Earlier access-blocked observations
below are historical and do not describe the current App/canary state.

Live administrator update: App creation and Kubernetes credential custody completed. An authenticated
read of the App installation API returned zero installations. This is a pending install/approval
condition, not a missing key or revoked credential. Verification exposed and repaired a source HTTP
error-family mismatch; the connected regression now proves empty-inventory feedback followed by
successful native retry. No live repository content or activation was attempted during diagnosis.

Later update, same date: the user authorized a local Kubernetes environment. Actual production
Secret PATCH, volume projection, rotation and pod-replacement checks now pass in dedicated kind.
The public HTTPS onboarding page is healthy. Live GitHub App creation/installation awaits the
administrator action in `deploy/local/github/README.md`. The original access-preflight matrix below
is preserved as historical evidence; its Kubernetes-blocked row is superseded by this executed proof.

| Boundary | Result | Evidence / remaining requirement |
| --- | --- | --- |
| Guided registration, successor, restart, old-generation fencing | Qualified with simulated GitHub and real PostgreSQL | Connected runtime test; provider conversion and Secret projection injected |
| Real GitHub administrator authorization / installation | Externally blocked | No App credential or onboarding deployment configured in this session; the GitHub connector is not the native App authorization path |
| Kubernetes credential projection | Externally blocked | No kubectl, kubeconfig, in-cluster service-account mount or selected cluster/namespace; existing component tests inject the Secret transport/projection |
| Raw custody | Qualified on disposable real transports with synthetic source bytes | Versioned RustFS S3 object read back byte-for-byte, confirmed Kafka publication, Kafka readback at acknowledged partition/offset |
| Normalization and replay | Qualified on disposable real transports | Composed raw-normalizer role emits four records; injected raw-offset commit failure and restart yields eight broker records in two identical sets |
| Canonical Evidence persistence and duplicate delivery | Qualified for representative output on real PostgreSQL | Composed coordinator persists first normalized work envelope; injected commit failure then replay from another actual Kafka offset leaves one Evidence item and one append receipt |
| Full company-source-to-canonical / target deployment | Open | No live provider intake, public webhook, target-cluster outage or actual Kubernetes projection proof; representative canonical outcome remains `EVIDENCE_STORED_PENDING_GROUNDING` |

The transport proof extends
`tests/app/test_github_v3_ingestion_capability.py::test_github_v3_capability_restarts_both_composed_roles_without_duplicate_state`
with opt-in `FYRALIS_GITHUB_TRANSPORT_QUALIFICATION=1`. It uses production S3/Kafka adapters and
composed normalizer/coordinator roles with real PostgreSQL. Test consumers inject offset-commit
failures; this does not prove consumer-group rebalancing or target-cluster process recovery.

Synthetic fixture digest: `bf6cbe4ae4a89f00ac24c1587f6247d81dd0bef2b233f311103d21cace18f960`.
No live GitHub content was fetched or stored. Think and model calls remain disabled.

Executed verification: 19 focused checks pass across both V3 pipeline variants, connected GitHub
onboarding/reconnect (memory and PostgreSQL), and credential-custody components. Ruff and scoped
diff/whitespace checks pass. Injected custody components are not counted as actual Kubernetes proof.

Transport images:

- RustFS: `sha256:ed9210d6411d77ffceb70d94b964a3cb7d225983368bc25bebe01e995293dcc2`.
- Kafka: `sha256:836cafdad9f4825880d7cf1d5a21202915ae2527bd0ef1c3600c526ed7814d1f`.
- PostgreSQL test container: existing local `pgvector/pgvector:pg16` image, isolated test databases.

Failed approach retained: the initial real-transport run expected the in-memory broker's four
deduplicated records after retry. Real Kafka correctly received eight at-least-once records.
The corrected executable gate checks duplicate byte equality and canonical idempotence across
distinct broker offsets rather than imposing in-memory deduplication semantics on Kafka.

Required external inputs: authorized onboarding configuration path, selected Kubernetes
context/namespace with the pre-created exact Secret and mounted keys, and an administrator able to
complete GitHub App creation/installation through reachable HTTPS callbacks. Keep credential values
in the deployment secret store. No new cluster or live company scope was inferred.

Lifecycle accounting: test-only opt-in adapter wiring and qualification records added; no runtime
contract, schema, migration, provider permission, custody owner or canonical writer changed. Existing
Kafka/S3 services and historical artifacts are preserved. Synthetic qualification objects remain in
the disposable local raw store; no customer data was used.
