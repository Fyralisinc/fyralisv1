# Native ingestion restoration — Lane B closeout

- **Date:** 2026-11-06
- **Branch:** `codex/native-ingestion-lane-b`
- **Frozen integration base:** `b1640ab9ea5b696a45d1ccf0bf0fa1cd510a28f7`
- **Scope:** Slack, Notion, Jira, GitHub, Discord, Signal, AWS, Figma and Miro
- **Claim:** Lane B source-local implementation and provider-free proof only; not final shared
  integration, live-provider, deployed-runtime or production qualification

## Outcome

Lane B now has one provider-native acquisition architecture for every assigned source. Slack,
Notion, Jira and GitHub retain their native provider clients, custody, lifecycle and normalization
paths while their active source-MCP acquisition modules, runners, exports and tests are removed.
Discord and Signal remain native; focused recovery, pagination, revocation and bounded-ingress gates
were added without widening Signal beyond its explicit `signal-cli` linked-device exception.

AWS, Figma and Miro now have the smallest provider-native cores that can be qualified without live
tenants:

- AWS assumes one selected cross-account role through an injected official-SDK boundary, verifies
  account/role identity and reads bounded regional tagged-resource inventories for selected EC2,
  RDS and Lambda families. It emits typed controls only. Tagged-resource enumeration is neither all
  AWS inventory nor deletion/history authority.
- Figma uses PAT-authenticated official REST reads for configured full files and direct children of
  configured v2 folders, plus passcode-verified webhook wakeups and periodic selected-root
  reconciliation. It emits typed controls only and does not claim workspace completeness.
- Miro verifies token team/user/read scope, enumerates bounded visible boards and hydrates selected
  board/item pages. Official experimental webhooks were retired, so unsupported webhook delivery
  fails closed and fresh bounded REST reconciliation is the lifecycle mechanism. It emits typed
  controls only and does not infer deletion from absence.

No source has a native/MCP fallback, dual acquisition route, dual canonical writer or Think call.
No live credential, provider request, model call, canonical write or production activation was used.

## Commits by source

| Source/family | Commit | Disposition |
| --- | --- | --- |
| Notion | `d112616dbb94dfc4129f65c4b420c32cf0cce6ea` | Preserve native recursive page/database/block acquisition; retire source MCP |
| GitHub | `86c3863b711104aa4d9ca06bd28687fc2af87165` | Restore native App/API/webhook, normalization, code snapshot and PR-overlay paths; retain only the historical receipt contract required by shared replay |
| Slack | `2c1ceb6ae4193b339aa51dbb38f4ed9e638b6046` | Remove MCP branches from the governed normalizer and retire source MCP while preserving native Web/API/export/events behavior |
| Jira | `c488cc37c76fa822df7ea83f98cf44dee51e8e94` | Preserve native acquisition/reconciliation and add bounded official changelog raw custody; retire source MCP |
| Shared seam | `0518336b5c2b46ad3a7a7533bf121e6e191ea706` | `SHARED-SEAM`: remove only the retired Slack MCP facade import/export so ordinary connector imports remain valid |
| Discord + Signal | `713b5598986e0262149531113f44ff1f7a1477c9` | Verify existing native pagination, replay, broker-handoff and revocation boundaries |
| AWS | `f11131ae04a4238389b5b54eb42ac50b0bf5a754` | Add bounded STS/tagging native core and retire source MCP |
| Figma | `9381166b7cf5e6c1e959e26e23e14906f8aa51ae` | Add configured-root REST/webhook native core and retire source MCP |
| Miro | `115db3767e8d34d25d1fd2648e66ddebe5e6243e` | Add bounded team/board REST native core and retire source MCP |
| AWS review correction | `2865f60da6e9e3eab571888c9b0ab9fa1265c231` | Replace direct SDK imports with `AwsSdkPort`; preserve real botocore transport proof and pass changed-file architecture |

The AWS correction is source-local and intentionally visible as a review commit: the first AWS
commit violated the repository's existing external-dependency ownership rule. No architecture rule
or shared SDK module was changed to conceal that failure.

## Lifecycle accounting

| Category | Lane B disposition |
| --- | --- |
| Added | AWS, Figma and Miro authority/client/custody/replay/control/onboarding cores; Jira bounded changelog history custody; Discord/Signal native recovery gates; nine source reports and this closeout |
| Modified | Lane B source exports, native Slack/GitHub normalization and contracts, focused source tests, source-local runbooks/plans |
| Superseded | Lane B source data acquisition through MCP; source-local MCP onboarding and runner entry points |
| Removed now | Active source-MCP implementation modules, source-local runners/config examples and active MCP-only tests for the owned sources |
| Preserved | Native provider bug fixes and lifecycle paths; GitHub code graph/index/retrieval and PR overlays; historical MCP plans/fixtures/receipts/migrations/reports; model-side private MCP Search; Lane A in full |
| No change | Database schemas/migrations, lockfile/dependencies, shared MCP runtime/policies, shared capability registries, application composition, canonical Evidence/Think semantics, production activation |

Two temporary integration bridges are explicit. `jira/retired.py` keeps shared application imports
loadable but every legacy constructor fails before I/O. `github/mcp_code.py` keeps only the
content-free historical receipt types still consumed by shared export/replay. The integration owner
owns both bridges; removal requires both lane merges plus a global producer/consumer and historical
receipt compatibility scan. They are not active acquisition paths.

## Requirement → affected paths → executed proof → remaining gap

| Requirement | Affected Lane B paths | Executed proof | Remaining gap |
| --- | --- | --- | --- |
| Native authority and secret safety | All nine source packages; new AWS/Figma/Miro authorities | Source-local authority, disabled-construction, scope/generation and safe-error tests; combined lane suite passes | Live principal/tenant grants, deployed secret resolution and revocation qualification |
| Bounded discovery and pagination | Native Slack/Notion/Jira/GitHub/Discord; new AWS/Figma/Miro clients | Source suites cover cursors/tokens, cycles, duplicates, byte/item/page/request limits and incomplete inventory semantics | Live quota/schema behavior and broader provider surfaces explicitly outside each core |
| Exact custody before progress | All native capture paths and shared V3 custody boundary | Broker-failure/retry, immutable-object recovery, digest replay and checkpoint withholding tests | Deployed object store, broker and PostgreSQL crash/restart qualification |
| Deterministic credential-free replay | Source normalizers/typed controls and native code snapshot paths | Provider-off source replay tests; controls are deterministic and non-canonical where semantics are unqualified | Shared control-topic registration and reviewed canonical/access mapping for AWS/Figma/Miro and Jira history |
| Lifecycle and reconciliation | Slack/Notion/Jira/GitHub/Discord/Signal events; Figma webhook; AWS/Miro polling | Event/revocation/retry tests, Figma passcode wakeups, and explicit false deletion/completeness fields | Sustained live delivery, missed-event repair, deployed schedules and access-withdrawal propagation |
| Onboarding and explicit activation | Existing source authorities; AWS/Figma/Miro canaries | Disabled-by-default checks and provider-free correction→canary→explicit activation paths | Shared application onboarding/composition and real operator approval receipts |
| Source-MCP retirement | Lane B source modules, runners, exports and active tests | Source scans find no active `fyralis.connectors.mcp` import; residual Jira/GitHub types are inert bridges documented above | Integration-owned shared MCP/app/registry/cross-source cleanup after both lane merges |

## Executed proof

Source commits were gated independently before their MCP replacements were removed:

- Slack: 53 provider-free tests passed; 20 PostgreSQL cases were explicitly deselected.
- Notion: 96 passed; 23 PostgreSQL cases were explicitly deselected.
- Jira: 91 passed; one PostgreSQL case was explicitly deselected.
- GitHub: the focused non-PostgreSQL selection exercised 175 cases with exit status zero; seven
  PostgreSQL cases remained unavailable. Six optional ingestion-runtime code lifecycle cases passed.
- Discord + Signal: 52 focused tests passed.
- AWS: 21 focused tests passed, including a real botocore endpoint/parser over fake HTTPS proving
  byte-identical pre-parse custody and failed-handoff recovery.
- Figma: 30 focused tests passed.
- Miro: 28 focused tests passed.

The final combined Lane B command selected the nine closeout modules for Slack, Notion, Jira,
GitHub, Discord, Signal, AWS, Figma and Miro and completed at **100% with exit status zero**. The
configured quiet output does not print a synthetic aggregate count, so this report does not invent
one.

Additional lane-level gates:

```text
mypy --strict --follow-imports=silent <nine Lane B source packages>
Success: no issues found in 61 source files

python scripts/check_architecture.py <changed/new Lane B source Python files>
architecture: PASS

ruff check <changed/new Python files>
All checks passed

ruff format --check <changed/new Python files>
27 files already formatted

git diff --check
passed
```

A broader source-package format check identified pre-existing formatting drift in unchanged Jira
files. The required changed-file check is green; unrelated formatting was not rewritten to create a
false Lane B scope expansion.

## Shared seams deliberately left untouched

Per the lane ownership contract, this branch does not remove or modify:

- `src/fyralis/connectors/mcp/`;
- shared source capability/adoption policy and runtime registries;
- shared application CLI/onboarding/runtime modules;
- cross-source tests, including the superseded AWS/Figma/Miro MCP constant test;
- Kafka/control-stream registration and normalizer composition;
- `pyproject.toml`, lockfiles, release manifests or migration manifests;
- historical migrations, fixtures, receipts, reports or the model-side private MCP Search path; or
- shared learning/current-position records.

The only shared-file change is the separately labelled two-line Slack facade removal needed for
ordinary connector package imports after source retirement. Shared learning records were not
updated because the user's binding lane contract reserves them for the final integration owner;
the nine source reports and this closeout provide the evidence for that later update.

Known integration-owned consumers remain intentionally visible: shared Jira MCP application
onboarding imports the fail-before-I/O bridge; the shared GitHub custody adapter imports the
historical receipt; shared source-MCP policies/runtime still list Lane B sources; the cross-source
AWS/Figma/Miro MCP test imports retired constants; and Figma/Miro/AWS typed control streams require
explicit topic/composition review. These are integration blockers, not Lane B passing claims.

## Open qualification gates and stopping point

1. Merge Lane B with Lane A into `codex/native-ingestion-integration-v1`; only then perform the
   global consumer scan and remove shared source-MCP infrastructure, registries, app wiring and
   cross-source tests.
2. Supply the AWS official-SDK port from the approved dependency/composition owner; register and
   route AWS/Figma/Miro control streams only after canonical and access semantics are reviewed.
3. Run PostgreSQL, broker and object-store failure/restart gates with their required services.
4. Live-qualify each native authority, current provider schema, pagination, quota, denial,
   revocation and lifecycle behavior with explicitly authorized disposable tenants/credentials.
5. Preserve the source-specific limits: Signal remains an unofficial bounded linked-device path;
   AWS is selected tagged-resource metadata only; Figma is configured file/direct-folder coverage;
   Miro is selected visible board/current-item polling; Jira history is bounded raw custody pending
   canonical mapping.
6. Complete shared onboarding from authority entry through bounded canary, explicit activation,
   durable scheduling and recovery before making deployment or production claims.

Provider-free source completion does not establish lower live failure incidence, complete source
coverage, deployment reliability or production readiness. This branch stops at the Lane B PR; it
does not begin final cross-source integration and must not be merged by the lane owner.
