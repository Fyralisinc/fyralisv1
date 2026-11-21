# Miro native ingestion live qualification — 2026-11-06

## Outcome

The authorized Miro read lane completed from credential validation through automatic visible-board
discovery, exact raw custody in the preserved MinIO store, confirmed Kafka raw/normalized/control
publication, native normalization and canonical Evidence in the preserved PostgreSQL database. No
Fyralis Think/model run or Miro write operation was performed.

The credential returned `boards:read` and `boards:write`. The implementation now admits that grant
because it contains the required read capability, records the complete grant in the authority
digest, and still exposes only fixed GET operations. Live HTTP requests used `Accept:
application/json`; the prior binary accept header was rejected by Miro with HTTP 406.

## Requirement -> affected paths -> executed proof -> remaining gaps

| Requirement | Affected paths | Executed proof | Remaining gaps |
| --- | --- | --- | --- |
| Admit a credential containing the required read scope plus an unused write scope | `MiroInstallationV1`, token-context decoding, `verify_context`, authority digest | 33 source tests pass. New tests admit `boards:read` + `boards:write`, reject missing read, and assert that both bootstrap and acquisition issue only GET requests | The credential itself retains provider-side write capability; this lane does not prove least-privilege credential issuance |
| Discover without per-board operator selection | token bootstrap, team-bound board enumeration, live runner generation transition | Token context derived the team/user; one offset page reported one unique, team-consistent visible board; the runner derived the acquisition authority automatically | Visible enumeration is not provider-certified complete team inventory; the current bounded authority admits at most 100 boards |
| Preserve exact provider bytes before progress | Miro capture commands, S3 V3 custody, Kafka raw publication, checkpoint advancement | Two discovery pages and five acquisition pages were sealed. The acquisition page digests are in the proof artifact; all three canonical lineage objects independently passed MinIO HEAD/readback checks | No crash was injected during this live run; provider-free restart/custody ordering remains the recovery proof |
| Normalize and durably deliver every admitted semantic record | Miro raw normalizer, normalized/control Kafka topics | Five acquisition pages produced five controls and 61 normalized envelopes. Kafka end offsets after the run were raw 7, normalized 61, control 7 and DLQ 0 across their partitions | This bounded run does not qualify sustained load, quota behavior or a continuously supervised worker |
| Store canonical Evidence in PostgreSQL | bounded Miro authority, Evidence adapter/coordinator, Evidence ledger | Independent SQL readback found one Miro source descriptor, 61 distinct source items, 61 distinct Evidence IDs, 61 normalized-delivery receipts and zero quarantines | The run produced current snapshots only; it does not establish board history, deletion, revocation or Latest Update history |

## Content-safe live inventory

- Credential team digest: `d698f4cec9b000fc2a94a56e677b45182731452d1058b8a4d85a286d97f1ebdc`.
- Credential user digest: `696d3f0a9312e8bfd84122c68ac431100de361f5adda037abc2fe234ef9865ae`.
- Visible board count: 1; board identity digest:
  `a490fa697e770269e652c89053992308e3962bbad86cd10f6c814e3035b63420`.
- Canonical records: one board plus 60 supported items = 61 Evidence rows.
- Canonical raw-lineage objects: 3; independent key-set digest:
  `4392ef4ad15999d7a0743c055c02f0909b5bcf29becd816d60f2ee1eb92fd0c4`.
- Proof artifact:
  `docs/reports/artifacts/native-ingestion-live-testing/miro-20261106.json`, SHA-256
  `5d02774fd81dafa802b153fcd3217a1713bf3b466fc80be58cd75470eefb6032`.

No provider payload body, board name, item content, token, database password or object-store
credential is present in the artifact or this report.

## Failed attempts retained as engineering evidence

1. The first runner attempt stopped at token context with HTTP 406 before custody or database
   mutation. Root cause: Miro JSON endpoints rejected `Accept: application/octet-stream`. The
   source client now uses the shared JSON GET boundary while preserving its exact raw bytes.
2. The second attempt completed token validation and then stopped at Kafka readiness before source
   acquisition. The persistent cluster predated the bounded-source topic additions. Only the three
   missing Miro topics (`normalized`, `control`, `dlq`) were created, with three partitions and
   replication factor one; the existing raw topic, containers and volumes were preserved.
3. The retained successful run started at `2026-11-06T14:40:54Z` and used a fresh tenant/source
   namespace. It did not run or resume any model workflow.

## Lifecycle accounting

- Added: a source-namespaced live qualification runner, this report and a content-safe proof
  artifact.
- Modified: Miro scope validation, fixed JSON GET acquisition, credential-owned token-context
  bootstrap, public exports and focused tests.
- Superseded: exact-equality scope admission and binary content negotiation for Miro JSON reads.
- Retired/deleted: nothing.
- Preserved: historical migrations and receipts, the existing PostgreSQL/Kafka/MinIO containers
  and volumes, disabled/configured-board application behavior, raw custody contracts and all
  authorization/publication rejection controls.
- Deferred: production supervision, sustained restart/load/quota qualification, provider-certified
  team completeness, more than 100 visible boards, unsupported item semantics and deletion/access
  lifecycle proof.

## Scoped gates

```text
python -m pytest -q tests/connectors/test_miro_native.py
33 passed

ruff check scripts/run_miro_native_live_qualification.py \
  src/fyralis/connectors/miro tests/connectors/test_miro_native.py
All checks passed

mypy --strict --follow-imports=silent \
  src/fyralis/connectors/miro/native.py scripts/run_miro_native_live_qualification.py
Success: no issues found in 2 source files
```

The shared learning ledgers were deliberately not edited in this lane; the integration owner will
reconcile them after all source tasks finish.
