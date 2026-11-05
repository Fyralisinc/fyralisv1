# MCP live-runner completion plan

Status: MCP-L0 through MCP-L2 implemented and provider-free qualified; MCP-Q live comparison pending

Base branch: `codex/company-harness-mcp-integration`

Pinned executable commit: `7790b1ce30b9df6775eca961dab100cff42f8dc0`

Planning commit parent: `10c2f7dd`

## Outcome

Complete the missing real-MCP acquisition boundary for Google Drive, Gmail, Google Calendar,
Fireflies and Grafana before spending credentials on the final comparison. The final live test will
run native and MCP against the same approved account, resources and time window exactly once, then
decide ownership capability by capability.

This plan does **not** activate MCP ownership, retire native acquisition, write canonical Evidence,
call a model, enable Think or deploy a production source.

## Implemented result

MCP-L1-G, MCP-L1-F and MCP-L1-R are implemented as separate reviewed commits and integrated at
`7790b1ce`. The implementation adds the five guarded source runners, exact/provider-pinned
profiles, external custody and provider-off replay named below. One integration review finding—the
valid Calendar free/busy read scope being rejected—was fixed with a regression before the gate was
closed. The provider-free MCP-L2 suite passes; MCP-Q still requires the planned live credentials,
same-scope native baselines and capability reports. No MCP-C ownership decision is implied.

## Provider facts established before implementation

| Source | Real MCP server | Required correction before a live call |
| --- | --- | --- |
| Google Drive/Docs/Sheets/People | Google-operated Developer Preview Streamable HTTP services | Replace simplified fixture catalogs with reviewed exact catalogs; use a dedicated agentic OAuth client and source-specific read scopes |
| Gmail | Google-operated Developer Preview Streamable HTTP service | Replace simplified catalog; implement dedicated agentic OAuth and current no-argument `list_labels` behavior |
| Google Calendar | Google-operated Developer Preview Streamable HTTP service | Replace simplified catalog; implement current calendar discovery/event pagination honestly |
| Fireflies | Fireflies-operated Streamable HTTP endpoint at `https://api.fireflies.ai/mcp` | Replace unprefixed tools, cursor pagination and one-call GraphQL-shape assumptions with current prefixed tools, offset paging and separate transcript/summary reads |
| Grafana | Grafana Labs `grafana/mcp-grafana`; pin v2.2.0 for qualification | Replace the fictional fixture profile, handle current dashboard identities and result shapes, and run the official server locally with writes, queries and usage reporting disabled |
| Telegram | No approved MCP path | No work in this plan; retain the official TDLib native path |

Primary references:

- Google Workspace MCP configuration: <https://developers.google.com/workspace/guides/configure-mcp-servers>
- Fireflies MCP configuration: <https://docs.fireflies.ai/getting-started/mcp-configuration>
- Fireflies MCP tools: <https://docs.fireflies.ai/mcp-tools/overview>
- Grafana MCP server v2.2.0: <https://github.com/grafana/mcp-grafana/releases/tag/v2.2.0>
- Grafana MCP configuration: <https://grafana.com/docs/grafana/latest/ai-tools/mcp/configure/>

## Target qualification architecture

```text
approved account and resource scope
        │
        ├── existing native live runner ──► native sealed capture
        │
        └── verified real MCP server
                 │ Streamable HTTP
                 ▼
            guarded MCP runner
                 ├── exact identity and selected-tool profile fence
                 ├── bounded read-only calls
                 ├── exact exchange custody before parsing
                 ├── content-free receipt
                 └── credential-free replay
                                      │
                                      ▼
                         one native/MCP comparison
```

The qualification runners stop at sealed source observations. They do not add another canonical
writer or bypass the existing source-specific Fyralis pipeline.

## Shared runner contract

Every new runner exposes four stages:

1. `discover`: contact only the MCP catalog endpoint and write catalog/profile digests.
2. `preflight`: authenticate, verify the expected principal, scopes and selected resources, but do
   not read source content.
3. `capture`: require an explicit live-read acknowledgement and a previously reviewed exact profile
   digest; capture the approved content scope.
4. `replay-only`: require no credential, client or network and reproduce the receipt from sealed
   exchanges byte-for-byte.

Every runner must:

- pin the exact HTTPS host/path or pinned local Grafana server identity;
- accept credentials only through protected secret references, never arguments or committed files;
- prohibit redirects, proxy inheritance, write tools, destructive tools and unreviewed profile
  drift;
- verify tenant/source/installation generation, provider principal and approved resources;
- enforce request, page, item, result-byte, retry and elapsed-time ceilings;
- custody the exact MCP exchange before parsing or progress;
- use mode-`0700` external directories and mode-`0600` regular files, reject symlinks and keep raw
  provider content outside Git;
- print and persist content-free diagnostics only;
- record `provider_write=false`, `database_write=false`, `evidence_write=false`,
  `model_egress=false`, `think_enabled=false` and `production_qualified=false`; and
- leave the native acquisition path and shared canonical writer unchanged.

## Parallel implementation lanes

Create three isolated worktrees from the same integration commit. Each lane uses a GPT-5.6 Sol
medium-reasoning implementation agent. Agents write tests first, commit only their lane and do not
edit shared learning records or ownership activation.

### Lane A — Google Workspace

Branch: `codex/mcp-live-google-workspace`

Scope:

- Add one small Google qualification helper for protected configuration, exact exchange files,
  receipts and replay.
- Add guarded live runners for Gmail, Drive/Docs/Sheets/People and Calendar.
- Replace synthetic catalog fixtures as authority with sanitized exact current catalog fixtures.
- Correct only behavior proven by the live catalogs: current tool inputs, pagination and result
  envelopes.
- Preserve `inventory_complete=false` for selected-file Drive reads and preserve native ownership
  of history/watch, lifecycle, permission reconciliation, MIME/attachment bytes and deletion facts.

Tests first:

- exact endpoint, selected catalog/profile and read-only annotation fences;
- dedicated agentic OAuth client and least-privilege scope assertions;
- expected principal and selected mailbox/calendar/root/file fencing;
- catalog drift, wrong principal, write-tool exposure and redirect rejection;
- pagination exhaustion or explicit fail-closed behavior when continuation is impossible;
- exact custody before parsing, interrupted restart, collision rejection and no-network replay;
- Drive eligibility/truncation accounting, Gmail attachment-byte limitations and Calendar lifecycle
  incompleteness; and
- token/header/content redaction.

Estimated engineering effort: 27–37 hours.

### Lane B — Fireflies

Branch: `codex/mcp-live-fireflies`

Scope:

- Replace `get_user`, `get_transcripts` and `get_transcript` with the current stable prefixed tools:
  `fireflies_get_user`, `fireflies_get_transcripts`, `fireflies_get_transcript` and
  `fireflies_get_summary`.
- Replace cursor paging with bounded `limit`/`skip` and approved `[from,to)` filtering.
- Aggregate transcript and summary as separate captured exchanges without fabricating missing native
  GraphQL fields.
- Add a guarded official-hosted MCP runner, typed field-availability record, receipt, replay and
  native/MCP comparison hook.
- Exclude experimental search/fetch and every write tool.

Tests first:

- exact current selected profile and prefixed allowlist;
- offset progress, duplicate/conflicting IDs and bounded history;
- split transcript/summary custody and honest missing-field representation;
- wrong principal before inventory, malformed/oversize results and bounded `Retry-After`;
- interrupted resume, replay without credentials and secret/content redaction; and
- field-by-field comparison without claiming webhook, deletion, access or workspace completeness.

Estimated engineering effort: 23–34 hours.

### Lane C — Grafana

Branch: `codex/mcp-live-grafana`

Scope:

- Pin Grafana Labs `mcp-grafana` v2.2.0 source/image identity.
- Run it locally over loopback Streamable HTTP with a separate MCP caller credential, the same
  Grafana service-account authority as native, writes disabled, queries disabled and usage reporting
  disabled.
- Replace the fictional selected catalog with an exact sanitized v2.2.0 catalog.
- Correct v1/v2 dashboard identity handling and annotation slice-boundary deduplication/conflicts.
- Add guarded discover/capture/replay commands and compare against the already sealed native
  Grafana baseline.

Tests first:

- pinned binary/image/catalog and allowed-tool profile;
- fake Grafana backend through the real pinned MCP server protocol;
- expected organization/principal, selected dashboard/rule/window fencing;
- v1/v2 dashboard identity, empty-organization fail-closed behavior and 403/404 non-deletion;
- annotation saturation, adjacent-window deduplication and same-ID/different-content conflicts;
- request/result ceilings, interrupted restart, exact custody and no-network replay; and
- proof that no Grafana query or write tool can be dispatched.

Estimated engineering effort: 20–28 hours.

## Conflict-free orchestration

The root agent owns integration and review. Source agents must not edit:

- shared `docs/learnings/*` records;
- the global ownership/cutover manifest;
- migrations or deployed configuration;
- unrelated package exports; or
- another lane's connector, fixtures, scripts or runbooks.

Lane A owns the Google-only helper. Fireflies and Grafana consume the existing generic MCP client
directly and keep qualification durability source-local. If two lanes independently prove the same
generic-client defect, the root agent extracts one shared correction after reviewing both proofs;
agents must not independently mutate the shared client.

Integration order:

1. Review and merge Google lane.
2. Review and merge Fireflies lane.
3. Review and merge Grafana lane.
4. Resolve imports/fixture names only, then run all affected MCP, native-runner, architecture,
   contract-snapshot, lint and typing checks.
5. Update journey/decisions/learnings/TODO once from the integrated truth.

Each lane must produce one separate local commit and a complete self-review before integration. The
integration commit must preserve a clean executable tree for the later credential run.

## PR and gate table

| Boundary | Deliverable | Required gate | Explicitly forbidden |
| --- | --- | --- | --- |
| MCP-L0 | This plan and verified provider inventory | Primary-source endpoint/tool/auth evidence | Source implementation or credential use |
| MCP-L1-G | Correct Google profiles and three guarded runners | Provider-free runner/replay tests and exact catalog fixtures | Live data, ownership activation, native retirement |
| MCP-L1-F | Correct Fireflies profile and guarded runner | Provider-free runner/replay and honest field-availability tests | GraphQL-field fabrication, webhook retirement |
| MCP-L1-R | Pin official Grafana server and add guarded runner | Real pinned-server protocol test against fake Grafana plus replay tests | Query execution, write tools, hosted-user/native-service-account comparison |
| MCP-L2 | Integrated executable qualification branch | All affected tests green or every non-green environment gate named exactly | Credentials, canonical writes, Think, production activation |
| MCP-Q | One combined live native/MCP run per applicable source | Same account/scope/window, provider-off replay and capability table | Aggregate “source passed” claim or automatic cutover |
| MCP-C | Separate owner-reviewed capability cutover | Accepted live evidence, rollback and cleanup gate | Implicit ownership change in qualification code |

## Single live comparison after implementation

After MCP-L2, use the already populated disposable sources. For each source:

1. Pin one authorization, account/principal, resource allowlist and time window.
2. Run native into one protected root.
3. Run MCP into a separate protected root under the same scope and provider rate budget.
4. Remove credentials and replay both roots.
5. Compare IDs, coverage, content/field fidelity, pagination, attachments, permissions, revisions,
   lifecycle facts, errors/rates, restart and replay.
6. Fill the existing qualification report and receipt exactly once.

Use only `MCP_REPLACE_NATIVE`, `HYBRID_MCP_NATIVE`, `NATIVE_REMAINS_OWNER` or `INCONCLUSIVE` for
each capability. `canonical_writer` remains `shared_pipeline`.

## Stop conditions

Stop the affected lane rather than weakening a guard when:

- a documented read tool requires write-capable scope;
- the real selected tool is absent or its semantics differ materially from the planned source use;
- the authenticated principal cannot be independently verified;
- a catalog/profile changes between discovery and capture;
- pagination emits a continuation that the discovered input schema cannot consume;
- content is filtered, truncated or ineligible and the runner cannot report that outcome honestly;
- Fireflies returns an unpublished shape that cannot be parsed without guessing;
- Grafana's service-account path cannot prove the expected organization;
- a result would require search absence, 403 or 404 to be treated as deletion; or
- any path would write provider data, canonical Evidence, invoke a model or activate production.

## Replacement and cleanup lifecycle

Added:

- source-specific live MCP qualification runners, exact catalog fixtures, protected configs,
  receipts, replay tests and runbooks;
- one Google-only qualification helper; and
- a comparison join key linking native and MCP receipts without rerunning either acquisition path.

Modified:

- only source MCP types/ingestion needed to match real observed catalogs and result envelopes;
- source MCP documentation and provider-free ownership evidence after the corrected tests pass.

Superseded and removed now:

- Fireflies' unprefixed tools, cursor pagination and one-call full-GraphQL assumption;
- fictional/simplified catalog profiles as qualification authority; and
- Grafana result assumptions disproved by the pinned v2.2.0 server.

Do not retain compatibility paths for false provider contracts. Historical commits, receipts and
failed proof remain immutable evidence.

Deliberately preserved:

- every native acquisition runner and lifecycle/webhook path;
- generic MCP transport/custody where live tests do not prove a defect;
- migrations, normalized/canonical contracts, existing Evidence/Think behavior and the shared
  canonical writer; and
- Telegram's native TDLib path.

Deferred until live evidence and separate owner approval:

- capability ownership activation and native cleanup;
- production OAuth refresh/revocation service and deployed secret management;
- production scheduling/load/retention qualification; and
- provider-specific unsupported capabilities named by the comparison.

## Expected duration

The three implementation lanes run concurrently. Estimated engineering work is 20–37 hours per
lane; the expected critical path is approximately 27–37 engineering hours plus root review and
integration. The later combined credential run is estimated at 4–10 hours per source depending on
provider rate limits and any observed catalog drift. These are engineering-effort estimates, not a
wall-clock promise for model agents or external provider approval.
