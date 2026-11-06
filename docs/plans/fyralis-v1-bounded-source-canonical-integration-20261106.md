# Fyralis V1 bounded-source canonical integration

- **Status:** implementation authorized
- **Date:** 2026-11-06
- **Base:** `origin/codex/native-ingestion-integration-v1` at `48dacdef`

## Current requirement

Close the provider-free raw-to-canonical path for the five bounded native sources that currently
stop at typed controls: HiBob selected profiles, Ashby jobs, AWS selected tagged resources, Figma
configured files and Miro selected boards/items. Reuse the existing raw custody, broker,
`NormalizedEnvelopeV1`, Evidence coordinator and source onboarding boundaries. Do not broaden any
source's completeness or deletion claim.

## Lifecycle accounting

### Add

- source-native deterministic Evidence snapshot outputs for semantically admitted records;
- trusted bounded-resource authority/access verification and canonical adaptation;
- shared capability rows that consume the five sources' existing disabled configurations;
- normalized/control/DLQ topic admission and focused raw-to-canonical proofs.

### Modify

- the closed primary-object claim vocabulary with exact provider identities;
- raw-normalizer and Evidence composition so controls can complete without an Evidence capability
  lookup, while canonical records still require one;
- the local topic manifest, architecture snapshots and current qualification records.

### Supersede

- the five sources' provider-free classification as control-only/non-canonical.

### Retire or delete

- no historical migration, receipt or raw object;
- no source acquisition implementation;
- no model-side Search MCP or approved-operation MCP transport.

### Preserve deliberately

- existing source controls for inventories, empty pages and unsupported/non-semantic records;
- exact provider response custody, checkpoint order, rate bounds and fail-closed absence semantics;
- source-local disabled -> canary -> explicit activation;
- all current Evidence, Think, batching, actor/entity and retrieval behavior.

### No change

- provider/live/deployment/production qualification status;
- provider credentials, production secret delivery or database migrations;
- broader HiBob history, Ashby recruiting surfaces, complete AWS inventory, Figma workspace
  completeness or Miro deletion claims.
- a second shared onboarding UI; the already proved source-local disabled -> canary -> activation
  path remains the operator boundary.

## Removal and cleanup gate

This change adds no feature flag, dual writer or compatibility reader. Existing controls remain a
permanent non-Evidence outcome for records that cannot truthfully become Evidence. The old
"non-canonical" status text is removed only after each source proves deterministic replay,
trusted-access rejection and one canonical-writer delivery. Live and deployment gates remain open
until executed against their named environments.
