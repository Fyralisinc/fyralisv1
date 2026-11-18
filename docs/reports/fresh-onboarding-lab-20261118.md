# Fresh all-configured-source onboarding lab — November 18

Ready for the human first-time UI test at **https://127.0.0.1:8791/sources**. The separate operator
token is in `/home/sarthak/fyralis-live-qualification/fresh-onboarding-20261118/bootstrap-token`
with permissions0600. It was generated for the lab and never read or submitted by tools. The
existing UI remains at https://localhost:8790/sources; no old connection was disconnected/reset.

All twelve configured families have a real **Connect** card and an HTTP200 initial setup page:
GitHub, Jira, Slack, Notion, Discord, Telegram, Miro, Fireflies, Grafana, Figma, Ashby and HiBob.
Every initial view reports Needs setup/generation1. GitHub guided policy is now present; there is
no copied private key, registration context, provider installation ID or repository selection.
Slack/Notion/Miro app profiles and Jira publisher profile are empty. Discord IDs are nonauthoritative
schema scaffolding; real bot/server identities are discovered and reviewed. Telegram has only a
nonsecret deployment floor policy, with fresh session/app storage and no authorized user account.

Start with GitHub and a disposable repository, then review other source forms. Use separate test
apps where supported and do not reset/revoke old provider tokens. Source/account availability still
applies: Ashby/HiBob accounts are unavailable, Figma quota/provider limits may block later steps,
and Google Workspace enterprise/AWS authority is not fabricated. Signal remains unsupported.

## Wiring, isolation and executed proof

The fresh namespace `fyralis-fresh-onboarding` has nine Kubernetes-managed roles (onboarding
UI v50, remaining eight v49): onboarding,
poll, raw, Evidence, pre-Think, webhook, Notion aggregate, document routes and document projection.
Existing reviewed activation artifacts feed the native poll supervisor; source authorization alone
enables nothing. Raw/Evidence and document/pre-Think consumers are already running for later
explicit activation. Checkpoint progress is exposed on the UI. All roles are ready, Think and route
release are false, and no source was automatically authorized, activated or exercised against a
provider. Prior ingestion tests were not repeated.

Isolation includes a new tenant, PostgreSQL server/database with the existing migration bundle and
11 restricted database principals (policy inspection clean), an independent broker with48 native
provider topics, independent S3 server/bucket and scoped writer/GetObject-only reader accounts,
23 empty provider Secret slots, new TLS/bootstrap credentials and state/session PVCs. Persistent
Docker containers/volumes have no published host ports. S3 administrator credentials stay out of
pods. Native plaintext Kafka remains restricted to loopback through the original proxy pattern,
whose upstream is the fresh broker. Existing topic names on the old broker are never subscribed by
this lab. The IP origin avoids localhost cookie collisions and retains existing webhook deferrals.

Three focused deployment/profile checks, Ruff and strict typing for two scripts pass. A native
in-pod composition with a throwaway, in-process operator token rendered all twelve Connect cards
and source pages against the actual fresh configuration/database/mounts. The deployed human token
was neither read nor consumed; GET-time Secret writes were explicitly rejected. Real login/health
GETs passed. Fresh database counts are0 for lifecycle snapshots, acquisition installations, raw
captures and Evidence items; all23 provider Secret slots remain empty. This is first-time readiness
and composition proof, not a real provider consent/canonical or failure-rate claim.

Existing deployment specs in both `local-qualification` and `fyralis-github` match their pre-lab
snapshots, including the already paused GitHub workloads. Existing collaboration lifecycle snapshots
match the retained v49 baseline. No old credentials/grants/session files, offsets, replicas or
scope were copied or altered by the lab setup. The new database applied existing migrations only;
no repository migration/schema/worker contract changed.

## Retained corrections and limits

The first uniform canary reduction violated Miro's minimum10; all source-specific bounds are now
preserved. A blank state volume exposed the missing Telegram deployment floor policy, which is now
seeded without provider/account identity. The first direct broker address was correctly rejected by
the plaintext-loopback guard; the correction retains the native proxy, with its separate upstream
and persistent topic data. A preliminary .localhost alias was replaced with literal127.0.0.1 before
handoff because existing local event classifiers recognize literal loopback. Initial preparation
notes and corrected receipts remain in the protected lab root; none is promoted to live proof.

Public push/webhook delivery is still externally deferred with ingress. GitHub's separately paused
memory-bound code/index qualification is preserved; this lab wires work-item ingestion, not a new
embedding service or a resumed code run. Cloud TLS/IAM, employee serving and all-source live
qualification are not established. No source ingestion suite or model call was run.

Added the lab profile/preparation checks, source-free example and scoped namespace/port options to
the existing forward supervisor. No old runtime paths were removed. Local maintainer owns cleanup
after human testing: retain evidence, then remove only the fresh namespace, its explicitly named
three containers/volumes and dedicated forward. Keep all old environments and failed-run evidence.
See [operation instructions](../../deploy/local/fresh-onboarding/README.md),
[plan](../plans/fyralis-v1-fresh-onboarding-lab-20261118.md) and
[content-free proof summary](artifacts/fresh-onboarding-lab-20261118.json).

UI polish update: [v50 manifest-first Slack and shared layout proof](onboarding-ui-polish-20261118-v50.md). The twelve deployed pages passed the sidebar and Slack prefill checks after rollout; provider authorization remains for the human.
