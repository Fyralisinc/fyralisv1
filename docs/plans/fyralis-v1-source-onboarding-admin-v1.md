# Fyralis V1 source onboarding admin

- **Status:** provider-free implementation complete for the unified 15-source Sources hub, strict
  source-owned setup routes, complete Google Workspace service selection, durable lifecycle
  recovery and an optional isolated Helm workload; live-provider, target-cluster and native-worker
  uptake qualification remain distinct follow-on gates
- **Date:** 2026-11-06
- **Base:** `origin/codex/native-ingestion-integration-v1` at `80943455`

## Current requirement

Give a company operator one consistent place to connect and operate every implemented native
source. The UI may guide different provider mechanisms, but it must not pretend that every source
has the same authorization contract. It must preserve the native connector rule: create one
disabled installation generation, verify exact provider authority, select explicit scope, run a
bounded canary and require explicit activation before acquisition begins.

The smallest executable core is a provider-neutral lifecycle controller, a static catalog of the
currently supported sources and authorization modes, and an authenticated Sources web surface.
Provider-specific OAuth callbacks, device sessions and credential vaults remain source-owned and
are reached through adapters. This boundary orchestrates them; it does not replace them.

## Completion tranche lifecycle accounting — 2026-11-07

This tranche completes the onboarding implementation rather than broadening ingestion semantics.

### Add

- source-owned mounted onboarding adapters for every implemented native connector still shown as
  unavailable;
- explicit Google Calendar and Google Drive setup beneath the existing Workspace DWD authority;
- per-service activation and health visibility where the Workspace services cannot activate
  atomically;
- deployed control-plane, HTTPS callback, exact Secret-patch RBAC, projected credential mounts and
  Telegram-session persistence contracts;
- activation-uptake and health receipts proving that one authorized native worker consumes each
  enabled installation;
- provider-free browser, restart, revocation, rotation, pause, reconnect and disconnect proofs.

### Modify

- the catalog so it represents every implemented native source capability without implying that
  Gmail alone is the whole Workspace suite;
- the executable composition so every configured source mounts only its source-owned adapter;
- the Sources views so initial sync, continuing health and required operator recovery are visible;
- Helm values/schema/templates and operator documentation for the isolated onboarding role.

### Supersede

- manual source-local setup as the intended operator entry point, source by source and only after
  route-equivalence proof;
- the Gmail-only Workspace presentation once Calendar and Drive selection/activation are proved.

### Retire or delete in the same source-equivalence change

- each superseded source-local page, compatibility wrapper and its active tests after the mounted
  route proves the same authority, scope, canary, activation and restart behavior;
- no historical migration, receipt, failed-run bundle or qualification report.

### Preserve deliberately

- all provider-native clients, custody, normalization and canonical-writer paths;
- the disabled-generation, bounded-canary, explicit-review and separate-activation sequence;
- source-specific authorization semantics and existing provider configuration formats;
- model Search/code-context MCP and approved-operation MCP, which are not source acquisition.

### No change

- canonical Evidence schemas, retrieval, batching, Think, actor/entity resolution and model calls;
- live-provider or production claims until their distinct evidence gates pass.

Temporary dual entry points are owned by each source connector. Removal requires provider-free
route equivalence plus any available live onboarding proof, followed by a producer/consumer search
showing no active caller. Commercial sources without an available tenant may close implementation
provider-free, but remain explicitly labelled live qualification pending.

## Operator flow

```text
Sources hub
    -> choose source
    -> satisfy provider prerequisites
    -> authorize/install, enter a machine credential, pair a device, or configure delegation
    -> verify provider tenant and principal
    -> discover and select explicit resources/subjects
    -> run bounded canary while the generation is disabled
    -> review content-free result
    -> explicitly activate
    -> observe initial sync and continuing health
```

The four setup modes are:

1. **OAuth or app installation:** Slack, Notion, GitHub and Discord.
2. **Machine credential:** Jira, Fireflies, Grafana, HiBob, Ashby, AWS, Figma and Miro.
3. **Device authorization:** Telegram and Signal.
4. **Enterprise delegation:** Google Workspace domain-wide delegation for Gmail, Calendar and
   Drive.

These are presentation and orchestration modes, not alternate ingestion transports. All completed
connections still feed the existing provider-native acquisition path.

## Lifecycle accounting

### Persistent control-plane slice (2026-11-06)

This slice adds durable storage only for the provider-neutral lifecycle after the in-memory core
proved its transition semantics. It modifies the lifecycle to accept an optional durable commit
boundary and adds one connector-runtime migration plus a PostgreSQL store. Existing in-memory
callers remain unchanged. No provider bridge, HTTP route, credential format, acquisition worker,
canonical writer or model path is superseded or retired in this slice.

The database stores the exact lifecycle snapshot and content-free transition receipts, fenced by
tenant, connector installation and generation. A transition is committed to PostgreSQL before the
process-local snapshot advances; a restarted process can restore the same generation, while a
stale process fails closed instead of overwriting a newer transition.

Provider-specific recovery is now proved for the mounted sources. Slack/Notion rediscover their
workspace and exact selected resources, then require the exact enabled artifact for active states.
Their disconnect path removes the Slack workspace installation where the provider API permits it,
guides Notion's administrator-owned connection removal, permanently fences the generation and
supports retirement-only retry after local credential projection failure. Slack event ingress also
reloads the durable lifecycle before and after custody.
Telegram restores the prepared disabled artifact, refreshes TDLib account/dialog authority and
requires a matching enabled artifact for active states. Jira persists only its non-secret site and
account context before credential advancement, rediscovers authority before scope selection, and
requires exact disabled or enabled configuration according to lifecycle state. OAuth state and
device login exchanges remain intentionally process-local and restart from their provider-owned
entry point. The deployed HTTP process, Kubernetes RBAC and Secret mounts remain later gates.

### Add

- immutable source catalog entries describing setup mode and honest operator prerequisites;
- an in-memory provider-neutral onboarding lifecycle with generation-fenced transitions;
- a PostgreSQL-backed commit boundary for exact lifecycle snapshots and content-free transition
  receipts, while preserving in-memory behavior for existing callers;
- an authenticated, CSRF-protected Sources hub with list, detail and delegated action endpoints;
- provider-free tests proving authentication, transition order and secret-safe rendering.
- a credential-custody boundary that patches only pre-created, explicitly configured Kubernetes
  Secret keys and resolves them only through exact read-only volume mounts;
- a mounted Jira Cloud route proving machine-credential entry, account verification, project
  discovery/selection, disabled bounded canary, review and activation.

### Modify

- composition only after the three independent cores pass: bind the catalog, lifecycle controller
  and HTTP surface through one application service;
- add connector-runtime migration ``025_source_connection_lifecycle.sql`` and its manifest entry;
- current-position documentation and public contract snapshots only if active exports change.

### Supersede

- no native connector contract;
- manual CLI/runbook orchestration as the intended day-to-day operator experience, once an
  equivalent provider adapter is bound and proved through this UI.

### Retire or delete now

- nothing in the first core boundary. Existing Slack/Notion trial OAuth and Telegram browser flows
  remain the proved provider-specific implementations until the unified surface delegates to them.

### Preserve deliberately

- every native client, webhook, poller, custody writer, normalizer and canonical writer;
- provider-specific authority, access and scope contracts;
- the disabled-generation, bounded-canary and explicit-activation rule;
- Google Workspace DWD as the company path and user OAuth as a limited test/personal path;
- Telegram TDLib and Signal `signal-cli` deployment boundaries;
- historical migrations, receipts, reports and failed-run evidence;
- model Search/code-context MCP and approved-operation MCP, which are unrelated to onboarding.

### No change

- existing provider credential formats or worker injection. The Kubernetes custody client is
  proved but not granted deployment authority until a separate control-plane role is named;
- ingestion, batching, retrieval, Think, actor/entity or model behavior;
- provider/live/deployment/production qualification status.

### Executable composition slice (2026-11-06)

The first production-shaped composition deliberately mounts only Jira. It loads one exact lifecycle
generation from PostgreSQL, uses one pre-created Kubernetes Secret target plus its projected volume,
and serves the authenticated Sources hub on literal loopback through `fyralis source-onboarding`.
Every other catalog row remains visible and unavailable rather than receiving a fabricated generic
adapter. The configuration is strict and secret-free; the database URL and one-use bootstrap token
come only from secret-delivered environment variables.

Kubernetes Secret PATCH success is not treated as credential availability. Before provider
verification, the submitted credential is constant-time digest-compared with the projected value.
A stale projection leaves the lifecycle disabled and gives fixed retry guidance; the same credential
can be resubmitted after propagation. Mounted requests are serialized per source because provider
side effects precede lifecycle compare-and-swap. This slice adds no Helm workload, RBAC, network
policy, worker activation or second acquisition path.

### Multi-source executable slice (2026-11-06)

The same command now accepts an explicit subset of Jira, Slack/Notion and Telegram instead of
requiring Jira. It merges only those already-proved source-owned routes. Slack/Notion keep their
one-use OAuth exchange and exact expected workspace IDs, write tokens to separate pre-created
Secret keys and confirm projected bytes before discovery. Telegram keeps one lazy official TDLib
owner, closes it before changing from onboarding authority to disabled canary authority, and closes
it on process shutdown. The Telegram owner entry point is now packaged so an installed wheel does
not depend on a repository `scripts/` path.

Cross-source Secret targets, mounted credential files and installation generations must be
distinct. The control plane still writes only disabled/enabled installation artifacts; worker
uptake remains separate. Existing source-local pages remain until live and deployed equivalence
permits their deletion. No universal provider registry, second acquisition path, Helm workload or
production claim is added.

The hub now exposes each mounted source's truthful next action directly on its catalog card, so a
new connection does not require an intermediate detail-page click. Cards render escaped operator
prerequisites and distinguish connect, continue, view and review states. Unmounted sources stay
visible but explicitly unavailable and receive no setup link. This is server-rendered, responsive
and keyboard-focusable; it adds no JavaScript, external assets or provider-side behavior.

### Google Workspace Gmail DWD slice (2026-11-06, provider-free complete)

The first enterprise-delegation proof is deliberately limited to Gmail. It adds a Google-owned
mounted route, disabled Gmail configuration writer, bounded read-only probe, activation writer and
restart validation. It modifies the executable's optional-source composition and credential
collision checks. It supersedes only Google Workspace's previously unavailable hub action. It does
not retire any connector, migration, OAuth test path or qualification
receipt, and it does not change canonical writers, acquisition workers, retrieval, Think or model
behavior.

The DWD token authority and Gmail acquisition installation are separate controls. Deployment may
supply an enabled, generation-fenced DWD authority so onboarding can mint a subject-bound token;
the Gmail installation remains disabled through Directory verification, explicit mailbox
selection and a source-owned bounded probe. Activation writes a distinct enabled Gmail artifact
for exactly the reviewed generation. Directory discovery may narrow the deployment allowlist to
active users but can never expand it. Owner-principal mappings are deployment input rather than
being inferred from Google identity.

Calendar and Drive are deliberately not hidden behind this first route. Calendar additionally
requires explicit calendar selection, while Drive requires trusted roots, access ceilings,
provider permission identity and an explicit impersonation subject. Their source-owned selection
and atomic activation contract remains postponed until this Gmail core proves the enterprise
delegation lifecycle; the hub must label the mounted capability as Gmail and must not claim that
the whole Workspace suite is active.

## Security and truthfulness rules

### Notion live OAuth correction — 2026-11-07

Notion workspace authority is now learned from the signed OAuth callback rather than supplied by
the operator or guessed from deployment state. The callback binds both the exact durable lifecycle
and Kubernetes credential write to the provider-reported workspace. Restart may automatically
recover only one matching Notion installation; multiple installations require an explicit future
deployment selection contract.

The token exchange now requires and atomically custodies the access/refresh pair in one versioned
secret payload. Existing native clients resolve only its access member. Long-running automatic
refresh remains owned by the native acquisition runtime and is recorded as an explicit production
gate; onboarding does not claim that separate worker behavior.

- The bootstrap operator token is accepted only in a POST body and is exchanged once for an
  HttpOnly, Secure, ``SameSite=Lax`` session cookie. Lax is required so the cookie returns on the
  provider's top-level OAuth redirect; signed one-use OAuth state authorizes the public callback,
  while origin and CSRF checks continue to guard every mutation. The token never appears in a URL.
- Every state-changing request carries a CSRF token and exact installation generation.
- The lifecycle stores only opaque secret references. Raw credentials are never returned in views,
  receipts, exceptions or logs.
- The UI displays the provider tenant/principal after verification and does not infer that identity
  from operator input.
- Scope selection remains explicit. Discovery does not authorize acquisition.
- A canary is bounded and cannot activate its generation. Activation is a separate operator action.
- No adapter may write canonical Evidence or start Think from the onboarding request path.

## Implementation sequence and cleanup gate

1. Prove the lifecycle, catalog and HTTP surface independently with provider-free tests.
2. Compose them behind a small controller protocol without persistence or provider behavior.
3. Bind one representative of each setup mode to an existing source implementation.
4. Persist the provider-neutral lifecycle in the existing connector-runtime PostgreSQL boundary
   with restart and stale-writer proof, then recompose Slack/Notion, Telegram and Jira from their
   exact source-owned authority. This provider-free recovery gate is complete.
5. Replace each old source-local entry page only after the unified route proves the same authority,
   scope, canary and activation result. The integration owner must then delete the superseded route
   and test in the same change rather than keep two operator experiences indefinitely.

The executable composition is now complete provider-free for all 15 catalog sources. Google
Workspace keeps separate Gmail, Calendar and Drive selection, canary and activation state under one
verified DWD authority. The next gates are live-provider qualification, deployed qualification of
Kubernetes/proxy/persistent-volume dependencies and enabled-artifact worker uptake. Do not
generalize the source-specific configurations into a universal provider schema.

The first bridge slice now reuses the existing Slack/Notion OAuth service through exact discovered
workspace identity, reflects Telegram TDLib account and dialog evidence through exact generation,
and proves the credential/delegation callback contract through provider-free tests. Slack/Notion
now bind their existing secret resolver to source-owned, three-operation disabled canaries and
exact-generation activation writers. Telegram now prepares an exact
disabled installation, accepts a source-owned bounded-canary callback, requires canary review and
then enables that same installation. Fireflies, Grafana, AWS, HiBob, Ashby, Figma and Miro now also
bind concrete source-owned credential verification, exact-scope review, canary and activation
operations. No bridge manufactures provider evidence, readiness or activation; live providers and
worker uptake remain separate qualification gates.

Figma uses a read-only company plan access token in production and labels a personal access token
qualification-only. One team, folder or file URL seeds bounded current-folder discovery; the
operator still selects exact admitted roots. The authority records credential kind and expiry, and
expired credentials stop before secret resolution. A real plan-token run and successor-generation
rotation remain required before production qualification.

Jira accepts its API token only as a password form value, stores it through the custody boundary,
verifies the exact Jira account from the provider, discovers visible projects and writes a disabled
configuration for the explicit selected subset. Its canary re-verifies that account and reads one
bounded issue page from the first selected project without custody or canonical writes. A failed
credential may replace the same pre-verification Secret reference; replacement is forbidden after
authority verification. Activation writes a separate enabled configuration for the reviewed
generation. The provider-free route uses a strict mock Jira endpoint; live Jira and deployed
Kubernetes qualification remain separate gates.

Kubernetes custody deliberately does not grant the onboarding web process generic Secret access.
The writer can PATCH only exact pre-created Secret names supplied by deployment composition and
cannot create, list, read or delete Secrets. Provider callbacks resolve only exact allowlisted
Secret-volume files; the Kubernetes API is not used for reads. The current Helm chart has no
control-plane Deployment and keeps service-account token mounting disabled, so no RBAC, Secret or
pod was added in this change. Deployment must add one separately isolated control-plane role with
exact-name patch permission and mounted target files before this is called deployed onboarding.

The existing Telegram source-local ``activate`` method is temporarily preserved as a compatibility
wrapper around prepare-plus-enable so the already qualified local page does not break before the
hub is equivalent. Owner: Telegram onboarding integration. Removal evidence: the unified route must
prove account authority, exact dialog/audience selection, a disabled live TDLib canary, explicit
activation and installation persistence. Delete the wrapper and old route in that same change.

The Sources hub now supports source-owned mounted routes behind its one operator session. Telegram
is the first complete mounted proof: authorization, verified account/dialog discovery, explicit
scope and audience, disabled preparation, bounded canary, review and activation all run through the
hub while TDLib remains the only provider boundary. This is provider-free route-equivalence proof,
not live TDLib or deployed persistence qualification. Other providers should use this mounting seam
only when their existing source-owned flow and canary are ready; do not generalize Telegram forms
into a universal provider schema.

Slack and Notion now also run their existing provider-owned OAuth start, one-use state callback,
verified workspace discovery and explicit resource selection through mounted routes. The callback
keeps the existing provider redirect paths (``/oauth/slack/callback`` and
``/oauth/notion/callback``); those two exact GET routes are the only public aliases, and signed
one-use OAuth state—not the SameSite operator cookie—authorizes them. Setup start and selection
remain operator-session and CSRF protected. Both sources remain disabled after selection, run one
bounded native read over the first selected resource, require explicit review and write a separate
enabled configuration for only that exact generation and verified workspace. The old trial page
remains until live route-equivalence and deployed persistence pass.

The Slack/Notion bridge uses the narrow completion seam needed for that gate: a source-owned
bounded-canary callback receives only the provider, exact disabled configuration path and item
limit; a separate activation callback receives that same path, generation and verified authority.
The lifecycle advances only after each callback succeeds. The UI renders canary, review and
activation actions only when both callbacks are installed. Concrete native callbacks now verify
identity, one exact selected resource and one bounded content page without custody or canonical
writes, then activate by writing a distinct enabled contract. This is provider-free proof against
strict mock providers; it is not live, deployed-secret or production qualification.

The owner of each temporary source-local page is the source connector. Its removal evidence is a
provider-free route-equivalence test plus the source's available live onboarding qualification.
Until then, the unified hub links/delegates to that source page and does not claim to own the
provider exchange.

## Acceptance gate for this boundary

- all catalog source keys are stable and unique;
- every implemented catalog source is mounted in the same executable Sources hub rather than
  rendering `Setup is unavailable in this server`;
- each setup form asks only for irreducible operator input: provider-verifiable identity, version,
  workspace/organization and resource inventory are derived from the authenticated provider;
- authorization and resource-scope choices remain explicit and are never inferred from discovery;
- every manual credential field includes a short provider-owned acquisition instruction and a
  direct official link where one exists; OAuth/App-install and device-authorization routes do not
  ask the operator to copy tokens that the provider flow can issue;
- invalid, skipped, stale-generation and replayed lifecycle actions fail closed;
- an operator can authenticate, list sources, inspect prerequisites and submit a guarded next
  action without a secret appearing in HTML or a receipt;
- all existing native source and onboarding tests remain green;
- the one versioned connector-runtime migration is exact and replayable; no second canonical writer,
  source MCP acquisition or production qualification claim is introduced.

After this UI gate passes source by source, run one local full-backbone qualification: connect the
available sources through this same hub, verify each activated generation is consumed by its native
worker, and observe backfill plus near-live acquisition through raw custody, checkpoints and
normalization. Stop before Think/model execution. Provider-free spammers may replace unavailable
commercial tenants, but must not be described as live-provider qualification.
