# Fyralis V1 AWS, Figma, Miro, Discord and Signal MCP source plan

- **Date:** 2026-11-04
- **Status:** Provider-free implementation complete, including the broad Figma/Miro revision;
  internally reviewed below. It does not authorize credentials, provider calls, source workload
  activation or native-path retirement.
- **Purpose:** Add the smallest honest source-local MCP boundaries for AWS, Figma, Miro, Discord
  and Signal while preserving V3 custody, source authority and the one canonical Evidence path.

> **2026-11-04 native replacement:** The Discord and Signal implementation sections below are
> preserved as the dated rationale for the original negative/shim boundary, but they are no longer
> current. Native Discord REST/Gateway and an explicitly unofficial local Signal linked-device
> receive core supersede them under
> [`fyralis-v1-native-discord-signal-ingestion-plan.md`](fyralis-v1-native-discord-signal-ingestion-plan.md).
> AWS, Figma and Miro remain governed by this plan.

> **2026-11-04 AWS qualification continuation:** the provider-free implementation restriction
> against live scripts is preserved for the original source slice. A later reviewed change adds the
> guarded, disabled-by-default AWS qualification entry point documented in
> [`aws-mcp-live-qualification-v1.md`](../runbooks/aws-mcp-live-qualification-v1.md). It reuses the
> exact V2 fixed scripts and shared V3 custody, makes no live call in implementation, and does not
> activate or change ownership.

> **2026-11-04 Miro qualification continuation:** A later source-specific qualification branch adds
> a guarded, disabled-by-default local runner around the existing Miro connector. It does not alter
> this plan's provider-free source semantics, create a deployed composition path or satisfy the live,
> deployment or production gates. See
> [`miro-mcp-live-qualification-v1.md`](../runbooks/miro-mcp-live-qualification-v1.md).

## 1. Current evidence and governing decisions

The repository already has a disabled shared MCP transport under `fyralis.connectors.mcp`. It
discovers and profile-pins selected tools, executes bounded calls, retains the exact logical MCP
result, and writes timestamped raw-custody V3 before source semantics. Slack, GitHub, Notion and
Jira prove the intended layering. `DEC-20261104-543` and the MCP source migration plan require MCP
to remain an acquisition transport rather than a canonical source type.

This work therefore adds no second MCP client, generic MCP observation, generic source mapper or
direct model-driven acquisition. Every source remains disabled. Each admitted result must pass:

```text
source authority -> selected MCP tool profile -> exact V3 custody
  -> source-local strict parser/normalizer -> source-local Evidence bridge
```

Current code, tests and raw-custody contracts take precedence over the provider facts summarized
here. Tool names and shapes are qualified inputs, not permanent assumptions: selected schema drift
must stop the profile before normalization.

## 2. Provider availability and trust decision

| Source | Verified provider position | Trust disposition for this work |
| --- | --- | --- |
| AWS | AWS operates the managed regional AWS MCP Server. AWS removed `aws___call_aws` on 2026-08-31; current authenticated API access uses sandboxed `aws___run_script`, with `aws___get_tasks` for long-running results. IAM still authorizes every downstream call and CloudTrail records it. | **Provider-operated, admissible only through SigV4 read-only mode, least-privilege IAM and source-generated fixed scripts.** Current broad coverage is governed by `fyralis-v1-aws-mcp-broad-ingestion-plan.md`; presigned URLs, arbitrary scripts, secret/bulk reads and writes remain denied. [AWS setup](https://docs.aws.amazon.com/agent-toolkit/latest/userguide/getting-started-aws-mcp-server.html), [AWS tools](https://docs.aws.amazon.com/agent-toolkit/latest/userguide/understanding-mcp-server-tools.html) |
| Figma | Figma operates `https://mcp.figma.com/mcp` and documents read and write tools. `get_metadata` without a node identifies the top-level pages of one already-known file, but the MCP surface does not provide an authenticated-user or workspace file inventory. | **Provider-operated, read-only qualification candidate.** One OAuth connection may traverse every configured known file root without per-node selection, but it cannot prove workspace completeness. Pin only the read tools applicable to the configured Design/FigJam surfaces and reject every write tool. [Figma MCP](https://developers.figma.com/docs/figma-mcp-server/), [tools](https://developers.figma.com/docs/figma-mcp-server/tools-and-prompts/) |
| Miro | Miro operates `https://mcp.miro.com`, uses OAuth 2.1, is team-specific and respects current board permissions. Current official tools expose spaces/sections, board search and the Canvas SVG read surface; legacy `layout_*`, `board_list_items`, `context_*`, `diagram_*` and `doc_*` tools have been removed. | **Provider-operated, read-only qualification candidate.** Bind one team, discover through every admitted MCP inventory surface, and allow only optional space/section/board exclusions. Search/discovery exhaustion is not provider-certified team completeness and never deletion truth. [Miro MCP](https://developers.miro.com/docs/miro-mcp), [tools](https://developers.miro.com/docs/miro-mcp-tools), [FAQ](https://developers.miro.com/docs/miro-mcp-server-frequently-asked-questions), [limits](https://developers.miro.com/docs/mcp-usage-and-daily-limits) |
| Discord | No provider-operated Discord MCP server is documented. Discord does provide the official app/bot REST and Gateway APIs; message content can require a privileged intent and access remains guild/channel scoped. | **No third-party/community MCP server is admissible.** The only implementation boundary is a disabled Fyralis-owned loopback shim contract over the official Discord API. The shim is provider-free only in this work and cannot be activated until separately reviewed and live-qualified. [privileged intents](https://support-dev.discord.com/hc/en-us/articles/6207308062871-What-are-Privileged-Intents), [bot data access](https://support.discord.com/hc/en-us/articles/7933951485975-Visibility-of-Bot-Data-Access) |
| Signal | Signal documents its cryptographic protocol and official clients but no provider-operated MCP server, supported bot API or governed organization export interface was found. Signal explicitly designs for private, end-to-end encrypted and potentially disappearing communication. | **Unsupported/fail closed.** Do not use `signal-cli`, scrape local databases or invent a provider identity. Add only a source-local availability contract and rejection tests so a community endpoint cannot be mistaken for an approved Signal source. No canonical normalization or Evidence write is authorized. [Signal protocol documentation](https://signal.org/docs/), [Signal privacy/ephemerality](https://signal.org/blog/) |

The negative Discord and Signal findings are bounded to the official provider documentation checked
on 2026-11-04. A future provider offering requires a new dated qualification and tool-schema
receipt; it must not silently turn these profiles on.

## 3. Exact initial source scopes

### AWS: broad fixed-script account discovery (supersedes the initial CloudFormation prototype)

The current V2 authority contains explicit profile/account pairs rather than selected resources.
It discovers every enabled region, then applies a source-owned manifest spanning governance,
inventory, compute, networking, storage, databases, application runtimes, security, observability,
data/AI and cost metadata. It uses only `aws___run_script` and bounded `aws___get_tasks`; callers
cannot add scripts or operations. Exact API-call audits must reconcile with the generated script.

The detailed scope, bounds, sensitive/bulk exclusions and replacement lifecycle are defined in
`docs/plans/fyralis-v1-aws-mcp-broad-ingestion-plan.md`. IAM denial, unsupported service state and
provider pagination ceilings remain explicit coverage dispositions/gaps, never deletion evidence.

### Figma: every configured known file root, without node selection

One authority contains a deduplicated, bounded set of known Design and FigJam file roots. It never
contains node selections. For each Design root the connector:

- calls `get_metadata` without `nodeId` to discover every top-level page;
- calls page metadata and assigns every top-level page child a terminal disposition, including
  standalone leaf nodes rather than only frames/groups;
- reads `get_design_context` and `get_variable_defs` for each non-excluded top-level child;
- calls `get_code_connect_map` only for a top-level subtree that metadata proves contains an
  instance; and
- calls recursive `get_motion_context` only when that subtree's design context signals motion.

Each known FigJam root is read as a whole through `get_figjam`. The selected profile is surface-
specific: Design-only authority does not admit FigJam and FigJam-only authority does not admit
Design tools. `get_libraries` and shader resource traversal remain explicit provider-free schema
gaps; screenshots, temporary asset following/downloads, `use_figma` and every write tool remain
outside the admitted acquisition contract. Defaults cap authority at 500 roots, 1,500 calls,
100,000 metadata items, 200 top-level children per page, depth 16, 8 MiB per MCP result and 128 MiB
of exact serialized exchanges per run. Every configured root receives a terminal receipt, but
`workspace_complete` is always false and absence is never deletion or permission-revocation proof.

### Miro: team-scoped MCP discovery and current Canvas reads

One authority binds exactly one OAuth-selected team. Boards are discovered automatically from
`space_list`, recursive `space_list_children`, `space_list_boards` and queryless
`board_search_boards` when the negotiated pinned schema permits enumeration. Optional exact
space/section/board exclusions only narrow that discovered set; no board allowlist is required.
Duplicate identities across discovery surfaces must reconcile exactly.

For every non-excluded accessible board, the admitted current read profile covers identity,
board-space membership, roles, Canvas overview/search and `canvas_read_as_svg`, comments, space
blog posts, table rows, image data and prototypes. The frozen schemas remain provider-free
assumptions pending a live catalogue receipt. The following official Search/Read labels stay
explicit gaps rather than silent omissions: interactive `board_show`; authoring guidance;
upload-slot reservation tools; ephemeral `image_get_url`; Latest Update history without a safely
discoverable field identity; and organization authoring context. Every cursor and recursive space
edge is exhausted within defaults of 1,000 calls, 100,000 items, 16 levels, 8 MiB per result and
128 MiB total exact exchanges. Completed receipts give each discovered board exactly one observed,
excluded or inaccessible disposition, distinguish queryless-enumeration availability from
provider-certified team completeness, and assert that absence is not deletion evidence. Every
write/update tool is rejected; daily quota and other run-bound failures fail without advancing a
synthetic completeness claim.

### Discord: disabled Fyralis-owned shim contract

The provider-free contract is limited to an operator-installed Discord application, selected guild
and selected text/forum/thread channels. The future loopback shim may expose only:

- `discord_get_current_application`;
- `discord_list_guild_channels`;
- `discord_list_channel_messages`; and
- `discord_list_thread_members`.

The adapter requires immutable Discord snowflakes, channel/guild fencing, explicit pagination,
message edit timestamps, attachment metadata, author IDs and current permission disposition.
Direct messages, voice content, presence, writes, reactions beyond returned message payloads and
attachment-byte download are excluded. Until the shim and official API behavior are separately
qualified, the MCP authority remains disabled. The source name has only an inert raw-custody topic
in the shared catalog and disposable local manifest; no connector capability or workload is added.

### Signal: explicit unsupported profile

The Signal source accepts no endpoint, tool name or payload. It provides a typed disposition stating
that no approved provider interface exists and a fail-closed validator that rejects remote,
loopback, community and arbitrary MCP configurations. There is no pagination, normalization or
Evidence claim to make until a supported provider interface exists. This is deliberate honest
incompletion, not a synthetic integration.

## 4. Ownership and non-overlapping files

Source implementers own only their source-local files and tests:

| Owner | Exclusive paths |
| --- | --- |
| AWS agent | `src/fyralis/connectors/aws/`, `tests/connectors/test_aws_mcp_*.py`, `tests/ingestion/fixtures/aws/` |
| Figma agent | `src/fyralis/connectors/figma/`, `tests/connectors/test_figma_mcp_*.py`, `tests/ingestion/fixtures/figma/` |
| Miro agent | `src/fyralis/connectors/miro/`, `tests/connectors/test_miro_mcp_*.py`, `tests/ingestion/fixtures/miro/` |
| Discord agent | `src/fyralis/connectors/discord/`, `tests/connectors/test_discord_mcp_*.py`, `tests/ingestion/fixtures/discord/` |
| Signal agent | `src/fyralis/connectors/signal/`, `tests/connectors/test_signal_mcp_*.py` |
| Root only | shared connector exports, ingestion/source catalogs, Kafka topic admission, migrations, composition roots, cross-source tests, plans and learning records |

Source agents may import the existing public MCP and ingestion contracts but may not edit shared
files. They must not create migrations, application services, deployed roles, CLIs, Helm objects,
secrets, live scripts or source activation. A source-local Evidence bridge may produce the existing
typed candidate/envelope boundary in memory; root decides whether it is admitted to a shared
registry after review.

## 5. Significant-change lifecycle accounting

### Add

- source-local authority, qualified-tool binding, call-plan, strict result parser, normalization and
  Evidence-bridge contracts for AWS, Figma and Miro;
- a disabled source-local Discord shim profile and strict message parser/normalizer boundary;
- a Signal unsupported-availability contract and configuration rejection boundary;
- immutable provider-free fixtures and focused tests;
- only the shared source/topic/catalog entries needed for reviewed, provider-free complete sources;
- one additive migration only if a reviewed source needs durable state that existing V3 custody and
  canonical Evidence cannot represent. No migration is planned initially.
- for the broad revision, Figma known-root traversal/coverage contracts and Miro team-discovery,
  Canvas/read-category and terminal-coverage contracts, plus their provider-free fixtures/tests.

### Modify

- public connector exports and the closed source-capability inventory only after source-local review;
- generated contract snapshots if public contracts change;
- repository records at closeout when the result materially changes current position.
- Figma and Miro source-local exports, parsers, orchestration and Evidence-candidate guards; the
  shared raw topic/catalog rows remain unchanged by the broad revision.

### Supersede

- the unactivated Figma `(file_key, node_id)` selection prototype is superseded by known-file-root
  authority and automatic page/child traversal;
- the unactivated Miro selected-board V1 profile and its removed `layout_read`/code-widget contracts
  are superseded by team discovery and current Canvas/read-category V2 contracts;
- no active or deployed runtime contract is superseded.

### Retire or delete

- obsolete source-local Figma selection planners/fixtures and Miro V1 selected-board parsers,
  fixtures and exports are deleted rather than preserved as compatibility paths;
- no active source, migration, receipt or historical proof artifact is retired;
- no native provider path. Discord's future official-API shim, if implemented later, would itself
  be the native provider bridge rather than evidence that native access can be retired.

### Deliberately preserve

- shared MCP V3 custody and its historical versions;
- every current source normalizer, Evidence ledger, authorization path and Kafka convention;
- all Slack, GitHub, Notion and Jira MCP behavior;
- historical migrations, failed proofs and receipts;
- provider credentials and live environments untouched.
- the four already-added inert raw topic/catalog rows; the broad revision adds no stage or runtime.

### Explicit no-change categories

- **Schemas/migrations:** none unless an observed source requirement survives source-local review.
- **Configuration/deployment:** the original five-source slice added four inert raw topics to the
  disposable local manifest; this broad revision changes no configuration. No CLI, environment
  setting, application role, Helm object or replica changes.
- **Production runtime:** no source is activated; no model or Think path changes.
- **Canonical contracts:** no normalizer/coordinator registration, canonical Evidence write,
  authorization store or public route changes; source-local Evidence candidates remain in memory.
- **Compatibility:** no dual architecture, dual canonical writer or temporary fallback path.

The root owns cleanup. Before closeout it searches every new source name and public contract through
producers, consumers, configuration, migrations, tests, scripts and docs. Any provider-free-only or
unsupported boundary stays named in `todo.md` with its evidence and cleanup/promotion gate.

## 6. Execution and review sequence

1. **Plan gate (this document):** verify official provider status, exact AWS scope, ownership,
   lifecycle and proof gates. No source code begins before the internal review below passes.
2. **Source-local wave 1:** AWS, Figma and Miro agents implement independently against the existing
   MCP/V3 public boundary.
3. **Root review 1:** reject generic abstractions, duplicated custody, guessed IDs, writes and
   unbounded parsing. Run each focused suite plus shared MCP regression.
4. **Source-local wave 2:** Discord and Signal agents implement the intentionally constrained
   boundaries above; they do not reinterpret missing provider support as success.
5. **Root integration:** add only safe shared exports/catalog entries, resolve conflicts and add
   cross-source default-off/trust tests. Do not add a deployed composition path.
6. **Validation:** focused and cross-source tests, architecture/public-contract checks, Ruff, strict
   mypy and a proportionate repository suite.
7. **Closeout:** update current position and dated journey; record material decisions, reusable
   lessons and explicit live/deployment/provider gaps without overstating proof.

## 7. Required source-local provider-free gates

For every source that claims a provider-free connector (AWS, Figma, Miro and the disabled Discord
shim), tests must prove:

1. exact official/shim endpoint and source authority fencing;
2. disabled-by-default behavior before any client/call construction;
3. selected read-tool profile pinning and selected-schema drift failure;
4. unrelated catalog growth tolerance;
5. deterministic arguments and rejection of write or out-of-scope operations;
6. complete cursor exhaustion, repeated-token rejection and item/call ceilings;
7. permission narrowing or inaccessible-resource behavior without treating absence as deletion;
8. exact result custody before normalization/Evidence;
9. same-plan replay/idempotence and different-bytes conflict;
10. failure before custody, after custody and before downstream acknowledgement with safe recovery;
11. stable source identity/revision behavior without inventing provider IDs;
12. exact custody bytes and hostile/unknown-field handling;
13. source-local normalization and Evidence bridge rejection when authority, resource or shape
    escapes the selected scope; and
14. credentials and provider bodies absent from public exceptions/logs.

The broad Figma revision additionally must prove exact terminal disposition for every configured
root/page/top-level child, surface-specific tool authority, mixed container/leaf traversal,
workspace-incompleteness receipts, aggregate byte bounds and current-coverage rejection of stale
Evidence candidates. The broad Miro revision additionally must prove recursive space/section cycle
rejection, reconciliation across discovery surfaces, no required board selection, current Canvas
tool replacement, exact observed/excluded/inaccessible partitions, explicit omitted-read reasons
and current-coverage rejection of stale or fabricated board candidates.

Signal instead must prove every configuration fails before client construction, no community or
loopback endpoint is accepted, and no normalized/Evidence output can be produced. It is not marked
source-complete until a provider interface exists and all fourteen gates become applicable.

## 8. Proof ladder and claims

### Gate PF — provider-free completion

- focused source suites pass;
- shared MCP regression passes;
- cross-source default-off, trust-class, topic and source-name tests pass;
- architecture/public-contract checks, Ruff and strict mypy pass;
- no credential lookup, network/provider call, model call or deployed runtime occurs.

Passing PF means only that deterministic source-local contracts work against frozen fixtures.

### Gate LC — bounded live canary (not authorized here)

Each official source requires separate authorization, a synthetic/non-sensitive account, an exact
call ceiling and retained receipts. The canary must prove initialize/catalogue/one harmless read in
one session, current schemas, pagination, access narrowing, throttling and one bounded representative
resource. Discord additionally requires the reviewed loopback shim and official app approval.
Signal cannot enter LC without a supported provider interface.

### Gate DP — deployment qualification (not authorized here)

Requires durable installation/authority persistence, secret rotation, supervised restart, Kafka/S3/
PostgreSQL readiness and failure recovery, least-privilege runtime identity, representative load,
operational receipts and zero unintended model/Think routing. Every workload remains zero/off until
this gate is separately reviewed.

### Gate PR — production readiness (not authorized here)

Requires owner-approved live parity for history, permissions, lifecycle, rate/restart behavior and
support status. Only a capability that independently proves equivalence may replace a native path.
Historical migrations and receipts remain. Hybrid operation is an acceptable final state.

## 9. Completion definition by source

- **AWS:** PF can complete for the V2 fixed collector manifest across every enabled region of every
  configured profile/account. It cannot certify IAM-hidden resources, service/provider completeness
  or excluded sensitive/bulk payloads.
- **Figma:** PF can complete for bounded automatic traversal of all configured known Design/FigJam
  roots. It cannot complete workspace inventory, durable lifecycle or binary-asset claims.
- **Miro:** PF can complete for every board discovered through the admitted team-space/search
  surfaces and every qualified current read category, with explicit exclusions and gaps. It cannot
  certify provider team inventory or deletion/lifecycle completeness.
- **Discord:** PF can complete only for the disabled Fyralis shim contract. It is not provider-live,
  deployable or production-ready.
- **Signal:** only the fail-closed negative boundary can complete. The source integration remains
  blocked by provider capability, not by missing implementation effort.

## 10. Internal plan review — passed before implementation

Reviewed against `AGENTS.md`, the current-position records, `DEC-20261104-543`, the MCP pipeline and
source-migration plans, current MCP/V3 code, and official provider documentation on 2026-11-04.

- **Executable core:** each positive source has a bounded read-only semantic core; AWS V2 uses a
  finite source-owned collector manifest rather than arbitrary API-name inference or caller code.
- **Trust:** official servers are named exactly; Discord and Signal are not promoted through
  community servers. Signal's unavailable state is explicit.
- **Architecture:** source-local parsers converge after existing V3 custody; no generic mapper or
  second canonical writer is planned.
- **Ownership:** paths do not overlap; root alone owns shared catalogs, migrations, composition,
  integration tests and records.
- **Lifecycle:** add/modify/supersede/retire/delete/preserve/no-change categories and cleanup owner
  are explicit.
- **Safety:** every source is disabled, read-only, credential-free and provider-free in this work.
- **Proof honesty:** provider-free, live, deployment and production claims are separate; all required
  drift/pagination/access/replay/recovery/custody gates are named.

No unresolved ambiguity remains that would change the provider-free implementation boundary. The
plan gate is therefore complete and source-local implementation may begin.

## 11. Implementation closeout

The source-local and root integration work is complete for this provider-free boundary. The final
Figma/Miro affected gate collects 90 checks and exits successfully: 87 pass and the three existing
Kafka/local-infrastructure integration cases skip behind explicit environment gates. It includes
both broadened sources, five-source reconciliation, shared MCP custody/OAuth, raw-topic wiring and
local-manifest proof. The public-contract snapshot adds three passing checks. The broader connector
suite collects 1,029 checks and exits successfully; its skips are the existing explicit database,
broker, object-store and representative-load gates rather than failures.

Affected formatting, repository-wide Ruff lint, strict mypy over all 430 source files and
`git diff --check` pass. Repository-wide Ruff formatting remains a pre-existing baseline: 119 files
outside this change would be reformatted, so this work does not rewrite them. The architecture
boundary suite has 18 passing checks and one unrelated failure caused by four existing direct
connector imports in `src/fyralis/app/jira_mcp_onboarding.py` at lines 22, 23, 31 and 39. No failure
names AWS, Figma, Miro, Discord, Signal, their fixtures or the four raw topics. The focused PF
boundary is complete; repository-wide release qualification is not claimed.

`journey.md` records the current position and dated closeout. `decisions.md` records the material
discovery/completeness boundary, `todo.md` records the exact live-qualification deferrals and
`learnings.md` records the reusable distinction between exhausted MCP discovery and provider
inventory completeness. Production persistence, refresh rotation, scheduled convergence,
semantic promotion and canonical Evidence writes remain deferred. No provider, credential,
deployment, model or Think operation occurred, and the two pre-existing untracked research reports
remain untouched.
