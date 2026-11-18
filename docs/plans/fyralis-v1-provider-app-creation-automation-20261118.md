# Provider app creation automation

User explicitly authorizes Slack app-management creation/custody from onboarding UI, and equivalent
supported automation for customer-owned applications. Keep Think/release disabled, old deployments
and source grants preserved, public ingress/employee access deferred. No provider call until human
submits the new protected creation form. Reuse ingestion proof, test only changed setup boundaries.

Requirement/affected paths: Slack's current manifest-first renderer still requires three issued
credentials. Existing source-owned app Secret store, generation guard, exact PATCH/projection,
signing-secret target and OAuth exchange/refresh are the credential consumers. Add an authenticated
same-origin/CSRF/generation POST for a workspace-bound configuration access token, a fixed official
Slack manifest-create transport and a generation-bound metadata-only creation receipt. Store the
returned credentials through existing custody, project the Signing Secret and retain ordinary OAuth
consent/scope/canary/activation. Do not persist configuration/refresh tokens or provider responses.

Creation has an external side effect without documented idempotency: record intent before sending,
never retry an ambiguous outcome automatically, retain known app identity and binding digest,
recover a successful Secret projection/custody without creating again, and expose explicit human
reconciliation plus manual import when provider-created credentials did not reach custody. Reject
active/stale generations before requests and after returned authority. No automatic app deletion.

Add source-specific client/receipt/UI hooks and scoped tests; modify Slack instructions and the
manual form as fallback, not remove it. Preserve old app profiles, native OAuth/ingestion, all
schemas/migrations and prior receipts/images. No new broker/worker/compatibility flag. Creation
receipts remain audit evidence; no long-term config-token management or refresh subsystem is added.
Deploy only the fresh UI role once proof passes. Old application registrations remain owned by
customers; direct provider management links explain expiry, revocation and unused-app cleanup.

Audit GitHub, Slack, Notion, Miro, Discord, Telegram, Figma and Jira ownership against primary docs.
Use generated manifests/deep links where supported; do not invent registration APIs, scrape account
sessions or confuse MCP dynamic client registration with native source OAuth apps. Document precise
unsupported/approval/manual boundaries and actual remaining work. Enterprise Google DWD and AWS
role provisioning remain separately governed deployment-authority paths, not native app registration.

Discord source-specific issuance improvement found during audit: the preparatory install URL
unnecessarily required Server ID even though Discord supports its own server picker. Modify only
that URL builder, its same-origin/CSRF/generation form decoder and initial guide to make the server
prefill optional; keep exact selected-server URLs and 66560/bot permissions unchanged. This URL
still grants no Fyralis authority; all native bot/server/channel verification remains unchanged.
No bot registration API, user-token authentication or new runtime acquisition path is introduced.

Closeout: Slack and Discord scoped implementation complete; fresh UI v51 deployed. See the
versioned provider automation report for77 focused tests,3 profile gates, visual/package proof,
unchanged deployment/lifecycle evidence and explicit real-provider/worker-health limits. No schema,
worker acquisition or ingestion test change. Human creation acceptance remains open; existing
Evidence/pre-Think health is unqualified rather than silently treated as UI rollout success.
