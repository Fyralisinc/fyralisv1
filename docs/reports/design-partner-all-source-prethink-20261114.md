# All-source readiness and GitHub grounding qualification — 2026-11-14

The all-source pre-Think milestone is **not complete**. Phase 4 remains active, with a newly
qualified bounded GitHub grounding gate in Phase 5. Think and route release stay disabled.
Domain/Cloudflare provisioning remains explicitly human-deferred; the temporary route is preserved.

The [fresh machine-readable matrix](artifacts/design-partner-source-readiness-20261114.json)
accounts for all 17 capabilities and all 15 onboarding families. It supersedes the November 8
inventory for current status, without deleting that baseline or its failed/partial receipts.
Module existence proves implementation, not a complete lifecycle. Catalog prerequisites below are
implementation contracts; this run did not freshly verify every provider's enterprise policy.

| Source | Current onboarding authority | Activation binding module | Retained live scope | Internal gate before readiness |
| --- | --- | --- | --- | --- |
| GitHub collaboration | Generated customer-owned App, selected repositories | Present | Current local managed canonical delivery, webhook, successor and recovery | Supervised grounding/current authority, durable successor recapture authorization and batch eligibility |
| Slack | Customer-owned app and member OAuth | Present | No current complete-flow proof | Finish client/signing credential bootstrap; selected-channel authority, current ACLs and pre-Think composition |
| Jira | Customer-owned 3LO app | Present | No current complete-flow proof | Finish client bootstrap; current project/issue-security authority and pre-Think composition |
| Notion | Customer-owned integration with selected/shared resources | Present | No current complete-flow proof | Finish client bootstrap; aggregate/document owner, current entitlement and final deployment proof |
| Gmail | Customer-owned Workspace delegation and explicit subjects | Present | Older user OAuth is not current DWD proof | DWD onboarding through document identity/current entitlement and admission |
| Google Calendar | Customer-owned Workspace delegation and explicit subjects | Present | Older user OAuth is not current DWD proof | Subject/calendar scope, document lifecycle and admission |
| Google Drive | Customer-owned Workspace delegation and selected resources | Present | Older user OAuth is not current DWD proof | Shared/private-resource ACLs, aggregate/document lifecycle and admission |
| Fireflies | Scoped customer API credential | Present | Earlier local live canonical/restart rehearsal | Final deployed document/meeting authority, reconnect and admission |
| Telegram | Consenting human TDLib account/session | Present | Earlier local live message/edit/delete/restart rehearsal | Native primary-object grounding, current conversation authority and managed admission |
| Grafana | Scoped customer service credential | Present | No current complete-flow proof | Occurrence grounding/current authority exists in components; compose and qualify the offered lifecycle |
| Miro | Customer-owned app/OAuth | Present | No current complete-flow proof | Finish client bootstrap; board/item grounding, current access and admission |
| AWS | Customer-owned role via guided CloudFormation | Present | No current complete-flow proof | Resource grounding, current role/account/resource access and admission |
| Figma | Scoped customer plan credential | Present | Token/setup reads are not complete-flow proof | File/design grounding, current plan/resource access and admission |
| HiBob | Scoped customer service credential | Present | No current complete-flow proof | People/resource grounding, current restricted access and admission |
| Ashby | Scoped customer API credential | Present | No current complete-flow proof | Job/resource grounding, current resource access and admission |
| Discord | Customer-owned guided bot/application | Missing | Setup/components only | Durable active acquisition/event/canonical composition, grounding and current access |
| Signal | Catalog marks externally unsupported | Missing | No supported production qualification | Keep unavailable; supported-provider decision precedes an offered production lifecycle |

All rows also require fresh exact-generation UI → bounded history/live → canonical owner →
pre-Think proof, including restart/replay, expiry/revocation/reconnect, deletion/access narrowing and
tenant/employee isolation. Account, plan and provider approval prerequisites are separately listed
per row in the JSON. An unavailable account does not turn an internal engineering gap into an
external-only blocker. Signal's unsupported boundary does not excuse the Discord runtime gap.

The GitHub code adjunct is separately open: acquisition/activation must feed exact default/PR
snapshot jobs, isolated managed CocoIndex processing, the accepted minimal structural graph and
qualified code embeddings. Retain the pinned Jina candidate and earlier failed resource-bound
experiments; no model run, paid call or budget increase occurred here. Document sources retain
their document/aggregate canonical owners; they must not be forced through Evidence's grounding
queue to make this table uniform.

## Requirement, affected paths and lifecycle inventory

Requirement: a shared canonical coordinator must issue the grounding policy for the **trusted
source**. An exact recapture/replay must retain one Evidence/route identity and must not reset
completed work or silently relabel historical installation generations.

Affected producers are `IngestionCoordinator.coordinate_{jira,github,slack,grafana}_v1`,
`coordinate_bounded_source_v1` (Ashby/AWS/Figma/HiBob/Miro), and `coordinate_native_chat_v1`
(Telegram/Discord/Signal). Their capability factories, injected compositions, the legacy GitHub
trial and the local Kubernetes Evidence launcher consume this constructor. The latter omitted a
policy and therefore issued `jira-project-v1` for all 45 real GitHub work records. Explicit trial/
Slack/Grafana policies were already correct. Document projection producers use another owner and
are preserved. Normalized wire decoding, native authority validation, ledger custody, command/
delivery receipts and guarded route publication are unchanged.

Downstream consumers are the exact grounder's typed claim/actor resolver, its durable attempt/
reference decisions, the authorization coordinator and readiness/outbox recovery. The grounder
supports GitHub but the local live deployment had no registered Objects and no current installation
authorization heads. The authorizer also deliberately rejects original-generation work after a
generation change; 43 work records originate in generation 1 and two in generation 2. A current
recapture is not permission to rewrite those historical generation IDs.

Added the explicit GitHub pending-policy repair helper and versioned matrix/qualification receipts.
Modified shared default policy selection, affected default-policy tests and the local Evidence
image reference. Known policies derive from trusted source; unimplemented Evidence-source policies
are labelled `<source>-unconfigured-v1`, so the existing grounder fails closed instead of receiving
a misleading Jira contract. Explicit supplied policies remain supported. No new resolver or
automatic authorization path was introduced.

The repair locks an explicitly selected tenant/source/work set in one transaction, verifies the
registered GitHub descriptor and typed repository claim, and only changes untouched pending
Jira-default work. It appends the existing redrive audit with actor/reason/old/new policy. Missing,
foreign or attempted work rejects; an exact repeat is a no-op. Attempted/parked/leased work needs
its own reviewed recovery, not this incident's shortcut. Audit/attempt state is preserved.

No schema, migration, wire contract, provider scopes/budgets, credentials, callback configuration,
Think policy or canonical writer changed. Retired the incorrect implicit Jira default and replaced
only the local Evidence worker's `managed-v2` image with `managed-v3`; other roles/proxy remain v2.
Historical receipts, migrations and original generations remain. This is an incident-specific
operator repair, not a second runtime writer or customer onboarding step. Keep it while affected
deployments need recovery; removal owner is source-ingestion integration/root, after inventory
finds no untouched GitHub/Jira-default work in supported deployments. Preserve its audit records
and historical decoding/tests when removing the helper.

## Executed proof

Component/native PostgreSQL: 59 passed, two opt-in real-transport variants skipped. Affected checks
cover canonical coordination/replay, cross-generation preservation, GitHub V3 role restarts,
Slack/Grafana default selection and bounded/native-chat adapters. The GitHub check reproduces the
wrong pending policy, rejects missing/attempted repair, performs an audited idempotent correction,
replays the original native delivery without duplicate canonical effects, resolves its exact
repository and restarts the grounder without claiming completed work. It leaves route readiness
closed. This is successful correction through the native boundary, not just rejection containment.
The unsupported native-chat defaults are explicitly asserted; that is not grounding support.

Local deployed repair: made a protected PostgreSQL dump, stopped only the Evidence Deployment,
repaired all 45 rows, and compared before/after hashes of Evidence items, append receipts and
normalized delivery receipts. All immutable rows and original work generations/claims matched.
Forty-five redrive audits were appended. Loaded the new development image and restored one ready
Evidence replica. Fifty-four fresh normalized deliveries then completed with no new quarantine;
canonical items/appends remained 45/45. This is transport/recapture recovery, not a new source edit.
See [policy-repair receipt](artifacts/github-prethink-policy-repair-20261114.json).

Bounded grounding on the current local real-provider-origin data: verified generation 2 is healthy,
loaded current registered provider authority and checked every primary repository against its
approved scope. Registered one exact repository and three numeric provider-user identities using
the existing Object writer. Ran five bounded batches (10/10/10/10/5), with one grounding worker
thread each. All 45 primary references and all 23 available author references resolved; no
grounding quarantine, identity parking or retry was produced. A new worker instance claimed zero
completed records. Original work generations stayed intact. All 45 work records are now
`GROUNDING_COMPLETE_PENDING_AUTHORIZATION`; all 45 outbox routes remain pending, with zero ready
routes and no installation authorization heads. No synthetic authorization grant was written.
See [bounded-grounding receipt](artifacts/github-bounded-grounding-20261114.json).

The first grounding harness compared string claim IDs with integer provider IDs and rejected
before any Object write. Compare the same canonical decimal identity on both sides; the rerun
passed. Retain this failure in the qualification receipt. This operator-driven bounded pass is
not a supervised grounding runtime or a fresh provider revision/live-event qualification.

Affected Ruff/mypy and scoped diff checks are recorded in the closeout. No unrelated frontend,
application-wide or release suite was run. Existing target-release pgvector mismatch and historical
DLQ findings remain; their gates were not relaxed.

## Exact next closure gates

1. Persist an authoritative, exact Evidence/current-generation recapture witness at the canonical
   handoff. Prove successor reauthorization while preserving original work generation, and prove
   absence/forgery/stale generation/foreign tenant/removed scope cannot grant access. Old receipts
   without this witness must not acquire a fabricated attestation.
2. Compose approved source Objects, current installation/resource/item/lifecycle authority and the
   existing grounder/sole authorization coordinator as bounded Kubernetes-owned work. Pause,
   removal, uninstall and reconnect must invalidate authorized reads and batch admission, including
   concurrent/restarted workers. Do not use the legacy trial's direct READY writer as the runtime.
3. Prove durable ready-queue/batch eligibility and recovery with route release/Think disabled, then
   extend each offered source through its own canonical owner and authority contract. This closes
   the shared pre-Think runtime rather than merely moving one captured batch.
4. Complete per-source onboarding/bootstrap and lifecycle gaps in the matrix, GitHub code adjunct,
   target-cloud admin identity/secret custody/RBAC/encryption/recovery, monitoring/load and fresh
   real-provider certification. Review/merge only at the agreed completion gate. Domain setup waits
   for the user's explicit resumption; it is the only newly human-deferred work here.

There are still internal engineering gates. Neither this matrix nor 45 grounded work records
authorizes an all-source design-partner-readiness claim.
