# Gateway Core V1: channel and source plugins

Status: **P0-P7 engineering COMPLETE for the selected full-standard OFFLINE profile**,2026-12-07.
Native/current/source/packaging/integrated/scoped-static and corrected installed-native checks pass.
[Final acceptance](../reports/gateway-core-v1-20261207/final-acceptance.json) exits 0/44.746s and
explicitly reuses matching already-green native leaves; it does not claim a full repeat.
[Cleanup](../reports/gateway-core-v1-20261207/cleanup-proof.json) and external artifact/log/fixture
custody are complete. Commit identity is supplied in the final handoff/retained branch.
See the [implementation report](../reports/gateway-core-v1-20261207/implementation-report.md),
[current runbook](../runbooks/gateway-core.md) and
[phase checkpoint](../plans/gateway-core-v1-20261207.md#engineering-checkpoint-2026-12-07).

The original planning baseline remains 38598d44413c83799e62e5e805d61296b09a8408; implementation
started from 80743657eafefa5c25e8c9c71ca070bfe242743f. The laws below remain the accepted boundaries.
Global architecture still fails at 43 inherited baseline/current findings, with zero new findings
or baseline allowance. Restricted Jagadamba web/WhatsApp startup is NOT QUALIFIED: an actual
baseline 807 build/install reproduces the same `REAL_CONFIG_ADAPTER` native import failure.
Analytics implicit browser approval is outside the selected profile. Existing live/paid/handset/
vendor/SDK/partner/production/performance/CI holds remain; no all-repository-green or production
qualification is claimed.

## 1. Decision

Create one gateway platform with two explicitly different port families:

- **ChannelPort** connects web and WhatsApp to the existing conversation/application services.
- **SourcePort** connects the SAP B1 source plugin to the existing approved acquisition and
  ingestion owners. It is a binding boundary inside that pipeline, not another ingestion engine.

Both families use trusted plugin registration, installation identity, tenant binding, versioned
contracts and tracing. They do not share an undifferentiated message handler, permissions or
completion semantics. The platform is a code and contract boundary; channel hosts and source
workers may remain separate processes with separate credentials and native role settings.

~~~mermaid
flowchart TB
    subgraph WebPlugin[Web channel plugin]
        Browser[Browser client] <--> WebAdapter[Python HTTP adapter]
    end
    subgraph WhatsAppPlugin[WhatsApp channel plugin]
        Baileys[TypeScript Baileys edge] <--> WhatsAppAdapter[Python adapter]
    end
    SAP[SAP B1 deployment] <--> SapPlugin[SAP B1 source plugin]
    subgraph Gateway[Gateway platform]
        Channel[ChannelPort]
        Source[SourcePort]
        Shared[Trusted registry, installation identity, tenant binding and tracing]
        Shared --- Channel
        Shared --- Source
    end
    WebAdapter <--> Channel
    WhatsAppAdapter <--> Channel
    Channel <--> Application[Existing conversation application]
    Application <--> Intelligence[Fyralis Intelligence]
    Application <--> Actions[Native action and Work services]
    SapPlugin <--> Source
    Source <--> Ingestion[Existing approved acquisition and ingestion owners]
    Ingestion --> Context[Authorized Evidence and company context]
    Context --> Intelligence
    Context --> Actions
~~~

The source arrows include approved read requests going out and results coming back. Native
acquisition owns the request, lease, source-read slot and custody/cursor handoff. The gateway
cannot turn source bytes directly into published Evidence or interpret them as a CEO command.

## 2. Ownership boundaries

| Boundary | Owns | Delegates to existing owner |
| --- | --- | --- |
| Channel plugin | Transport verification, channel decoding, rendering, physical delivery and channel receipt verification | Human principal resolution, application semantics and native authority |
| Gateway channel path | Durable admission/deduplication, channel-to-conversation mappings, sequencing, native context references, response delivery coordination and trace | Conversation history, semantic interpretation, business reviews, execution and source permissions |
| Conversation application | Questions, clarification, business-record/Work selection, intent interpretation, action preparation and result views | Native authorization, signed reviews, versions, budgets and effects |
| Intelligence | Authorized retrieval, reasoning, explanations, citations and proposals | Permission grants and execution |
| Native action services | Permissions, reviews, versions, preparation input closure, command idempotency, effects and actual outcomes | Channel delivery |
| Source plugin | Registers supported method/profile bindings; provides bounded reads through existing SAP implementation | Approval, leases, read slots, capture IDs, cursor/checkpoint policy, normalization and canonical publication |
| Ingestion application | Binds SourcePort to existing acquisition/normalization/canonical/grounding services | SAP-specific transport implementation; no second writer or scheduler |
| Existing source owners | Onboarding, credentials, approved resources, raw custody, confirmed publication, cursor CAS, coverage, Evidence and grounding | Gateway metadata and user messaging |

PrincipalContext remains the native identity contract. Plugins provide verified channel identity
evidence or an approved service-installation reference, not caller-selected roles. Native owners
reauthorize at their existing effect and read boundaries. Installation registration is not access
approval, scheduling activation or environment qualification.

## 3. Contracts and dependency direction

ChannelPort and SourcePort are protocols, implemented by trusted installed plugin packages.
Their application-side ports are implemented by Fyralis product/ingestion bridge modules.
Gateway Core imports foundation types and its own contracts/ports; it must not import product
controllers, SAP readers, Baileys code, native SDKs or business-operation implementations.
Application bridges may depend on gateway ports and existing native services. Composition roots
assemble those dependencies. No runtime import path or executable plugin is selected by message text.

| Contract family | Required information |
| --- | --- |
| Shared | Contract version, opaque IDs, tenant/installation/generation binding, trace/causation references and bounded error codes |
| Channel input | Adapter identity, stable external-event key, verified sender reference, external conversation, original provider/capture time, immutable admission cutoff, input parts and reply/interaction references |
| Application handoff | Resolved principal, canonical request/conversation references, original event, native request/command mapping and context references |
| Channel output | Immutable response identity, destination, content blocks, mandatory review presentation requirements, native review/result references and application release-authorization reference |
| Delivery evidence | Exact response/render-plan/part digests, destination and installation, attempt identity, assurance/state, native channel receipt reference and confirmation time |
| Source operation | Registered source/method/profile version, installation/generation, native approved-operation/resource references and trace; no caller-supplied authority, SQL, cursor reset or credentials |
| Source result | Existing bounded read-result/capture/publication/coverage references with native method/format identity; each completion stage is named separately |

ChannelPort verifies/normalizes inbound transport, describes channel capabilities, renders a
delivery plan, performs delivery and verifies its native delivery evidence. SourcePort supplies
registered capabilities and the bounded read binding invoked by an existing acquisition owner.
A bounded sync request, if exposed, delegates to the existing native supervisor. A structurally
valid source request is not authority: the native installation/resource/slot checks must issue
and validate the operation before any provider read and again at their existing effect fences.

Gateway-to-native request IDs are mapped once before handoff. Existing native command IDs,
capture IDs, reply IDs, retained bytes and installation generations remain stable during adoption.
Core event deduplication does not replace native effect idempotency.

## 4. State, presentation and recovery invariants

1. Gateway state describes receipt, admission, handoff and delivery. Native Work state describes
   execution. Source state distinguishes read/capture, raw publication, normalization, canonical
   publication, grounding and verified coverage. No transport ACK means business completion.
2. Keep application history and native business/source state with their current owners. Gateway
   storage holds coordination metadata and native receipt references. WhatsApp physical-send and
   encrypted session custody remain authoritative in the edge; do not create a competing ledger.
3. Freeze implicit authority at the earlier of original provider/capture time and native admission
   time. Delayed consumption, replay and coarse timestamps cannot acquire a newer unseen review.
4. An implicit confirmation or displayed-version selection requires the exact eligible same-channel
   presentation, matching principal/conversation, destination, installation/generation, content and
   native receipt, confirmed no later than the cutoff. Kafka acceptance alone is insufficient.
5. Declare channel assurance honestly. WhatsApp uses its existing exact edge Sent receipt. Web
   uses an authenticated presentation acknowledgement bound to the response digest/session/nonce
   when presentation evidence is needed; HTTP admission or response-start alone is insufficient.
   Neither assurance proves that a human read the content. Preserve explicit native web review
   references and native validation; do not weaken them to fit a generic boolean delivered flag.
6. Reviews are native references. Required presentation blocks must all be delivered before they
   supply implicit approval; chunking cannot drop critical fields. Native expiry, current source,
   version and role checks still govern confirmation. Never auto-bump an expected version.
7. The same verified human can use both channels; conversations remain separate by default.
   Continuing a conversation across channels requires explicit authorized selection/linking.
   Implicit yes/do-it never borrows a review from another channel. No phone-string history merge.
8. Preserve native 64-turn limits and explicit reset. Reset clears implicit context/approval;
   it does not cancel Work, erase history or replenish native/provider allowances.
9. Invalid requests get bounded actionable feedback and a successful explicit correction path.
   Internal post-effect faults remain recoverable under native identity, not safe-new-command retries.
10. Fresh application/native reads fence protected output. Suppression retains exact old bytes and
    prevents stale approval; later authorized native Work versions can still notify the conversation.
11. External send ambiguity stays ambiguous. Confirmed-unsent retries and unknown outcomes have
    different policies. Neither a restart nor a second adapter may blindly repeat uncertain sends.
12. Native voice is request provenance, not independent company Evidence. Approved upload Evidence
    uses the existing media pipeline; attachment content and source captures cannot confer authority.

## 5. SAP B1 guarantees retained

The SAP source plugin wraps the current Service Layer, SQL Server/HANA database and DI API
bindings; those are method/profile implementations, not new universal environment support.
Retain existing explicit V1/V2 decoder and authority bindings; reject unknown/mismatched versions
without trying another decoder or broader acquisition method. Use existing onboarding and native
cutover/rollback APIs; one approved method per logical resource/generation, with no silent fallback.

Retain the approved Items, BusinessPartners, Orders and Invoices profiles, exact native keys,
engine-specific ordering, decimal/null/Unicode semantics, header/child membership and immutable
real_schema_v2.json bytes. Four resources do not establish payment, aging or inventory completeness.
Independent controls, consistent cutoffs and fresh source visibility are still required.
Missing records do not imply deletion; a terminal page does not imply business coverage.

Native leases, attempts/allowances, single-read slots, exact raw bytes/object/broker receipts,
native cursor CAS, canonical writers, grounding, withdrawal/restoration and shared/exclusive
effect guards remain authoritative. Preserve receipt-first no-refetch recovery, cleanup-loss
distinctions and atomic same-assessment correction/cutover/rollback with monotonic generations.
No gateway table owns an acquisition cursor, canonical Evidence row or SAP cleanup state.

The current SAP acquisition/normalizer/evidence role composition requires Think and route release
disabled. Source-worker composition preserves that guard. Application inference uses a separate
authorized application role. This architecture does not activate managed production polling,
an outbound agent, VPN, SAP writes, actual HANA imports or live/SDK/partner qualification.

## 6. Accepted target layout

Create modules only in the phase that proves their need; this tree is the end-state, not a
request to scaffold empty packages or build every layer before the first executable slice.

~~~text
src/fyralis/
  gateway/
    __init__.py
    core.py                         # admission and typed application handoff
    registry.py                     # explicit trusted port-family registration
    store.py                        # gateway metadata; native receipt references
    contracts/{__init__,shared,channel,source}.py
    ports/{__init__,channel,source,application}.py
    channels/{__init__,conversations,delivery}.py
  product/gateway_application.py    # existing Ask/actions implement application port
  ingestion/gateway_application.py  # existing acquisition/ingestion implement source bridge
  app/gateway_runtime.py            # channel-host composition
  app/source_gateway_runtime.py     # source-role composition

plugins/
  web/
    README.md
    python/pyproject.toml
    python/src/fyralis_web/{__init__,adapter,routes,authentication,rendering,config}.py
    python/tests/
    client/                        # existing browser app, moved in packaging phase
  whatsapp/
    README.md
    python/pyproject.toml
    python/src/fyralis_whatsapp/{__init__,adapter,transport,rendering,config}.py
    python/tests/
    edge/{package.json,tsconfig.json}
    edge/src/{index.ts,contracts.ts,postgres-custody.ts,control-delivery.ts,...}
  sap_b1/
    README.md
    python/pyproject.toml
    python/src/fyralis_sap_b1/{__init__,adapter,registration}.py
    python/tests/

tests/gateway/                     # port, admission, context, release and recovery laws
tests/e2e/                         # channel parity and SAP-to-application journey
docs/architecture/gateway-core-v1.md
docs/plans/gateway-core-v1-20261207.md
docs/runbooks/gateway-core.md       # written with implemented runtime, not preclaimed
~~~

Existing SAP connector/ingestion/authority/grounding/cutover code and services/sap-b1-di-helper
remain in place and are imported, not copied into the plugin. Existing approved optional driver
and helper bindings retain their pins and rights requirements. The current Hatch root build and
helper force-includes remain authoritative until installed-package tests prove a specific change.
Plugin Python packages use trusted explicit composition and candidate-compatible build metadata;
no arbitrary package discovery/installation, new releases or manual version bumps are implied.

## 7. Locked scope and change control

V1 delivers the current configured CEO workspace through web and WhatsApp and binds SAP's
existing bounded OFFLINE acquisition profiles through SourcePort. Broader optional host APIs are
available only when the native host and the actual gateway adapter support them; no new business
capability or grant follows from plugin registration. Every active in-scope entry point must
converge on the shared owners; authentication/static/admin exceptions must be inventoried.

Do not require new brokers for web, another database, a workflow/ingestion engine, a scheduler,
an automatic plugin marketplace or a frontend redesign. Preserve wire contracts initially.
Physical web/edge grouping is a late packaging change with its own import/build/deployment proof.
Schema changes require demonstrated gateway metadata needs, forward idempotent migrations and
reviewed least-privilege policy. Production gateway writers remain unqualified until explicitly
installed/tested; borrowing an overprivileged source/coordinator role is not a shortcut.

This decision supplements the [ERP ingestion architecture](erp-ingestion-core-system-architecture.md)
and preserves the [shared WhatsApp decision and proof](../reports/whatsapp-workspace-actions-20261207.md).
It does not replace those native owners or their qualification limits. Reopening a locked boundary
requires an explicit decision update with affected producers, consumers and preservation evidence.
