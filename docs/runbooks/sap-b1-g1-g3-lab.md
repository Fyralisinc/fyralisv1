# SAP B1 G1–G3 lab verification

Scope: fabricated local Service Layer data through the existing native owners. Real SAP releases,
database engines, hosters, accounts and customer acceptance remain unqualified. The partner profile
checker still requires genuine partner declarations; do not feed it fabricated approvals.

## Existing transport versus verified coverage

`SapB1SyncRunnerV1.run_cycle()` retains its original behavior. Its `completed_resources` means the
native transport cursor reached a terminal page; it does not establish complete business data.

For the explicit controlled-extract lab path, use `runner.run_verified_cycle(controls)`. The result
has separate `transport` and `coverage` fields. Only `coverage.verified_collection_eligible` means
that the selected installation's captured inventory/content matched its declared controls at the
observed native state. No coverage report grants source permission or authorizes publication.
Future business consumers must repeat ordinary native authority/publication fences.

Each frozen `SapB1CoverageControlV1` supplies:

- The exact approved native installation and resource, including generation, authority digest,
  lane and historical range. CompanyDB/display labels do not replace opaque source identity.
- The expected scan-start cursor version, aware reporting cutoff, independently attested stable
  extract/window reference and control reference. Reporting cutoff need not equal capture time.
- An independently specified ordered tuple of native record-key strings and canonical content
  SHA256 values. Source numeric keys retain numeric order before conversion to strings. An empty
  tuple is affirmative expected empty membership; `None` is unknown.

Do not build these expectations from the verifier's results or from captured bytes being checked.
Lab tests use separately specified literal controls or the independent checked-in simulator corpus.
Real controls require an agreed extract protocol/data owner and real qualification.

The verifier checks original command/receipt binding, exact raw-object key/length/digest, native
cursor/page continuity, bounded decoding and member/content equality. It reads no SAP credentials
and makes no provider contacts. A reserved refresh slot blocks reuse of an older terminal scan;
partial scans never silently fall back to yesterday's verified set. A final registry and all-resource
status check detects local progress, withdrawal and new selected aliases during raw reads.

| Outcome | Meaning / correction |
| --- | --- |
| `incomplete` | Current scan is unfinished, refresh is reserved, shutdown occurred or native progress changed. Recover the existing attempt/receipt and rerun explicitly. Do not reset allowances. |
| `unreconciled` | Missing controls, stale scan start, mismatched members/content/order or incompatible cutoffs/windows. Correct the independent control or obtain a consistent extract; do not publish a verified total. |
| `verified_under_declared_controls` | Exact captured membership/content matches the declared controls for one installation and compatible selected-resource cutoffs/windows. This is not independently authenticated remote completeness. |
| Native authority/integrity refusal | Correct source authority, installation binding, range or retained raw-object custody through its existing owner. No report can waive the refusal. |

Reports expose observed metadata/counts/digests and fixed reasons, never raw record content or
credential/control bodies. Observed zero is not verified zero unless the state and independent
controls establish it. Cancellation flags are ordinary source content; missing rows never issue
Evidence deletion/retraction. Changing endpoint/company/source/generation or reusing stale controls
is fenced. An identical silent SAP backup restore cannot be inferred from identical inputs and
requires independent successor/history attestation during REAL qualification.

## Explicit upstream access withdrawal and restoration

The internal authorized operator action is
`set_sap_b1_collection_access_v1(connect, expected, resource="Items", enabled=False,
operator_id=..., reason=..., now=...)` in `app/sap_b1_authority.py`.

Call it after reported upstream permission loss, including a control mismatch identified as access
loss. It atomically disables every existing supported alias/lane of that collection, fences leases
and writes resource-scoped pause audit events. Ordinary old Evidence reads and claim/ACK paths then
refuse it; unaffected collections retain access. It neither creates resources nor changes raw
bytes, cursors, provider allowances or installation-level pause/disabled state.

Restoration is a separate explicit `enabled=True` decision after the operator has independently
validated upstream permission. It records resume events without reviving old leases or opening
unknown scope. Repeating the same decision is idempotent. This is a manual withdrawal protocol,
not automatic SAP record-level permission mirroring or discovery.

Forward migration 064 expands the existing audit constraint to allow paired resource/lane fields
for pause/resume. Global events and cursor-reset constraints are preserved; historical SQL remains
immutable. Apply through the normal migration bundle and exact hash lock. No production migration
or activation is authorized by this lab runbook.

## Recovery and proof commands

Confirmed custody with an interrupted cursor handoff completes through the existing native
`advance_cursor`, under fresh lease/resource/generation fences, without re-reading SAP or raw
storage. Downstream normalization still needs the retained original object and its integrity;
an unavailable object is never reconstructed from a new provider observation. Successful GET plus
failed Logout retains its cleanup condition and native pause until explicit correction.

The complete four-resource lab witness uses the existing ephemeral native infrastructure:

```sh
PYTHONPATH=src:. .venv/bin/python deploy/local/erp-core/run.py \
  --receipt /private/lab-native-receipt.json -- \
  .venv/bin/python -m pytest -q tests/e2e/test_sap_b1_lab_verified_cycle.py
```

Run source-isolation witnesses in a separate fresh infrastructure invocation. Newly created Kafka
consumer groups start at retained raw messages; two independently approved fixture installations
must not accidentally consume each other's unbound messages as their intended first page. Keep the
normalizer's foreign-source rejection intact rather than changing production behavior for a test.

The [execution report](../reports/sap-b1-g1-g3-lab-20261205.md) owns exact executed nodes, source
pins, independent QA, failed/corrected attempts and retained limitations. CI and the previously
deferred ERP performance/capacity work remain untouched. No model inference, recurring service,
Think or route activation, SAP writeback or real credentials are needed for these lab proofs.
