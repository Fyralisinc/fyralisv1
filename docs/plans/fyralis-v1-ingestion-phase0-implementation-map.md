# Fyralis V1 ingestion production-readiness Phase 0 implementation map

- **Date:** 2026-09-02
- **Updated:** 2026-09-03
- **Status:** PR 0B/0C are local commits `4db5b5c`/`529c223`. Sarthak Sharma, requesting
  project/change owner, approved all nine section 12.1 recommendations and closed the Phase 0
  engineering-design gate on 2026-09-03. PR 1B now specifies the fail-closed role/deployment
  contract locally. PR 1C now specifies and locally tests migration-attempt fencing, an exact
  existing-schema process-role policy, and disposable backup/fresh-restore evidence. It does not
  complete Phase 1 or make any role runnable.
- **Authorization boundary:** the PR 1A-specific and subsequent security-remediation authorizations
  cover the local release-artifact foundation, validation, documentation, review, and separate local
  commits; neither grants production deployment, company data, credentials, Jira activation, Think
  activation, or remote mutation. Separate standing autonomy permits later local PR boundaries only
  after their named gates pass. PR 1A's local artifact-security gate passes and PR 1B's structural
  role/chart gate is implemented. PR 1C's local contract is implemented, but named external
  release/platform, database/security, runtime/operations, platform/security, and publication/OIDC
  gates remain pending. Every production runtime gate remains separate and unimplemented.
- **Target baseline:** `85b2c13b10c6a8e4a63c489f0f679232e8d24c80`
- **Donor baseline:** `04e1d466f9e378bf7c882840fcdc8d8b53651384`, read-only
- **Governing plan:**
  [`fyralis-v1-ingestion-production-readiness-plan.md`](fyralis-v1-ingestion-production-readiness-plan.md)

This map is for the ingestion-readiness Phase 0. It does not reopen the original V1 semantic-core
Phase 0. It records the approved contract, ownership, failure behavior, empty Phase 1 donor port
set, and ordered gates before any production runtime is added to V1.

PR 0B added the versioned wire/candidate contracts and architecture enforcement. PR 0C adds only
trusted command and pure adapter source, tests, sanitized fixtures, and the resulting public
contract snapshot. PR 1A adds only the release-artifact foundation, and PR 1B adds only the
fail-closed role and chart contracts described below. PR 1C adds only the local deployment/recovery
contracts described below. None adds a connector, provider access, production data, runtime intake,
or Think behavior. Every later PR retains its own boundary and gate.

## 1. Approved design boundary

The proposed path is:

```text
trusted connector installation
  -> provider acquisition and raw custody in fyralis.connectors
  -> versioned NormalizedEnvelopeV1 on normalized Kafka
  -> source-specific pure adapter in fyralis.ingestion
  -> trusted command derivation + EvidenceCandidate
  -> existing V1 EvidenceWriter / EvidenceLedger
  -> durable source-grounded claim resolution and readiness
  -> existing V1 assimilation/reconciliation Think-bearing path
```

The following architectural directions were first approved for PR 0B on 2026-09-02. Sarthak
Sharma, requesting project/change owner, approved all nine recommendations as the completed Phase 0
engineering design on 2026-09-03. That closure does not select a pilot or close any production,
security, deployment, data, Jira, or Think gate:

1. Wire-envelope serialization, stable `EvidenceCandidate` canonicalization, and command-ID
   derivation are three different canonical domains with different owners and inputs.
2. A source-grounded primary Object claim is a typed metadata relationship. It is not a literal
   mention and never receives a fabricated text span.
3. Evidence remains immutable after source deletion, movement, or access change. A current,
   fail-closed authorization/lifecycle overlay controls present visibility and Think eligibility.
4. `fyralis.ingestion` is a source-neutral adapter/coordinator layer. `fyralis.connectors` owns
   provider acquisition and normalization but cannot become canonical Evidence or Object authority.
5. Phase 1 release, deployment, role-isolation, migration, backup/restore, and rollback gates pass
   before any runtime Jira, Kafka, S3, custody, normalized consumer, or coordinator composition.
6. Only donor ingestion batching/episode flow is excluded. Existing V1 downstream Think batching
   remains unchanged. New production-ingestion routes enter it only after their trusted
   `source_ingestion_v1` readiness/access policy passes the shared claim API.
7. Jira is the proposed first connector, not an approved pilot. Company, scope, authentication,
   provider behavior, and access assumptions still require named owner approval.
8. `EVIDENCE_STORED_PENDING_GROUNDING` is the Phase 2 custody-complete handoff for a routed append.
   It permits normalized Kafka acknowledgement once Evidence, receipts, the unclaimable route, and
   recoverable readiness work are durable; it does not wait for grounding, access readiness, route
   claimability, or Think.
9. Phase 3 and Phase 4 remain fail-closed at
   `GROUNDING_COMPLETE_PENDING_AUTHORIZATION`. Only the Phase 5 authorization/security gate may
   produce `READY_FOR_THINK`; no Jira route is claimable earlier.

## 2. Lifecycle inventory

### Added through PR 0C

- PR 0B: the V1-owned normalized wire contract/codecs, immutable wire fixtures, contract tests, and
  scoped ingestion/connectors/donor-import architecture rules.
- PR 0C: the trusted append-command basis, canonical bytes, derivation and assertion verification;
  a non-durable exact-basis replay comparison shape; and the pure Jira-shaped snapshot adapter with
  typed rejections.
- PR 0C: trusted installation/project/access input contracts, an adapted-command contract,
  sanitized immutable adapter fixtures, and tests for authority, generation, descriptor, access,
  namespace, Unicode/timezone, collision, volatility, and content conflict behavior.

### Added by PR 1A

- One narrow installed CLI for version/release/migration inspection and migration execution.
- Packaged byte-identical migrations and release policy, an immutable migration hash lock, a
  deterministic wheel build, one non-root `linux/amd64` image build, strict release manifest, and
  pinned SBOM/scan/Cosign-policy tooling.
- Controlled wheel-only image context, donor/dependency/artifact guards, dedicated PostgreSQL 16 +
  vector migration proof, and deployment contract tests.

### Added by PR 1B

- A closed seven-role catalog, strict role settings, fail-closed run/liveness/readiness commands,
  and release-policy v3 command inventory. Assimilation and reconciliation are the existing
  Think-bearing roles; there is no standalone Think role.
- One strict Helm chart/schema with a migration Job, all workload/switch/scale defaults off, exact
  digest and release/role identity, deterministic external Secret references, distinct
  ServiceAccounts, hardened Pod shapes, exec probes, bounded resources/replicas, and default-deny
  NetworkPolicies.
- A pinned-Helm rendered-manifest validator bound to the current clean source, lock, manifest,
  wheel, SBOM, scan report, and image digest, plus donor/CRD/escape-hatch guards and immutable
  all-role fixtures. Dotted release names fail closed; truncated names retain a hash of the complete
  release/resource identity so co-located releases cannot converge on one external Secret name.

### Added by PR 1C

- A strict `fyralis-database-access-policy-v1` for the existing nine schemas, 72 relations/sequences,
  two Evidence functions, and six pre-created login-role classes; a validator, transactional
  administrator apply/inspect API, and disposable PostgreSQL privilege/escalation tests. The two
  future ingestion roles remain CONNECT-only. This is a proposed process-role matrix, not RLS or
  tenant-isolation proof.
- Attempt-specific migration Job/Pod/NetworkPolicy identity, exact installed migration digest and
  attempt assertions, a stable migration ServiceAccount, a 600-second deadline, no retry/TTL/hook,
  one in-cluster namespace/pod-label TCP/5432 egress shape, and exclusive private extraction of the
  three one-shot resources from an all-workloads-off render. DNS, external/managed databases, and
  actual CNI enforcement remain unproved.
- Local recovery primitives and tests for PostgreSQL 16 + pgvector 0.8.6 exported-snapshot custom
  backup, strict archive TOC, verified-fresh restore, exact migration/schema/logical-state
  comparison, canonical mode-0600 receipts, and unchanged PR 1B/current migration inventory.
- The proposed deployment/backup/restore/rollback runbook. The recovery module deliberately has no
  arbitrary production target entry point.

### Modified through PR 0C

- PR 0B exposes the bytes already used for stable candidate digesting without changing the digest
  definition, adds the architecture graph/rules, and publishes the wire schemas.
- PR 0C extends only ingestion exports/types and the public contract snapshot, plus the governing
  plan, map, ADR, journey, architecture, and repository summaries. It changes no Evidence field,
  digest, ledger, route, or downstream consumer.

### Modified by PR 1A

- Release version/build metadata, `uv.lock`, lazy application exports, the existing migration
  script as a compatibility wrapper, repository commands, and governing/stable documentation.
- The separately authorized security remediation changes only release policy v2's pinned Python
  builder/runtime bases, build interpreter path, exact runtime inspection validation, and the
  disposable migration-database readiness probe, plus a bounded retry only when Grype emits no
  report. A produced report is never retried. The manifest v1 schema and field set remain unchanged.
- No SQL migration byte, ingestion contract, Evidence digest, route, runtime composition, or Think
  behavior changes.

### Modified by PR 1B

- The application CLI and release inspection expose only the exact role catalog/commands; the
  release candidate executes every role command and proves disabled readiness/run behavior.
- Repository commands and documentation now expose the manifest-bound deployment check. PyYAML is
  development-only validation tooling; the runtime dependency set is unchanged.
- No existing worker, semantic runner, fixed-count batching path, provider, persistence contract,
  migration, or production configuration is composed or changed.

### Modified by PR 1C

- Migration application now takes its advisory lock before ledger DDL and rejects unknown, changed,
  duplicate, or per-component non-prefix applied history before executing SQL. Invocation requires
  the exact installed migration-set digest and a 32-lowercase-hex attempt ID.
- The ordinary release render now excludes every migration resource; the one-shot attempt render is
  validated and written separately. Release manifest v1 remains unchanged for N-1 compatibility.
  Runtime inspection v2 validates and reports migration, release-policy, and database-access-policy
  digests; the exact wheel/source-tree digests transitively bind the new policy bytes.
- Release build proof supplies the new migration assertions. No runtime dependency, SQL migration,
  core package edge, ingestion/Evidence/Object/workflow contract, or Think behavior changes.

### Reserved for later gates

- Typed source-claim decisions and resolution, durable delivery/readiness outcomes including
  `EVIDENCE_STORED_PENDING_GROUNDING`, current authorization/lifecycle overlays, and route fences.
- A clean exact PR 1C candidate and external signature; controlled database-policy invocation;
  actual target-cluster admission/CNI/IAM/DNS/topology; whole-release N/N-1 disabled-workload
  upgrade/rollback; production backup custody/PITR/RPO/RTO; named operational approvals; and every
  Phase 2 provider, transport, custody, coordinator, or persistence path.
- Runnable acquisition/normalization/coordinator roles belong to their Phase 2 owners. Runnable
  assimilation/reconciliation production composition remains gated by Phase 5 authorization and
  explicit Think enablement. Until then, PR 1B readiness and run commands fail closed.
- Canonical claim exposure, trusted admission, and Object/readiness/access/Think integration.

### Superseded through PR 1C

PR 1A supersedes the duplicate static version declaration, checkout-only migration loading, and the
open-ended `>=3.12` interpreter metadata/lock resolution with one
`src/fyralis/__init__.py` version source, the same migration bytes readable from the installed wheel,
and the approved Python 3.12-only release target. Its remediation supersedes only the blocked
Trixie base pin and unqualified single-base local release-policy v1 with release-policy v2 and exact
Azure Linux Python 3.12.14 builder/distroless-runtime bases. No signed/published artifact or
supported N-1 policy consumer uses v1. The failed Trixie, Alpine, and interim general-purpose-base
evidence remains recorded. The eventual production path will supersede the conceptual
`connector -> EvidenceCandidate` shortcut, but existing synthetic/document paths and route
semantics are unchanged. The remediation also supersedes server/socket-only `pg_isready` migration
probing with a loopback-TCP query against the named database, and replaces the shell-based
final-stage smoke block with post-build container command and runtime-inspection checks. It also
supersedes a single-attempt scanner database fetch with at most two no-report-only retries; report
validation and vulnerability policy are unchanged.

PR 1B supersedes the proposed nominal standalone Think deployment with the approved mapping of the
existing assimilation and reconciliation workers as the only Think-bearing roles. It also
supersedes release-policy v2's four-command inventory with v3's exact inspection/migration/role
surface. No supported published N-1 deployment consumes v2; manifest v1 remains unchanged.

PR 1C supersedes the stable-name completed migration Job as a rerun mechanism: each execution now
has a new attempt-specific Job/Pod/NetworkPolicy while retaining one stable ServiceAccount. It also
supersedes unchecked migration-ledger replay and runtime inspection v1 with strict ledger validation
and inspection v2. Manifest v1, release-policy v3, every historical migration byte, and exact PR 1B
artifact readability remain preserved.

### Deliberately preserved

- `EvidenceCandidate`, Evidence identity, the Evidence ledger, revision classification, and
  append-receipt behavior remain V1 authority.
- Existing synthetic connector proof and the separate document normalization/entitlement path are
  not production compatibility paths and remain unchanged.
- Existing routes retain their current route policy. This is deliberate permanent scope separation,
  not a temporary compatibility path; a Jira envelope/adapter cannot choose or omit its trusted
  `source_ingestion_v1` policy.
- Existing literal `EvidenceObjectBinding` history remains span-based.
- Existing V1 fixed-count assimilation/Think batching and semantic/workflow recovery paths remain
  unchanged.
- All 46 SQL migration files remain byte-identical. PR 1C changes their invocation/ledger
  verification, adds a separate local deployment-recovery contract, and proves the current PR
  1B-to-PR 1C relation as `exact_no_schema_delta`.
- Existing migrations, receipts, proof artifacts, and failed-run evidence remain append-only.
- The donor repository remains read-only and is never imported, packaged, mounted, called, or used
  as a Phase 1 file/dependency source.

### Retired or deleted through PR 1C

PR 1A-R retires final-image shell, OS-package-manager, and installed packaging-tool/executable
availability by replacing the general-purpose base with the vendor's distroless package set; it does
not delete packages from that selected final base. The final runtime copies in only the locked
application environment from the discarded builder stage. No repository source, SQL migration,
Python/application dependency, Fyralis command or application behavior, compatibility path, or
historical artifact is deleted.
All 46 SQL migrations and the current `scripts/migrate.py` interface are preserved, and no temporary
feature flag or cleanup obligation is introduced.
PR 1B deletes no source, migration, artifact, or historical record and retires no current runtime
path. Its deliberately temporary fail-closed role skeleton has named cleanup gates in
`TODO-20260903-071`.
PR 1C deletes no source, migration, artifact, receipt, or historical record and retires no runtime
path. It adds one deliberate permanent historical/N-1 evidence-readability path: manifest v1 remains
current, and the local recovery contract accepts a PR 1B wheel without the newly packaged access
policy as the exact N-1 case. This is not a dual runtime path and has no cleanup gate because
preserved release evidence must remain readable.

## 3. Package map

PR 0A contains the three governing documentation files. PR 0B contains the wire/candidate contract
paths, PR 0C contains only the command/pure-adapter paths, PR 1A contains only the local
release-artifact foundation, PR 1B contains only the structural role/deployment paths, and PR 1C
contains only the local upgrade/recovery paths and supporting checks/documentation shown below.
Every new migration, provider, or runnable ingestion path remains reserved for a later boundary.

```text
docs/
  plans/
    fyralis-v1-ingestion-production-readiness-plan.md     # V1-local governing plan
    fyralis-v1-ingestion-phase0-implementation-map.md    # this map
  learnings/
    decisions.md                                         # DEC-245 through DEC-250, DEC-253/254

# Phase 0 contract and pure-adapter proof
src/fyralis/
  ingestion/
    __init__.py                 # explicit public contracts
    types.py                    # envelope payloads, primary claim, adapted result
    wire.py                     # version dispatch, canonical wire bytes/digest
    commands.py                 # trusted command bases, derivation, assertion verification
    api.py                      # adapter protocol and typed rejection outcomes
    jira.py                     # pure Jira snapshot -> adapted Evidence command
  evidence/
    payload.py                  # expose existing canonical candidate bytes; preserve digest
    __init__.py                 # public export only

tests/
  ingestion/
    fixtures/jira/normalized_envelope_v1/
    fixtures/jira/adapter_v1/
    test_wire_v1.py
    test_command_id.py
    test_jira_adapter.py
  evidence/
    test_payload_and_normalization.py
  architecture/
    test_boundaries.py
    fixtures/forbidden_donor_imports/

architecture/
  dependencies.json
  public_api_snapshot.json
scripts/
  check_architecture.py

# PR 1A release-artifact foundation, before production intake
src/fyralis/app/
  cli.py                        # approved inspection/migration/role commands
  migrations.py                 # installed byte-identical bundle loader/runner
  release.py                    # strict policy, inspection, and pending-signature manifest
pyproject.toml                  # console commands and one locked artifact
src/fyralis/__init__.py         # one release-version source
Dockerfile
.dockerignore
deploy/release/{policy.json,migrations.sha256}
scripts/{build_release.py,check_release.py,migrate.py}
tests/deployment/

# PR 1B fail-closed role/deployment contract
src/fyralis/app/{commands.py,settings.py,worker.py}
src/fyralis/app/{cli.py,release.py}
deploy/helm/fyralis/{Chart.yaml,values.yaml,values.schema.json,validation.json,templates/}
deploy/release/policy.json
scripts/{check_deployment.py,check_release.py,build_release.py}
tests/app/test_roles.py
tests/deployment/{test_helm_contract.py,test_release_artifact_guards.py,test_release_build.py,test_release_contract.py,fixtures/helm/}
Makefile
pyproject.toml
uv.lock
README.md
architecture/README.md
docs/learnings/{decisions.md,journey.md,learnings.md,todo.md}
docs/plans/{fyralis-v1-ingestion-phase0-implementation-map.md,fyralis-v1-ingestion-production-readiness-plan.md}

# PR 1C local upgrade/recovery contract
src/fyralis/app/{migrations.py,database_access.py,release.py,cli.py}
deploy/release/database-access-v1.json
deploy/helm/fyralis/{values.yaml,values.schema.json,templates/migration-job.yaml,templates/networkpolicies.yaml}
scripts/{check_deployment.py,build_release.py,rehearse_deployment_recovery.py}
tests/deployment/{test_migration_lifecycle.py,test_database_access_contract.py,test_database_access_postgres.py}
tests/deployment/{test_upgrade_recovery_contract.py,test_upgrade_recovery_postgres.py}
tests/deployment/fixtures/helm/migration-attempt.values.json
docs/runbooks/deployment-backup-restore-rollback-v1.md

# PR 2A-local/provider-free acquisition; no deployed runtime or durable custody
src/fyralis/connectors/jira/{types.py,errors.py,client.py,poller.py,state.py}
tests/connectors/{test_jira_acquisition_contract.py,test_jira_acquisition_runtime.py}
tests/connectors/fixtures/jira/acquisition_v1/

# PR 2B-local/provider-free custody ordering; memory-backed proof only
src/fyralis/connectors/runtime/{types.py,custody.py,fakes.py}
tests/connectors/test_raw_custody.py

# Later Phase 2 runtime intake, only after its external/live gates
src/fyralis/
  connectors/
    runtime/
      authority.py
      checkpoints.py
    transports/
      kafka.py
      s3.py
    jira/
      normalizer.py
  ingestion/
    outcomes.py
    coordinator.py              # pending-grounding custody handoff + duplicate recovery
  evidence/
    api.py                       # trusted route-policy input; guarded claims require current READY
    postgres.py                  # scoped singular/recovery/batch fence before first Jira route
migrations/
  connector_runtime/
  ingestion/

# Phases 3-5 grounding/readiness and current authorization
src/fyralis/
  objects/{types.py,api.py,postgres.py}
  evidence/{types.py,api.py,postgres.py}
  retrieval/
  semantic_loop/
  workflows/
migrations/
  objects/
  evidence/
  ingestion/
```

The initial contract/adapter PRs add no HTTP, Kafka, S3, database, provider SDK, deployment, or
model dependency. Historical migrations remain in place. New migrations are forward-only and land
only with the executable persistence core that proves their need.

## 4. Three separate canonical domains

### 4.1 Normalized wire serialization

**Owner:** `fyralis.ingestion`

**Implemented target:** `src/fyralis/ingestion/wire.py`

```python
serialize_normalized_envelope_v1(envelope: NormalizedEnvelopeV1) -> bytes
normalized_wire_digest(payload: bytes) -> str
```

The serializer produces deterministic UTF-8 JSON with:

- sorted object keys;
- no insignificant whitespace;
- NFC-normalized strings;
- timezone-aware timestamps rendered in UTC at microsecond precision;
- schema-defined ordering for arrays whose order is semantic; and
- explicitly sorted entries for map-like collections.

The wire bytes include custody and processing data. A retry may legitimately change its raw object
key, raw digest, Kafka coordinates, delivery ID, normalization timestamp, or build version. The wire
digest therefore proves exact envelope custody and schema compatibility only. It must never be used
as an Evidence payload digest, Evidence ID, primary-claim identity, or append command ID.

`NormalizedEnvelopeV1` is proposed as a strict envelope with this common header:

```text
schema_version = 1
record_kind
authority_assertion:
  tenant_id
  source_instance_id
  connector_installation_id
  installation_generation
  source_type
raw_lineage:
  raw_object_key
  raw_content_digest_algorithm = sha256
  raw_content_digest
  raw_topic / partition / offset
  ingress_kind
  delivery_id (optional)
producer_versions:
  connector_version
  parser_version
  normalizer_version
command_domain
command_id_assertion
normalized_at
payload
```

The authority block and command ID are assertions made by the producer. They are useful for audit
and producer/consumer differential tests, but they do not select tenant, source, or command at the
consumer.

The `payload` is a strict discriminated union:

| `record_kind` | Payload | Candidate behavior |
| --- | --- | --- |
| `evidence_snapshot` | item/revision identity, content, source times/locators, access assertion, stable attributes, primary claim | eligible for the pure adapter |
| `access_transition` | installation/project/item scope, ordered authority version, access state and digest | no `EvidenceCandidate`; update the current authorization overlay |
| `item_lifecycle_transition` | item ID, delete/retract/move kind, ordered authority version, destination claim when applicable | no fabricated tombstone candidate |
| `project_lifecycle_transition` | project ID, remove/restore kind, ordered authority version | one scope transition, not per-item fan-out |

The Jira snapshot projection is exact `fields.description` content. It uses immutable Jira issue ID
as `source_item_key`, a provider-proven revision value/order, timezone-aware source timestamps, and
the typed project claim below. A polling snapshot is `upsert_snapshot`; first-versus-edit semantics
are decided by the V1 ledger, not guessed from discovery order.

V1 is the first contract version; there is no honest N-1 V1 envelope yet. The v1 schema, codecs,
positive fixtures, and rejection fixtures become immutable. Before v2 is emitted, the current
release must dual-read v2/v1 and retain a writer mode that emits the mutually supported v1 during
rolling deployment. Strict version models remain `extra=forbid`; compatibility does not mean
silently changing v1.

### 4.2 Stable EvidenceCandidate canonicalization

**Owner:** `fyralis.evidence`

**Existing authority:** `src/fyralis/evidence/payload.py`

The adapter constructs the existing strict `EvidenceCandidate`; trusted authority supplies its
tenant and source instance. The Evidence component remains the only owner of stable candidate
canonicalization and the ledger independently recomputes the digest at append.

PR 0B exposes, without changing its fields or behavior:

```python
canonical_evidence_candidate_bytes(candidate: EvidenceCandidate) -> bytes
stable_payload_digest(candidate: EvidenceCandidate) -> str
```

`stable_payload_digest` is SHA-256 of those canonical bytes. They contain every existing immutable
candidate field: source identity and revision, kind, content, source timestamps, author/source
locators, immutable arrival access, and sorted source-stable attributes. They exclude envelope
bytes, raw lineage, Kafka/delivery metadata, command identity, installation generation,
normalization time, and build telemetry.

The typed primary claim is persisted separately, but the adapter deterministically commits its
stable native fields into reserved candidate attributes:

```text
source_primary_claim_kind = source_grounded_primary_object
source_primary_relationship = issue_belongs_to_project
source_primary_object_kind = project
source_primary_reference_namespace = jira.project.id
source_primary_reference_value = <immutable project ID>
```

These attributes are an integrity commitment, not the resolution API. Resolution consumes the
typed claim. A changed project claim under the same source revision therefore changes the candidate
digest and becomes a conflict rather than an unnoticed metadata rewrite. PR 0C reserves the entire
`source_primary_*` namespace: after NFC normalization, any source-provided key with that prefix is
rejected before all five adapter-owned attributes are appended. Source attributes also cannot set
`native_signal_type`; only the separately trusted adapter policy can supply the existing governed
key or explicit omission. The approved initial runtime policy is omission; the keyed fixture is
only a contract-capability proof and cannot authorize emission.

### 4.3 Trusted command-ID derivation and verification

**Owner:** `fyralis.ingestion`

**Implemented by PR 0C:** `src/fyralis/ingestion/commands.py`

For an Evidence append:

```text
EvidenceAppendCommandBasisV1:
  domain = fyralis.evidence.append.v1
  tenant_id              # reloaded trusted authority
  source_instance_id     # reloaded trusted authority
  source_item_key        # validated candidate
  revision_key           # validated candidate
```

The command is:

```text
evappend_v1_ + sha256(canonical_json(EvidenceAppendCommandBasisV1))
```

Tenant and source instance are opaque trusted identifiers and must match the candidate exactly;
they are not Unicode-folded into another identity. The source item and revision text are NFC
normalized in command canonicalization, matching their existing Evidence identity behavior.

Before deriving it, the consumer reloads durable installation authority and requires:

- the installation is active;
- asserted installation ID and generation exactly match;
- asserted tenant/source and provider type match trusted authority;
- the claimed project is in the trusted allowlist and has current accepted access;
- the candidate tenant/source match trusted authority; and
- the active `SourceDescriptor` and asserted revision capability match.

The locally derived command is compared with `command_id_assertion`. The verifier itself requires
the trusted authority and candidate and re-derives before comparing, so a caller-supplied
self-consistent basis cannot become authority. A mismatch produces durable
`COMMAND_ASSERTION_MISMATCH`; only the local value can reach `EvidenceWriter.append`.

Installation generation is a stale-worker fence, not source identity, and is deliberately excluded
from the append command basis. A generation-only credential rotation rejects queued old-generation
envelopes, while an authorized re-emission of the same source revision produces the same candidate
and command. A true reinstall, tenant/site change, or revision-capability change requires a new
`source_instance_id`.

Candidate content, access, primary claim, raw lineage, and processing telemetry are also excluded
from the command basis. The same source revision therefore retains one command while
same-revision/different-stable-content produces a different candidate digest and an explicit
command/payload conflict.

Control records use distinct command domains and bases, such as
`fyralis.evidence.authorization.v1` and `fyralis.evidence.lifecycle.v1`; an access or lifecycle
authority version is part of those bases. Command namespaces cannot overlap.

The coordinator keeps these as two receipt families:

- one canonical command/outcome receipt keyed by the verified command, retaining the exact
  structured command basis as well as its basis digest and candidate digest when applicable; and
- append-only delivery-lineage receipts keyed by the raw/normalized delivery, retaining wire digest,
  raw lineage and Kafka custody coordinates while pointing to the canonical command receipt.

Several volatile wire deliveries may therefore converge on one command and candidate without
rewriting the first lineage. A basis digest cannot reveal a collision in the digest function that
created it, so replay compares the retained exact structured bases. If an equal command ID arrives
with different exact basis fields, it produces durable `COMMAND_ID_COLLISION`, appends nothing,
changes no route, and preserves the first receipt. Tests force the command-ID collision; production
does not treat a SHA-256 collision as a silent duplicate.

### 4.4 Pure adapter result

The pure source-specific adapter accepts only `evidence_snapshot` and returns:

```text
AdaptedEvidenceCommandV1:
  candidate: EvidenceCandidate
  candidate_digest
  primary_object_claim: SourceGroundedPrimaryObjectClaimV1
  command_id
  command_basis_digest
```

It performs no network, database, filesystem, Kafka, Object creation, fuzzy resolution, semantic
interpretation, or model call. Authority and the active descriptor are passed as immutable inputs.
The ledger still recomputes the candidate digest rather than trusting the adapter.

### 4.5 Durable delivery-to-readiness handoff

Phase 2 introduces this custody receipt for an append disposition that created an `ASSIMILATE` or
`RECONCILE` route:

```text
EvidenceStoredPendingGroundingV1:
  outcome = EVIDENCE_STORED_PENDING_GROUNDING
  normalized_delivery_ref          # cluster/topic/partition/offset
  normalized_envelope_version
  normalized_wire_digest
  raw_lineage_ref
  trusted_tenant_id
  trusted_source_instance_id
  trusted_installation_id
  installation_generation
  source_authority_version
  verified_command_id
  command_basis_digest
  evidence_id
  candidate_digest
  canonical_append_disposition     # original initial/head-advance result, not replay DUPLICATE
  route_event_id
  grounding_work_id
  committed_at
```

The receipt is normalized-delivery lineage and remains immutable. It points to exactly one
recoverable work item, unique by tenant and route:

```text
GroundingReadinessWorkV1:
  grounding_work_id
  trusted_tenant_id
  evidence_id
  candidate_digest
  route_event_id
  typed_primary_object_claim
  captured_primary_reference       # generalized from Project by forward migration in GitHub GH-D
  arrival_access_assertion
  source_grounding_policy_version
  installation_generation
  source_authority_version
  current_state
  recovery_pointer
```

The Evidence/append receipt, exact input/raw-lineage receipt, expected unclaimable route carrying a
trusted permanent `source_ingestion_v1` readiness policy, and work
item must be durable and mutually digest-consistent before the pending-grounding receipt permits a
normalized Kafka ACK. The work retains, or digest-binds a retention-guaranteed pointer to, every
grounding input not present in Evidence. Missing work/readiness always denies claims for that route
policy. Existing synthetic/document policies retain their current behavior. Trusted
tenant/source/installation authority is still required before Evidence storage; it is Phase 5
visibility and semantic authorization—not storage identity—that may remain unresolved after ACK.

Custody and readiness then evolve on separate axes:

```text
immutable delivery custody:
  EVIDENCE_STORED_PENDING_GROUNDING -> normalized ACK eligible

append-only current readiness:
  PENDING_GROUNDING
    -> GROUNDING_IN_PROGRESS
    -> GROUNDING_PASS_COMPLETE
    -> GROUNDING_COMPLETE_PENDING_AUTHORIZATION
         -> Phase 5: READY_FOR_THINK
         -> Phase 5: ACCESS_PARKED | QUARANTINED

  PENDING/IN_PROGRESS -> RETRYABLE_FAILURE -> PENDING_GROUNDING
                      -> IDENTITY_PARKED | QUARANTINED
```

`IDENTITY_PARKED`, `ACCESS_PARKED`, and `QUARANTINED` are terminal for the current work generation
but retain an explicit operator redrive/correction path. `READY_FOR_THINK` is not terminal workflow
completion; it only permits the existing route to enter unchanged downstream V1 Think processing.
Promotion appends a state decision and advances the work's current pointer; it never rewrites the
delivery receipt.

On duplicate delivery, the coordinator revalidates trusted authority, rebuilds the adapter result,
and recomputes the candidate digest and command. It reloads the original append receipt, Evidence,
route, and readiness work; creates only a missing mutually matching work/delivery receipt after a
crash; appends a new delivery-lineage receipt for a distinct Kafka delivery; and ACKs once that
handoff is durable even if readiness is still pending. Later workers lease the same work and resume
from its current state. Any command basis, candidate digest, Evidence, route, typed claim, or
authority-pin mismatch becomes a durable conflict quarantine with no second canonical object.

## 5. Source-grounded primary Object claim

### 5.1 Wire and verified type

```text
SourceGroundedPrimaryObjectClaimV1:
  claim_kind = source_grounded_primary_object
  relationship = issue_belongs_to_project
  object_kind = project
  reference_namespace = jira.project.id
  reference_value = <immutable provider project ID>
```

It contains no V1 `ObjectId`, project display name, text, text offsets, resolution result, author,
assignee, or wire-controlled `required_for_think` flag. Requiredness comes from a trusted, versioned
source-grounding policy. The adapter validates the project ID against trusted installation scope
and derives a verified claim carrying trusted tenant/source identity.

This claim does not assert that the project name appears in the description. It does not establish
authorship, assignment, ownership of arbitrary content, or permission to ground another Object.

### 5.2 Persistence and exact resolution

The future Object/grounding migration adds:

```text
objects.evidence_source_claim_decisions   # immutable claim + resolution decisions
objects.current_evidence_source_claims    # selected decision per Evidence/relationship
```

Each decision records:

- claim ID, tenant, Evidence ID, relationship, Object kind, and exact source reference;
- trusted source-grounding-policy version and whether the relationship is required for Think;
- resolved/unresolved/conflict status and optional Object ID;
- installation generation and source-authorization version used;
- resolver version, Object Registry version, shared binding/grounding sequence;
- predecessor/supersession lineage and creation time.

The grounding worker constructs
`SourceReferenceInput(source_instance_id, "jira.project.id", project_id)` and calls the existing
exact source-reference resolver. The pilot Object catalog must already contain one Project Object
with that reference. A miss is unresolved; conflicting identity is parked. Ingestion never selects
by project name and never creates an Object automatically.

Source-claim decisions reuse the existing binding/grounding watermark so Retrieval and admission
can pin one identity-decision cutoff. They are not inserted into literal
`evidence_binding_decisions`, whose real `Mention` and character offsets remain mandatory.

The Evidence-owned access migration separately stores the verified source-native project link used
for current authorization. The Object claim and authorization link must be byte-equal on tenant,
source instance, Evidence/item identity, namespace, and value. This duplication has separate
owners: Evidence authorizes current visibility; Objects resolves identity.

### 5.3 Canonical exposure and Think readiness

Canonical exposure and model-issued Evidence gain a separate typed source-grounded-claim field.
Existing literal `bound_object_ids` remain literal; no hidden union erases provenance. Target
selection and admission may treat a current resolved `issue_belongs_to_project` claim as direct
authority for that exact Project only.

Phase 2 first records `EVIDENCE_STORED_PENDING_GROUNDING` and may acknowledge the normalized message.
The linked readiness state then advances independently through `PENDING_GROUNDING` and
`GROUNDING_IN_PROGRESS`. Successful Phase 3–4 grounding stops at
`GROUNDING_COMPLETE_PENDING_AUTHORIZATION`; an identity miss may instead become terminal
`IDENTITY_PARKED` for the current work generation. Neither outcome is claimable.

Only the Phase 5 authorization/security evaluator may promote a Jira route to `READY_FOR_THINK`, and
only when:

1. Evidence append, pending-grounding custody receipt, unclaimable route, and recoverable readiness
   work are durable and mutually consistent;
2. its one policy-required primary claim is persisted and exact-resolved;
3. the claim decision is current at the pinned grounding watermark;
4. installation generation, project allowlist, source authorization, item lifecycle, and current
   Evidence head still match the readiness receipt; and
5. the current access overlay permits the worker principal and the production Phase 5 gate has
   passed for this exact connector/resource/access matrix row.

The readiness receipt pins Evidence/head IDs, candidate digest, claim/resolution IDs, resolved
Project Object ID, grounding-policy/resolver/Object Registry versions, installation generation,
and authorization/lifecycle versions and digests.

Literal mention extraction runs independently. Incidental unresolved mentions remain reportable but
do not substitute for, or automatically block, a resolved required primary claim. A required claim
miss becomes `IDENTITY_PARKED`; its route remains unclaimable.

Claim eligibility is checked when a route is selected, again before model invocation, and
atomically at final admission. Revocation or claim correction supersedes readiness. A result from an
in-flight model call is discarded if the final check fails.

An issue move with a valid newer revision preserves the old Evidence-to-Project-A claim and creates
a new Project-B claim. Reconciliation remains blocked until B resolves, then reviews effects on
both projects. A correction appends a new claim decision and uses the existing reconciliation and
affected-State cleanup family; history is never rewritten.

## 6. Current authorization and lifecycle overlay

Ordinary V1 Evidence currently has immutable arrival access but no mutable access overlay equivalent
to document entitlements. The production path requires an Evidence-owned append-only family:

```text
evidence.source_authorization_transitions / heads
evidence.source_item_lifecycle_transitions / heads
evidence.source_evidence_authorization_subjects
evidence.source_authorization_watermarks
```

Installation, project, and item state are ordered independently from content revisions. Unknown or
equal-order/conflicting authority state is `DENY`. Older grants can never reopen a newer revocation.
Widening/reactivation requires a new trusted authorization snapshot plus explicit resync.

Effective current visibility is the conjunction of:

```text
immutable arrival AccessLabel
AND active trusted installation/generation
AND active/in-scope current item lifecycle
AND authorization to the item's current project
AND authorization to the Evidence revision's captured project
```

Every ordinary read, Retrieval/Search/index hydration, Object context, route claim, prompt, Memory
or State exposure, citation release, and final admission applies the same current overlay. A pinned
snapshot records its authorization watermark; a live revocation check may narrow or deny it.

Stored Evidence, bindings, claims, receipts, and historical State provenance remain immutable for
authorized audit. Revoked Evidence and any derived row whose formation basis is no longer accessible
are hidden immediately. Provenance-based reconciliation/cleanup is durable follow-up consistency
work; it is not the security boundary. The original content delivery may already have been
acknowledged at `EVIDENCE_STORED_PENDING_GROUNDING`; access change, grounding, cleanup, and Think do
not retroactively invalidate that custody receipt.

## 7. Deterministic operation and access matrix

All provider content/control inputs first pass trusted tenant/source/installation-generation storage
authority checks; absent or mismatched authority quarantines rather than appending under envelope
authority. The normalized offset advances after the listed durable delivery receipt or a recoverable
quarantine. `EVIDENCE_STORED_PENDING_GROUNDING` is completed custody even though its linked readiness
work is open. The offset never waits for Object resolution, Phase 5 access readiness, route claim,
Think, or asynchronous semantic cleanup.

| Input | Durable content/access action | Evidence, readiness, and route outcome |
| --- | --- | --- |
| First upsert snapshot | Append initial Evidence; persist append/input lineage receipts, captured-project subject, typed primary claim, one unclaimable route, and one recoverable readiness work item | Phase 2 records `EVIDENCE_STORED_PENDING_GROUNDING` and may acknowledge. Phase 3–4 reaches `GROUNDING_COMPLETE_PENDING_AUTHORIZATION` or terminal `IDENTITY_PARKED`/`QUARANTINED`; Phase 5 alone may produce `READY_FOR_THINK/ASSIMILATE` or `ACCESS_PARKED`/`QUARANTINED` |
| Newer upsert snapshot | Append the head advance and same complete handoff; retain old Evidence and claim history | Phase 2 records and acknowledges `EVIDENCE_STORED_PENDING_GROUNDING`; Phase 5 alone may produce `READY_FOR_THINK/RECONCILE` after grounding and current authority checks |
| Exact duplicate | Revalidate trusted authority; rebuild candidate/claim/digests/command; reload the original Evidence, route, command receipt, and readiness work; idempotently fill only a missing matching work/delivery receipt and append new delivery lineage | No duplicate Evidence, route, or work. Matching delivery acknowledges while readiness is pending and later workers resume the same work; any basis/digest/claim/route mismatch is conflict quarantine |
| Historical/out-of-order content | Append according to actual revision order; do not move head | `NO_ROUTE_COMPLETE(HISTORICAL)`; stale content cannot change current access/lifecycle heads |
| Cursor gap/incomplete enumeration | Retain provider cursor and create repair/resync work; never infer deletion | Durable repair outcome; Jira total-order timestamp skips are not synthetic revision gaps |
| Same revision, different stable content/locator/project claim | Append nothing; persist conflict quarantine | Existing head, claim, and route stay unchanged; independently authenticated restriction still applies |
| Full resync | Process each record through duplicate/historical/newer rules and persist a final parity receipt | Absence is not deletion unless the certified API/auth mode proves complete inventory |
| Permission narrows from tenant-visible to restricted/private/unknown | Commit authorization transition, visibility denial, route/readiness invalidation, and recoverable cleanup pointer before acknowledging this control input | Original content ACK remains valid. Hide stored/derived data immediately; pending or grounding-complete work becomes `ACCESS_PARKED`/`QUARANTINED`; stale READY is suppressed at claim/pre-model/admission. Do not wait for cleanup or Think |
| Permission revoked | Commit inactive authorization head/watermark, suppress current routes/work, and persist cleanup work before acknowledging this control input | Same immediate hiding/fencing at every race point. Original pending-grounding ACK remains valid; in-flight model output is discarded; no automatic reactivation |
| Late/older permission grant | Record as stale observation without changing current head | Cannot reopen visibility or readiness |
| Equal-order, different permission payload | Mark scope authority-conflicted and denied | Quarantine; no route or widening |
| Authoritative issue delete/retract | Persist inactive item lifecycle transition, route/work invalidation, and recoverable affected-head cleanup pointer; do not fabricate nonblank tombstone Evidence | Hide all item Evidence immediately and complete this control input as `NO_ROUTE_COMPLETE(ITEM_DELETED|RETRACTED)`; prior content ACK remains valid and semantic cleanup is asynchronous |
| Ambiguous 403/404 or missing poll result | Persist existence/access-unknown denial; do not claim deletion | Fence/quarantine and investigate; no tombstone or automatic head change |
| Move A -> B, both projects authorized | Keep Jira issue ID as item key; require a newer provider revision; capture B, append the new claim and complete a new pending-grounding handoff | Old A revision/claim remain historical; new content delivery may acknowledge at pending grounding, but reconciliation remains unclaimable until B exact-resolves and Phase 5 reauthorizes it |
| Move A -> B with B unallowlisted/unknown/inaccessible | Persist `MOVED_OUT_OF_SCOPE`; append no B content Evidence | Hide all item Evidence from serving, invalidate route, enqueue correction, and require explicit B authorization plus resync |
| Move without a revision advance | Treat changed locator/project claim as same-revision payload conflict | No new head or claim; any restrictive access transition still wins independently |
| Issue-key rename without native-ID change | Same item identity; accept only with a newer revision | Locator/key metadata changes on the new revision; no new source item |
| Project removed from allowlist, permission lost, or authoritatively deleted | Commit one project-level deny/removal transition, route/work invalidation, and affected-head cleanup manifest before acknowledging the control input | All linked current/historical Evidence is hidden without per-item security fan-out; pending/ready routes and batches fence; original content ACKs remain valid; re-add requires authorization plus resync |
| Installation generation increments | Put installation into revalidating/deny, reject queued old-generation envelopes, then activate only revalidated scopes | Generation-only rotation preserves candidate/command identity; true reinstall/site/capability change requires new source instance |
| Already-stored Evidence after any access/lifecycle change | Rewrite or delete no Evidence, claim, receipt, or history; apply the current overlay and append a superseding readiness/access decision | Prior delivery ACK is unchanged. Exclude from reads, Retrieval, prompts, citations, route/batch claims, and final admission immediately; hide derived current State by formation-basis closure while cleanup proceeds |

This matrix remains a specification for later owning PRs. PR 0C implements only pure snapshot
adaptation and deterministic typed rejection of access, item-lifecycle, and project-lifecycle
envelope variants; it persists or executes none of the control outcomes above. PR 2A-local adds
only acquisition-time fail-closed rejection for malformed/out-of-allowlist pages and the explicit
`ACCESS_OR_EXISTENCE_UNKNOWN` error class for `403`/`404`. It creates no control envelope, tombstone,
access transition, Evidence, readiness state, or durable outcome. PR 2A-live must establish the
provider facts needed by these rows before any row is enabled against a real Jira site.

The three custody acknowledgements remain independent:

1. provider cursor after raw S3 plus raw-Kafka broker acknowledgement;
2. raw offset after broker-confirmed normalized/control output or recoverable DLQ; and
3. normalized offset after durable `EVIDENCE_STORED_PENDING_GROUNDING`, no-route, lifecycle/access,
   or recoverable quarantine delivery outcome.

## 8. Jira proposal and donor boundary

Jira issue descriptions are proposed because V1 already governs
`issue_tracker.issue.fields.description` and `EvidenceKind.TICKET`. This does not approve a pilot.
The source matrix remains disabled until the company, site, projects, history window,
authentication/API mode, tenant-visible policy proof, revision behavior, move/delete signals, and
freshness expectations are confirmed.

The pinned donor commit no longer contains a qualified source-specific Jira path. Its generic REST
fleet, Observation-shaped envelope/writer, and local-queue Kafka acknowledgement behavior are not
portable production code. The earlier Jira implementation at
`85b39af3e5e2ed0d897edb418ce8ecc0e92636bb` may be differential reference only after explicit
provenance approval; current provider behavior must be independently verified before implementation.

Reference-only concepts that a V1-local implementation may independently reproduce after its own
authorization and qualification:

- strict installation/cursor/access/source-object concepts;
- trusted installation authority and generation fencing;
- conditional raw storage and verified read;
- S3-before-Kafka and emit-before-cursor-CAS sequencing;
- idempotent producer configuration, redesigned around awaited broker receipts;
- audited DLQ/redrive ordering; and
- the associated failure fixtures and tests.

Phase 1 ports zero donor files or dependencies. Any future copied file requires its own provenance,
license, ownership, and port decision before copying; the conceptual list above is not an allowlist.

Do not port the donor `NormalizedEnvelope`, generic REST fleet, Observation/source-evidence writer
or schemas, old actor/entity truth, Think triggers, ingestion episodes/batches, domain/reasoning
imports, embeddings, summarization, document-LLM path, synthetic/spammer code, or any donor runtime
dependency/callback.

The batching exclusion is narrow: donor ingestion batching and episode construction are excluded.
V1's existing `workflows/batching.py`, assimilation batch schema, recovery behavior, and fixed-count
Think batching are preserved. The shared Evidence route-claim API filters unready or revoked
`source_ingestion_v1` routes before either singular or batched claim formation; existing route
policies keep their current behavior and no parallel batching subsystem is added.

## 9. Exact architecture graph and enforcement

The core order remains unchanged:

```text
foundation -> evidence -> objects -> memory -> retrieval -> semantic_loop
  -> workflows -> answering -> app
```

For the machine rule, “owner may import” is exact:

| Owner | Phase 0/contract-stage allowed public imports | Later gated addition | Forbidden direction |
| --- | --- | --- | --- |
| `ingestion` | `foundation`, `evidence` | add `objects` only with the Phase 3 source-claim resolver | never `connectors`, `memory`, `retrieval`, `semantic_loop`, `workflows`, `answering`, or `app` |
| `connectors` | `foundation`, `evidence`, `ingestion` | approved external provider/transport libraries only in their owning PR | never `objects`, `memory`, `retrieval`, `semantic_loop`, `workflows`, `answering`, or `app` |
| `connectors.jira` | `foundation`, public `ingestion`, its own package | transport libraries only after Phase 1 | no direct `evidence` import; all production output is a normalized envelope |
| `app` | existing public core plus registered adapters | role-specific composition in Phase 1 | no cross-component internals or donor imports |

`connectors -> evidence` remains permitted for the deliberately preserved synthetic and document
paths. A path-scoped test rejects that edge specifically from `connectors/jira`.

No core component imports `ingestion` or `connectors`. Readiness and current-authorization changes
needed by workflows are exposed through public Evidence/Object contracts; `app` composes concrete
roles. `ingestion` never imports a provider connector, so there is no adapter cycle.

The contract PR changes `architecture/dependencies.json` conceptually to:

```json
{
  "adapters": {
    "ingestion": ["foundation", "evidence"],
    "connectors": ["foundation", "evidence", "ingestion"]
  },
  "forbidden_runtime_import_prefixes": [
    "fyraliscore",
    "services",
    "lib.shared",
    "lib.observability"
  ]
}
```

The current architecture scan is extended only over runtime source, `src/fyralis/**/*.py`, so
historical documentation may cite donor paths. Negative fixtures prove rejection of
`import fyraliscore`, `from services.ingest ...`, and named donor `lib.*` imports. Additional
artifact checks prove:

- no donor distribution, Git/path/editable dependency in `pyproject.toml` or the lock;
- no `services/` or `fyraliscore/` package in the wheel/image;
- no donor image, command, mount, or service in rendered deployment artifacts; and
- no donor component in the release SBOM.

Before implementation closes, consumer inventory covers public exports/snapshots, app composition,
Evidence and Object APIs, Retrieval exposure, semantic admission, reconciliation/correction,
singular/batched route claims, scripts, migrations, fixtures, and documentation.

## 10. Required tests before runtime composition

### Wire and canonical-domain tests

- Strict v1 parsing, unknown-field/version rejection, canonical UTF-8 JSON, Unicode NFC,
  timezone equivalence, and sorted map-like fields.
- Prove the wire digest changes for raw/telemetry changes while candidate bytes/digest and command
  remain stable when normalized source semantics are equal.
- Prove envelope bytes/digest can never be passed as candidate digest or command input.
- Specify N/N fixtures and the first-release no-N-1 declaration; add dual-codec tests before v2.

### Authority and command tests

- Forged envelope tenant/source/install/project or command assertion cannot affect local authority,
  candidate, or command.
- Current generation succeeds; a queued prior generation becomes `STALE_INSTALLATION_GENERATION`
  without append; authorized generation-only re-emission produces the same candidate/command; new
  source instance produces new identities.
- Force the command hash to collide for two different canonical bases and require
  `COMMAND_ID_COLLISION`, zero partial mutation, and preservation of the first receipt.
- Same trusted source/item/revision with changed content produces the same command and Evidence ID,
  a different candidate digest, and an explicit conflict with no second Evidence/route.
- An alternate-command attempt at the same changed revision still produces the ledger's
  same-identity/different-payload conflict.
- Command namespaces for append, authorization, and lifecycle records cannot collide.

### Pending-grounding custody and duplicate-resume tests

- Require canonical Evidence/append receipt, exact normalized-input/raw-lineage receipt, one
  expected unclaimable route, and one digest-consistent recoverable readiness work item before
  `EVIDENCE_STORED_PENDING_GROUNDING` permits normalized Kafka acknowledgement.
- Prove acknowledgement succeeds with Object resolver, current-access evaluator, route workers, and
  Think all unavailable; none is an acknowledgement dependency.
- Crash after Evidence/route but before work, after work but before delivery receipt, and after the
  receipt but before Kafka offset commit. The first two replay to complete the one handoff before
  acknowledging; the last verifies the existing handoff and acknowledges without duplication.
- Redeliver the same logical record at the same and a different Kafka location while readiness is
  pending, in progress, grounding-complete pending authorization, identity/access parked,
  quarantined, and ready. Each delivery retains its own lineage and points to one canonical
  Evidence/route/work; it never waits for semantic promotion.
- Race two coordinators creating the work/receipt and require one result. Mismatched command basis,
  candidate digest, Evidence ID, route ID, primary claim, or authority/policy pins quarantines with
  zero partial mutation.
- A permission revocation consumed after a pending-grounding ACK advances the partition, hides the
  stored Evidence, suppresses the work/route, and acknowledges its own control receipt without
  waiting for grounding, cleanup, or Think.

### Primary claim and move tests

- A project claim exact-resolves even when the project name has no content span; no fabricated
  `Mention` or literal binding exists.
- Claim miss/conflict parks readiness; incidental literal miss remains a separate outcome.
- A newer move A -> B within scope preserves A history, creates/resolves B, and gates reconciliation.
- A move outside scope hides the item; move into scope needs explicit authorization and resync.
- A project-ID change without revision advance conflicts; issue-key-only rename preserves item ID.
- Claim correction invalidates issued context and drives affected-State reconciliation.

### Permission/lifecycle tests

- Revoke/narrow before append, after append/before grounding, after readiness/before claim, after
  claim/before model, during the model call/before admission, and after derived State exists.
- At every point after the fence: zero unauthorized prompt, effect, row exposure, or citation.
- Older grant after newer revoke stays denied; equal-order/different authority becomes conflict-deny.
- Authoritative delete hides existing Evidence/State; duplicate delete is idempotent; stale restore
  does not reopen; ambiguous absence/403/404 does not assert deletion.
- Project removal hides all linked Evidence and excludes its routes before fixed-count batch
  formation; re-add does not reactivate before full authorization/resync.
- Restrictive authorization applies even when the accompanying content revision conflicts.
- Stored immutable history remains available only to an explicitly authorized audit path.
- Missing readiness or authorization rows deny claimability for trusted `source_ingestion_v1`
  routes. `GROUNDING_COMPLETE_PENDING_AUTHORIZATION` yields zero Jira claims until the Phase 5 joint
  gate, and only Phase 5 can create a current `READY_FOR_THINK` decision. Existing
  synthetic/document route policies remain unchanged and cannot be selected by ingestion input.

### Regression and architecture tests

- Existing downstream V1 fixed-count batching retains byte/behavior compatibility except that
  unready/revoked `source_ingestion_v1` routes are filtered by the common claim API before batch
  formation.
- Existing Evidence replay, revision, synthetic normalization, documents, literal bindings,
  Retrieval cutoffs, admission, reconciliation, and public snapshots remain green.
- Scoped architecture fixtures reject donor imports and `connectors.jira -> evidence` while
  allowing historical docs to mention the donor.
- The pure adapter has no I/O, persistence, model call, Object creation, fuzzy matching, or semantic
  inference.

## 11. Updated PR and gate order

PR 0B/0C are committed, the Phase 0 engineering-design gate is complete, the original PR 1A
foundation plus its separately authorized 1A-R remediation are locally complete at their stated
artifact gates, PR 1B implements the structural fail-closed role/chart contract, and PR 1C locally
implements the migration/access/recovery contract. The Phase 1 external gate and every runtime row
remain subject to their listed approval and separate PR boundary.

| Order | PR boundary | Scope | Required gate before merge/next stage |
| --- | --- | --- | --- |
| 0A | V1-local governing plan, Phase 0 map, and ADRs | Self-contained plans, source matrix, port allow/deny manifest, canonical domains, pending-grounding handoff, primary claim, operation/access matrix, graph, and owner gates | Sarthak Sharma's dated PR 0B-only approval of DEC-245 through DEC-250 is recorded; documentation only |
| 0B | Wire/candidate contract tests first | Failing wire/canonicalization/compatibility/architecture tests, then minimum `ingestion` types/codecs and Evidence canonical-bytes exposure | The section 12.1 approval is recorded; deterministic N/N contract; domains cannot be substituted; no I/O, migrations, config, runtime wiring, or new dependency |
| 0C | Command and pure adapter tests first | Trusted command basis/assertion checks, adapted-command type, one pure Jira-shaped snapshot adapter, protected `source_primary_*` namespace, and sanitized fixtures; no provider/runtime behavior | Local commit `529c223`; every variant maps/rejects deterministically and authority/collision/volatility/conflict tests pass. The approved runtime policy is now explicit native-signal omission; the keyed fixture remains capability proof only |
| **Phase 0 gate** | Engineering-contract approval | All nine section 12.1 directions, explicit native-signal omission, and empty Phase 1 donor port set | Complete on 2026-09-03 by Sarthak Sharma, requesting project/change owner; no pilot or production authority implied |
| 1A | Release artifact foundation | One version source, deterministic wheel and wheel-bound non-root image, packaged unchanged migration bytes, base inspection/migration console commands, strict manifest, SBOM/signing-policy/scanning guards | Local commit `b13cc9b`; component proof passed, but its Trixie candidate failed the fresh Grype gate and issued no valid manifest. This failed result remains evidence |
| 1A-R | Release artifact security remediation | Replace only the blocked base constraint with release-policy v2's exact builder/distroless-runtime pins, validate actual runtime identity, harden disposable-database readiness, and bound no-report-only scanner retry | Complete for the separate local remediation boundary: policy and clean-tree identity bind both bases while the manifest v1 schema/field set remain unchanged; exact Python 3.12.14/`linux/amd64`, no final-stage shell/package manager/build command, approved commands, PostgreSQL 16 + vector migration replay, CycloneDX 1.6, and the fresh no-exception Grype gate pass; any emitted scanner report is judged once and cannot be retried away; external OIDC signing remains pending. This is not a deployable/Phase 1 exit claim |
| 1B | Role isolation and deployment | Closed role settings/factories and fail-closed commands; strict chart/schema, workload identities, deterministic external Secret refs, declared DB connection/resource ceilings, exec health, and kill switches; intake/route/Think default off | Implemented structurally in this boundary: one manifest-bound digest, distinct commands/identities/credential classes, collision-resistant release names, no donor/CRD/override artifact, and pinned-Helm mutation proof. All role runtimes remain unavailable; no cluster/CNI/IAM/DB-grant or Phase 1 exit claim |
| 1C | Upgrade/recovery foundation | Attempt-fenced migration invocation/lifecycle; exact current/N-1 no-schema-delta contract; closed existing-schema process-role policy; disposable snapshot backup/fresh restore; rollback runbook | Local contract and disposable PostgreSQL proof implemented. Manifest v1/current PR 1B migration bytes are compatible, but the exact PR 1B artifact is unpublished/local and the recovery receipt API is not a production orchestrator. No cluster apply, whole-release N/N-1 upgrade/rollback, production access-policy invocation, tenant/RLS proof, or production recovery claim |
| **Phase 1 local gate** | Local/provider-free deployment-foundation acceptance | Sarthak Sharma, requesting project/change owner, accepts commit `fc2e675fcaa79aa3b3b303d3c64700126dfc899e` and its recorded limits for disposable local work across release/platform, database, runtime/operations, and platform-security defaults | **PASSED LOCALLY on 2026-09-03.** Public pulls and a disposable local cluster with synthetic credentials/data are allowed; no external owner, signed candidate, cloud deployment, production recovery, or production readiness is claimed |
| **Phase 1 external gate** | Production deployment-foundation approval | External publication/OIDC plus environment-owned signing, access-policy operation, target-cluster admission/CNI/IAM/DNS/topology, whole-release N/N-1 rollout/rollback, and production recovery evidence | **NON-GREEN/PENDING.** Required before PR 2A-live and every deployed/runtime boundary; all seven deployed roles remain unavailable |
| **Pre-2A-live owner gate** | Pilot/source and company targets | Consenting company, Jira site/scope/auth/access/provider facts plus latency, capacity, backlog, revocation, RPO/RTO, retention/purge, and on-call targets | Required before PR 2A-live, not provider-free PR 2A-local; local defaults make no company SLO claim |
| 2A-local | Provider-free Jira acquisition | Disabled loopback-only installation/basic-token-reference contract, read-only allowlisted bounded poll/backfill and pagination, retry/timeout/rate-limit/malformed handling, generation fence, process-local ownership/checkpoint proof, sanitized fixtures and mock server; no canonical write | Synthetic tests and architecture/release regressions pass. Process-local capture acknowledgement is explicitly not durable custody; no deployed configuration, real provider, customer data, or live compatibility claim |
| 2A-live | Live Jira acquisition qualification | Qualify the same path against one consenting company's approved Jira site, scope, auth, permissions, revision/move/delete behavior, rate limits, history, inventory and freshness | Requires Phase 1 external gate and pre-2A-live company/source facts; still no canonical write |
| 2B-local | Provider-free raw-custody core | Provider-neutral immutable-object and confirmed-broker ports, deterministic memory fakes, versioned receipts/message bytes, failure injection, and Jira cursor integration | Local cursor advances only after matching object and broker receipts; no product, persistence, deployment, or durability claim |
| 2B-runtime | Durable raw custody | Approved S3-compatible store, Kafka-compatible broker, persistent provider cursor, real broker receipt and failure injection | Requires concrete products/libraries/topology plus external deployment gates; cursor never advances before conditional object storage plus broker acknowledgement |
| 2C-local | Provider-free normalization delivery | Strict raw-message/object verification, sanitized Jira normalizer, deterministic normalized/control/DLQ bytes, memory broker/offset fakes and replay | Local raw offset advances only after matching confirmations for every normalized/control output or one recoverable DLQ; no durability or provider claim |
| 2C-runtime | Durable normalization delivery | Kafka-compatible normalized/control topics, recoverable DLQ/redrive, persistent offsets, topic policy and crash recovery | Requires concrete products/topology plus the external deployment gate; raw offset advances only after broker-confirmed normalized/control/DLQ custody |
| 2D-local | Provider-free Evidence coordinator and initial claim fence | Trusted descriptor/command verification, append, permanent `source_ingestion_v1` route policy, Evidence-owned readiness projection, immutable command/delivery lineage outcomes, unique recoverable work, duplicate resume, and missing/non-READY denial across claim APIs | Disposable PostgreSQL replay/conflict/concurrency/crash proof passes; every routed append returns acknowledgement-eligible `EVIDENCE_STORED_PENDING_GROUNDING` but no actual broker offset is committed; existing routes are unchanged and Think remains off |
| 2D-runtime | Durable normalized-consumer composition | Kafka-compatible normalized consumer, persistent offset acknowledgement after an exact 2D-local outcome, deployed coordinator role, production pools/RLS and transport crash recovery | Requires selected transport/product topology and external deployment/security gates; failure before the complete durable handoff never commits the normalized offset |
| 3A | Claim persistence/resolution mechanism | Object claim migrations/API, exact source-reference resolution, grounding receipt and repair starting from the Phase 2 work item | Required claim miss parks; zero fabricated spans or automatic Objects; delivery ACK never waits for this work |
| 3B | Fail-closed readiness transitions and claim-gate proof | Grounding state transitions, crash resume, concurrency proof for the already-installed `source_ingestion_v1` singular/recovery/batch fence, and pre-model/final-admission hooks | Production Jira work reaches at most `GROUNDING_COMPLETE_PENDING_AUTHORIZATION`; zero `ASSIMILATE` or `RECONCILE` claims |
| 4 | Pilot Object catalog | Idempotent Project/source-reference preload and correction tooling | Every required project reference exact-resolves or visibly parks; successful grounding remains pending authorization and unclaimable |
| 5A | Current authorization/security substrate | General access/lifecycle overlay, RLS/roles, revocation fencing, derived-visibility closure, cleanup | Production-role access and revocation matrix passes without changing Phase 2 ACK semantics |
| 5B | Sole READY promotion and claim gate | Trusted authorization compare-and-set, claim/pre-model/admission rechecks, singular/batch eligibility | Joint Phase 3–5 gate passes; only current authorized work becomes `READY_FOR_THINK`; no Jira route is claimable or real company data admitted before this gate |

DEC-20260903-253 resolves the Phase 1 Think-process question: the current assimilation and
reconciliation workers already call the semantic runner and are the existing Think-bearing roles.
PR 1B therefore defines no nominal standalone Think Deployment, command, identity, or credential
set. Both roles are disabled and zero-replica by default, and remain unready and unrunnable for all
PR 1B configurations; this decision neither selects a model provider nor authorizes model calls or
Think activation.

## 12. Phase 0 closure, PR 1A authorization, and later owner decisions

Sarthak Sharma, acting as Fyralis project/change owner, approved DEC-245 through DEC-250 on
2026-09-02 as the architectural direction for PR 0B and expressly authorized only PR 0B contract
implementation. The domain roles below remain accountable reviewers and owners for changes beyond
that pure-contract boundary and for the later gates assigned to them.

On 2026-09-03 the same project/change owner separately authorized PR 0C's trusted command
derivation/verification and pure Jira-shaped normalized-envelope-to-`EvidenceCandidate` adapter,
including sanitized fixtures and the reserved `source_primary_*` candidate-attribute namespace.
That implementation authorization does not select Jira, approve a native-signal policy, grant any
provider assumption, or authorize I/O, persistence, runtime intake, production data, Think, or a
later phase.

Later on 2026-09-03, Sarthak Sharma, acting as the requesting project/change owner, approved all
nine section 12.1 recommendations and closed the Phase 0 engineering-design gate. The owner selected
explicit `native_signal_type` omission, an empty Phase 1 donor file/dependency port set, and moved
company-specific operational targets to the pre-PR-2A-live gate. The record's PR 1A-specific grant covers
the local release-artifact implementation, tests, review, documentation, and one local commit; it
grants no production, company-data, credential, Jira, remote-mutation, or Think authority. Its
separate standing local autonomy applies to later boundaries only when their documented
prerequisites pass. The same owner authorized a separate PR 1A security-remediation boundary on
2026-09-03 to broaden the blocked Debian-slim constraint without vulnerability exceptions. DEC-252
records the resulting public, credential-free runtime choice and local proof; it grants no new
runtime, deployment, data, provider, Jira, or Think authority.

The same requesting project/change owner then authorized local progression one PR boundary at a
time and confirmed assimilation/reconciliation as the existing Think-bearing roles. That authority
permits this PR 1C contract, tests, self-review, documentation, and local commit. It is not approval
by the still-unnamed release/platform, database/security, runtime/operations, platform/security, or
publication/OIDC owners; it grants no cluster or production action and does not close Phase 1.

### 12.1 Approved Phase 0 engineering decisions

The requesting project/change owner's dated approval of DEC-245 through DEC-250 covers the nine
contract-shaping summaries below as the Phase 0 engineering direction. The rows decompose those six
ADRs and create no production or activation authority:

| Contract-shaping decision | Owning implementation reviewers | Approved Phase 0 direction |
| --- | --- | --- |
| Package and dependency ownership | Architecture + ingestion | Accept `ingestion -> foundation,evidence`, `connectors -> foundation,evidence,ingestion`, the narrower Jira rule, app-only composition, no reverse core edge, and scoped donor-import/artifact rejection at the proposed paths |
| Wire schema, bytes, and compatibility | Ingestion/contract + release compatibility | Accept the exact `NormalizedEnvelopeV1` discriminator/fields, strict canonical UTF-8 JSON rules, record/control union, unknown-version behavior, immutable v1 fixtures, and the honest first-release no-N-1 plus future dual-read policy |
| Trusted command authority | Ingestion + security/privacy + Evidence | Accept event tenant/source/command as assertions only; the exact trusted append basis and domain; generation as a pre-derivation fence but not identity; separate command and delivery receipts; collision and same-revision/different-content behavior |
| Existing Evidence canonicalization | Evidence | Accept exposing the existing canonical candidate bytes without changing fields/digests, excluding raw/processing volatility, and committing the stable native primary-claim fields as reserved attributes |
| Typed primary Object claim | Object/runtime + Jira/source + model-behavior | Accept `source_grounded_primary_object` / `issue_belongs_to_project` / `project` / `jira.project.id`, trusted policy-owned requiredness, no fabricated span or Object ID, exact-reference-only later resolution, and storage of the unresolved typed claim in Phase 2 recoverable work |
| Pending-grounding custody contract | Ingestion/workflow + operations + security/privacy | Accept the exact durable prerequisites for `EVIDENCE_STORED_PENDING_GROUNDING`, normalized ACK at that outcome, two-axis custody/readiness model, recovery pointer/retention duty, and crash/duplicate resume semantics |
| Readiness and claim fence | Evidence/workflow runtime + security/privacy | Accept the permanent trusted `source_ingestion_v1` route policy, scoped missing-row deny in every claim API, inability of input to choose/omit the policy, unchanged existing synthetic/document route behavior, Phase 3–4 maximum `GROUNDING_COMPLETE_PENDING_AUTHORIZATION`, Phase 5 as sole `READY_FOR_THINK` writer, and claim/pre-model/admission rechecks |
| Operation/control semantics represented by v1 | Jira/source + Evidence + security/privacy | Accept deterministic create/edit/duplicate/historical/conflict, access transition, delete/retract, move, project removal, installation-generation, and full-resync meanings; ambiguous absence never asserts deletion |
| Jira's provisional status | Product/pilot + Jira/source + security/privacy | Accept that Jira-shaped sanitized fixtures do not select or enable a pilot, grant provider assumptions, or make a route claimable; the matrix row remains disabled pending the later company decision |

The 2026-09-02 record authorized PR 0B, and the first 2026-09-03 record authorized bounded PR 0C.
The later 2026-09-03 requesting-owner records close Phase 0 engineering design and separately
authorize only the local PR 1A foundation and its 1A-R security remediation. Every runtime,
external, data, deployment, provider, Jira, and Think action remains subject to its own gate.

### 12.2 Decisions that remain open after local PR 1C

These do not alter the source-neutral contract if the fields and fail-closed states above are
preserved, but they block their named later PR/gate:

The earlier Python 3.12 base/runtime decision is no longer open: DEC-252 resolves it with a pinned
Azure Linux candidate whose exact proof report passes the unchanged no-exception local
artifact-security gate. External OIDC signing remains separately deferred under
TODO-20260903-070.

| Later owner decision | Required owners | Blocking gate |
| --- | --- | --- |
| Actual consenting tenant, Jira site, immutable project allowlist, history/content bounds, authentication/API mode, provider access proof, revision/move/delete signals, inventory completeness, and freshness | Pilot company/product + Jira/source + security/privacy | Before PR 2A-live or any real Jira provider/runtime enablement; PR 2A-local proves only a loopback sanitized acquisition shape |
| Any future donor file/dependency copy, if one is ever proposed | Legal/license + owning implementer + requesting project/change owner | Before that specific file is copied; Phase 1's approved donor port set is empty |
| Approve the attempt-fenced migration lifecycle and execute an exact-candidate whole-release N/N-1 disabled-workload rollout/rollback | Named release/platform owner | Phase 1 exit; PR 1C proves the local render and exact no-schema-delta contract only |
| Approve exact role names/matrix and a controlled administrator application/receipt path; later prove RLS and real runtime pools | Named database/security owner | Phase 1 exit for the process-role policy; tenant isolation and runnable-role proof remain later gates |
| Approve and execute the recovery runbook with environment-owned custody/PITR/RPO/RTO and operational evidence | Named runtime/operations owner | Phase 1 exit; PR 1C executes only a disposable local backup/fresh restore |
| Qualify target-cluster admission, the namespace/pod-label PostgreSQL NetworkPolicy including DNS assumptions, CNI, IAM, Secret delivery, and database topology | Named platform/security owner | Phase 1 exit; Helm/render validation is not enforcement evidence |
| Produce and verify the exact candidate's external keyless signature | Authorized publication/OIDC owner | Phase 1 exit and any deployable/signed-release claim; TODO-20260903-070 |
| Replacement of each fail-closed role placeholder by its owning runnable process | Ingestion/runtime for Phase 2 roles; workflow/security/model owners for assimilation/reconciliation | Phase 2 role-specific PRs, and Phase 5 plus explicit Think authority for Think-bearing production composition; tracked by TODO-20260903-071 |
| Real workload start/restart/scale, crash recovery, and cross-role continuity | Each role's runtime/operations/security owner | The owning Phase 2–5 runtime PR and the later end-to-end gate; Phase 1 proves only disabled structural controls |
| Kafka/S3 products, topics, partitions, groups, prefixes, libraries, leases, table layout, retry counts, and repair commands | Ingestion/operations + security/database | Owning Phase 2–3 runtime PR |
| Company latency, capacity, backlog, revocation, RPO/RTO, retention/purge, and on-call targets | Operations + security/privacy + company/product | Before PR 2A-live after company/source selection; contract revision is required if a value changes a wire limit or retained recovery field |
| Any future native-signal key and semantic/epistemic ceiling | Jira/source + model-behavior | Before a later adapter emits it; the approved initial policy is omission |
| Object catalog contents, claim-correction behavior, grounding watermark integration, and exact model presentation of the typed claim | Object/runtime + model-behavior + Jira/source | Phase 3–4 implementation/exit |
| Restricted access model, historical visibility after moves, and deterministic derived-State behavior after deletion/revocation | Product + security/privacy + workflow/runtime | Phase 5 exit |
| Activation epoch, canary scope, observation window, and live Think authorization | Product/company + security/privacy + operations + runtime/model-behavior | Phase 9 |

Jira therefore remains only the proposed first connector. No company, credentials, OAuth/API-token
choice, provider-wide visibility, complete enumeration, deletion semantics, or permission freshness
is assumed by PR 0B, PR 0C, PR 1A, PR 1A-R, PR 1B, PR 1C, or this map.

## 13. Phase 0 exit and no-go conditions

The Phase 0 engineering-design gate passed on 2026-09-03 when Sarthak Sharma, requesting
project/change owner, approved all nine section 12.1 recommendations. The accepted design includes
the v1 wire and command bases, exact package graph, typed primary claim, proposed-but-disabled Jira
matrix, every operation/access outcome, compatibility strategy, three acknowledgement boundaries,
pending-grounding custody handoff, explicit native-signal omission, and empty Phase 1 donor port
set. This is not a production-readiness, pilot, provider, data, credential, Jira, or Think approval.
Company-specific operational targets and pilot facts remain required before PR 2A-live, and later runtime
choices remain required at their listed gates.

Do not authorize Phase 2 runtime work if any of these remain true:

- a command can be derived from event-supplied tenant/source authority;
- wire bytes, candidate bytes, and command basis are interchangeable;
- a primary project is represented as a fake text mention or unresolved required claim can become
  Think-ready;
- a routed normalized delivery can be acknowledged without durable mutually consistent Evidence,
  append/input receipts, an unclaimable route, and recoverable readiness work, or acknowledgement is
  incorrectly made to wait for Object resolution, access readiness, route claim, or Think;
- Phase 3 or Phase 4 can write `READY_FOR_THINK`, or any Jira route can be claimed before the Phase 5
  authorization/security gate;
- stored Evidence remains readable after current authorization/lifecycle denial;
- revocation relies on asynchronous semantic cleanup for security;
- deletion or move is inferred from ambiguous absence or permission failure;
- Jira authentication, access, revision, move, or delete behavior is assumed rather than certified;
- real-provider or deployed source/Kafka/custody/coordinator work begins before the external Phase 1
  deployment gate; loopback-only PR 2A-local is not deployed runtime;
- donor ingestion batching is confused with, or used to replace, existing V1 Think batching;
- donor imports or artifacts can enter source, dependencies, wheels, images, charts, or SBOMs; or
- a nominal standalone Think role contradicts DEC-20260903-253, or assimilation/reconciliation can
  receive model authority before the Phase 5 and explicit Think-activation gates.
