# Restored public GitHub ingress — 2026-11-14

The GitHub webhook endpoint is restored and real provider-native redelivery passes through the
Kubernetes-managed roles to canonical pre-Think persistence. This remains a temporary development
ingress, not stable production hosting. No App reinstall, additional repository consent, credential
rotation, source-content edit or model call was needed.

Public origin: https://richard-lib-nursing-rack.trycloudflare.com

Webhook: https://richard-lib-nursing-rack.trycloudflare.com/webhooks/github

| Requirement | Affected paths | Executed proof |
| --- | --- | --- |
| Restore the public route | New Cloudflare tunnel → verified loopback TLS → host router → webhook Service/node port | Public health returns 200; origin certificate CA/SAN are verified without disabling TLS validation |
| Repair the actual provider destination | Mounted current App registration/key → App JWT → GitHub webhook configuration API | Exact App 5755693 verified; webhook URL updated/read back; JSON and SSL verification stay enabled |
| Test real provider delivery | Existing issues/edited delivery → GitHub-native redelivery API → public webhook | Request accepted 202; new delivery 3853984133183176704 receives 204 at the new URL, with provider signature header present |
| Prove custody and control completion | Managed webhook → S3/raw Kafka → managed normalizer → control Kafka → managed Evidence owner | Exact GUID/capture matches raw partition 0 offset 286 and verified S3 bytes; control partition 2 offset 3 reaches CONTROL_COMPLETE |
| Prove work reaches the sole canonical owner | Webhook reconciliation wake → real provider acquisition → S3/raw Kafka → normalized Kafka → Evidence | A fresh post-trigger capture carries the issue-21 marker through verified object/raw/normalized digests into EVIDENCE_STORED_PENDING_GROUNDING |
| Preserve replay and authority behavior | Original installation generation, leases/groups, backfill and canonical ledger | Items/appends remain 45/45; normalized receipts 2,349 → 2,403; controls 10 → 11; quarantine remains 1; predecessor remains disconnected with 123 captures and successor healthy |
| Align browser origin | Local runtime file + ConfigMap → recreated onboarding pod → refreshed host forward | Projected origin matches new public origin; public login and health return 200; unauthenticated Sources remains 401; operator bootstrap token was not consumed |

Delivery GUID: `23177e00-e000-11f1-8a68-9c1c951828ef`. This is a new authenticated transport attempt
for the existing administrator-authored issue edit, not a new source revision. The webhook is an
audit/reconciliation control; REST remains the work-content owner. A completed control alone would
not prove canonical delivery, so the proof separately verifies a fresh provider-read marker lineage.
The managed poll/raw/Evidence/webhook Deployments stay ready. Think remains disabled.

The previous quick-tunnel process had exited and its hostname returned 530. No named Cloudflare
tunnel/account configuration was available on this machine. Created a new quick tunnel with the
installed cloudflared, HTTP/2 transport, the protected origin CA and `localhost` SAN validation.
The process/log are local; no Cloudflare account or domain was added. GitHub's existing App JWT
authority can repair its webhook URL and request redelivery through the
[App webhook API](https://docs.github.com/en/rest/apps/webhooks). Key/JWT stay inside the existing
managed webhook pod; only content-free provider metadata returns to the qualifier.

GitHub action required from the administrator: **none for webhook delivery**. The qualifier already
updated the URL, verified it and requested the real delivery. The App's Homepage URL still names
the retired hostname; optionally change **Homepage URL** to the new public origin in
[App settings](https://github.com/organizations/Fyralisinc/settings/apps/fyralis-local-qualification-3).
That display/navigation link does not gate ingestion. No new callback registration is required:
this implementation uses the Manifest registration redirect, not user OAuth callbacks. The
[Manifest fields](https://docs.github.com/en/apps/sharing-github-apps/registering-a-github-app-from-a-manifest)
distinguish that registration redirect from optional callback/setup URLs. Future manifests derive
their registration return URL from the corrected local origin.

Inventory/lifecycle: added one local public-ingress qualifier and versioned sanitized receipt;
changed only the live App webhook destination and local origin ConfigMap/file, recreated the
onboarding pod and refreshed its host forward. Existing managed ingestion pods, Service, router,
credentials, source authority/generation/scope, events/permissions, custody contracts, canonical
writers, schemas, migrations and provider budgets are preserved. Retired the old hostname from
active configuration; preserved all earlier receipts and the prior private config as history.
No temporary compatibility architecture or automatic URL-rotation controller was added. Scoped
qualifier Ruff/mypy and diff checks pass. This configuration-only runtime repair required no
application/frontend test changes; the executed provider qualification is its positive gate.

The [receipt](artifacts/github-public-ingress-20261114.json) records the private proof directory,
delivery metadata, custody/control offsets, canonical counts and origin checks. Raw provider content,
private keys, JWTs and signatures are excluded from committed artifacts. Existing historical
quarantine/DLQ evidence is preserved. No unrelated test suites were run.

Remaining production requirements: choose an owned stable hostname and managed ingress/tunnel,
keep routing/TLS and credentials under deployment supervision, then qualify restart/failover without
URL changes and provider-side settings drift. Cloudflare documents that
[quick tunnels are temporary and lack uptime guarantees](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/).
Restarting this tunnel may require another URL repair; a new quick tunnel does not close that
production gate. Earlier release/Helm, identity/network/storage, progress/stall monitoring,
HA/backups/partner-SLO, empty-page DLQ and pgvector-version requirements remain open. Phase 4 and
the overall production Phase 6 exit are not complete.
