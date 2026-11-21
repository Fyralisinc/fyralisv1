# Miro source closure through pre-Think — 2026-11-16

Authorized after Notion, with independent source cores prepared in parallel. Reuse existing native
Miro canonical/grounding/successor and shared custody/recovery infrastructure. Think and route
release stay false; employee access and domain/Cloudflare remain deferred. No live Miro grant is
currently configured in the local onboarding deployment.

## Boundaries and observed gaps

The provider grant covers boards visible to the authorizing user in the installed team, not all
private boards across a company. Derive team/user from OAuth plus token introspection and board
IDs from discovery; the operator selects names. Do not claim token introspection proves a company
administrator role. Enterprise Content Admin metadata is not a private-board content grant. Use a
guided customer-owned app for this BYOC deployment, scoped to boards:read. Expiring authorization
is chosen when the app is created; a nonexpiring app requires replacement, not a settings toggle.

The current production canary runs full acquisition into the production raw topic while disabled,
with memory-only checkpoints, then truncates reported digests. The production normalizer requires
approved active authority and persisted checkpoints. Rejecting that mismatch does not complete
onboarding. The source read client also lets generic HTTP transport errors escape, which the
supervisor correctly refuses to treat as authorized retries. App client configuration is operator-
supplied and OAuth state does not yet bind the app pair.

## Ordered gates

1. Preview core: sealed trial-only custody, actual provider item bounds and pure content projection
   shared with V2 normalization. No enabled clone, fabricated native checkpoint/grant, production
   broker or canonical eligibility. Provider list minimum10 means a smaller configured bound gets
   actionable feedback before credential/HTTP/file access; explicit correction is required. Sample
   one selected board and one item page without following continuation. Report unvisited coverage.
   Native nonowner PG and dependent parser gates pass; active operations/receipt/UI integration is
   underway. Old production-canary receipts must not silently become valid new preview receipts.
2. Read recovery: a source-specific safe-GET outage type retains existing bounded waits through the
   actual read client, poll runner and supervisor. Preserve SourceHttpError compatibility. Credential,
   authority, cursor, malformed and one-use OAuth ambiguity stay terminal. Component RED→GREEN
   passes; persisted native checkpoint/restart/fencing qualification also passes. Its exact nonowner
   activation and checkpoint owner waits, resumes page1, restarts, completes four raw captures and
   fences a later401 across restart. See the [scoped proof](../reports/artifacts/miro-safe-read-recovery-native-proof-20261116.json).
   No retry allowance,
   schema, queue or cursor reset is added.
3. MB0 app core before UI/ops: dedicated tenant/source/connector/generation/callback-bound app pair,
   protected receipt and exact projected Secret. Reuse existing Kubernetes custody and atomic-file
   primitives; preserve the Notion-specific implementation. One current pair governs begin, code
   exchange, refresh and revoke; opaque state privately binds it. Prove wrong-pair/nonrotating-app
   correction, projection lag, restart, changed pair, tenant/team/callback and stale-generation fences.
   Then add guided CSRF-protected setup and exact generated configuration/provider links.
4. Align optional local mounts/RBAC and poll/onboarding pair resolution after MB0. Onboarding alone
   may write the dedicated app target; both existing OAuth writers retain only the named token
   target. Keep known mount lag isolated from peers and foreign bytes terminal. Preserve current
   Notion grant/configuration. A real Miro authorization is human-owned and requested only when
   the concrete configuration and candidate are ready.
5. Live qualification: selected board, disabled bounded canary, review/activation, bounded backfill,
   polling update, verified raw custody, V2 normalization, native current-use grounding and durable
   pre-Think eligibility. Reuse G0/G1/G2 evidence where unchanged; qualify the new connected boundary,
   restart and reviewed successor. Record unavailable team/distribution/enterprise cases separately.

## Lifecycle and cleanup

Add narrowly typed preview/error/app contracts and scoped tests; modify current Miro operations,
receipt readers, HTTP guidance, app-resolution/state and exact poll composition. No database schema,
policy or new publication owner is currently needed. Preserve historical SQL/raw/failed receipts,
legacy low-level full-capture helpers and immutable old wire readers. Retire the active production-
topic canary and min(count,limit) path when the replacement gate passes; search every issuer,
restore/approval/activation consumer and runtime composition. Root owns legacy app-mode removal
after all active deployments migrate with native refresh/revoke/restart parity. Do not reinterpret
old receipts or import an old grant automatically.

Miro retired experimental webhooks on2025-12-05; polling is the supported live transport here, not
an externally blocked webhook implementation. The refresh reference documents form-body token
parameters; code-exchange reference and official SDK still use a query URL. Move refresh only with
its native proof, keep errors/request logging secret-safe, and do not claim undocumented code-body
support. Shared target-cloud admin identity, KMS/secrets, restore/load and release remain separate.

Primary provider references: [OAuth](https://developers.miro.com/docs/getting-started-with-oauth),
[expiring tokens](https://developers.miro.com/reference/authorization-flow-for-expiring-tokens),
[refresh body](https://developers.miro.com/reference/get-new-access-token-using-refresh-token),
[code exchange](https://developers.miro.com/reference/exchange-authorization-code-with-access-token),
[distribution](https://developers.miro.com/docs/deploy-a-miro-app),
[retired webhooks](https://developers.miro.com/changelog/removed-experimental-webhooks-support).

## Current checkpoint — 2026-11-16, v21

Gates1–4 are implemented/native-qualified and the local combined profile is deployed. Actual native
HTTP correction/restart, private app-state binding, credential versions, same-pair form-body refresh,
revoke, discovery names, partial restart, sealed production-free preview, old receipt correction,
app-poll isolation/current-generation recovery and optional profile/reapply/nonroot controls pass.
Top-level Miro-only onboarding additionally completes with absent/unused legacy raw configuration
and production S3/Kafka constructors forbidden. Other governed sources retain their requirements.
All eight roles match immutable v21; app/token targets are empty pending human setup. Existing
Miro raw/control/DLQ/normalized topics were discovered without creating/resetting them.

Gate5 is active: app setup/real authorization is requested in the UI. No real Miro grant, enterprise
distribution/visibility, connected backfill/live delivery or live successor claim yet. See the
[native proof](../reports/artifacts/miro-guided-source-native-proof-20261116.json) and
[v17 matrix](../reports/artifacts/design-partner-source-readiness-20261116-prethink-v17.json).

## Live gate5 checkpoint — 2026-11-16, 10:16 UTC

Real human expiring-app consent, explicit one-board scope/canary/activation and bounded backfill
succeeded.8 SHA/parser-valid raw captures,6 normalization receipts,3 canonical/current native
records,3 primary grounded READY/authorized routes. Missing Evidence issuer-state mount caused
correct authority rejection/crashloop; exact read-only PVC/ConfigMap wiring now recovers retained
Kafka deliveries. Local+Helm11 scoped checks pass without credentials/grants/runtime guard changes.
Actual managed poll/Evidence restart preserves checkpoints and canonical/head/payload digests.
Human M1 now passes original raw/native current content:12 verified raw captures,10 normalization
receipts and4 current grounded/authorized READY routes;3 superseded heads ACCESS_PARKED. Live rotating refresh, successor,
external distribution/enterprise visibility and target-cloud operation are not claimed by this gate.

Actual forced refresh and ordinary managed projection now pass: v1→v2, same reviewed provider
identity/scope, then additional managed v3 before new-pod startup, pending-none/current mount and
unchanged4 current authorized records after restart. The401 trigger is an inference, not directly
traced; natural expiry is unproven. Exact g1 authority is frozen for human reviewed reconnect.
See [live rotation](../reports/artifacts/miro-live-credential-rotation-proof-20261116.json).

## Live gate5 successor checkpoint — 2026-11-16, 11:10 UTC

Human reviewed app reuse/fresh same-team authorization and one-board canary/approval/activation g2
pass. Four exact-g2 original raw objects SHA/parser-valid→4normalized receipts→4current canonical
IDs, native get/bulk/visible, primary grounding and authorized READY routes. M1 present once; total
Evidence7unchanged. Stable canonical/work IDs are revalidated by fresh g2 witnesses and current
item/installation auth heads; original grounding-work generation1 is not current grant authority.
Frozen predecessor producer authority and real checkpoint authority digest are denied. No source
runtime fix or repeated S3 scan was required to correct the observer's generation interpretation.

The available one-board connected correctness/lifecycle gate is qualified. Broader distribution,
enterprise/private visibility, representative partner load, natural expiry/unexpected external
revocation and shared target-cloud release are separate unqualified scopes. Think/release remain
false, employee/domain deferrals stand. See the versioned successor proof and v21 readiness matrix.
