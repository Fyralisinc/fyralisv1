# Figma native configured-root core — 2026-11-06

Base: `b1640ab9`. Source-owned Lane B replacement only. No provider credentials or live API calls
were used. Official public documentation was inspected on 2026-11-06.

## Requirement and affected paths

The violated restoration requirement was that configured Figma roots could only be acquired through
MCP. The replacement uses official REST for selected full files and direct files of selected
projects (now called folders), with verified webhook wakeups and explicit periodic reconciliation.

The source-local producer/consumer inventory before replacement was `figma/connector.py`,
`planning.py`, `types.py`, `normalization.py`, the package exports and
`tests/connectors/test_figma_mcp_contracts.py`. They implemented MCP issuance, decoding, custody,
traversal and Evidence candidates. Native acquisition now lives in `figma/native.py`; package exports
expose only its native contracts. It emits typed controls and cannot write canonical Evidence or
invoke Think. No canonical mapping or verified provider ACL mapping has been established.

## Provider contract and explicit limits

- [File endpoints](https://developers.figma.com/docs/rest-api/file-endpoints/): use
  `GET /v1/files/:key` without `depth` or `ids`, preserving the full returned document bytes. Native
  node JSON remains opaque after validating document identity, version, timestamps and node bounds.
- [Folder endpoints](https://developers.figma.com/docs/rest-api/folders-endpoints/): use
  `GET /v2/folders/:folder_id/files`, the supported replacement for deprecated project-file reads.
  It lists only direct visible children. Nested folders, branches, unknown files and workspace-wide
  inventory are excluded. These endpoints are unavailable to public OAuth apps; this first core
  deliberately supports PATs only.
- [Official OpenAPI](https://github.com/figma/rest-api-spec/blob/main/openapi/openapi.yaml), observed
  version `0.47.0`: validates the folder response's name/files and file descriptor identities and
  timestamps. Neither selected endpoint defines pagination; no provider cursor is invented. Extra
  pagination/branch fields on folder responses fail closed. Root scans restart by explicit cycle.
- [PAT authentication](https://developers.figma.com/docs/rest-api/personal-access-tokens/) and
  [scopes](https://developers.figma.com/docs/rest-api/scopes/): use `X-Figma-Token`, exactly
  `file_content:read`, plus `folders:read` only when projects are selected. Config stores only a
  `secret://` reference. Organization ownership and actual token grants require administrator
  attestation; this implementation does not introspect or claim provider organization verification.
- [Webhook security](https://developers.figma.com/docs/rest-api/webhooks-security/): compare the
  documented body passcode in constant time and check the configured webhook identity. There is no
  invented HMAC signature or assumed delivery identifier. Webhook provisioning remains external and
  does not add write scope to the read token.
- [Webhook events](https://developers.figma.com/docs/rest-api/webhooks-events/): accept `PING`,
  `FILE_UPDATE`, `FILE_DELETE`, and `FILE_VERSION_UPDATE` as wakeups only. File-update notification
  can lag editing inactivity; delete notifications do not cover every file inside deleted folders.
  A wakeup never grants new file authority or emits a tombstone. Project hooks trigger selected-root
  reconciliation; their payload file keys never directly select a file for acquisition.
- [Rate limits](https://developers.figma.com/docs/rest-api/rate-limits/): 429 and transient server
  failures request external retry with the checkpoint unchanged. There are no internal retry loops,
  redirect following, arbitrary URLs or mutation methods. Every attempt consumes the client's
  bounded request allowance.

Scopes do not grant access beyond provider permissions. The configured organization must be the
operator's own organization, as required by the official folder contract. This is an attested
boundary pending live tenant verification, not proof of organization membership from document JSON.

## Core flow and proof

1. Create one disabled authority generation with tenant, organization attestation, credential
   reference, exact scope, selected roots and compartment requirements. No secret is loaded for a
   disabled ordinary client.
2. Explicit onboarding reads one selected file or project into exact V3 object custody and confirmed
   broker handoff. The canary remains disabled until an operator explicitly activates the matching
   authority. The correction test first rejects an unselected file with actionable selection advice,
   then creates a corrected generation, performs a real mocked HTTP canary and activates it.
3. Reconcile selected projects, seal inventories, then hydrate the deduplicated union of configured
   files and direct discovered files. A discovered file requires same-cycle selected-project raw
   bytes plus a matching confirmed custody receipt before HTTP acquisition. Bound requests, raw bytes,
   document nodes and aggregate discovered file identities. Oversize/incomplete reads fail closed.
4. Store exact response bytes through existing V3 custody, then use the existing shared durable
   capture helper for per-resource checkpoint completion. A cycle identifies immutable custody;
   another revision must use a new cycle. A changed response cannot overwrite a pending capture.
   Recover pending handoffs from their already-custodied exact bytes rather than replacing them with
   a fresh response. This core exposes the shared durable seam; it does not implement a new scheduler.
5. Replay provider-free raw bytes into deterministic controls. A separate-process test with two hash
   seeds and no credential environment proves stable authority digests and control bytes even with
   multiple compartments. Duplicate raw delivery does not create duplicate object/broker writes.
6. Verified webhook bytes enter restricted raw custody before returning a wakeup. They include the
   provider's passcode, so raw storage requires secret-level access/retention controls. Neither
   controls nor broker metadata include that passcode. Periodic full selected-root scans repair missed
   notifications. 401/403/404 and inventory absence never prove deletion or revocation.

The focused source suite proves native URLs/headers, direct-child discovery, duplicate identities,
restart replay, changed revisions in new cycles, malformed/duplicate/nonfinite JSON, byte/item/request
bounds, HTTP denial/expiry, rate-limit and transport failures, onboarding correction, webhook
passcodes and IDs, exact custody, and no checkpoint advance on broker failure. The checkpoint proof
uses the actual shared custody/capture function with a mocked state repository; it is not deployed
PostgreSQL crash-recovery qualification.

Executed from this worktree, using the repository's existing `.venv/bin` tools:

```text
python -m pytest tests/connectors/test_figma_native.py
30 passed
ruff check src/fyralis/connectors/figma tests/connectors/test_figma_native.py
All checks passed
mypy --strict --follow-imports=silent src/fyralis/connectors/figma tests/connectors/test_figma_native.py
Success: no issues found in 3 source files
git diff --check
clean
```

## Lifecycle and integration owner handoff

Added native core, native tests and this report; modified the source package exports. Removed the four
MCP-only source modules and their active source test after native proof passed. Historical Figma
fixtures, plans, reports and migrations remain intact. There is no fallback, dual writer or temporary
source-local compatibility contract. No schemas, migrations, deployment configuration, lockfile,
shared composition, canonical writer, frontend or model changes were made.

Remaining shared consumers are intentionally assigned to the integration owner:

- `tests/connectors/test_native_and_mcp_source_integration.py` imports removed MCP constants; retire
  that superseded cross-source assertion after merging source changes. It is intentionally not a
  source-local passing claim.
- `src/fyralis/connectors/mcp/runtime.py`, `mcp/source_policies.py` and their cross-source tests retain
  shared Figma entries pending global MCP cleanup. Remove them after all source merges and the global
  producer/consumer scan.
- `runtime/kafka.py` currently admits only the Figma raw stream. The typed control output is a proposed
  native seam; integration must explicitly wire/declare it before any durable normalizer worker is
  enabled. This source-local core does not publish those controls itself.
- Connect native onboarding, selected-resource scheduling, webhook HTTP ingress and normalizer replay
  in shared composition only after reviewing those seams. Recheck persisted authority at execution
  time; no source API response becomes a visibility grant.

The integration owner owns shared learning records and TODO updates; this source commit deliberately
does not edit them. The material scope choice is direct-child folder coverage using the current v2
API, with typed controls pending canonical review. Open work is not source compatibility cleanup:
canonical/access semantics, project nesting/branches/history/comments/assets if separately required,
plan-token/OAuth support if required, real tenant authority and provider-schema qualification, secret
storage for passcode-bearing webhook custody, and deployed PostgreSQL/broker/object-store recovery.
Provider-free core proof passes; live, deployed and production qualification remain open. No complete
workspace, complete historical, guaranteed near-live, deletion, revocation or production claim is made.
