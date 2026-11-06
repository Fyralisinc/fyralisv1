# Fyralis V1 Google Drive MCP ingestion plan

## 2026-11-06 — Retired source acquisition experiment

This document below is historical design evidence. Native Drive/Docs/Sheets APIs are the sole
active acquisition architecture under `fyralis-v1-native-ingestion-restoration-plan.md`. The MCP
live comparison and activation gates below are superseded and must not be executed.

Lifecycle inventory before implementation:

- Added: no runtime, schema, migration, configuration, credential, topic or compatibility flag.
- Modified: Drive package exports and this plan's current status.
- Superseded and deleted: source-local MCP adoption, ingestion, types, qualification runner,
  synthetic MCP-only fixtures and tests; Google-only qualification helpers and runner tests retire
  with Gmail and Calendar. The source MCP runbook is marked retired.
- Preserved: native selected-root inventory and change fences; exact metadata, permission,
  content and revision custody; Docs first-section-break zero-range fix; Sheets/range and PDF
  behavior; deterministic native normalization; user-OAuth runner/provider-off replay; and the
  shared Workspace DWD authority with explicit subject/scope fencing. Existing canonical writers,
  access/persistence contracts, schemas, migrations, failed-run bundles and receipts are unchanged.
- SHARED-SEAM: integration owner removes the cross-source Google/Slack/Notion adoption test,
  updates shared playbook/registries and reconciles learning records. Preserve the combined
  historical adoption proof JSON; no source-MCP fallback is retained.

The native replacement gate covers provider-free inventory/content/permissions/revisions,
Docs/Sheets/PDF parsing, replay and DWD composition. Live administrator grant, real DWD Docs/Sheets
hydration and production qualification remain external. Native qualification details remain in
`../runbooks/google-drive-live-qualification-v1.md`.
Executed provider-free proof and integration seams are recorded in
`../reports/google-workspace-native-restoration-20261106.md`.

- **Date:** 2026-11-04
- **Status:** Provider-free selected-resource core implemented; live qualification and activation
  remain unapproved.
- **Boundary:** Add official Google Workspace MCP as a bounded read and onboarding transport while
  preserving native Google Drive acquisition as the source of inventory, lifecycle and canonical
  document truth.

## 1. Decision

Google exposes separate official MCP services for People, Drive, Docs and Sheets. Fyralis therefore
binds all four service authorities to one existing Google Drive installation generation rather than
pretending that one server has company-wide Drive semantics.

The MCP path may:

1. verify the authenticated Google principal through People;
2. read exact preselected file metadata and permissions;
3. snapshot exact selected Docs, Sheets ranges and ordinary Drive files; and
4. custody every exact MCP exchange before interpreting its result.

It may not search for or choose resources, claim a complete inventory, infer deletion or revocation
from absence, write provider data or publish canonical Evidence. Native Drive change feeds,
selected-root inventories, exports, revision fences, permission reconciliation and mixed-content
parsing remain authoritative.

```text
existing typed Drive installation generation
             |
             +-- People MCP: verify expected principal
             +-- Drive MCP: exact metadata/permissions/file read
             +-- Docs MCP: exact selected Doc read
             `-- Sheets MCP: exact selected Sheet metadata + approved ranges
                           |
                    exact V3 custody
                           |
               strict source-local snapshot

native Drive APIs (unchanged) -> complete inventories/change feeds -> existing canonical path
```

Google's MCP search/content formats are Developer Preview and may be incomplete or change. Search
is therefore excluded from this executable core: selected resources must already be present in
trusted native authority. MCP content is not fed into the existing native normalizer, and a Gemini
transcript is treated as an ordinary selected Drive document unless its source bytes prove stronger
provenance.

## 2. Authority and contract

`GoogleDriveMcpInstallationAuthorityV1` owns:

- the existing credential-free `GoogleDriveInstallationAuthorityV1`;
- expected principal email;
- exact official People, Drive, Docs and Sheets endpoints;
- the exact read-only tool set and selected-tool schema digest for each endpoint;
- selected resources, their trusted root, expected parent, exact MIME kind and explicit Sheet ranges;
- a bounded request ceiling.

Every service authority must match the source tenant, source instance, installation ID, generation
and enabled state. A selected file must belong to a root already present in native Drive authority.
Returned metadata must match the selected file, parent and exact approved MIME kind. An ordinary
Drive file cannot use a Google-native MIME kind, including a folder. Arguments never
come from returned content or a model.

Selected read tools are:

| Service | Tools | Purpose |
| --- | --- | --- |
| People | `get_user_profile` | Verify the authenticated principal before Drive reads |
| Drive | `get_file_metadata`, `get_file_permissions`, `read_file_content` | Exact selected-resource snapshots |
| Docs | `read_doc` | Read one preselected Google Doc |
| Sheets | `get_spreadsheet`, `get_values` | Read metadata and only explicitly authorized ranges |

Any extra write tool in the authority, selected-schema drift, generation mismatch, principal drift,
returned identity drift or out-of-scope parent fails closed.

## 3. Execution and custody

One single-use cycle discovers and verifies all four selected tool profiles, verifies the principal
and snapshots selected resources in stable file-ID order. Every tool response is placed through the
shared V3 raw-object and broker custody path before shape or scope validation. Capture identity
includes installation authority, resource, tool, exact arguments and observation time; exact replay
is idempotent and changed bytes under the same identity conflict.

The result manifest records catalog/profile digests, exchange digests and selected file IDs.
`inventory_complete` is permanently false because this MCP path never enumerates selected roots.

## 4. Lifecycle accounting

### Added

- source-local MCP authority, limits, snapshot and cycle contracts;
- source-local deterministic MCP acquisition;
- sanitized fixtures and provider-free tests;
- this source plan and implementation records.

### Modified

- Google Drive package exports;
- the MCP migration plan and learning records.

### Preserved deliberately

- shared MCP transport and V3 custody contracts;
- native Drive acquisition, permissions, parsing, normalization and canonical projection;
- migrations, persistence, retrieval, Think, CLI, Helm and deployment composition.

### Superseded or retired

Nothing. This is additive qualification, not a cutover. There is no compatibility flag or dual
canonical writer to clean up.

### Deferred cleanup gate

`TODO-20261104-128` owns live schema, OAuth, principal, permission, lifecycle, restart/load and
native-parity evidence. Native capability removal requires a later capability-specific decision.

## 5. Provider-free gate

The local gate requires tests for:

- disabled, tenant, source, installation-generation and principal fencing;
- exact endpoints, read-only allowlists and selected-schema drift;
- exact trusted-resource selection, MIME drift and request ceilings;
- custody before malformed, conflicting or out-of-scope result rejection;
- exact replay and same-capture/different-byte conflict;
- structured-result requirements, byte ceilings and redacted provider failures;
- 401, 403, 429 and timeout behavior;
- explicit false inventory-completeness and no write capability.

Passing this gate proves only the provider-free source-local contract. It does not prove that the
current Developer Preview schemas match fixtures or authorize a live company read.

## 6. Live gate

Before any activation, an authorized company installation must prove:

1. current official endpoint and tool schemas for all enabled services;
2. OAuth/client registration and the expected principal;
3. exact selected-root/resource visibility and least privilege;
4. representative Docs, Sheets, PDFs and ordinary files against native capture;
5. pagination, rate limits, large payloads, restart/replay and permission narrowing;
6. move, deletion and access-change behavior without treating read failure as lifecycle fact; and
7. explicit capability ownership: MCP, native or unsupported.

Until then, deployment remains disabled and native Google Drive is authoritative.
