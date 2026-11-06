# Discord and Signal native source verification — 2026-11-06

Base: `b1640ab9`; source family: Lane B Discord + Signal. This is provider-free
contract verification, not live compatibility, deployed recovery, canonical promotion or
production qualification. No credentials, account linking, provider writes or activation occurred.

## Requirement and affected paths

The restoration plan requires native authority, exact custody before progress, bounded history,
lifecycle/replay, disabled onboarding and no active source-MCP import. The existing source cores
already implement native acquisition contracts; the missing executable evidence was multi-page
Discord message history and source-boundary retry after object custody but failed broker handoff.

Inventory inspected before edits:

- Discord `types.py`: disabled generation, bot/application/guild/intents, exclusions, limits and
  opaque token reference. `connector.py`: injected REST client protocol, snapshot traversal and
  Gateway frame capture; `parsing.py`: deterministic records and intent/scope fencing;
  `evidence.py`: in-memory message candidate requiring the exact tenant/channel access label.
- Signal `types.py`: disabled consenting-account authority, unofficial bridge declaration,
  0.14.x version/digest/socket declarations and privacy bounds. `custody.py`: exact notification
  custody and coverage accounting; `parsing.py`: strict receive observations and privacy filtering.
- Both use shared raw V3 object custody and confirmed broker handoff. Neither source owns an
  installed durable cursor store, normalizer worker, canonical writer or Think invocation.
- Repository consumer search found only source-local tests plus
  `tests/connectors/test_native_and_mcp_source_integration.py` outside these packages. No native
  Discord/Signal application composition or qualification runner exists. The shared trust/topic
  test and shared MCP infrastructure belong to the integration owner and were preserved.

## Executed proof and limits

| Requirement | Source paths and proof | Remaining gap |
|---|---|---|
| Authority and secrets | Existing Discord disabled/client-factory, intent and stale-generation checks; Signal ACI/consent/local-socket/privacy/version checks and cross-account rejection | Real bot identity/intents, linked account, runtime secret delivery and executable digest verification |
| History and bounds | New Discord full message page requests `before` the oldest snowflake, completes a second page, rejects repeated identities after custody; existing rate/access outcomes; new Signal event byte ceiling gate | Discord remaining inventory pagination combinations and live rate behavior; Signal deliberately has no arbitrary history or provider inventory |
| Exact raw custody | Existing malformed/error raw custody and digest replay; new failed broker handoff tests on REST, Gateway and Signal preserve object bytes and withhold successful progress until retry | Real object-store/broker crash recovery and durable cursor commit |
| Replay and restart | New REST restart reruns the snapshot, reuses the already stored first response and completes; Gateway retries the same caller-held cursor and returns sequence 43 only after successful handoff; Signal credential-reference environment absent on retry | In-memory doubles only; no process restart, daemon supervision or durable checkpoints claimed |
| Lifecycle and narrowing | Existing message partial edit/delete, member/role events, excluded Evidence and inaccessible resource tests; new Discord/Signal revocation immediately after handoff withholds returned cursor/observation | Hydration of partial updates, authoritative permission reconciliation and removal of already published visibility |
| Onboarding | Existing disabled authority stops before Discord client construction or Signal custody; defaults remain disabled | No verify → select → canary → explicit activation application workflow exists; flags alone do not prove onboarding |
| Source MCP retirement | New AST import gates scan each owned source package; source-package text scan has no active MCP route | Shared source-MCP cleanup belongs to integration; historical references remain evidence |

Executed focused test command:

```text
pytest tests/connectors/test_discord_native_contracts.py \
  tests/connectors/test_discord_native_ingestion.py \
  tests/connectors/test_signal_native_ingestion.py
52 passed
```

Scoped Ruff passes for both source packages and all three focused test modules. Strict mypy
(`--follow-imports=silent` over both source packages) passes for 10 source files, and
`git diff --check` passes. The exploratory strict mypy command including
the two test modules exposed 17 existing Discord-test errors (unbranded authority IDs and an
untyped `**kwargs` helper); none are in the new gates. This is not a whole-test-tree typing claim.
The first two pagination test attempts incorrectly changed the fixture's fixed archive/thread-member
limits along with message limits; restricting the fixture adjustment to message requests corrected
the test setup without changing runtime behavior.

## Primary contracts checked

Read on 2026-11-06:

- [Discord message resource](https://docs.discord.com/developers/resources/message#get-channel-messages):
  history is newest first, `before` is a message snowflake, page limit is 1–100, and missing
  history permission may yield an empty list. Empty pages therefore do not establish deletion.
- [Discord Gateway resume](https://docs.discord.com/developers/events/gateway#resuming):
  session ID, provider resume URL and last dispatch sequence establish a bounded replay horizon;
  an invalid session requires a new connection rather than an invented successful resume.
- [signal-cli v0.14.0 JSON-RPC manual](https://github.com/AsamK/signal-cli/blob/v0.14.0/man/signal-cli-jsonrpc.5.adoc):
  Unix daemon transport, manual receive subscription and subscription-wrapped receive notifications.
  This is upstream bridge documentation, not official Signal endorsement.
- [signal-cli v0.14.0 changelog](https://github.com/AsamK/signal-cli/blob/v0.14.0/CHANGELOG.md):
  the release requires Java 25 and an explicit daemon channel. No installed bridge was qualified.

The pinned upstream manual illustrates `params.result.account` as a phone-number account identity;
the current parser/fixtures demand an ACI UUID there. The exact 0.14.x release/account shape must
be established from a disposable authorized capture before a live compatibility claim or any
activation. The fixture's `0.14.9` version and executable digest are synthetic authority declarations,
not proof that such a binary was examined. Do not silently broaden identity matching or add an
unproved ACI/phone mapping. This discrepancy remains an explicit live/schema qualification gap.

## Lifecycle accounting and handoff

Added: focused provider-free tests and this report. Modified: the two owned test modules only.
Runtime paths/contracts, schemas, migrations, configuration, persistence, application composition,
canonical writers and production activation are unchanged. No compatibility path or feature flag
was introduced. No active owned MCP path was present to delete; historical source-local plan
references describe the already retired shim and remain preserved as evidence.

Shared journey/decisions/learnings/TODO records were deliberately not edited under the parallel
ownership contract. The integration owner should reference this report in the dated journey entry.
No new architecture decision was made; existing TODO-20261104-140 and TODO-20261104-141 continue to
own live/runtime/onboarding gaps. This verification does not close those TODOs or expand them into
authorized live work.
