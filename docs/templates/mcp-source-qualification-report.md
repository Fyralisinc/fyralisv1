# MCP/native source qualification report

Copy this file once per source. Keep raw company content and secrets outside Git. Replace every
placeholder; use `not tested` rather than leaving a material field ambiguous.

## Identity

- Source:
- Tester:
- Qualification branch:
- Commit SHA:
- Working tree clean before calls: yes/no
- Started/finished UTC:
- Provider account/workspace/site:
- Authorization reference:
- Approved resource scope:
- Approved history/time boundary:
- Credential type and secret-reference name:
- Production activation: false
- External model egress/Think: false

## Implementations compared

| Path | Version/profile digest | Source instance | Installation generation | Artifact root | Canonical-write target |
| --- | --- | --- | --- | --- | --- |
| Native | | | | protected external path | none/disposable_local |
| MCP | | | | protected external path | none |

Explain why the scopes and time windows are comparable. If they are not, state the mismatch and use
`INCONCLUSIVE` for affected capabilities.

## Execution evidence

| Gate | Native result and proof digest | MCP result and proof digest | Notes/limits |
| --- | --- | --- | --- |
| Identity and scopes | | | |
| Tool/catalog discovery | | | |
| Resource discovery | | | |
| Historical pagination | | | |
| Item/child hydration | | | |
| Attachments or binary content | | | |
| Provider-off replay | | | |
| Incremental update | | | |
| Interrupted restart | | | |
| Access narrowing/revocation | | | |
| Move/delete behavior | | | |
| Rate limiting/retry | | | |
| Catalog/schema drift | | | |
| Disposable canonical import/idempotency | | | |
| Source-specific retrieval | | | |
| Credential/content logging check | | | |

Record discovered, selected, captured, normalized, skipped, inaccessible, unsupported and capped
counts. State the earliest and latest captured provider timestamps and the provider/plan retention
boundary. Absence, 403 and 404 are not deletion facts.

## Capability conclusions

Allowed verdicts are `MCP_REPLACE_NATIVE`, `HYBRID_MCP_NATIVE`, `NATIVE_REMAINS_OWNER`, and
`INCONCLUSIVE`. A verdict describes evidence only; it does not change runtime ownership.

| Capability | Verdict | Native evidence | MCP evidence | Exact missing behavior or advantage | Recommended owner after separate approval |
| --- | --- | --- | --- | --- | --- |
| connection | | | | | |
| resource_discovery | | | | | |
| historical_backfill | | | | | |
| incremental_scan | | | | | |
| live_wakeup | | | | | |
| item_hydration | | | | | |
| attachments | | | | | |
| reconciliation | | | | | |
| deletion_revocation | | | | | |
| fresh_retrieval | | | | | |

Canonical writer owner: `shared_pipeline` (unchanged). Neither acquisition path may write canonical
Evidence directly.

## Failures and recovery

List every failure, whether it was reproduced, the root cause, the correction, and the evidence that
the corrected path completed. Preserve sanitized failure receipts. Do not describe rejection-only
containment as successful recovery.

## Security and privacy review

- Credentials absent from Git, chat, command arguments, fixtures and logs:
- Raw company content stored only under the approved protected external root:
- Permission/resource scope matched written authority:
- No source write occurred without separate mutation authorization:
- No external model call or Think occurred:
- No production/deployed activation occurred:
- Native and MCP paths did not both write canonical Evidence:

## Recommendation and remaining gaps

Summarize capability-specific recommendations. Name every missing live, load, retention, permission,
recovery or production fact. Do not use a single “source passed” conclusion.

## Machine receipt

Create a sibling JSON file conforming to
`docs/templates/mcp-source-qualification-receipt.schema.json`. Validate it with any JSON Schema
Draft 2020-12 validator. Commit only the sanitized report and content-free receipt.
