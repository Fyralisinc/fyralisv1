# Tester3 independent native QA — final scoped assessment, 2026-12-06

The independently demonstrated canonical profile/content security defect is corrected on frozen
`9b61331be1fc2948af289c8f733dbac70563f7f1`: final source-held execution passed **36 tests, zero skips**.
An appended, separately source-held run passed **four normalization/grounding withdrawal cases, zero
skips**, closing the previously disclosed CORE-02 interleaving gap without rerunning the original 36.
Four retained Service Layer replay/canonical resource cases also passed. This is **OFFLINE** scoped
native proof. QA Lead/master own consolidated CORE acceptance; ENGINE/SDK/REAL, A5/A6 and production
readiness remain separate. Original failing source `0c0beeea` and every failed receipt are preserved.

## 1. Work package

Independent CORE-02..05 Items authority, recovery, declared-control coverage and retained release
limits for `database` and `di_api`. Master owns full encrypted S3/Kafka execution and integration.
A5 four-resource mapping/cutover and A6 packaging remain later packages, outside this checkpoint.

## 2. Files inspected

Repository AGENTS, git workflow, complete December 6 plan and execution directive, QA strategy,
current learning records and applicable December 5 partner release constraints. Reviewed acquisition,
ERP completion, native state, extraction, normalization, canonical adapter/capability, authority,
grounding and coverage owners; existing native PostgreSQL, coverage, authority and demo app helpers.
The supplemental grounding cases reuse the actual registration/finalization boundary demonstrated by
`tests/app/test_sap_b1_grounding_postgres.py::test_fresh_pause_between_registration_and_finalization_denies_then_recovers`.

Actual session `01a24a32-ef34-7131-963a-7ef04e9e13c5`, agent `/root/alt_qa_lead/tester3`, latest verified
turn `01a24a50-3e77-7631-b800-e621c05c5fb9` records `gpt-6.1-sol` / `medium`. This is observed metadata.

## 3. Files changed

Only owned `tests/connectors/test_sap_b1_alt_qa_native.py` and this report. No runtime, schema,
migration, shared fixture, source implementation or learning-record edit. Shared records are
master-owned. Runtime evidence is retained outside Git under
`/home/prajwal-adhikari/Desktop/saurya fyralis/.sap-b1-alt-runtime-20261206/qa-native*`.

## 4. Decisions and independent oracles

The test authors its own method profiles, six-field Item inputs and separate literal expected JSON.
`AvgPrice=17` deliberately exercises an exact decimal serialized as an integer token. Expected
membership/content controls hash literal JSON with the standard library; no mapper/output produces
the expected values. Case-distinct `A`/`a`, Unicode, exact membership/order and an independently named
stable fixture are explicit. The canonical challenge retains genuinely broad native Items/Orders
grants and exact registered producer versions/ingress under an Items-only approved profile.

Observed fault hooks are executor `response`, completion `prepared`, `custody_confirmed` and
`receipt_persisted`; test wrappers inject lost acknowledgements after native object put, broker
acceptance, cursor advance and canonical commit. No production hook or checkpoint store was added.
Receipt handoff must read neither source nor object; later normalization still requires retained bytes.

`cutoff_ref` remains an opaque attestation. A declared stable extract/fixture does not prove an
observed SAP snapshot, replica lag or an indistinguishable restored source.

## 5. Tests added

Owned independent nodes (each parameterized over both methods):

- `test_canonical_profile_and_typed_content_denied_then_integer_decimal_corrects`
- `test_stage_fault_preserves_slot_and_recovers_only_durable_original` (seven stages)
- `test_withdrawal_at_publication_stages_then_explicit_restore` (four stages)
- `test_literal_controls_case_keys_alias_cutoffs_pending_refresh_and_final_fence`
- `test_native_grounding_app_withdrawal_claim_ack_restore_and_canonical_replay`
- `test_unrepresentable_decimal_exponent_is_classified_and_valid_exact_bytes_correct`
- `test_equal_key_companies_and_successor_keep_history_but_fence_old_raw_canonical_app`
- `test_empty_alternate_scan_needs_affirmative_independent_zero`
- `test_typed_item_identity_mismatch_denied_before_metadata_then_corrects`
- `test_normalization_pause_after_retained_object_read_denies_canonical_then_restores`
- `test_grounding_finalize_pause_after_actual_registration_denies_then_redrives`

These challenge current public/native owners. They reuse the existing `Native`/connection factory and
actual grounding/app helpers, with in-memory raw transports for these scoped controls. They do not
replace master's full S3/Kafka CORE-01 witness. The file is larger than the usual review target because
the assigned single test owner contains independent inputs, canonical forgeries and multiple native
fault/authority boundaries; no production functionality is included.

## 6. Exact executions and retained receipts

All runs used `/home/prajwal-adhikari/Desktop/saurya fyralis/fyralisv1/.venv/bin/python`, `PYTHONPATH=src:..`.
Exploratory runs used `0c0beeea`; final runs used the named correction freeze `9b61331b`.
PostgreSQL admin DSN was read inside Python from the authorized PG17 state file
into the child environment, never printed. No Docker, engine, SDK, SAP, model or performance run.
Each receipt retains the full command, exit and elapsed time; XML records exact nodes where noted.

| Receipt prefix | Selected nodes | Observed result |
| --- | --- | --- |
| `qa-native-red` | original owned file | two harness failures: assertion derivation required trusted authority type |
| `qa-native-red-canonical` | original owned file | two harness reporting failures accessing absent success `.reason`; unauthorized canonical success already observed |
| `qa-native-red-canonical2` | `-k canonical` | substantive RED, two failures; eleven unauthorized Evidence rows per method |
| `qa-native-stage-coverage-first` | `-k 'not canonical'` at that source | 24 passed; seven stage, four withdrawal and one coverage case per method |
| `qa-native-red-final` (log/XML/receipt) | `-k 'canonical_profile or native_grounding or unrepresentable'` | two grounding/app controls passed; two canonical and two numeric-classification failures |
| `qa-native-company-app-first` (log/XML/receipt) | `-k 'equal_key or empty_alternate or native_grounding'` | six passed |
| `qa-native-final` (log/XML/receipt + pre/post manifests + immutable source) | complete owned module on `9b61331b` | **36 passed, zero skips/errors/failures**, 85.279s |
| `qa-native-retained-sl` (log/XML/receipt) | `tests/connectors/test_sap_b1_normalization.py::test_exact_credential_free_replay_udf_cancellation_honest_authority` | **four passed, zero skips**, 6.520s |
| `qa-native-interleaved` (log/XML/receipt + pre/post manifests + immutable source) | `-k 'normalization_pause or grounding_finalize_pause'` | **four passed, zero skips/errors/failures**, 13.605s; original 36 source preserved byte-for-byte |

Counts overlap and are not a coverage percentage. The explicit canonical acknowledgement-loss wrapper
and database-identity stdout recorder executed in the final source-held run. Earlier wrappers calculated whole-file hashes after
the child exited while tests were being extended; those pins can include later unexecuted additions.
The exact original RED-final source was reconstructed from retained session patches and its SHA-256
matches the recorded pin; it is archived as `qa-native-red-final-test-source.py`. Current source is
separately archived as `qa-native-current-test-source.py`; final executed bytes are separately archived
as `qa-native-final-frozen-test-source.py`. No test result is inferred from file presence.

## 7. Results

Independent RED confirmed a canonical authority violation for both methods: all eleven challenged
records became durable Evidence. The observer also accepted the malformed work, leaving metadata
head counts `(installation=1, scope=7, primary=2, item=4)` rather than zero. Full per-case outcomes,
including success versus `NO_ROUTE_COMPLETE`, are retained in `qa-native-red-final.log` and XML.
The same broad-grant/literal invalid inputs pass on the corrected freeze with **zero Evidence and
zero installation/scope/primary/item metadata heads**, then the exact integer-decimal Item succeeds.
The separate valid-content/wrong-identity case also rejects before metadata and permits correction.

The passed controls cover exhausted-slot preservation and explicit successor correction; original-byte
object/broker recovery without source refetch; receipt-only zero-read handoff; cursor idempotence;
withdrawal and explicit restoration; native grounding and issued ordinary app reads; fresh read/claim/
ACK guards; equal keys in distinct companies; generation fencing and retained history; affirmative
empty controls; exact member/content/order controls; mixed alias cutoffs; pending refresh and final
permission changes. Supplemental actual-worker interleavings close the initial normalization/grounding
gap: a raw reader pauses the native installation after reading retained bytes and before pure decoding;
the decoder emits untrusted normalized bytes, but the fresh canonical worker quarantines with
`source_authority_denied`, zero Evidence/grounding work/permission heads and zero app originals. Explicit
restore processes the identical normalized payload at a new delivery position, grounds and reads the
literal original. No source contact, cursor rewind or allowance reset occurs.

During grounding, the actual worker registers the collection object, then the test pauses immediately
before native `_finalize`. Both methods retain exactly one registered object, zero completion/reference
decisions and one `RETRYABLE_FAILURE`; app original release is denied. Explicit resume/redrive completes
the same work with one object/reference decision/redrive and an ordinary issued original read. Think
and outbox consumption remain off. These are deterministic tested interleavings, not an arbitrary
concurrency-stress claim. These are bounded OFFLINE native checks, not engine or sustained operation proof.

## 8. Failures and corrections

Canonical defects: foreign Orders under Items approval, missing ItemName, extra Hidden field, invalid
Valid enum, impossible date, truncated time, 257-character key, control character in key, integer
ItemName, string AvgPrice and boolean AvgPrice. Expected denial must produce zero Evidence and zero
observer metadata, retain native cursor/budget, then permit the exact integer-decimal Item.

The huge-exponent extraction token raised raw `decimal.InvalidOperation` on both methods instead of
the fixed `invalid_extraction` condition. On `9b61331b`, both independently reject with that fixed
classification and decode the original valid exact bytes successfully. The two test-harness
mistakes above were corrected without weakening the oracle and their receipts were preserved.

## 9. Remaining blockers and qualification limits

The master's named freeze was verified by execution. Canonical adapter and observer independently bind
approved resource, strict content and exact ItemCode identity. Retained Service Layer exact cold replay,
UDF/cancellation semantics and canonical adapter paths passed for four resources on the same candidate.
TLS/full encrypted S3/Kafka execution remains master-owned; no TLS test was run by Tester3. Existing
SL session/recovery/coverage/isolation assertions and immutable migrations remain preserved; this run
does not claim fresh execution of all historical suites. The initially disclosed normalization/grounding
interleaving gap is now covered by the four separately executed supplemental cases above. No production
hook, synthetic completed-grounding seed or migration was added to obtain that result. Credential-free
raw decoding intentionally remains possible while paused; fresh native publication/release is the fence.

Actual SDK/COM, official HANA factory, SQL/HANA TLS/grants/type behavior and SDK Double/null/decimal
fidelity remain explicit engineering/qualification gaps. No actual ENGINE/SDK/REAL qualification,
A5/A6 acceptance, partner access, package release or production readiness is established. Original
G4–G11/release prerequisites, CI hold and ERP `3.507275s` versus `2s` failure remain unchanged.

## 10. Source/runtime pins, resource custody and Git closeout

Branch `test/sap-b1-alt-qa-native-20261206`, initial base `0c0beeea`, final runtime freeze
`9b61331be1fc2948af289c8f733dbac70563f7f1`. Original coherent 36-test QA SHA-256 is
`17a8d55456dcd5ba5000633d99267c65541bd336130db8631f4084c46dfa2731`, identical before/after.
All **1,284** selected runtime/support file digests matched before/after; manifest SHA-256 is
`da5ce2332a51d3c16d425eb87be92440cdcd08e50d4c951ddbddd01d0b7d10c4`. Manifests include all tracked
`src`, migrations, native acquisition fixture/connection fixture and the actual demo app helper.
Original owned QA commit is `80c8bf5bd9635e4096858e13cb4d736b193f004f`. The supplemental four-test run
started from that commit with appended owned tests only; its original 36-test source is a byte-identical
prefix. Supplemental pre/post QA SHA-256 is
`d8e84616945cd30d17bb8cdc6f121d65b1506c9f90031c2ca8c2c19ad0d0e710`; all 1,284 runtime/support pins
again matched. Supplemental manifest SHA-256 is
`a75735efae882647dab0618d04aa588f3808a56d412ecd9a8575067faad47b64`. No source edits occurred during either
run; the complete appended source is retained as `qa-native-interleaved-frozen-test-source.py`.
Only the owned test/report are committed for master review. No push or PR.
No work was lost. Reconstructed RED source matches its retained receipt; all failed/corrected
observations listed above remain outside Git. No shared runtime was changed or infrastructure started.

Existing per-test fixtures create empty schema databases, record/check exact OID and clients, drop
only their owned database and verify absence. No full company copy was made. Earlier runs did not
emit database identities to the external receipt. The final recorder captured **34 exact database
names/OIDs**, and the post-process admin catalog check confirmed every owned target absent. No clients
were forced off. The supplemental run separately captured and verified retirement of **four** more exact
name/OID-owned schema databases. Master retains PG cluster lifecycle ownership. No owned database, container or worker
remains for Tester3. Runtime pins: CPython 3.12.13, pytest 8.4.2, psycopg 3.3.4, PostgreSQL 17.9
(Ubuntu 17.9-0ubuntu0.25.10.1), OpenSSL 3.5.6, Linux x86_64; these are not SAP/SDK pins.
Scoped Ruff format/check and whitespace checks pass. Shared learning records remain master-owned.
Owner action: review/integrate the actual two-file diff and consolidate the other independent QA,
concurrency and full-native witnesses. Final acceptance authority remains with QA Lead/master.
