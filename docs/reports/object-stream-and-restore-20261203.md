# Object response lifetime and native restore — December 3

## Requirement and pre-fix inventory

Every acquired S3 response body must be closed before success or failure returns, including
rejected response headers, interrupted reads and bounded-read/digest failures. Corrected reads
must complete through actual native custody/materialization without weakening integrity,
authority, immutability or borrowed-client ownership.

The code-object reader did not explicitly close any response body. The shared raw reader already
closed around its read, but converted/validated GET ContentLength before entering that block;
rejected headers could leave the received body open. This is an ownership defect, not an observed
explanation for the current embedding OOM history or a latency optimization.

| Producer/consumer/wiring | Inventory and disposition |
| --- | --- |
| Shared raw custody | `S3RawObjectStore` put/read/read_verified; all v1/v2/v3 keys share `_read_body`; move response-length checks into its existing close scope |
| Code snapshot custody | `S3CodeObjectStore.read_verified`, duplicate-put readback, `GitHubCodeSnapshotCustodyV1` writer and `S3CodeSnapshotResolverV1` materialization; add matching close scope |
| Current raw composition | Ingestion/normalizer, evidence, poll, webhook, machine onboarding, GitHub and WhatsApp gateway runtime roots all construct the shared raw store; no per-provider decoder or writer contract changes |
| Current code composition | `github_code_runtime` constructs both stores; governed snapshot resolver consumes code-object bytes before private atomic materialization |
| Script consumers | GitHub role/delivery/ingress/load/transport-restore/offset-replay qualification helpers construct the same raw store; they are not run or promoted by this slice |
| Other direct S3 reader | `S3WhatsAppObjectReaderV1` already closes in finally before metadata checks; inspection finds no affected change, so no unrelated media test rerun |
| Non-S3 search match | PDF `get_object` is not an S3 response path |
| Active runtime | The ongoing worker remains on its pinned v3 image/two-module overlay; this source patch is **not deployed** |

## Minimal change and lifecycle

Modify only the two response-lifetime scopes. Preserve all read bounds, digest/length/metadata/
encryption checks, conditional writes, authority, typed failures and borrowed-client semantics.
Close each acquired body in finally; do not close an injected SDK client. No new abstraction,
configuration, runtime flag, schema/migration, source generation, credential, allowance or resource
setting. No image build/promotion, deployment/restart or existing object/bucket/policy change.
Supersede the incomplete lifetime scopes; remove no historical data, failed receipts or contracts.

Add a shared parameterized regression at the raw/code API boundary and a test-only native local
S3 opt-in. It covers each known affected reader owner; representative v3 plus existing v1 reads
exercise the same raw helper. Reuse existing positive private snapshot materialization and
link/scope/tamper controls rather than rerunning all source families.

Native proof creates four nonce-owned versioned buckets on the existing original-ID/mount-bound
**RustFS** local service: separate raw/code source and target. Data and repository are fictional.
Capture a governed code archive through its actual custody writer; restore exact key/bytes/digest
through the native stores; a fresh client verifies raw data and materializes the code snapshot.
The native GETs use real SDK StreamingBody objects with tracked close calls. Read/header faults
are injected into those responses; they do not mutate original service data. Retire only owned
bucket versions/buckets and owned native repository/cache after receipt custody. SDK clients close;
no owned native resource remains. No company database/object copy is made.

## Executed proof and preserved failed approaches

- New ten-case response-lifetime regression before repair: four existing raw cases pass; four
  code cases and two raw-header cases fail (six failures). Missing explicit ownership is observed
  at success/read-error/oversize/digest and declared-length/invalid-length boundaries.
- After repair: **21 scoped checks pass, zero skips**: non-integration raw-store checks, all ten
  corrected close/return cases and the two dependent snapshot materialization/authority/tamper
  tests. A failed read then explicitly corrected read succeeds, with exactly one close per
  response and borrowed client left open. Prior immutability/permission/error controls remain.
  The old fixed-key native test is deselected because it writes an existing bucket; new native
  proof uses only owned resources. No PostgreSQL/provider/frontend or broad application suites.
- Harness preflight initially assumed MinIO env names; actual original service is RustFS. It
  failed before any object request/mutation, then used actual configuration privately. Credentials
  are never printed/committed. No runtime credential changes.
- First native run passes real stream-failure cleanup, correction/copy, duplicates/conflicts and
  cold raw read, then fails because the fixture omitted the resolver's required private cache
  directory. Preserve that guard; create mode-0700 cache in the fixture. Failed logs/cleanup
  remain; all four owned buckets and workspace retire.
- Corrected native node
  `tests/connectors/test_s3_object_restore_native.py::test_native_raw_and_code_restore_closes_streams_and_materializes`
  **passes at15:29:21 UTC**, zero skips. All eight actual response streams explicitly close once,
  including header rejection and interrupted read. Correction returns exact raw receipt and code
  archive. Duplicate writes create no extra versions; conflicting writes reject. Both source/
  target raw/code keys have one non-null version. Fresh-client raw reads and actual private code
  materialization return the original synthetic contents. Physical provider version IDs are not
  preserved or part of the existing receipts.
- Independent final process checks all eight owned bucket names from both native runs absent,
  original service identity exact and native repository/cache absent. Compact receipt/source pins
  are retained. Free space at final custody:8,090,091,520 bytes. No database is created/retired.
- Scoped Ruff lint/format and whitespace checks pass. Native IAM, cloud S3/KMS, retention lifecycle,
  service restart, representative payload/load and failure-incidence reduction are not claimed.

Private custody:
`/home/sarthak/fyralis-live-qualification/production-foundation-20261201/object-stream-and-restore-20261203`
and sibling `-attempt2`. Preserve native identity pins, result/logs, native receipt, cleanup records
and `final-custody-and-absence.json`. Final native receipt SHA:
`573f7c91bb7af6ea99e45c84060c7fdb7a55d6621763e5ceca2a9164aca73cc8`.
No keys, credentials, tenant bodies or synthetic archive copies are committed. Existing unit
fixtures use pytest's ordinary temporary lifecycle; native owned stores/workspaces are retired.

## Current operation and remaining requirements

At15:31:38 UTC target cache is **49,318/85,181**, missing35,863, zero published vectors; global
cache96,082 is not target coverage. At15:31:29 the exact managed worker is Ready, zero OOM/restarts
observed, unchanged2CPU/2GiB and all56 explicit Think/release flags false; source flags match.
No indexing interruption, source scope/PR-retirement change or deployed S3 patch.

Requirement → both affected readers and their native custody/materialization consumers → failed-
then-corrected component/native proof closes this **source/local S3 core**. Exact deployed artifact
promotion/readback remains open; do not attribute the source fix to current worker behavior.
No new architectural choice is made, so decisions.md does not need an entry. The reusable cleanup
scope lesson is recorded separately. Full GitHub publication/input-vector/current-read/managed
restart, coordinated PostgreSQL/S3/Kafka/key/credential recovery, stale authority, agreed history/
retention, measured RPO/RTO, exact release and external qualification remain open.
