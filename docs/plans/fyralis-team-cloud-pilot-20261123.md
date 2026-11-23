# Fyralis-team cloud pilot — readiness and shortest completion plan

Date: 2026-11-23. Planning/read-only audit; no deployment, provider mutation, runtime repair,
paid/model call, resource increase or source reauthorization is performed by this assessment.
Scope: one Fyralis company deployment; Slack, Notion, Jira, GitHub and stored meeting transcripts.
Existing connections and evidence stay intact. Existing Think-off, employee-access and public-domain
work deferrals are not silently revoked. Cloud launch will need an explicitly resumed ingress task.

## Accepted scope and readiness verdict

User clarification November23: final Fyralis-team launch includes answers/briefs powered by Think,
used only by the CEO with access to all approved ingested data. Current work stops before Think;
source-dependent retrieval preparation, including GitHub code indexing/tree/embeddings, belongs
inside ingestion closure. Employee-specific ACL/account linking remains deferred. Preserve tenant,
provider authority, resource selection, secret protection, generation/revocation and operator gates.
CEO audience does not grant provider access to data the authorizing account cannot read.

Cloud account/domain are unavailable. Complete locally testable ingestion/retrieval preparation
first, then Think qualification as a separate phase, then deploy and test on the eventual cloud
and domain. Do not make cloud provisioning a prerequisite to current engineering. Real public
webhook/cloud IAM/TLS/restore qualification cannot be called locally complete; retain explicit
external gates. No cloud or provider configuration mutation is authorized by this planning update.

Not yet ingestion/retrieval-preparation complete: restore local health and embedding observation,
finish actual GitHub model publication/audits, audit selected-source retrieval contracts, close
remaining selected-source/document/composition gaps and qualify one coherent local release.
Unrelated sources and enterprise-wide discovery are outside this pilot. Existing supported scope
limits must be visible; unsupported content cannot silently become a completed retrieval feature.

## Evidence reviewed

- `docs/learnings/{journey,decisions,todo,learnings}.md` and the existing onboarding/ingestion,
  production-readiness and GitHub completion plans; old planning status is not current proof.
- `docs/reports/slack-automatic-app-live-acceptance-20261119.md`: real one-token app creation,
  credential custody, consent, activation and automatic initial raw/normalized/canonical/READY.
- `docs/reports/artifacts/design-partner-source-readiness-20261118-prethink-v48.json`: source
  limitations and real Notion table/text freshness, current routes and lifecycle evidence.
- Jira authorization/refresh/revoke/successor reports and receipts dated November19–20: broker
  retains publisher/refresh secrets; BYOC gets access-only credentials; real rotations and restart.
- `docs/reports/github-code-completion-20261120.md` and its aggregate: all five base captures and
  graphs, active overlays, PR3 head2/2vectors, retained disk/OOM/lease corrections; full vectors open.
- Google document/native managed receipts dated November16: provider-free integration only,
  zero live Google provider calls; current UI profile expects Workspace delegation/approved subjects.
- `src/fyralis/connectors/google_drive/content.py`, source activation and document pipeline:
  native Docs/Sheets, PDF/text supported; no audio/video transcription feature is established.
- Current Helm chart, GitHub-code profile, release/signature wiring, operator auth and Jira service.
- Read-only local snapshot November23: multiple workloads unready, including GitHub code and CoreDNS;
  code pod has3restarts; host inotify instances back to128; root about2.8GiB free. Checker last
  receipt November21 16:08UTC:36,842cached vectors,10pending targets; no complete receipt found.
  This is a stale/interrupted local qualification, not proof of current progress or a diagnosed
  single cause. Do not turn this planning request into an automatic recovery/retry campaign.

## Source matrix

| Source | Reusable implementation/proof | Pilot-specific remaining gate |
| --- | --- | --- |
| Slack | Guided customer-owned manifest/app creation, rotating user OAuth, selected-channel backfill, local canonical/pre-Think and earlier update/restart proof | Real Fyralis workspace scope; stable event URL; real challenge/signature/new/edit/delete/retry check on offered public-channel scope; current grant rotation/reconnect in final release. Private/DM/files coverage is not inferred. |
| Notion | Customer-owned guided OAuth, selected pages/data sources and new rows, formula/text acquisition, managed current documents/routes and freshness/reconnect proof | Real shared Fyralis resources; declare supported content limits; target-release update/new-row/freshness check. Polling owns content; provider webhook hints are optional acceleration, not the sole correctness path. |
| Jira | BYOC authorization broker, real consent/refresh/revoke/reconnect and successor/restart proof | Cloud broker TLS/enrollment/encryption-key custody/backup/rotation; production callback and app sharing settings for intended users; access-only customer deployment; actual Fyralis site/project activation and post-refresh update. |
| GitHub | Guided App, reviewed repos, bounded backfill/live webhook to canonical/pre-Think; captures/lexical graphs/minimal tree and checkpoint recovery | Real cloud callback/webhook App configuration; target-release native permissions and transport proof. Full default/base/head embedding publication/audits and later model search_code remain separate open feature gates. |
| Transcripts from Drive | Native supported-document acquisition/projection/routing and provider-free lifecycle proof | Confirm actual file format and account. Current managed onboarding is Workspace DWD; real Workspace super-admin/approved subject access was unavailable. Qualify one real folder, new file, edit, removal and recovery through pre-Think. Personal Gmail-only support is not proved by these receipts. |

Stored transcript text is document ingestion. If only recordings exist, ASR, speaker/timestamp
preservation and meeting metadata are additional product work; do not claim Drive performs them.
Start with existing readable transcripts. If Drive organization prerequisites remain unavailable,
explicitly choose a smaller approved alternative (existing Fireflies source or transcript pages in
Notion) or implement/qualify a dedicated folder-only Google auth path. Neither is silently substituted.

## Phases and acceptance gates — revised local-first order

### Phase 1 — Recover the existing local qualification safely

Diagnose current unready roles, host/network/storage constraints and stopped qualifier. Compare
current authority/scope and saved targets before native recovery; preserve cache, failures,
connections and budgets. Keep one code owner at2CPU/2GiB and Think/release off. No repeated consent
or blanket retry, lifecycle SQL rewrite, cache reset or additional image deletion.

Gate: selected role graph healthy; actual post-recovery cache/checkpoint progress; active bounded
checker; current source flags unchanged. A Ready pod alone is insufficient.

### Phase 2 — Close source-specific retrieval preparation

Scope update later November23: provider closed PR1/2/3/12/19 and user explicitly chose default-
branch embedding completion plus closed-PR retirement. This supersedes earlier requirements in
this plan to finish those five obsolete PR model targets; retain their incomplete receipts.
Full default vectors/input audits and actual restart remain required. General PR infrastructure
and existing reference tests remain; no closed overlay reactivation or historical rewrite.

Build a code/consumer-backed matrix for every item below: implemented, executed evidence, missing,
unsupported/not offered, or externally blocked. Confirm the existing retrieval consumers' required
contracts before adding features; no speculative second graph/index or all-source embedding owner.

| Source | Ingestion-owned retrieval preparation to audit/close |
| --- | --- |
| GitHub | Approved default/PR snapshots, correct PR base/head association, file coverage/exclusions, CocoIndex chunks, minimal structural tree/symbol/dependency relationships already in scope, lexical serving, full pinned model vectors and atomic promotion; current/old-generation and removal fences. Native reads qualify here; model-issued search_code comes later. |
| Slack | Message identity/body, channel context, timestamps/permalinks, offered thread/reply context, revisions/deletions and supported attachments. Resolve actual existing reader dependencies; label private/DM/files gaps instead of claiming company-wide completeness. |
| Notion | Pages/data sources/rows, hierarchy, supported blocks/properties/relations, stable document sections, source links, fresh revisions/new rows and archived/deleted withdrawal. Declare media/file/reference coverage limits. |
| Jira | Issues, offered comments, project/status/context and existing supported issue relationships, stable source links, revisions/deletion and source-security fences needed by current readers. Preserve broker-only publisher/refresh custody. |
| Drive transcripts | Confirm account/auth path and transcript format; selected-folder discovery, supported text/Docs extraction, stable sections/source references and meeting/speaker/time metadata when present and required by existing contracts, new/edited/removed files and document routes. Preserve source content; do not fabricate missing metadata or imply ASR. |
| Shared | Canonical identity/currentness, deterministic grounding, durable pre-Think eligibility, existing chunk/search/metadata interfaces, queryable current source references, bounded pagination and stale/deleted content exclusion. Reuse current canonical/document owners. |

Gate: GitHub full saved-target chunk/vector/input audits and actual publication pass; each selected
source's offered retrieval interface has native positive proof and relevant revision/removal/restart
checks. Data reaching canonical storage alone does not prove that interface is usable. Reuse
unchanged proofs; test only changed contracts and concrete dependent paths.

### Phase 3 — Close remaining onboarding and automatic backfill/live gaps

For each selected source, confirm guided first-time app/credential setup, authority discovery,
explicit scope, bounded canary, review, activation and automatic managed worker uptake, including
truthful UI backfill/live/failure progress. Qualify refresh/rotation, revocation/reconnect and
checkpoints at source-specific boundaries without repeating the entire shared ingestion suite.
Use actual authorized accounts where available; no synthetic substitute for live provider proof.

After shared recovery, independent future lanes can cover(A)Slack/Jira,(B)Notion/Drive and
(C)GitHub/code. Reuse the existing source tests and ask the user only for genuine consent/setup.
Provider-free webhook verification can complete locally; real public deliveries await ingress.
Drive account availability remains unresolved: current managed profile expects Workspace DWD,
while last confirmed availability was personal Gmail only. Close the supported authentication
choice and its engineering locally where possible; retain actual account authorization as an
explicit external gate. Do not silently replace Drive with another transcript provider.

Gate: each available source completes UI→bounded history→fresh update→raw→normalized→canonical→
retrieval-ready/pre-Think; unavailable live steps are separately named. No manual role launch or
DB activation is needed after UI approval.

### Phase 4 — Qualify one coherent local release and shared recovery

Inventory/review required changes in the dirty working tree, preserving unrelated work. Build one
image containing selected source/document/code and Jira-client paths, pinned model/dependencies,
migrations and role policies. Exercise its nonowner runtime composition, secret projection/rotation,
operator restart recovery, existing vulnerability/release gates and selected UI workflow.
Run one final-composition shared restart/replay/duplicate/transport-outage and isolated backup/restore
campaign; retain topic policies/offsets, checkpoints, raw/canonical identities and revoked-generation
fences. Add source-specific checks only where the boundary differs. Measure representative agreed
volume, disk/memory, backlog/freshness and recovery at current limits. No new paid infrastructure.

Gate: one reproducible local deployment, qualified selected-source paths, no runtime admin DB
credential or secret leakage, recovery receipts and honest progress UI. Signed publication and
positive artifact verification remain required release gates; if external CI permissions are
unavailable, record that external gate separately rather than marking the artifact signed.

### Phase 5 — Local ingestion/retrieval-preparation sign-off

Produce the five-source matrix with implementation/native/live status, supported coverage,
backfill/live progress, retrieval features and exact remaining external steps. Distinguish
"local engineering complete" from "all five sources live-qualified" if Drive access or ingress is
unavailable. Unfinished full GitHub embeddings are an internal gap in this milestone, not an
optional feature waived by an ingestion-only label. No model-issued search_code or Think call.

Gate: no unacknowledged internal work in the declared ingestion/retrieval scope; only explicitly
listed external account/public-endpoint/cloud execution gates remain. This is readiness to proceed
to the next phase, not a claim the final CEO product or cloud deployment is complete.

### Later phase — Think and CEO-facing product

Separate audit/execution for actual retrieval tool calls(including model search_code), bounded Think,
answers/briefs, current citations, budgets, failure handling and CEO-only authenticated serving.
Employee-specific ACL remains deferred for this audience; operator/tenant/provider authorization
is preserved. Do not enable Think automatically at ingestion sign-off.

### Later phase — Cloud/domain deployment and qualification

Once account/domain are available, select cloud/region/budget and deploy the verified release using
existing Helm composition. Configure actual private PostgreSQL/Kafka/object storage, managed
secrets and scoped IAM/KMS, TLS trust, nonowner roles, egress and durable review/Jira broker state.
A stable HTTPS endpoint is required; Cloudflare is optional. Restrict administration; expose only
necessary callbacks and signature-verifying webhook routes.

Connect real Fyralis scopes against final callbacks; verify live public Slack/GitHub events and
any offered Notion signals, actual provider refresh and transcript ingestion. Execute cloud-specific
load/monitoring/backup/stale-restore/rollback checks instead of repeating all component suites.
Only after CEO product and cloud gates pass can the full internal product be called launch-ready.

## Execution order and speed

Immediate critical path: local health → GitHub full publication plus selected-source retrieval
contract audit → missing onboarding/document/live wiring → one local release/recovery gate → local
sign-off. Run independent source work after shared recovery. Do not wait for domain/cloud to close
locally testable engineering; do not use their absence to excuse internal work. Keep unqualified
external proof visible. Finish Think afterward, then actual cloud/domain deployment and testing.
No fixed completion date is justified before the remaining contract gaps and account options are
known. Avoid unrelated sources, new generic retrieval architecture and repeated broad test suites.

## Lifecycle / cleanup accounting for later implementation

Added: this revised plan and later scoped proof artifacts; cloud environment only in its later phase. Modified later:
selected release wiring and only demonstrated cloud/source gaps, associated scoped tests/runbooks.
Superseded after parity: mixed local development composition as the deployment reference. Preserved:
all historical migrations, local connections, failed-run bundles, raw data/checkpoints and earlier
receipts. No existing image/data/volume/connection deletion is authorized by this plan.
Runtime contracts/schema changes are not proposed without a demonstrated gate failure. Cloud-specific
secrets/IDs stay outside repository/receipts. Any temporary compatibility path must name its owner
and removal gate when introduced. Broader historical-image cleanup retains its existing signed-
release parity gate; the November21 eleven-tag exception is already exhausted.

## Current provider references checked for planning

- [Slack rate limits](https://docs.slack.dev/apis/web-api/rate-limits): internal customer-built
  apps and commercially distributed non-Marketplace apps have different treatment; verify the
  actual internal deployment classification, do not assume distribution approval for partners.
- [Atlassian 3LO](https://developer.atlassian.com/cloud/jira/software/oauth-2-3lo-apps/): configure
  the correct registered callback and intended sharing/access model; keep refresh ownership singular.
- [Google credential choices](https://developers.google.com/workspace/guides/create-credentials):
  limited shared-document access need not inherently require DWD, but the currently qualified
  managed Fyralis profile uses DWD; a narrower alternative needs explicit implementation/proof.
