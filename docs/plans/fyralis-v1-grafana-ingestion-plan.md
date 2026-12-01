# Fyralis V1 Grafana ingestion plan

## Production lifecycle update — 2026-11-14

Production onboarding now owns exact local disconnect, guided Grafana contact-point removal, and
independent retirement of the service-account token and signing secret. Alert webhook ingress
requires the exact durable lifecycle before and after custody. Successor reconnect, target-deployed
recovery and refreshed live webhook proof remain open.

## Native restoration — 2026-11-06

The native client and guarded native capture/replay runner are the sole acquisition path for
connection verification, dashboard and alert-rule pages, annotations, complete inventory, polling,
signed webhooks and reconciliation. Selected resources are interpreted by the existing native
normalizers under the installation authority. The shared pipeline remains the only normalized and
canonical writer. Source MCP acquisition and its hybrid ownership router are superseded.

Lifecycle inventory for this restoration:

- Added: a source-local regression gate against source-MCP imports and exports.
- Modified: this plan and Grafana package exports; the historical MCP plan/runbook are labelled
  superseded so their old commands cannot be mistaken for current operation.
- Retired/deleted: Grafana MCP ingestion/types/qualification/adoption modules, the hybrid ownership
  router, executable MCP qualification runner and their active source-local tests. Sanitized MCP
  fixtures remain historical comparison evidence; no current runtime reads them.
- Preserved: native Cloud v13 and organization identity fixes, exact raw bytes and replay,
  native dashboard/rule inventory and annotation splitting, webhook signature/replay fences,
  operational context, saved-query ceilings, current access/deletion/revocation semantics,
  historical fixtures, receipts, reports and all migrations.
- No change: schemas, migrations, dependencies, production activation, native authority/config,
  canonical Evidence/Think contracts, telemetry/query policy or global app composition.
- Shared seam: the integration owner removes the Grafana branch of the cross-source
  `test_jira_grafana_mcp_ownership.py` test and updates shared learning records. Shared MCP runtime
  retirement waits for the other sources; Grafana has no dependency on it after this change.

There is no compatibility path, dual acquisition, fallback or temporary feature flag. The removal
gate is passing native provider-free acquisition/custody/replay/lifecycle/context/telemetry tests
and zero source-MCP imports in the active Grafana package. Database setup failures and unavailable
live/deployment qualification are reported separately from executable provider-free proof.

Closeout proof: the focused Grafana connector, ingestion adapter, application authorization/context
and native qualification-runner tests passed on 2026-11-06: 68 passed, one optional representative
load test skipped, 28 PostgreSQL tests deselected. The separately attempted PostgreSQL lifecycle
test failed at setup because `/var/run/postgresql/.s.PGSQL.5432` is unavailable and no test admin
DSN is configured; no database-backed lifecycle pass is claimed. Scoped Ruff and strict mypy pass
for all 13 remaining Grafana modules, and whitespace/diff checks pass. The active Grafana package
has zero MCP imports or exports; the repository-wide executable-reference scan finds only the
explicit shared cross-source test seam and the new removal assertions. No live provider/model
call was performed. Shared journey/decision/TODO/learning updates remain with the integration
owner; this source-local change introduces no additional deferral or engineering policy.

- **Date:** 2026-11-03
- **Status:** GF0 accepted for local/provider-free implementation direction; GF1-local through
  GF8b-local implemented; live provider access, deployed workers, model route, Think and
  production operation remain unauthorized
- **Target:** Grafana OSS, Grafana Enterprise and Grafana Cloud as a company operational-signal and
  bounded operational-context source
- **Governing product plan:**
  [`fyralis-v1-product-completion-execution-plan.md`](fyralis-v1-product-completion-execution-plan.md)
- **Governing ingestion plan:**
  [`fyralis-v1-ingestion-production-readiness-plan.md`](fyralis-v1-ingestion-production-readiness-plan.md)
- **Donor use:** the local `fyraliscore` repository is read-only historical evidence. Its generic
  annotation poller, webhook shape and onboarding code are not current V1 provider qualification
  and must not be imported.

## 1. Purpose

Grafana is not primarily a document store. It is an operational view and alerting layer over
metrics, logs, traces and other data sources. A useful Fyralis connector must therefore do more
than turn each webhook into a sentence, but it must also avoid copying every telemetry sample into
canonical Evidence.

The connector should help Fyralis answer questions such as:

- Which production or development condition fired, resolved or repeatedly recurred?
- Which service, environment, alert rule, dashboard and panel supplied that signal?
- What deployment or operator annotation occurred near the change?
- Was the alert merely reported, or is there source evidence for its root cause?
- What bounded metric window supports or contradicts the alert at that time?
- Which current dashboard, rule or data-source change makes an older alert interpretation stale?
- Has the installation, selected operational scope or underlying access since narrowed?

It must not treat a firing alert as proof of an outage or root cause, infer service identity from a
free-form label, expose arbitrary data-source queries to a model, copy an entire metrics/logs/traces
estate into Evidence, or confuse a notification retry with a new operational event.

## 2. Product decision in one sentence

Ingest exact Grafana-managed alert transitions and selected annotations as attributed company
signals, maintain a small versioned **operational context map** from selected Grafana configuration,
and use that map to fetch tightly bounded telemetry context only when an authorized retrieval needs
it.

## 3. Why Grafana needs two planes

### 3.1 Signal plane

The signal plane contains durable occurrences that can change company state:

- a selected Grafana-managed alert instance starts firing;
- that exact alert instance resolves;
- a selected dashboard or organization annotation is created or changes;
- optionally, after separate capability qualification, a Grafana IRM incident changes state; and
- optionally, after separate capability qualification, a Grafana Cloud SLO enters a material
  status or error-budget condition.

Alert webhook deliveries are grouped notifications, not canonical events. One delivery can contain
many alert instances; notification policies can delay, group and repeat them. Fyralis splits the
verified delivery into exact alert-instance occurrences while retaining the delivery and group
lineage.

### 3.2 Context plane

The context plane explains where a signal came from:

```text
folder
  -> dashboard
       -> panel
            -> exact saved query template
                 -> data source

alert rule
  -> evaluation expressions/data source
  -> optional dashboard + panel
  -> labels, annotations and runbook link
```

Dashboard, panel, rule and data-source definitions are not ordinary Think-triggering Evidence.
They form a versioned operational context map used by retrieval and source interpretation.

### 3.3 Telemetry context plane

Metrics, logs and traces remain in Prometheus/Mimir, Loki, Tempo or another configured backend.
When a visible alert or a user question requires operational detail, Fyralis may execute an exact,
pre-approved saved query through Grafana for a bounded time window and retain the returned bytes as
query-run custody.

```text
visible alert Evidence
  -> exact alert occurrence
  -> current authorized alert rule
  -> linked dashboard/panel
  -> approved saved query
  -> allowed data source
  -> bounded time window around alert
  -> exact result snapshot + citations
```

This is analogous to GitHub's code-context path, but it is deliberately smaller. Fyralis does not
need a general infrastructure knowledge graph or a second telemetry database to obtain this value.

## 4. Provider scope and portability

### 4.1 Portable core

The first V1 certification targets capabilities available across supported Grafana deployments:

1. service-account authenticated read-only HTTP API access;
2. Grafana-managed alert webhook notifications with exact-body HMAC and a timestamp header;
3. selected folder, dashboard, panel, alert-rule and data-source inventory;
4. selected Grafana annotations; and
5. explicit, disabled-by-default data-source query capability.

The exact endpoint profile is negotiated from the server version and tested capability set. Grafana
12 introduced versioned `/apis` resources, while legacy `/api` routes remain available but begin
deprecation in Grafana 13. A supported installation uses one named, tested API profile; it does not
silently mix response interpretations.

### 4.2 Optional capability packs

These surfaces are useful but are not portable prerequisites:

- Grafana Cloud IRM incidents, alert groups and on-call response state;
- Grafana Cloud SLO definitions and error-budget state;
- historical alert transitions backed by configured Loki or Prometheus state history;
- data-source-managed rules from external Alertmanagers; and
- audit logs for dashboard, rule and permission changes.

Each receives a separate capability contract, fixtures and live qualification before it can produce
canonical Evidence. An installation without a capability remains complete for its declared portable
scope; missing Cloud-only features are not treated as connector failure.

### 4.3 Explicitly not Grafana source ingestion

Fyralis may itself use Grafana for product observability. Those Fyralis health dashboards and alerts
are an operator surface and remain separate from the customer Grafana connector. The source
connector reads only the exact customer installation authorized by its installation contract.

## 5. Onboarding and authority

### 5.1 Fewest honest onboarding steps

```text
Customer BYOC operator
  1. enters the exact Grafana base URL
  2. creates/stores a read-only Grafana service-account token
  3. Fyralis verifies server version, organization/stack identity and capabilities
  4. operator bulk-selects folders, alert rules, annotation scope and dashboards
  5. operator separately selects any data sources allowed for contextual queries
  6. operator creates one Grafana webhook contact point using the generated
     Fyralis URL, HMAC secret, signature header and timestamp header
  7. sends a test notification and confirms the discovered coverage receipt
```

No per-dashboard bot or per-alert-rule installation is required. The initial connector does not
need write access to Grafana. A later assisted-provisioning option may create the contact point only
with a separately supplied, short-lived write authority and an explicit change preview; the core
connector must not depend on it.

### 5.2 Installation generation

One immutable installation generation contains:

- tenant, source instance, connector installation and generation identities;
- exact normalized HTTPS origin, except literal loopback HTTP for provider-free tests;
- verified Grafana edition/version and organization or stack identity;
- service-account token reference, never token value;
- webhook HMAC-secret reference, signature header, timestamp header and replay window;
- one named supported API profile and discovered capability digest;
- selected folder, dashboard and Grafana-managed alert-rule UIDs;
- annotation dashboard/tag/time coverage;
- selected data-source UIDs and qualified plugin kinds for contextual queries;
- explicit mappings from selected source labels to existing Fyralis Project/System Objects;
- explicit Fyralis principal audiences for each selected operational compartment;
- retention, backfill, payload, query, rate and concurrency ceilings; and
- separate disabled-by-default switches for acquisition, context queries, document routing and
  Think.

Authority is the intersection of:

```text
current enabled installation generation
  AND verified Grafana organization/stack
  AND current selected resource
  AND current service-account visibility
  AND configured Fyralis audience
  AND exact content/query policy
```

Webhook receipt does not prove selection. A verified alert whose rule is not in the current
allowlist is raw-custodied and quarantined without Evidence.

### 5.3 Credential and permission warning

Grafana service accounts replace API keys for HTTP API automation. In Grafana OSS, basic Viewer
access can query organization data sources broadly. Enterprise and Cloud can apply more granular
data-source permissions and RBAC. Therefore:

- the read-only inventory token and telemetry-query authority are logically separate capabilities;
- contextual querying remains off unless exact allowed data sources are selected;
- the customer must make underlying data-source credentials read-only;
- query execution cannot exceed the service account's current rights; and
- absence of granular provider permissions never widens Fyralis access.

## 6. Canonical source semantics

### 6.1 Alert notification delivery

The exact signed HTTP request is a delivery record. Its stable identity includes installation
generation, signature timestamp, exact-body digest and trusted ingress request identity. It is
custody and replay evidence, not canonical company Evidence.

The default Grafana webhook schema is supported. A custom payload is rejected unless it declares a
separately versioned Fyralis-qualified schema. Unknown raw fields remain in custody but cannot
silently change semantic interpretation.

### 6.2 Alert occurrence

For a Grafana-managed alert, the canonical occurrence coordinate is:

```text
(organization/stack, rule UID, alert fingerprint, startsAt)
```

The rule UID must be resolved from trusted Grafana fields and the selected rule inventory. A URL,
title or free-form label is not sufficient authority. An explicit provider UID or a strictly parsed
same-origin generator coordinate may be reconciled to the inventory; an arbitrary URL may not. If
a webhook lacks an exact rule coordinate, the alert is retained as unresolved custody and cannot
become READY.

The occurrence has independently versioned dimensions:

- lifecycle: firing or resolved;
- attributed content: source labels, annotations, summary and runbook coordinates;
- source linkage: rule, dashboard, panel and generator coordinates; and
- raw custody: delivery digest and exact provider bytes.

Repeated notifications with the same occurrence, lifecycle and attributed-content digest are raw
duplicates. Changing sampled values during a repeat does not create an unbounded stream of Evidence;
the exact delivery remains in custody and current telemetry can be retrieved separately. A changed
status or attributed-content digest creates a new semantic revision. Equal claimed revision with
different semantic content is quarantined. Resolution is terminal for one exact
`(rule UID, fingerprint, startsAt)` occurrence; a later genuine refire is a new occurrence with a
new `startsAt` rather than a delayed firing delivery reopening the resolved occurrence.

The alert's epistemic ceiling is **attributed report**. It proves that the selected monitoring rule
reported a condition; it does not by itself prove user impact, root cause, responsibility or a
successful fix.

### 6.3 Annotation occurrence

The canonical annotation coordinate is:

```text
(organization/stack, annotation ID)
```

It preserves the exact time or interval, text, tags, dashboard UID, panel ID, provider author fields
when present and arbitrary provider data in custody. Since the portable annotations API does not
provide a universal monotonic revision marker, Fyralis versions semantic changes by content digest
under a local custodied poll version. Absence from a bounded query is never deletion.

An annotation is an attributed company record, not automatic proof that a deployment, incident or
business event actually occurred. Provider author IDs remain guarded actor assertions.

### 6.4 Operational configuration resources

The connector maintains current, immutable revisions for:

- folder;
- dashboard;
- panel;
- Grafana-managed alert rule;
- data-source descriptor with every secret value omitted;
- approved saved query template; and
- exact relationship edges among them.

These are contextual resources, not canonical Evidence by default. A rule/dashboard edit updates
the map and may make future retrieval use a new revision; it does not pretend that a new company
event occurred.

### 6.5 Optional incident and SLO occurrences

IRM incident timelines and SLO state can be high-value signals, but they use Cloud-specific APIs and
semantics. They remain separate future document types. They must never be synthesized from ordinary
alerts merely because titles or labels resemble an incident or SLO.

## 7. Source-grounded Objects and actors

No new Object kind or migration is needed for the first Grafana boundary.

```text
alert occurrence primary Object
  kind: other
  namespace: grafana.alert.occurrence.identity.v1
  value: exact organization/rule/fingerprint/start coordinate

annotation occurrence primary Object
  kind: other
  namespace: grafana.annotation.identity.v1
  value: exact organization/annotation coordinate
```

Alert rule, dashboard and panel coordinates are guarded source relationships. A configured exact
label mapping may propose an existing System or Project relationship, but labels such as
`service=api`, dashboard titles and folder names never create or merge cross-source Objects by
themselves.

Alert rules are system authors. Annotation authors may be users or automation identities. Exact
provider identifiers can enter the guarded actor resolver, while display names and email-looking
text remain mentions until resolved under existing actor rules.

## 8. Operational context map

### 8.1 Exact nodes and edges

The initial map contains only provider-grounded relationships:

```text
folder --contains--> dashboard
dashboard --contains--> panel
panel --queries--> data source
panel --uses--> saved query template
alert rule --evaluates--> rule query/expression
alert rule --links-to--> dashboard/panel       (only when exact IDs exist)
annotation --attached-to--> dashboard/panel   (only when exact IDs exist)
resource --links-to--> runbook URL             (untrusted external coordinate)
```

Service, environment, team, region and ownership labels are retained as typed assertions. They can
aid search and configured mappings, but are not exact graph edges to canonical company Objects
without explicit authority.

### 8.2 Representation

GF7 first proves one deterministic typed manifest and current head per installation generation. It
does not introduce a generic graph database. The manifest contains stable node/edge IDs, source
revision, semantic digest, raw-custody references and selection/access compartment.

GF7-local implements the base core from lifecycle-verified current folder, dashboard and alert-rule
heads. It emits exact folder containment and exact rule-to-dashboard/panel-coordinate links when
the custodied rule annotations contain those provider IDs. Folder, dashboard and rule nodes require
an explicit configured audience; a derived panel coordinate inherits its containing dashboard's
compartments. Retrieval filters nodes before bounded traversal.

GF8b-local extends the same manifest only from a typed, secret-reviewed dashboard capture. Each
qualified static Prometheus/Mimir target adds an exact query-template node and a data-source-use
node scoped to that query, with exact panel relationships and the stricter union of dashboard and
data-source compartments. It does not infer these facts from the old opaque digest. Scoping a
data-source use to its query avoids sharing topology between dashboards with different audiences.

A separate graph persistence schema is justified only if representative retrieval proves that the
existing typed manifest and bounded in-memory adjacency are insufficient. This preserves the
smallest executable core and avoids building an infrastructure CMDB by accident.

### 8.3 Updates

Current configuration is periodically reconciled. Exact provider revision/resourceVersion is used
when the selected API profile exposes it; otherwise an immutable semantic digest plus local
custodied inventory version orders changes.

- new resource: add a new current node and exact edges;
- changed resource: retain the old immutable revision and move its current head;
- exact provider deletion: retire the current resource and disable dependent query templates;
- resource missing from a partial or failed inventory: make no deletion claim;
- moved dashboard: change the exact folder edge and re-evaluate its access compartment;
- changed panel query or data source: invalidate the old query-template head;
- installation generation change: no old node or query authority carries forward implicitly.

### 8.4 Why this map is useful

Example question: “Why did checkout latency alert after the release?”

```text
visible firing alert
  -> selected rule UID
  -> linked checkout dashboard / latency panel
  -> exact Prometheus query template
  -> approved production metrics data source
  -> bounded [-30m, +60m] alert window

visible deployment annotation
  -> same dashboard/panel and nearby time
```

Fyralis can return the alert claim, nearby deployment annotation and cited metric snapshot without
letting the model guess a repository, dashboard, data source or query. The map improves retrieval;
it does not establish causation. Think may conclude only that the signals are temporally related
unless other Evidence proves more.

## 9. Bounded telemetry retrieval

### 9.1 Trusted request flow

The model does not receive a general Grafana query tool. It may request a typed need such as:

```text
operational_metric_context(
  evidence_handles=[...],
  question="Did checkout latency and error rate change around this alert?"
)
```

Trusted Fyralis code then:

1. validates the caller's current Evidence visibility;
2. resolves every Evidence handle to one exact installation and occurrence;
3. selects only current map nodes reachable from those occurrences;
4. filters to explicitly allowed data sources and saved query templates;
5. binds only approved source-derived variables;
6. clamps the time range around the occurrence;
7. executes through Grafana's data-source query API under the installation authority;
8. enforces response-series, point, line, trace, byte, time and concurrency ceilings;
9. stores the exact response and query manifest as a time-bound context snapshot; and
10. gives the model a bounded normalized view with query, time, source and digest citations.

No arbitrary model-generated PromQL, LogQL, SQL, TraceQL, URL or plugin payload is executed.

GF8a-local implements steps 1–3 for configuration context. Its strict internal request accepts
only one to sixteen canonical Evidence IDs after the existing runtime has resolved any issued model
handles; it accepts no tenant, source, installation, node, query, time range or result-limit field.
Trusted application code reads every Evidence item through current visibility, verifies its
immutable Grafana authority fence against the current installation, derives the rule/dashboard/
panel origin from canonical attributes and traverses the authorized GF7 manifest under a trusted
fixed ceiling. Credential-free absolute runbook URLs may be returned as inert untrusted coordinates;
they are never fetched, and userinfo, query strings, fragments and malformed/control-bearing URLs
are excluded.

GF8b-local implements the smallest provider-free static-query core for steps 4 and 6–9. It extracts
only exact saved Prometheus/Mimir expressions from a custodied selected dashboard, rejects all
unbound variables, verifies the exact current dashboard head and audience again at execution, and
applies fixed time, response-byte, series, point and concurrency ceilings. Exact canonical request
and response bytes pass through a custody port before response parsing. Malformed or over-limit
responses expose no partial series. The resulting typed snapshot carries Evidence lineage and
digests but is retrieval context, not canonical Evidence and not a Think trigger.

GF9a-local implements the durable provider-free custody boundary. A PostgreSQL replay claim binds
one signed webhook payload to its first exact delivery identity across workers and restarts; only
that identity may retry. Exact telemetry request and response bytes are placed independently into
the existing immutable raw-object port, and PostgreSQL records the tenant/installation-bound pair
only after both objects succeed. A failed second write therefore leaves no authoritative pair
receipt, while an exact retry reuses the first immutable object. GF9b-local composes the staged
provider-free runtime: exact GF2 custody replays into the shared normalized/control topics,
Grafana normalized Evidence uses the existing durable coordinator and restart receipt, and a
trusted context result is the only path that can select a saved query for GF8b execution. Each
query carries only the Evidence IDs whose authorized traversal reached it. A dedicated
`grafana-runtime` database principal can access only the shared acquisition plus Grafana lifecycle,
replay and telemetry-custody tables; it cannot read Evidence, Memory or retrieval indexes.
Configuration controls remain content-free but retain the exact raw-object key and digest needed
for deterministic replay. This is a recovery-tested staged worker chain, not one monolithic process.
GF9c-local closes the provider-free GF9 gate with a deterministic content-free workload covering
100 folders, 1,000 dashboards, 1,000 alert rules, 5,000 alert occurrences and 2,000 annotations.
It produces 2,100 configuration revisions, 1,000 saved-query templates and a 5,100-node/6,000-edge
context manifest in 2,377 milliseconds with 524,709,888 bytes observed peak RSS on the recorded
local run. It executes no telemetry query, model call or Think route. These measurements prove the
local workload ceiling only; they are not provider throughput or production capacity. No
model-facing query tool or Think wiring exists.

### 9.2 Qualified query kinds

The first executable query profile should be **Prometheus/Mimir range metrics**, because alert and
dashboard relationships can be proven against immutable fixtures and numeric output can be tightly
bounded. Loki log excerpts and Tempo traces are later profiles with their own redaction, cardinality
and access tests. Unknown plugin query shapes remain context-map metadata only.

The plan does not require every customer to use Prometheus, Loki or Tempo. A new data-source plugin
profile is added only when a concrete installation needs it and provider-free fixtures prove its
request/response/bounds semantics.

### 9.3 Snapshot semantics

A telemetry result is **retrieval context**, not canonical Evidence by default. It records:

- tenant, installation generation and current authority digest;
- exact dashboard/panel/rule/query-template revision;
- data-source UID and qualified plugin kind;
- exact absolute time range and observed-at time;
- exact request/response digests and custody references;
- truncation/limit outcomes; and
- the Evidence handles that authorized the request.

Later queries may differ because telemetry expires, is compacted or is corrected. Fyralis never
pretends a later response reproduces an earlier snapshot; the exact returned bytes are retained
under the query-run receipt policy.

### 9.4 Embedding and indexing

Alert/annotation text and dashboard/panel titles/descriptions may use the existing lexical/vector
retrieval path after authorization. Raw numeric series are not embedded. Exact map traversal and
time alignment select telemetry first; semantic search is only a fallback over authorized textual
metadata when no exact link exists.

## 10. Access and authorization

Grafana resource visibility and data-source query rights are not automatically equivalent to
Fyralis end-user visibility. The source service account represents ingestion authority, not every
reader.

The V1 default is an explicit Fyralis audience per selected folder/rule/dashboard compartment:

- an alert inherits the exact selected rule/folder audience;
- an annotation inherits the selected dashboard/folder audience, or the explicitly configured
  organization-annotation audience;
- every context-map node retains its compartment;
- a telemetry query may use only nodes and data sources whose current audiences admit the caller;
- every result is filtered before cross-source fusion or model use; and
- narrowing, deselection, token loss, generation change or current provider denial hides already
  stored Evidence and prevents new context queries.

Grafana team/folder/RBAC synchronization may be added only when an installation exposes a complete,
qualified mapping to current Fyralis principals. Partial team discovery, dashboard search results or
service-account visibility cannot establish all end-user entitlements. Unknown access fails closed.

## 11. Acquisition, replay and completeness

### 11.1 Alert webhooks

- verify HMAC-SHA256 over exact request bytes before JSON parsing;
- require the configured timestamp header in the signature calculation;
- reject stale/future timestamps outside the replay window;
- bind ingress route to tenant/source/installation/generation before custody;
- retain exact headers needed for verification without retaining secrets;
- custody the complete grouped delivery before scheduling instance normalization;
- acknowledge only after raw object and broker receipt are durable; and
- make retry, partial broker failure and worker restart idempotent.

Polling does not manufacture historical alert transitions. The webhook route starts reliable live
coverage from successful contact-point activation.

### 11.2 Configuration inventory

Folders, dashboards, alert rules and data-source descriptors are reconciled under bounded pages and
independent durable resources. Data-source secret fields are never requested, logged, normalized or
placed in the map. Each page is raw-custodied before its resource cursor/version advances.

### 11.3 Annotations

Annotation backfill uses explicit selected dashboards/tags and bounded time slices. Because the
portable API is limited rather than a durable change stream, overlapping windows and semantic
deduplication provide recovery. A dense window is recursively split instead of silently accepting
the result limit. Polling fairness prevents old annotation history from starving live alert work.

### 11.4 Historical alerts

Grafana-managed alert state history is optional and deployment-dependent. OSS and Enterprise must
configure Loki or Prometheus state history; Grafana Cloud behavior also varies by capability. V1
may backfill transitions only after it discovers and qualifies that exact backend/profile. Without
it, the coverage receipt states:

```text
alerts: live_from_webhook_activation
active_snapshot: qualified capability or unavailable
historical_transitions: unavailable
annotations: exact configured window
configuration: current plus changes observed after activation
```

The connector never claims complete historical alert coverage from current rules or dashboards.

### 11.5 Rate and fairness

- reserve capacity for live webhook custody;
- round-robin installation and resource work;
- bound pages, time slices, in-flight response bytes and query concurrency;
- honor valid provider retry timing;
- persist retries without source content or credentials in logs; and
- report content-free lag, oldest pending resource, quarantine count and coverage mode.

## 12. Think and retrieval behavior

### 12.1 Events that may become Think inputs

After the normal grounding, current authorization and readiness gates:

- firing transition;
- resolved transition;
- material annotation creation or correction;
- separately certified incident lifecycle event; and
- separately certified SLO lifecycle event.

Repeated notifications, dashboard refreshes, unchanged rule inventory, telemetry query snapshots
and context-map maintenance do not independently trigger Think.

### 12.2 Noise control

Fyralis retains exact source history but avoids spending one model batch per alert retry:

- one occurrence/lifecycle/content revision enters canonical Evidence once;
- repeat delivery lineage stays in raw custody;
- grouped alerts can enter the existing Think batching window together;
- a storm ceiling parks excess READY work for operator review rather than dropping it; and
- no new source-specific Think batching replaces the existing V1 downstream batching.

### 12.3 Retrieval examples

Non-telemetry question:

```text
Question: Which production alerts remained unresolved after yesterday's release?
Evidence retrieval:
  current visible firing/resolved occurrences
  + visible release annotations
  + exact time/service mappings
No data-source query required.
```

Telemetry question:

```text
Question: Did request latency recover when the alert resolved?
Evidence retrieval:
  visible alert occurrence
  -> operational context map
  -> approved latency panel query
  -> bounded metric window before/after resolution
  -> cited exact context snapshot
```

Root-cause question:

```text
Question: Did deployment 482 cause the database saturation alert?
Result discipline:
  alert + deployment annotation + metric correlation may support a hypothesis;
  they do not prove causation without additional source-grounded Evidence.
```

## 13. Operation and access matrix

| Source operation | Canonical action | Access/readiness consequence |
| --- | --- | --- |
| New firing instance | Insert firing semantic revision after exact rule resolution | Pending until Object grounding and current audience pass |
| Grouped firing delivery | Split into exact instance occurrences; retain group lineage | Each instance evaluated independently |
| Exact repeat notification | Raw duplicate only | No new Evidence or Think work |
| Same occurrence, changed attributed content | Insert corrected content revision | Re-authorize current revision |
| Instance resolves | Insert resolved lifecycle revision | May trigger existing Think batching after authorization |
| Out-of-order firing after resolved | Classify stale by exact lifecycle ordering | Retain custody; do not reopen current head |
| Equal lifecycle marker, different content | Quarantine conflict | No READY route |
| Silence or mute timing | Context/routing fact only when exact API support is qualified | Does not mean the condition resolved |
| Notification suppressed | No event can be inferred | Coverage receipt states limitation |
| Alert rule edited | Move rule/context-map head | Existing alert Evidence retained; future retrieval cites exact rule revision |
| Alert rule deleted exactly | Retire rule/query authority | Existing Evidence retained but new retrieval fails closed unless historical revision is authorized |
| Alert absent from current list | No deletion inference | No state change |
| Dashboard/panel edited | Move context/query-template head | Old telemetry template cannot be used as current |
| Dashboard moved to another folder | Replace exact folder edge and audience compartment | Re-evaluate/hide stored Evidence and context as needed |
| Dashboard/panel deleted exactly | Retire context node | Existing Evidence retained; dependent queries disabled |
| Data source changed/removed | Replace or retire descriptor/query capability | No query under stale UID/configuration |
| Annotation created | Insert attributed annotation revision | Pending grounding/access |
| Annotation edited | Insert semantic content revision | Current head/access reevaluated |
| Annotation absent from bounded poll | No deletion inference | No state change |
| Selected resource deselected | Restrict current entitlement and query authority | Already-stored Evidence hidden; bytes retained by policy |
| Folder/rule audience narrows | Write newer restrictive entitlement | Already-stored Evidence hidden immediately |
| Service-account access narrows | Fail current authority refresh closed | No new READY/query; current governed visibility revoked |
| Installation disabled/disconnected | Restrict all current source entitlements | No acquisition, retrieval query or Think release |
| Installation generation changes | Fence all old work/query authority | Old Evidence remains immutable but unavailable until explicitly reauthorized |
| Custom webhook schema appears | Quarantine unless exact schema version is qualified | No semantic projection |
| Provider/API profile changes | Pause affected resource and require capability requalification | No silent fallback interpretation |

## 14. Raw custody and normalized contracts

Every semantic revision must be reproducible from exact custody containing:

- installation generation and trusted authority digest;
- API profile/capability digest;
- method, normalized path, bounded query variables and response status;
- exact provider request/response or webhook body bytes;
- verification metadata and non-secret headers;
- object-store key, byte length and SHA-256 digest;
- acquisition resource/cursor version;
- observed-at time independent of provider event time; and
- truncation, retry, rate and parked outcome.

The normalized layer should define closed versioned types for:

- alert notification delivery lineage;
- alert occurrence and lifecycle/content revisions;
- annotation occurrence and semantic revisions;
- operational resource nodes/edges;
- query-template authority; and
- telemetry context snapshot receipts.

Wire-envelope bytes, EvidenceCandidate canonical bytes and trusted command-ID derivation remain
separate under DEC-245 through DEC-250. Provider volatility, notification timestamps and HTTP
headers do not enter stable Evidence semantics unless explicitly named by the source contract.

## 15. Package and dependency map

### 15.1 Connector package

```text
src/fyralis/connectors/grafana/
  __init__.py
  types.py          installation, capabilities, coverage and provider resources
  errors.py         strict HTTP/provider/capability error taxonomy
  client.py         read-only bounded HTTP API profiles
  webhook.py        exact-byte HMAC/timestamp verification and delivery types
  custody.py        Grafana raw-resource identities and replay validation
  normalization.py  alert occurrences, annotations and contextual resource revisions
  lifecycle.py      occurrence/configuration/access head transitions
  context_map.py    deterministic operational node/edge manifest
  telemetry.py      typed bounded query requests/results; introduced only at GF8
  durability.py     shared webhook replay claims and exact telemetry object-pair receipts
  governed.py       shared acquisition/custody composition
```

Application composition is added only when shared services cannot express a proven transition:

```text
src/fyralis/app/grafana_documents.py
src/fyralis/app/grafana_authority.py
src/fyralis/app/grafana_context.py
```

Files are created only in the boundary that executes them. GF0 does not authorize empty modules or
a Grafana-specific alternate Evidence writer.

### 15.2 Dependency direction

```text
foundation / ingestion / evidence / retrieval contracts
                      ^
                      |
          connectors.grafana ----> connectors.runtime shared ports
                      ^
                      |
             app composition ----> infrastructure adapters
```

Rules:

- foundation, ingestion, evidence, retrieval and Think never import Grafana;
- Grafana never imports donor code or another provider connector;
- connector semantics never import Kafka, S3, PostgreSQL or model clients directly;
- infrastructure implements shared ports;
- telemetry querying is a retrieval capability, not an Evidence write path;
- the model never receives a raw Grafana client; and
- scoped architecture checks reject donor, cross-provider and reverse-layer imports.

### 15.3 Existing contracts deliberately reused

- `NormalizedEnvelopeV1` and strict wire codec;
- trusted command derivation and authority verification;
- shared raw S3/Kafka custody and durable acquisition state;
- canonical Evidence ledger and pending-grounding outcome;
- exact source-grounded `other` Objects and guarded actor assertions;
- current entitlement/revocation and sole readiness writer;
- existing lexical/vector retrieval, batching and Think route; and
- content-free health/release receipts.

## 16. Provider-free fixtures and tests

Immutable fixtures must include:

1. one default signed webhook with a single firing alert;
2. one group containing mixed firing/resolved instances;
3. repeat, out-of-order and delayed webhook deliveries;
4. HMAC with required timestamp, bad signature, missing timestamp, stale timestamp and substituted
   body;
5. default payload with additive unknown raw fields;
6. unsupported custom payload;
7. selected and unselected rule UIDs;
8. same fingerprint refiring at a later `startsAt`;
9. identical lifecycle with different attributed content;
10. equal revision/content conflict;
11. alert without a resolvable trusted rule UID;
12. dashboard/panel URL mismatch with exact IDs;
13. short and dense Unicode annotations, interval annotations and edits;
14. an annotation window at the result ceiling that must split;
15. annotation absence and ambiguous `403`/`404` that remain inert;
16. Grafana 12 versioned resources and a supported legacy profile;
17. folder/dashboard/panel/rule moves, edits and exact deletions;
18. data-source descriptors containing only secret-presence/redaction indicators, never secret
   values;
19. rule-to-dashboard/panel exact linkage and missing linkage;
20. label assertions that do and do not have explicit Object mappings;
21. permission narrowing, deselection, disconnect and installation-generation change;
22. selected-resource webhook race during narrowing;
23. `429`, valid retry timing, timeout, malformed JSON, oversized body and partial broker failure;
24. deterministic context-map ordering and semantic digest;
25. Prometheus saved-query selection and bounded range result;
26. attempted arbitrary model query, disallowed data source, unbound variable and excessive time
   window;
27. high-cardinality/oversized telemetry response parked without partial model exposure;
28. telemetry result changes between observed snapshots;
29. no raw numeric-series embeddings or telemetry-triggered Think work; and
30. source Grafana installation remaining isolated from Fyralis's own operator Grafana.

Required proof ladder:

```text
pure contracts and webhook verification
  -> controlled mock Grafana HTTP server
  -> disposable S3/Kafka/PostgreSQL custody and restart
  -> canonical Evidence/grounding/access/lifecycle
  -> deterministic context-map and bounded telemetry query
  -> representative alert/config/annotation storm load
  -> provider-free retrieval/Think quality set with model calls off first
  -> separately approved live Grafana shadow with Think off
  -> separately approved bounded model-quality comparison
```

The representative load should cover thousands of rules, dashboards/panels and annotations plus a
large grouped-alert storm. It records raw bytes, semantic revisions, duplicates, quarantines,
context nodes/edges, query count, elapsed time, peak RSS and lag. Mock throughput is not provider or
production capacity.

## 17. Implementation boundaries

| Boundary | Smallest deliverable | Gate |
| --- | --- | --- |
| GF0 — accepted local direction | This source architecture, operation matrix, context design and proof sequence | Accepted by the requesting project/change owner for local/provider-free implementation on 2026-11-03; no external authority |
| GF1-local — implemented | Disabled installation, exact authority/capability profile and strict read-only mock client | Version/org verification, `/apis` versus supported legacy profile, bounded pages, rate/error handling, selection; no webhook/custody/Evidence |
| GF2-local — implemented | Exact signed webhook plus configuration/annotation raw custody through shared S3/Kafka ports | Exact `timestamp + ":" + body` HMAC, freshness and signed-payload replay binding; grouped-body custody; app/legacy page and recursively split annotation-window custody; duplicate/partial-publish restart and generation fencing; provider-free raw only |
| GF3-local — implemented | Deterministic alert, annotation and operational-resource normalization | Stable occurrence identities/revisions, sampled-value-insensitive repeats, terminal resolved ordering, equal-revision conflicts, annotation edit revisions and secret-free semantic configuration digests; no Evidence |
| GF4-local — implemented | Canonical alert/annotation Evidence and exact source Objects | Durable pending Evidence/receipt, replay/conflict handling and exact occurrence grounding use shared writers; a non-user pending compartment and unset readiness decision make no access or READY claim |
| GF5-local — implemented | Installation/resource audience and current fail-closed authorization | Explicit rule/dashboard/organization-annotation audiences can release an exact occurrence only after current authority passes; narrowing/deselection/disconnect/generation changes hide stored Evidence and unknown access fails closed |
| GF6-local — implemented | Complete alert/config/annotation lifecycle and reconciliation | Generation-fenced immutable heads retain exact webhook/poll transitions, terminal alert resolution, confirmed annotation deletion and resource moves/deletions; ambiguous absence is inert and restart replay is idempotent; no telemetry query |
| GF7-local — implemented | Deterministic operational context map and authorized config retrieval | Lifecycle-verified folder/dashboard/rule heads, exact panel coordinates, authority-bound custody references, access-first bounded traversal and quality fixtures; no generic graph database or query inference |
| GF8a-local — implemented | Trusted retrieval request and exact config/runbook context | Strict Evidence-ID-only internal request; current visibility and authority derive exact origin before authorized traversal; inert credential-free runbook coordinates only; no model wiring or query execution |
| GF8b-local — implemented | Disabled-by-default bounded Prometheus/Mimir query profile | Typed secret-reviewed static saved queries, exact query/data-source context edges, current-head/audience revalidation, time/cardinality/point/byte/concurrency ceilings, exact request/response custody port and no Evidence/Think trigger |
| GF8c-later | Individually justified Loki, Tempo or additional data-source profiles | Separate redaction/access/load gates for each current product need; not required for GF8b |
| GF9a-local — implemented | Durable shared replay and telemetry snapshot custody | Cross-worker/restart webhook claim; exact request/response object pair is receipted only after both immutable writes; current authority and tenant RLS fail closed |
| GF9b-local — implemented | Governed provider-free worker chain and restart recovery | Exact raw replay reaches shared Grafana normalized/control topics; existing Evidence receipts restart idempotently; current authorization and persisted lifecycle gate context before saved-query telemetry; dedicated Grafana runtime role cannot access Evidence/Memory/retrieval; no model/Think |
| GF9c-local — implemented | Representative provider-free storm/load proof | Content-free deterministic receipt covers 100 folders, 1,000 dashboards, 1,000 rules, 5,000 alerts and 2,000 annotations; 2,100 revisions, 1,000 templates and a 5,100-node/6,000-edge map pass the local time/RSS ceiling with zero query, model or Think work |
| GF-live-runner — implemented provider-free | Protected one-command bounded live capture and provider-off replay | Injected client proves exact installation verification, selected configuration plus recursively complete annotation capture, interruption resume, seal, deterministic normalization and byte-identical provider-off receipt; no real-provider/production/Think claim |
| GF-live | Approved live Grafana shadow | Exact edition/version/org, folders/rules/dashboards, webhook, history capability, quotas, permissions and query profiles; Think off |
| GF-think | Separately approved bounded quality comparison | Exact Evidence/query scope, model/egress/cost cap and before/after retrieval quality |

Every boundary is one reviewable local commit. Tests precede the smallest code. No later boundary is
pulled forward because its file is nearby. In particular, GF1 must not create speculative graph,
telemetry, incident, SLO or model infrastructure.

GF9a, GF9b and GF9c now pass locally. The split narrowed review and recovery proof; completion of
this provider-free gate does not authorize live provider access, production deployment, model
egress or Think.

GF-live-runner is also provider-free complete. It requires an owner-protected enabled installation
file, resolves only the named secret environment reference and requires an explicit live-read
acknowledgement. It verifies the configured server version and organization before reading exact
folder/dashboard/rule pages and recursively complete bounded annotation windows. Every response is
durable before cursor or split progress, and a sealed capture replays without a credential or
provider client to the identical content-free receipt. This composition proof does not itself
authorize or prove a real Grafana read.

## 18. Accepted local defaults; external gates remain

1. **Portable core.** Recommend Grafana-managed alerts, annotations and operational configuration;
   keep IRM/SLO/data-source-managed alerts as optional packs.
2. **No broad telemetry ingestion.** Recommend leaving raw metrics/logs/traces in their backends and
   storing only bounded query-run snapshots.
3. **Operational context map.** Recommend a deterministic typed manifest first, not a generic graph
   database or CMDB.
4. **Read-only onboarding.** Recommend one service account plus manual one-time webhook contact
   point; defer Grafana writes/assisted provisioning.
5. **Explicit audiences.** Recommend configured Fyralis audiences per selected compartment; do not
   infer company-wide access or sync partial Grafana teams.
6. **Query safety.** Recommend saved-query-only, disabled-by-default retrieval. Start with
   Prometheus/Mimir; add Loki/Tempo/plugin profiles only after separate proof.
7. **Alert meaning.** Recommend attributed-report epistemic ceiling. A firing alert is neither root
   cause nor proven user impact.
8. **History honesty.** Recommend live alert coverage from webhook activation and historical
   transitions only when an exact state-history backend is qualified.
9. **Think behavior.** Recommend only semantic firing/resolved/annotation revisions enter existing
   batching; repeat deliveries, config changes and telemetry snapshots do not independently trigger
   Think.

The requesting project/change owner authorized implementation from this plan on 2026-11-03. That
accepts these defaults only as local/provider-free implementation direction. It does not authorize
a live Grafana read, company telemetry, model egress, production deployment or Think activation.

## 19. Deliberately excluded from initial V1 certification

- copying or embedding entire metric, log or trace stores;
- arbitrary model-generated PromQL, LogQL, TraceQL, SQL or plugin payloads;
- Grafana write/admin actions or automatic rule/dashboard modification;
- Cloud IRM or SLO as a portable dependency;
- a generic infrastructure dependency graph or CMDB inferred from label correlation;
- automatic root-cause or causation claims;
- service/person/project identity inferred from labels, titles or free text;
- canonical Evidence for every dashboard/rule/config edit;
- historical alert completeness without qualified state history;
- deletion inferred from list absence or ambiguous `403`/`404`;
- tenant-wide access inferred from the ingestion service account;
- secret-bearing data-source configuration in custody, logs or normalized records;
- Grafana screenshots/images as canonical truth;
- source-specific replacement of existing Think batching; and
- live provider or model activation during local implementation.

## 20. Replacement and cleanup lifecycle

### Added by the planned implementation

- one Grafana connector package, fixtures, mock server and scoped architecture checks;
- installation/capability/coverage, alert/annotation and operational-context contracts;
- exact Grafana raw custody and normalized revisions;
- alert/annotation Evidence, grounding, access and lifecycle composition;
- bounded telemetry context retrieval; and
- provider-free, live-shadow and model-quality receipts.

### Modified

- disabled source capability/runtime registry;
- canonical source/Object signal catalogs only when their boundary is exercised;
- retrieval capability registry only at GF8;
- onboarding/operator/release documentation; and
- implementation records after each completed boundary.

### Superseded

- the donor's generic `/api/annotations` poller, generic webhook/idempotency assumptions and shallow
  one-record source model are superseded as design references only;
- no active V1 runtime is superseded by GF0; and
- any temporary provider-free direct composition must name its removal gate when introduced.

### Retired or deleted

- nothing in GF0;
- no historical migration, receipt, fixture or failed-run evidence; and
- no current connector or Fyralis operator-observability path.

### Deliberately preserved

- wire/Evidence/command separation and existing digest semantics;
- shared S3/Kafka acquisition and pending-grounding outcomes;
- sole Evidence, Object, entitlement and readiness writers;
- current retrieval authorization, batching and Think behavior;
- Fyralis's own Grafana/operator observability; and
- all historical migrations, receipts and failed-run bundles.

### No change in GF0

Runtime code, schemas, migrations, dependencies, configuration, tests, credentials, provider
access, production infrastructure, Object semantics, retrieval and Think are unchanged. GF0 is
documentation only.

## 21. Official research sources

- [Grafana HTTP API reference and API-generation transition](https://grafana.com/docs/grafana/latest/developer-resources/api-reference/http-api/)
- [New `/apis` resource structure](https://grafana.com/docs/grafana/latest/developer-resources/api-reference/http-api/apis/)
- [Service accounts](https://grafana.com/docs/grafana/latest/administration/service-accounts/)
- [Webhook notifier, default payload and HMAC](https://grafana.com/docs/grafana/latest/alerting/configure-notifications/manage-contact-points/integrations/webhook-notifier/)
- [Alert notification template fields and fingerprint](https://grafana.com/docs/grafana/latest/alerting/configure-notifications/template-notifications/reference/)
- [Alert notification grouping and repeats](https://grafana.com/docs/grafana/latest/alerting/fundamentals/notifications/group-alert-notifications/)
- [Alerting provisioning HTTP API](https://grafana.com/docs/grafana/latest/alerting/set-up/provision-alerting-resources/http-api-provisioning/)
- [Alerting RBAC](https://grafana.com/docs/grafana/latest/alerting/set-up/configure-rbac/)
- [Folder/dashboard search and access filtering](https://grafana.com/docs/grafana/latest/developer-resources/api-reference/http-api/api-legacy/folder_dashboard_search/)
- [Dashboard and folder permissions](https://grafana.com/docs/grafana/latest/administration/user-management/manage-dashboard-permissions/)
- [Annotations HTTP API](https://grafana.com/docs/grafana/latest/developer-resources/api-reference/http-api/api-legacy/annotations/)
- [Data-source query HTTP API](https://grafana.com/docs/grafana/latest/developer-resources/api-reference/http-api/api-legacy/data_source/)
- [Data-source permissions and LBAC](https://grafana.com/docs/grafana/latest/administration/data-source-management/)
- [Alert state-history configuration](https://grafana.com/docs/grafana/latest/alerting/set-up/configure-alert-state-history/)
- [Grafana IRM APIs](https://grafana.com/docs/grafana-cloud/observe-and-act/respond-to-incidents/reference/)
- [Grafana Cloud SLO dashboard and underlying signals](https://grafana.com/docs/grafana-cloud/observe-and-act/alert-and-measure-reliability/slo/dashboard/)

These provider facts were reviewed on 2026-11-03. GF1 must pin supported API profiles against
immutable fixtures, and GF-live must re-check current documentation and the exact deployment before
making compatibility, permission, history or query-capability claims.
