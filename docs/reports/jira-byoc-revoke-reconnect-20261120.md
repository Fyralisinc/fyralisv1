# Jira QA real revocation and disabled successor

2026-11-20. User explicitly revoked only the separate new QA app at Atlassian Connected apps,
then authorized continued rejection/reconnect qualification. The older Jira app/connection and
all unrelated source authority must stay intact. Think/release remain off.

## Executed result

- Actual old QA bearer request to Jira `myself` rejected with HTTP401.
- Native forced refresh returned no successor; broker/native revision stayed3 and refresh lease
  was released. The service's generic provider-error boundary entered durable refresh_pending
  for60s. This proves no new credential issuance, not a typed invalid_grant diagnosis.
- After that boundary expired, another native request returned terminal reauthorization required;
  native generation1 had no active credential. The expired pending-grant guard rejects before
  another provider refresh, so the old refresh family was not blindly retried.
- Actual native reviewed `/reconnect` returned303, disconnected predecessor1, retired broker grant
  and advanced service head2, then created disabled successor2/setup. No credential, scope, canary,
  activation or disabled artifact was copied into the successor. Historical approved/activation
  artifact hashes were unchanged.
- Captured native predecessor refresh and authenticated predecessor broker refresh both rejected.
- Human was told to authorize again through the same QA app/site; fresh consent is now saved.
  Native mounted credential is access-only generation2/revision1/active version1. Generation1's
  versions1/2 are superseded and version3 reconnect_required. No new app/secret was created.

## Gate at first successor consent (superseded below)

Human screenshot shows authorization_ready and site selection with a generic setup error. The site
radio is unselected in the displayed result, but error rendering can reset it; that alone does not
prove the original submitted form omitted selection. Human asked to select the displayed site and
retry Discover projects without reauthorizing, and report project selection versus repeated error.
No failed-site root cause or successful site verification is claimed yet. Gen2 consent/custody is
verified independently from that UI action. Project review/canary/activation and cold successor
qualification remain pending.

## Inventory, preservation and boundaries

Exercised existing provider read/refresh, encrypted broker pending/head/grant state, native lease/
credential versions, current-generation guard, reviewed reconnect HTTP handler and protected
predecessor artifact validation. No executable, image, config, schema, migration, feature flag,
policy or compatibility path changed. Other five namespace Deployment specs match their baseline;
nine fresh roles and authorization service ready; existing fresh non-Jira lifecycle snapshots
unchanged. No old-app provider request/refresh/revoke or old namespace mutation performed.

Private proof root:
`/home/sarthak/fyralis-live-qualification/jira-byoc-revoke-reconnect-20261120/`.
Includes HTTP401 observation, first/terminal refresh rejection, safe broker-state receipts, actual
successor preparation/old-generation rejection, historical artifact checks, authorized successor
mount observation and preservation receipts. Credential bytes, callback codes, account details and
issue content are not copied into repository records.

No application suite rerun: only existing deployed behavior and documentation qualification so far;
shared generation/custody/publication tests remain provider-free evidence, not new live publication
rejection proof. Real refresh/restart prior proof remains valid separately. Natural expiry, stale
backup recovery, final successor lifecycle and production publisher/cloud/service gates remain open.
Employee access and public domain/Cloudflare stay explicitly deferred; Think/release disabled.

## Generation 2 activation and restart closeout

Human explicitly retried site selection and reached projects, then selected the same project,
completed bounded canary/review and activated. The earlier generic-error screenshot is resolved
through successful user retry, without another authorization or a code change; its original request
cause is not established by the screenshot.

Actual deployed native cold composition confirms generation2 healthy, access-only revision1/native
version1 with no pending projection or held refresh lease. Account, cloud site and exact project set
match the retired QA generation's reviewed artifact. Initial generation2 backfill and live capture
completed. This is the successor of the new QA connector, not a migration of the older original
Jira connection.

Managed authorization-service restart retained the exact decrypted-state fingerprint, generation
head2, current active grant and retired predecessor state. Managed poll restart produced a new ready
pod and retained both generations' checkpoints. Post-restart native composition called the enrolled
broker successfully without provider rotation and verified the current bearer against the same real
Jira account. No new consent or credential reset was needed.

Before and after restart, the actual native predecessor refresh guard rejected generation1; an
authenticated broker token request with generation1 returned400/stale_generation; a stale generation1
activation form returned400 without changing the generation2 lifecycle. The actual typed Jira
trusted-authority loader rejected generation1 and returned active authority for generation2. These
are executable native/broker/authorized-read fences. No new old-generation payload was injected into
Kafka or canonical publication; shared custody/publication rejection tests remain separate evidence.

Historical generation1 artifact hashes, capture counts and checkpoints stayed unchanged across
this bounded restart window. Existing original namespaces' Deployment specs match exactly; only
QA service/poll restart timestamps changed. Existing fresh non-Jira lifecycle snapshots also match.
All nine fresh roles plus the authorization service are ready. Think and route release remain false.

Private restart/fencing evidence:
`/home/sarthak/fyralis-live-qualification/jira-byoc-generation2-20261120/`.
Contains cold native before/after receipts, exact encrypted service-state comparison, managed pod
restart receipts, historical hashes/checkpoints/count comparisons and isolation/off-switch checks.
Scheduled post-restart live tick observations are retained alongside these receipts; timing follows
the existing five-minute schedule without configuration changes.

No runtime/source/image/config/schema/contract change and no broad application/ingestion suite was
needed. Reused shared tests, executed real local qualification and reviewed edited records/whitespace.
New decisions/learnings were unnecessary: established authority and projection semantics were verified.
Natural-expiry timing, stale-backup recovery and target-cloud/public service/provider production
qualification remain open; employee access/domain/Cloudflare stay deferred. This local QA acceptance
is not a production cloud or whole-ingestion-backbone completeness claim.


Final scheduled live tick passed: generation2 live cursor1→2 after restart, with a completed capture
and healthy state; predecessor capture count/checkpoints remained unchanged. No artificial tick or
poll interval adjustment was used. Sanitized result:
[generation2 restart receipt](artifacts/jira-byoc-generation2-restart-20261120.json).
