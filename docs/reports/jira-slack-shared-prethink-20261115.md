# Jira/Slack shared pre-Think continuation — 2026-11-15

Phase 4 remains open. Reuse the qualified GitHub transport/custody/canonical/grounding/admission
infrastructure and test the changed source boundaries. Think and route release remain disabled;
domain/Cloudflare remains human-deferred. The [v7 all-source matrix](artifacts/design-partner-source-readiness-20261115-prethink-v7.json)
preserves the other fourteen source rows without fresh qualification claims.

## Requirement and affected paths

An activated native source must retain verified typed authority across restart, reach the sole
canonical owner, and become deterministically grounded/currently authorized before durable batch
eligibility. A stale READY row must not bypass pause, scope removal, tenant isolation or generation
fences. Owner-only adapter tests were insufficient: Jira did not persist the typed authority its
normalizer consumes; only GitHub had a managed pre-Think binding; native normalized Evidence
selection remained unbound; current-use SQL/authorization guards special-cased GitHub. Slack's
existing file producer also requested no `files:read` and rejected its official download host.

Affected issuance: Jira activation, protected approved/enabled loaders, Slack OAuth request and
manifest. Affected consumers: native raw registrations, canonical capability observers, native
Evidence composition, exact grounder/Objects catalog and sole AuthorizationCoordinator. Affected
reads/publication: Evidence current-use SQL and both native route claims. Durable paths: typed
installation stores, source snapshots, normalized delivery attestations, grounding work, existing
source-head transitions and route eligibility. No new canonical writer, model or queue owner.

## Implementation and lifecycle

* Add `source_prethink.py`, parameterizing the existing GitHub worker over exact Jira project and
  Slack conversation identities/access compartments. Catalog/ground/evaluate only the selected
  source and tenant. Existing Jira/Slack source projectors remain their head writers; the shared
  worker does not synthesize their item/scope truth. GitHub's original head projector is preserved.
* Replace `github_prethink.py` with compatibility imports, preserving existing callers and GitHub
  object/idempotency identities. Native identity-role composition selects the shared implementation.
* Persist Jira typed authority before acquisition and use its digest. Bind the enabled artifact to
  its protected approved configuration, including site/account/transport identity. Inactive Jira
  lifecycle does not stall discovery of other sources. Existing incompatible digest rows require a
  governed successor; they are not overwritten silently. Jira snapshots initialize absent shared
  project truth independently of each issue's revision: reverse-ordered issues cannot stall ack or
  overwrite project/access controls. Per-item snapshot writes use the existing atomic boundary;
  older snapshots preserve deletion/denial, while explicit higher-version correction remains.
* Bind configured GitHub/Jira/Slack Evidence adapters to the existing concrete consumer/coordinator.
  Canonical writes use the Evidence credential. `FYRALIS_AUTHORITY_DATABASE_URL` is mandatory for
  this binding: an independently provisioned identity-repair-redrive credential supplies source
  projections/descriptor issuance, with tenant scope on fresh connections and foreign-tenant routing rejected before any authority
  read. Evidence-role grants
  remain unchanged. Add identity-role SELECT for Jira/Slack typed authorities and descriptor INSERT;
  preserve its existing authorizer responsibilities. Both credentials belong in the deployment's
  Secret store; this change does not qualify cloud IAM/KMS or secret rotation.
* Require Slack `files:read` with actionable explicit reauthorization guidance. Permit only exact
  official `https://files.slack.com` downloads for production Slack, preserving bounded bodies,
  no redirects, credential refresh and post-download authority verification. Preserve restricted
  conversation polling and public-only event subscription policy; do not turn DMs into public data.
* Forward migration 033 extends the already-governed current-use checks to Jira/Slack and matches
  each work row's source type. Preserve all prior migrations/receipts and legacy non-managed
  fallback semantics. The bundle now has 228 entries. No new table or parallel publication schema.

Compatibility owner: ingestion/root. Retire GitHub aliases only after all supported explicit helpers,
qualification scripts and import consumers migrate and exact GitHub regression passes. Historical
proof/migrations remain. No second automatic implementation, dual read/write or runtime feature
flag was introduced. Local full-code Deployment is deliberately scaled to zero as described below;
this is operational suspension of its failed index job, not removal of its durable state.

## Executed evidence

The Jira reverse-issue regression first failed at the stale shared-project head. After correction,
17 selected Jira projection/native/shared cases and four focused denial-replay cases pass, including
explicit restoration/access correction and stale/conflicting controls. Snapshot observers run after
canonical persistence and before broker acknowledgement, so this gates a real stuck-offset boundary.

The scoped source run passes 85 checks: Jira activation/artifact replay, OAuth/callback correction,
Slack official-origin file acquisition, actual V3 raw custody/normalization/canonical handling,
native entrypoint and immutable migration lock. Shared PostgreSQL cases reuse the source snapshot
seed helpers, retaining the source tests' independent deletion controls. They prove managed
catalog/grounding, native reads and both claims, duplicate-free restart, unrelated tenant/source
isolation, projector-absent pause, approved resume, durable explicit denial and higher-version
explicit correction. Exact nonowner identity-role cases prove typed-authority reads with tenant RLS.
Seventeen environment-composition checks, including foreign-tenant rejection before database
access and actual split-role proof, feed source fixture bytes through the real native normalizer and
EvidenceCoordinatorWorker: canonical rows use the nonowner Evidence credential; typed reads,
descriptor issuance and head projection use the nonowner authority credential. Replay acknowledges
without duplicate work. Evidence's descriptor/head INSERT remains denied. The complete database
policy gate passes; the earlier eight GitHub shared-worker cases and exact-nonowner case remain
qualified. Thirty-eight affected release/packaging checks pass; all 227 prior SQL hashes are intact.
See current source tests rather than inferring a live provider pipeline from these provider-free runs.

Actual provider preflight is narrower: the existing Slack token authenticates and can read all ten
previously selected conversation identities, but lacks `files:read`; the saved Jira access token
returns 401 and has a stored refresh token. Native refresh recovery remains to be tried before any
fresh-consent claim. See [live preflight report](jira-slack-live-preflight-20261115.md). No source
content, credential value, access grant or lifecycle was modified by this preflight.

GitHub capture check: all 4,016 unique blob tasks and 588 tree tasks finished. The sealed manifest
covers 4,778 paths: 4,776 acquired and two explicitly excluded oversized files. Actual S3 manifest
and 90,347,520-byte snapshot archive digests verify. The representative index repeatedly OOMKilled
at the unchanged 2 GiB limit. Preserve the queued job/failed attempts; code replicas are zero and
visible code heads are zero. This is an internal memory-bounded index repair gate, not a provider
approval blocker or a qualified minimal-tree/lexical/embedding result. See [receipt](artifacts/github-capture-index-check-20261115.json).

## Remaining gates

Jira/Slack are not design-partner ready. Finish guided app/bootstrap ownership and callback/signing/
rotation setup, migrate legacy artifacts only through explicit verified scope review, wire current
native roles/Secrets in the local Kubernetes deployment and qualify the complete connected flow.
Jira needs verified refresh/recovery and successor lifecycle UX; Slack needs additional attachment
consent and reviewed access compartments for legacy DMs. Then exercise provider backfill/live,
restart/replay, token expiry/revoke/reconnect, missed updates/deletion and employee access. Public
webhooks cannot be production-qualified under the deliberately deferred domain setup. Other source
rows, pinned embeddings and target-cloud/security/restore/load gates remain in the matrix.

Removed now: duplicated GitHub worker implementation and native normalized-delivery stub for these
three configured sources. Preserved: source-owned normalizers/canonical stores/projectors, historical
migrations/failed artifacts, explicit GitHub API helpers and all unrelated source composition.
Overall completion PR remains unmerged while these required gates remain open.
