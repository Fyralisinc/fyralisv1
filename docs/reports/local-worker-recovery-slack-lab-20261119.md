# Local worker recovery and fresh Slack acceptance lab

Current position: all nine existing fresh-onboarding Deployments are ready, including Evidence and
pre-Think after a second Kubernetes-managed restart. A separate Slack first-time test is ready at
https://127.0.0.2:8792/sources/slack/setup, with eight applicable managed roles, empty provider
Secrets and no active connection. Existing Slack connections were not disconnected or reset.
Think/release remain false. Employee access and public domain/Cloudflare remain deferred.

## Requirement → paths → repair

1. Local roles must recover after laptop restart. Docker assigned new PostgreSQL/Kafka/S3 addresses,
   while seven database URL Secrets and the transport Secret retained old addresses. Nine roles
   consume those through env bindings; startup failed before useful source work. Added an explicit
   local resume reconciler that discovers the three named containers, changes only address fields
   in those exact infrastructure Secrets and restarts affected roles. Passwords, database principals,
   provider Secrets, bootstrap sessions, fixed Kafka topics, loopback proxy restrictions, storage
   policy and state volumes are preserved. A second actual invocation changed nothing/restarted
   nothing. This is documented local resume, not a new automatic boot daemon or cloud service DNS.
2. Pre-Think must run with its approved grounding owner. The earlier lab provisioner bound
   `prethink-runtime` to `source-runtime`; SELECT1 passed but actual grounding raised
   `InsufficientPrivilege: permission denied for schema ingestion`. Bound that Secret to the
   already provisioned `identity-repair-redrive` account. No grants or role policy changed. The
   checked-in profile generator now emits the exact principal map so future provisioning does not
   repeat the private historical mapping mistake. Evidence's authority URL references that Secret.
3. A superseded queued generation must not publish or indefinitely crash current delivery.
   Evidence was replaying Slack generation1 while the current acquisition head was generation2.
   The typed loader joined the current installation on the old generation, raised unavailable and
   restarted forever. The existing native GitHub/Jira/Slack composition now checks the exact
   tenant/source/connector/type acquisition head. Only a strictly newer stored generation becomes
   PermissionError, using the existing durable `source_authority_denied` quarantine/commit path.
   Missing, equal and future authority still go to their typed loaders; database faults remain
   failures without an offset commit. No catch-all unavailable→success or approval bypass exists.
4. Fresh Slack acceptance must preserve current grants. New namespace/tenant, persistent Docker
   infrastructure, database principals, scoped object credentials, broker/topics/offsets, PVCs,
   empty app/token Secrets, TLS and new operator session. Shared Slack/Notion setup/profile and
   native workers are reused; Notion is unused in this Slack test. No active grant/profile/session
   was cloned. Literal127.0.0.2 separates cookies from both older test hosts. Port-forward accepts
   an explicit validated loopback address; nonloopback values fail before invoking kubectl.

## Executed evidence

- Native composition guards:19 focused non-DB cases pass, covering all three affected source
  registrations, foreign tenants, exact superseded/equal/missing/future heads and required authority
  wiring. True split-nonowner Jira/Slack PostgreSQL composition/delivery checks pass (2 cases).
- Durable denial and unavailable-authority controls pass (2 cases): rejection commits only after
  PostgreSQL quarantine custody; a cold worker receiving the same position creates one receipt
  and no Evidence. A general authority-store failure still does not commit.
- Ten scoped lab/profile/recovery/forward checks pass. Ruff clean; mypy3 source targets clean.
  Secret-free Slack profile CLI executes successfully. Existing native ingestion tests reused;
  no new source content mutation, provider consent/app creation or model call was performed.
- Frozen v52 image contains one source-module overlay over v51 with1276-file parity. Only the
  fresh Evidence role uses it; fresh onboarding remainsv51 and other runtime images remainv49.
  New Slack lab uses the same role versions. No schema/migration/contract changes.
- Actual fresh backlog: two superseded authority denials are durably quarantined; four current
  Evidence/normalized receipts and four grounding rows become `READY_FOR_THINK`. Evidence and
  pre-Think were restarted through Kubernetes again; counts stay unchanged and both recover ready.
  This is eligibility with Think disabled, not Think execution or whole-source historical coverage.
- There are also88 `invalid_control_record` quarantines from the existing workload. They are
  recorded separately and were not reclassified or claimed valid by this repair. No general claim
  that all queued controls/content are complete follows from the four current records.
- Both older namespace Deployment specs and the existing lifecycle snapshots are identical to
  their before snapshots. Nontransport Secret versions stayed identical except `slack-token`, whose
  resource version advanced during normal active runtime operation. The repair code writes no
  provider Secret and no reconnect/reset occurred; do not describe all Secret versions as frozen.
- All eight new Slack lab roles are ready. Native real-config HTTP composition with a throwaway
  in-process operator token proves initial Slack setup, generation1, primary automatic creation
  form and zero GET Secret writes/provider calls. Actual HTTPS login/health return200. No human
  bootstrap token was read or consumed by tools.23 provider slots empty, zero lifecycle/Evidence rows.

Retained failures: the first shared PostgreSQL proof runner supplied a keyword DSN to a fixture
expecting a URI, causing two split-role fixture failures; only those cases were rerun with a valid
URI and passed. No unrelated test infrastructure was changed. The initial new Slack scaffolding
included document projection without a supported configured source; removed only that new unused
Deployment and excluded it in the generator. Native Slack/Notion canonical/aggregate paths remain.
Earlier worker crash logs, before snapshots, v49/v51 images and failed receipts remain evidence.

## Scope and remaining gates

Added local transport recovery operation, Slack-only profile preparation and scoped tests. Modified
native Evidence generation guard, local profile principal/image mapping and loopback forwarding.
Removed the unsupported **new** Slack lab document-projection workload; no old worker, source,
credential, migration or historical artifact was deleted. No compatibility flag or dual architecture
was introduced. The optional local resume command is owned by the local qualification maintainer;
keep it while Docker-addressed labs exist. Cloud deployment must use its intended service addressing.

Human first-time Slack create→authorize→scope→canary→approve→activate remains the acceptance gate;
this preparation does not prove real manifest-create acceptance. Public Slack Events/old-message
edit/delete coverage still needs reachable ingress. Target-cloud security/operation, enterprise
accounts, provider review/quota and separately paused GitHub code qualification retain their prior
gates. No old namespace rollout, source ingestion campaign or Think execution is claimed.

Private evidence: `/home/sarthak/fyralis-live-qualification/worker-recovery-20261119/final-receipt.json`,
failed/corrected shared proof logs, frozen v52 snapshot alongside fresh lab artifacts, and
`/home/sarthak/fyralis-live-qualification/slack-onboarding-20261119/initial-ui-proof.json` plus
infrastructure/deployment/isolation receipts. [Content-free summary](artifacts/local-worker-recovery-slack-lab-20261119.json).
[Human steps and restart/cleanup runbook](../../deploy/local/slack-onboarding/README.md).
