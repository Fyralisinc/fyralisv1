# Provider-free all-source end-to-end qualification plan — 2026-11-06

## Objective and proof boundary

Qualify every current native Fyralis v1 source from a strict provider-shaped mock through raw
custody, Kafka normalization and its sole canonical retrieval-ready projection. This establishes
provider-free end-to-end correctness only. It does not replace live-provider, deployed-cloud,
model-quality or production-operation gates.

The smallest executable core is one source record crossing:

`native client -> raw object -> raw Kafka -> normalized/control/DLQ Kafka -> current canonical
writer -> PostgreSQL retrieval-ready state`.

Only after that core passes for one semantic record, one control and one malformed record may its
source load and lifecycle cases run. Think and model calls remain disabled.

## Lifecycle accounting

- Add: normalized/control/DLQ topic rows for Fireflies, Gmail, Google Calendar, Telegram, Discord
  and Signal; the missing source-local raw normalizers/adapters/capability rows; one parameterized
  provider-free qualification harness; versioned content-free receipts.
- Modify: the local topic manifest, the closed application capability composition, affected strict
  provider mocks and focused source tests.
- Supersede: raw-only shared-runtime treatment for the six named sources and the Jira-only shape of
  the backbone qualification harness.
- Retire/delete: no historical migration, receipt, fixture, native source client, source-specific
  document projection or canonical row. Remove a temporary source-local bridge only when its final
  canonical capability consumes the same contract and the source gate passes.
- Preserve deliberately: native acquisition ownership; existing Notion/Drive aggregate writers;
  GitHub code indexing/retrieval; model-side Search MCP; historical reports/migrations; all current
  access, authority, lineage and command assertions.
- No change: model/Think behavior, live credentials, provider activation, production Helm gates,
  entity/actor resolution and externally visible retrieval APIs.
- Deferred: real-provider gates; OS/container-kill and cloud-object-store proof; concurrent
  performance qualification after every individual source core passes.

There is no dual writer, fallback, feature flag or indefinite compatibility path. Each normalized
record has one canonical owner: the existing Evidence coordinator or its existing document/
aggregate projection. Source-local adapters may translate into that owner but may not persist a
second representation independently.

## Execution order

1. Repair the pullable local S3-compatible dependency and prove clean-host startup, bucket
   versioning and production-adapter custody.
2. Add strict source-local normalized contracts for Fireflies, Gmail and Google Calendar, reusing
   their existing dossier adapters and document projections.
3. Add Telegram lifecycle normalization without weakening TDLib new/edit/delete authority; wire
   Discord's existing Evidence candidate builder; define only the smallest evidenced Signal
   message/conversation contract.
4. Integrate the six rows into the closed topic and capability manifests and prove semantic,
   control, malformed, replay, authority and access cases.
5. Extend strict AWS, Figma and Miro mocks only for endpoints already required by their native
   clients, then run their existing bounded canonical rows at scale.
6. Generalize the provider-free backbone harness across all seventeen sources. First run each
   source independently, then run mixed backfill/incremental traffic with exact counts, duplicates,
   checkpoint restart and bounded resource telemetry.
7. Preserve versioned receipts, update current-position/learning/TODO records and delete all
   disposable infrastructure after proof.

## Acceptance gate

For each source, the receipt must name its exact corpus and prove multi-page acquisition,
credential-free replay, current authority/access, duplicate idempotency, semantic canonical output,
control completion, malformed-input DLQ and both raw-publication and canonical-commit restart
boundaries. Where a provider exposes updates/deletes/revocations, the receipt must prove them.

The overall provider-free gate passes only when every individual receipt passes and one concurrent
mixed-source run reaches the same exact canonical counts after restart. Any missing source row keeps
the overall claim open; partial success is recorded rather than inferred.
