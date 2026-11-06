# Miro native acquisition core — 2026-11-06

Base: `b1640ab9`. Source-local Lane B work; no live credentials or provider calls.

## Requirement and affected paths

Source acquisition must use official provider APIs, preserve exact response bytes before confirmed
handoff/checkpoint, and make its scope and lifecycle limits visible. The previous package had only
MCP team/space/board acquisition, MCP parsing/types and an in-memory Evidence adapter. Its only
external direct consumer is the cross-source test `test_native_and_mcp_source_integration.py`, which
imports MCP constants. Shared MCP runtime/policies retain a Miro enum/policy entry. Those are owned
by the integration owner and deliberately untouched here; they must be removed at lane integration.
Existing Kafka topic inventory lists Miro raw only; adding the control topic/normalizer routing is
also an integration seam, not a deployed path delivered by this commit.

## Replacement lifecycle

Added `miro/native.py`, source-local public exports and `test_miro_native.py`. The native core uses
the fixed official API origin, an opaque credential reference, exactly `boards:read`, one selected
team/user per installation, and explicit selected boards. Disabled runtime construction returns
before secret lookup. Onboarding verifies token context, obtains bounded visible team inventory,
reads one explicitly selected board and its item pages under a ten-page canary, then requires
explicit approval to activate the matching configuration. Discovery may run with no selected boards
but cannot activate. Broader selections require a new authority and fresh qualification.

Removed source-local MCP connector, parser, types, Evidence adapter and their two active tests after
native proof passed. There is no fallback or dual writer. Historical fixtures, plans, reports,
migrations and receipts are preserved. No schemas, migrations, dependencies, shared registries,
application wiring or shared learning records changed. The integration owner owns their final
cleanup gate after both lanes merge and the global producer/consumer scan passes.

## Native boundary and proof

The core verifies `/v1/oauth-token` team/user/scope, discovers only visible boards with
`/v2/boards?team_id=...`, reads exact selected board metadata and cursor-paginated item collections.
Provider URLs in responses are never followed. Board metadata must confirm the selected team before
its item stage. Stable run/checkpoint identities recover already sealed objects before network;
raw object custody and confirmed broker publication precede checkpoint compare-and-swap. All raw
responses, including rejected bounded JSON, retain their exact bytes. Controls contain identities,
authority/access labels and custody digests, with canonical mapping explicitly pending. They never
write Evidence or call Think. The source normalizer uses the existing control/DLQ delivery seam.

Focused provider-free checks cover disabled construction and acquisition, token/board scope denial,
explicit canary/activation, offset/cursor pagination, duplicate IDs and deliveries, exact replay,
object/broker/checkpoint crashes, changed authority before checkpoint, repeated/partial cursors,
empty inventory without deletion, edited revisions in a fresh reconciliation run, malformed JSON,
DLQ, fixed official GET paths and cursor encoding, bounded HTTP retries/rate limits, authentication,
access/existence-unknown, expired/invalid request failures, oversize content and page ceilings.
The mistaken grant receives actionable correction feedback and a new generation completes through
the actual native HTTP client using a provider-free transport double.

Verification commands (project virtualenv, Python 3.12):

```text
python -m pytest tests/connectors/test_miro_native.py
ruff check src/fyralis/connectors/miro tests/connectors/test_miro_native.py
ruff format --check src/fyralis/connectors/miro tests/connectors/test_miro_native.py
mypy --strict --follow-imports=silent src/fyralis/connectors/miro tests/connectors/test_miro_native.py
git diff --check
```

Final results: 28 focused tests passed; source-local Ruff and format checks passed; strict mypy
passed for the three affected Python files; scoped diff/whitespace checks passed. No application,
frontend, unrelated source or broad cross-source suite was run.

## Official contracts consulted

- [Get boards](https://developers.miro.com/reference/get-boards-1): `boards:read`, visible boards,
  team filter, offset pagination and limit up to 50. Visible enumeration is not complete team truth.
- [Get specific board](https://developers.miro.com/reference/get-specific-board-1).
- [Token context](https://developers.miro.com/reference/get-access-token-context).
- [Official token model](https://miroapp.github.io/api-clients/python/miro_api/models/token_information.html),
  [board model](https://miroapp.github.io/api-clients/python/miro_api/models/board.html),
  [board pagination](https://miroapp.github.io/api-clients/python/miro_api/models/boards_paged_response.html),
  [item pagination](https://miroapp.github.io/api-clients/python/miro_api/models/generic_item_cursor_paged.html).
- [REST API reference guide](https://developers.miro.com/docs/rest-api-reference-guide): standard
  `/v2/boards/{board_id}/items`; item cursor behavior is documented by the official client model.
- [Experimental webhooks retirement](https://developers.miro.com/changelog/removed-experimental-webhooks-support):
  endpoints and event delivery retired December 5, 2025. No supported webhook signature/event
  contract is invented; `reject_webhook` fails closed. Reconciliation repeats bounded REST reads
  under a fresh run identity. There is no source-local background scheduler.

## Qualification and remaining gates

Provider-free component/custody-to-control proof only. Canonical item semantics/access mapping,
shared composition/topic registration, deployed object-store/broker/checkpoint adapters, live tenant
permissions/pagination/quota/revocation and sustained production operation remain unverified.
Native REST current snapshots do not prove board history, Latest Update history, all item types,
attachment bytes, comments, groups, spaces, enterprise team inventory or complete deletion/access
lifecycle. HTTP 403/404 means access or existence unknown; no absence creates a tombstone.
Offset enumeration can move while users edit and cannot establish a consistent team snapshot.

The source-local decision is to use currently supported REST polling because official webhooks have
been retired. Shared journey/decision/TODO/learning updates are reserved for the integration owner;
this report supplies the exact decision, removal inventory and open gates for that closeout.
