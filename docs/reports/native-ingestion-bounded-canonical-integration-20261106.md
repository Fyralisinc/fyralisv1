# Bounded native source canonical integration

- **Date:** 2026-11-06
- **Sources:** HiBob, Ashby, AWS, Figma and Miro
- **Qualification:** provider-free only

## Outcome

The five bounded native sources no longer stop at typed controls. Semantically admitted provider
records now produce strict `NormalizedEnvelopeV1` snapshots and enter the existing single canonical
Evidence coordinator. Inventory, empty, metadata-only and unsupported records remain typed controls;
they do not become Evidence.

The shared adapter reloads current trusted authority and rejects changed installation generation,
authority digest, tenant/source identity, access compartments, provider scope, primary reference or
command assertion. It adds only the existing source-primary claim attributes before the canonical
ledger independently recomputes the append command and candidate digest.

## Source boundaries

| Source | Canonical record | Current scope deliberately not claimed |
| --- | --- | --- |
| HiBob | selected current employee profile | complete workforce inventory, history, deletion or revocation |
| Ashby | jobs returned by the bounded jobs API | candidates, applications, interviews, offers or complete recruiting lifecycle |
| AWS | selected tagged EC2, RDS and Lambda resources | complete account inventory or deletion from list absence |
| Figma | configured/discovered text-bearing files | complete workspace inventory, arbitrary binary design interpretation or deletion completeness |
| Miro | selected board and supported item snapshots | complete team inventory, unsupported item families or deletion completeness |

## Runtime changes

- Activated normalized, control and DLQ topics for all five sources in the shared topic manifest.
- Added one bounded-source capability row that joins each source-local raw normalizer to the current
  authority loader, source descriptor and canonical coordinator.
- Allowed controls to complete durably before Evidence capability lookup. A source may therefore
  publish honest non-Evidence outcomes without enabling a second writer.
- Extended only the closed source-grounded primary-object vocabulary. No Evidence schema, database
  migration, model, Think, batching or retrieval behavior changed.

There is no feature flag, dual writer, compatibility reader or source-MCP fallback to remove later.

## Executed proof

- Parallel source lanes recorded 225 focused passes before integration. The final 243-case focused
  source/shared selection passed with seven explicit PostgreSQL skips.
- 11 shared adapter tests prove deterministic acceptance for all five sources and rejection of
  changed authority digest, forged access and out-of-scope AWS resources.
- Shared capability, control-without-Evidence-registration, Kafka topic and local deployment
  manifest tests pass.
- Changed-file Ruff, formatting and architecture checks pass. Strict mypy reports no changed-file
  error, but its transitive invocation still exits non-zero on 26 pre-existing errors; it is not
  represented as a passing full-tree type gate.

## Remaining gates

This closes the provider-free canonical/access review. It does **not** live-qualify a provider,
deploy Kafka/PostgreSQL/object storage, prove crash recovery in that deployment, deliver production
secrets or activate a customer installation. Those remain the explicit live and deployment gates in
the source matrix. Historical captures remain evidence and are not relabelled as current-build runs.
