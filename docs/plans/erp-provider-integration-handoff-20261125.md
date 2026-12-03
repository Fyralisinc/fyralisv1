# ERP provider-integration handoff draft — 2026-11-25

**Status: BLOCKED pending reviewed passage of all ERP-C01–20 on the final matched candidate.**
This is a Phase5 preparation document, not a selected-provider implementation plan, authorization
to authenticate/connect to an ERP, or a qualification claim. No real provider, tenant, endpoint,
credential, client implementation, model call, paid call or rollout is selected or approved here.
The [proof map](../reports/erp-ingestion-core-proof-map-20261125.md) records executed boundaries and
remaining gaps. A failed or incomplete mandatory core row keeps this handoff blocked.

## Proved extension seam and its limits

The current fabricated path composes existing native owners:

```text
approved installation/resource -> lease and fresh authority -> bounded provider read
 -> exact RawCaptureCommandV3 bytes -> S3 custody + confirmed raw Kafka publication
 -> durable capture receipt -> cursor CAS
 -> existing raw-normalizer worker -> normalized/control/DLQ receipt -> raw offset
 -> existing EvidenceCoordinator/IngestionCoordinator -> durable delivery -> normalized offset
 -> existing current-authority/lifecycle checks before ordinary read/claim/ACK
```

`connectors/runtime/acquisition.py::PostgresAcquisitionState` remains the lease, prepared-attempt,
custody-receipt and cursor owner; `capture_raw_page_v3`, `deliver_raw_message_v1` and
`redrive_raw_message_v1` remain the custody, normalization and redrive owners. Canonical state is
written by the existing Evidence/authorization owners, never by acquisition or a provider normalizer.
Cloud and edge join at exact central custody, with credential-free immutable-byte normalization.

The concrete `ErpCloudExecutorV1`, assignment/configuration literals, strict fabricated pages,
normalizer, trusted authority type and claim namespace are **synthetic-specific**, not a finished
generic provider adapter API. `erp_synthetic_ingestion_capability.py` demonstrates explicit raw and
Evidence registrations, separate `authority_connect`, a current-authority loader and observer
using the existing canonical writers. A real provider must receive its own honest approved source
identity, mapping and authority semantics. It must not alias itself to `erp_synthetic`, broaden its
trusted authority class silently, reuse fixture credentials, or inherit synthetic-only correction
rights. The reviewed three-attempt budget/reset methods and forward057/058 synthetic authority
branch do not automatically authorize equivalent behavior for another provider.

## Minimum separately approved provider contract

The next plan must name one provider/version and approved test installation, exact resources,
execution profile and retained workload. Decide the following from that provider's documented and
observed behavior before implementation; this draft chooses none of them.

| Boundary | Required provider-specific decision and smallest acceptance proof |
|---|---|
| Authentication/current approval | Credential reference and minimum read scopes; resolution/refresh/expiry/revocation owner; current installation generation/digest/resource selection. Prove denied/stale/expired work performs no credential resolution or provider I/O, explicit corrected approval completes, and secret bytes never enter raw metadata/logs/metrics. No write-back scope. |
| Discovery and identity | Read-only company/resource discovery, stable provider IDs, approved resource selection and configuration/authority digest. Prove foreign company/resource denial and the intended own-resource positive; discovery cannot expand scope without explicit approval. |
| Bounded paging | Exact request/response/cursor semantics, stable capture/revision identity, maximum page/records/bytes/timeout, live/backfill isolation and completion condition. Define incremental updates, deletions/cancellations and access changes from real semantics. Prove cursor-last crash recovery, identical retry convergence, changed-byte conflict, expiry fences and bounded provider read counts. |
| Failure/correction | Map actual rate, credential, malformed, timeout and terminal outcomes to approved finite native retry/action-required behavior. Specify durable restart bounds and explicit operator correction; prove corrected native completion as well as containment. Existing synthetic3-attempt/1–2–4s policy is evidence, not approval of provider limits or allowances. |
| Raw custody | Exact provider bytes, immutable digest/length/object receipt and `RawCaptureCommandV3` identity, confirmed publication then cursor CAS. Prove actual approved encrypted object/broker path, no overwrite on conflict and no provider reread after durable byte custody. |
| Normalization | Strict resource-tag decoding and exact field/time/revision/access/lifecycle mapping into existing supported `NormalizedEnvelopeV1` variants/control/DLQ. No universal ERP table/model or speculative projector. Retain all raw coordinates and producer versions; prove fresh-process credential-free byte equality, malformed DLQ, sole-owner authorized redrive and complete durable receipt coverage. |
| Authority/canonical release | Approved provider-specific trusted authority, namespace/relationship and scope/lifecycle mapping. Reuse `AuthorizationCoordinator` and existing canonical entry/adapter seams. Prove ordinary reads, generic/exact claims and ACK deny after native authority withdrawal before Python reevaluation, with unaffected positive and explicit correction. Do not invent grounding readiness; name any existing supported grounding policy and its separate evidence. |
| Private edge, if selected | Approved local secret placement, provider endpoint/CA and outbound gateway trust; no central database/S3/Kafka credentials or dependencies in edge. Prove actual provider network isolation, TLS/mTLS rejection, encrypted bounded fsync spool, stop-before-read, lost-ACK replay, same-artifact process recovery and current assignment fencing. |
| Operability | Compose finite counters/actual native age/rate and broker lag observations, encrypted spool age, exact capture→output→durable trace and independent expected-vs-observed reconciliation. Keep business payload/credentials out of ordinary receipts and labels; test a deliberate mismatch and actionable correction. |

The provider-free test contract must use fabricated provider-shaped responses with independent
expected counts, lengths, digests and semantic outcomes, including malformed and mutation cases.
Define expected results before adapting the normalizer. Keep actual native PostgreSQL/S3/Kafka
integration, component adapters, process recovery, live-provider and production evidence separate.
The new plan must identify exact existing/new test nodes and the smallest affected target; no
unrelated suites, paid calls, budget changes or human-paused run resumption follow from this draft.

## Roles and credential boundaries

- Acquisition remains under the existing source-runtime responsibility: approved resource/lease,
  provider credential reference, bounded read and central raw custody. It has no canonical write or
  Think authority. Credential values are resolved only after fresh native authorization.
- Raw normalization reads immutable objects and publishes exact outcomes; it needs no provider
  credential, provider network or canonical write access.
- Evidence coordination uses the existing evidence-coordinator connection. Current authority and
  descriptor observation require a separate explicit authority connection, following
  `source_evidence_runtime_environment.py` and the scoped role witness. No admin fixture connection
  may be represented as deployment least-privilege proof.
- The existing identity/authority owner writes scope/lifecycle heads; current-authority SQL remains
  INVOKER. Any necessary provider metadata read grant must be enumerated and tested for only the
  affected principals. No SECURITY DEFINER bypass or new alternate writer is implied.
- An edge receives only its local approved provider secret/trust and outbound gateway identity.
  Central raw store, broker, database and server private credentials remain central. Secret
  rotation, revocation, installation replacement and local-stop/upload-only behavior need explicit
  provider-plan semantics and positive/negative native witnesses.

## Runtime promotion gap

Current production role dispatch is `local_role_entrypoint.py` →
`source_poll_runtime_environment.py`, `source_raw_normalizer_runtime_environment.py` and
`source_evidence_runtime_environment.py`. Those roots have not been switched to synthetic ERP.
Qualification tests explicitly register the synthetic capabilities with the same native workers;
that proves reuse and does not establish a production ERP composition or deployment.

After the core review and provider-plan approval, any promotion must separately name actual
approved onboarding/activation wiring, source/topic/contract registration, poll/normalizer/canonical
composition, authority reload/read/claim/ACK consumers, role grants, secret/trust/network config,
artifact/version pins, operator correction and rollback/cleanup owner. Prove only the affected
actual deployment boundaries. The inherited full release-admission WhatsApp repair-table inventory
debt remains open; scoped ERP role proof does not bypass it or qualify target deployment.

## Required next approval and lifecycle

The core reviewer must first accept the final matched `qualify-erp-core` receipt and all mandatory
rows, with failed baselines and limits preserved. Then request explicit approval of a **separate
provider-specific implementation plan** that names:

1. selected provider/version and approved installation, resources, scopes and execution profile;
2. bounded retained workload, numeric limits, native extension changes and full producer/consumer
   inventory, including role/policy/schema implications where actually required;
3. fabricated component/native contract tests, exact separate live-provider gates, authorized
   credentials/data/call budgets and privacy handling; and
4. production promotion/rollback criteria, temporary-path owner/removal gate and owned-resource
   retirement/receipt plan.

Approval of that concrete plan is required before provider auth/client implementation or live
qualification. A core pass alone does not grant it. No endpoint exploration or credential setup is
needed to review this draft.

This draft adds documentation only. It replaces no runtime, schema, service, source contract or
historical receipt, and introduces no feature flag or compatibility bridge. Existing synthetic
fixtures and qualification topology stay reproducibility evidence. Final core results may update
this draft's seam/limits; until reviewed all-row passage, its status remains BLOCKED.
