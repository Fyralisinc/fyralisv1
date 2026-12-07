# Independent extension QA assessment

The component checkpoint below is preserved as interim history. The final independent decision
and its additional native/cutover/installed evidence follow it; initial Items acceptance is unchanged.

2026-12-06. Status: **IN PROGRESS**, not final extension acceptance. Lead actual session
`01a249cc-4b88-7781-b0b6-a69a9f81c581`, latest reviewed turn
`01a24ae3-a6f7-7091-a70f-b10be7621bbb`: `gpt-6.1-sol` / `medium`.
QA worktree branch `test/sap-b1-extension-qa-20261206` starts at `15598fd1`; inspected later
donors with Git object reads and persistent receipts, without modifying shared runtime.

## Database/HANA/schema independent review

Reviewed actual 730-line new test plus 133-line report in donor
`91db3a5c11e8b9d565eeb8f0bef4c84ad182959c`, frozen runtime `15598fd1`, integrated as c902c44e.
Literal metadata, field lists, binary key order, independently rendered fixed queries, vendor rows
and separate semantic expected objects do not import implementation fixtures or derive expected
values from the manifest/mapper. Actual spawned V2 reader/supervisor executes. Coverage includes
all four resources/two dialects, header/child sentinels, bounded documents, precise Decimal19.6,
null/native date conversion, selected metadata, wide-table selected catalog predicates, hostile
bound continuation, fresh child authority, timeout/cleanup/EOF/unsent-permit paths and correction.
Inert package/native/trust files instrument HANA/ODBC import/pin/readiness; no actual client executes.

Lead inspected gate/independent/corrected/wide XML and nested before/after manifests under
`.sap-b1-ext-runtime-20261206/qa-db-15598fd1`: exact current gate **55 passes**, initial independent
**20 passes / 14 failures**, corrected **34 passes**, separately added catalog **2 passes**; zero
skips in successful receipts. No single final 36-case result is claimed. Gate's 8,255 existing
tracked inputs are unchanged; only a newly authored unexecuted QA file appears afterward. Each
independent/corrected/wide run has exact 8,256-file equality including its QA bytes. Lead AST review
finds only header/expected Orders CANCELED C→Y correction; existing 34 bodies/setup remain identical
after adding two wide-table cases. Original QA oracle failures/source/log/traces remain retained.
Conclusion: donor suitable as OFFLINE reader/factory/schema evidence; ENGINE grants/TLS/conversion,
HANA CLIENT_IMPORT, native custody/app and cutover remain separate obligations.

## Production COM-kernel/IPC independent review

Reviewed actual 515-line new test and 107-line report in donor
`9d69e3820cd49de42ca03a2d0851c0be177c9b3f`, frozen runtime c902c44e, integrated as 9777f1f8.
Independent ordinal/null-flag metadata and rows exercise the SAME production ComSession, row
materializer, metadata validator, query renderer, GetByKey checks and projector through compiled
V2 IPC. Activation/provider facade alone is fake; this is not finished-page callback injection.
Literal four-resource/two-engine semantics, ninth sentinel, Unicode, decimal/null/date/enum/children,
registration deviations before secrets, authority through cleanup, artifact pins, nonexecuting
readiness and closed phase/write attempts all include corrected positives. Expected common values
are authored independently; production manifest hash is used only for the required request binding.

Lead inspected original XML/log/manifest: independent **44 passes / 27.018s**, existing protocol
**31 passes / 31.500s**, existing console **26 passes**, separate receipts. All 19 source hashes
in source-runtime-manifest.json independently match exact c902c44e Git bytes; QA source hash matches
the donor. Own Release DLL322a0ba9, protocol Debug2de3dfcf and historical specialist33a627ca remain
explicitly distinct artifacts. No unchanged prior body was replaced and no new runtime defect was
demonstrated. Conclusion: suitable OFFLINE production-algorithm/IPC evidence. Windows registry,
DLL loading/RCW/STA, actual SDK Variant/cast fidelity, login/license/account permissions remain NOT RUN.

Root's separate current legacy DI gate covers the V1 producer affected by the shared `_Pipe`
cleanup-transport change: 54 cases pass, zero skips/errors/failures on 9777f1f8, immutable helper
33a627ca. Lead inspected `root-legacy-di-9777f1f8/legacy.xml`: JUnit43.471s, console43.58s reported
by root. The four owner/test source-before/after maps are retained. This is a distinct full-final
V1 gate, not the historical combined64 or affected28 subset, and is justified by the shared producer.

## Installed composition and packaging review

Reviewed runtime integrations 991795ee/1d0aa111, installed_proof.py and actual private receipts in
`.sap-b1-ext-runtime-20261206/runtime-packaging`. Initial composition XML **41 passes** and final
deployment XML **49 passes** are separate checkpoints. Lead matched all six final runtime source
pins to actual 1d0aa111. All 15 installed helper source hashes equal their source-build counterparts;
shared projection manifest is `01ed44ddeb78cbb2925a02f4ec1f592a4d517e2ad8578d10bc3c4f1460b980d4`.

Installed proof excludes checkout imports and asserts actual installed module origins. Provider
readiness succeeds while SDK observation/provider fixtures are inaccessible, rejects wrong helper
pin, then actual compiled production ComSession automation yields 32 records/four pages for each
resource. Explicit pyodbc5.5.0 import afterward establishes CLIENT_IMPORT only. No HANA/SAP COM
import occurs; HANA import remains license-held. This is installed read/composition proof, not a
native custody/canonical/ordinary app run or Windows/SDK/ENGINE/REAL qualification.

## Remaining independent acceptance gates

Whole-repository architecture remains red: root reports 125 inherited baseline findings → 123
current with no added path/message multiplicity, without weakening baseline. Facade Ruff retains
93 inherited diagnostics. These are scoped preservation results, not global green claims.

Tester 3 is resumed under this hierarchy and verified the requested model. Agreed scope is actual
fake-vendor DB and production COM algorithm → existing TLS/KMS S3/Kafka/native cursor/canonical/
grounding/ordinary app reads for all four resources, independent SL semantic parity, current native
cached-authority/cleanup-pause recovery and actual approved cutover/rollback. Existing 29 native
authority/CAS checks are separately attributed and reusable only with exact source/body pins.
Final source/cutover freeze and serial topology execution remain master-coordinated. No arbitrary
concurrency, performance or production claims follow. No second cursor/custody/canonical owner,
schema change, automatic fallback, business write, scheduler or VPN is selected.

## Ten-field handoff

1. Package: independent QA1/QA2 donor and installed evidence acceptance review.
2. Inspected: actual 730/515-line tests, reports, original/corrected XML/log/source manifests and
   installed proof script/artifact receipts; named runtime source integrations.
3. Changed: this new QA review only; shared source/status/learning records untouched.
4. Decision: bounded donor/component/kernel/installed evidence suitable; final extension IN PROGRESS.
5. Tests added by Lead: none this turn.
6. Tests executed by Lead: none; source/AST/XML/hash reads only, no duplicate unchanged checks.
7. Results: exact pin/body attribution verified; no new defect identified in reviewed scope.
8. Failures: original Orders-enum QA failures and historical scope limits retained; one exploratory
   guessed missing filename was a read-only inventory error, not an executed runtime failure.
9. Blockers: final all-resource native/parity/cutover/rollback and installed/full integration proof;
   actual CLIENT_IMPORT(HANA)/ENGINE/SDK/REAL and release prerequisites remain separate.
10. Pins/custody: exact commits/manifests above; no Lead PG/Docker/model/SAP/client install/import,
    credential access, source copy or proof resource created. Root owns cluster and integration.

CI and held ERP3.507275s/2s work remain untouched. No push/PR. Prior accepted initial Items scope
and all original failed evidence remain preserved, without promotion to the broader extension.

## Final independent decision — 2026-12-06

**ACCEPTED — DEFINED OFFLINE EXTENSION LAB PROFILE COMPLETE** on frozen production source
`f8990f1cbdf013415c8f4672da315e65bd4ae894`. This accepts implemented HANA/COM algorithms under
the documented fake-provider/automation boundary, four-resource mapping/native ingestion,
bounded explicit cutover/rollback and installed Linux-role artifacts. It is not actual engine,
Windows SDK, real SAP company or production deployment acceptance. Windows Python file-based
CLI remains unsupported; larger-history cutover beyond the declared bound refuses. These are
explicit engineering profile limits, not silently satisfied qualification requirements.

Lead's final actual turn `01a24b13-0936-7d60-9d57-6fb11cf0a6a8` again records
`gpt-6.1-sol` / `medium`. All three independent testers have reported and their actual source,
oracles and receipts were reviewed. Final QA3 donor is
`f24090b13db9b61d0249117407d9b89a9064303d`, integrated by root as c48bb6d2. No demonstrated
unresolved critical security/integrity defect remains in this defined profile. Root retains final
engineering integration and resource/record ownership. No tests were rerun by Lead for totals.

## Final actual-source and oracle review

Lead read all 487 lines of the new application cutover owner and all 1,224 lines of the independent
QA3 native test, plus its ten-field report and installed_proof.py. Actual fake-vendor DB worker and
compiled production ComSession query/materializer/protocol execute; no completed-page callback
stands in for either backend. Separate source rows, semantic dictionaries, SL property dictionaries
and JSON/member hashes are independently authored. Literal null/Unicode/Decimal19.6/date/enum and
parent/line identity are checked through issued application originals. Nine headers force 8+1 pages.

Cutover assesses retained exact raw history only after paused/quiescent cursor/attempt/lease state;
requires exact output stream, canonical/control/grounding terminal receipt and declared scope/profile/
membership/projection compatibility. Activation stages all resources through existing native owners
in one shared backend transaction/savepoints. The acquisition state constructor changes only import/
annotation to accept an existing context manager; executable constructor body and other state methods
remain unchanged. Existing CAS/authority laws remain the owners, with no new schema, checkpoint,
cursor, canonical writer or source connection. Invalid operator preflight precedes mutation.

Independent actual-worker cases persist 36 wrong-topic quarantines and prove they cannot falsely
drain pending SAP publication; explicit resume/correct topic then drains. A real successor resource
INSERT is interrupted: rollback preserves predecessor pause/token and zero successor grants, then
the SAME assessment retries successfully. Resume/re-pause invalidates stale assessment. Delayed old
executors/raw/canonical/app release is fenced without old SL/source contact; retained bytes remain.
Newly approved rollback preserves source keys/history; exact `/U_Keep` loss refuses until consent.

Root's original operator/topic/staging REDs and explicit corrected positives remain retained, as do
QA3's import-only initial cutover and wheel installer PATH failures. The same built wheel was resumed
offline without rebuilding. These QA setup errors did not execute source reads or alter production.
Global architecture remains red at 123 inherited findings versus baseline125, with no added
path/message multiplicities; facade Ruff retains93. No baseline or historical SQL was weakened.

## Final evidence independently inspected

All paths below are private persistent receipts under `.sap-b1-ext-runtime-20261206/qa-native`,
unless another root is stated. JUnit time and full wrapper time are deliberately distinct.

| Proof | Exact receipt/result | Meaning |
| --- | --- | --- |
| Actual DB/COM SQL profiles → native/app | `reader`: 1 pass, zero skips; JUnit82.921s, wrapper91.482s | Two methods × four resources × nine records, 16 captures, 72 canonical/grounded/issued originals, independent SL parity and receipt-only authority recovery |
| Four-generation actual source cutover | `cutover-corrected`: 1 pass, zero skips; JUnit164.655s, wrapper171.204s | DB-SQL → COM-HANA automation → actual TLS SL richer rollback → DB-HANA-shaped vendor; 144 observations, 36 stable logical keys, 32 captures |
| Initial cutover attempt | `cutover`: 1 import-only failure, JUnit5.358s, wrapper12.099s | Preserved QA import error before source execution; never relabeled passing |
| Final installed wheel | `wheel-final/{receipt,execution-receipt}.json` | Exact f899 wheel, 576 Fyralis module origins under installed site, four resources each 8+1 records, eight credential resolutions/112 authority callbacks; no optional client import |
| Pending boundaries/history | alt-runtime `native-cutover-pending-boundaries`: 5 pass, zero skips; JUnit62.997s, wrapper68.570s | Four missing-boundary cases plus repeated four-resource positive after fixture extraction, not additive positive coverage |
| Operator/atomic/topic corrections | alt-runtime `native-cutover-atomic-corrected`: 6 pass, zero skips; JUnit17.430s, wrapper23.460s | Operator3 + atomic staging2 + exact-topic drain1; not six CAS cases |

Lead independently checked source before/after map equality for reader8,268 and corrected-cutover8,270
tracked+QA inputs, and the final wheel8,270 inputs. Original reader test bytes remain an unchanged
prefix; corrected donor QA SHA256 is
`071591cf06a0b0d6c5d0ac8b04a04094dba8dc66e5d101da479343742004f365`, matching executed source.
Critical cutover/state/DB/DI/manifest file hashes match actual f899 Git bytes. Root29 retained
authority/CAS proof reuse has explicit AST-body/constructor-annotation attribution, separately from
new actual atomic activation tests. No unchanged 29-case rerun is invented.

Wheel SHA256 `1f3c62932405de2448a82630668b85d4bed43af98a87a927c7e891a9e13c2106` independently
matches its file. All 15 packaged helper source/project/docs assets match both recorded hashes and
actual frozen Git bytes; cutover/runtime/shared manifest inside the wheel also match f899. SDK or
compiled helper vendor binaries are not distributed in that wheel. Earlier installed32/resource
proof and pyodbc5.5 CLIENT_IMPORT remain separate historical/current-component receipts.

Pending raw proof recovers original retained object without new provider/credential read; pending
grounding completes through the actual worker; pending empty control requires durable control
receipt before affirmative zero cutover. All correct explicitly. A real 257-capture history refuses
before any partial audit/object read and retains all history/cursor/attempt state. This is a bounded
lab audit, not large-history or sustained-capacity qualification. Root's five/six exact source-pin maps
are unchanged and their actual cutover/state hashes match f899.

## Acceptance boundary, cleanup and closeout

OFFLINE A4 algorithm/profile engineering, MAP-01..03 four-resource semantic/cutover and OPS-01/03
declared Linux installed-role scope are accepted by this review. OPS-02 outbound topology remains
unselected. HANA CLIENT_IMPORT remains license-held; actual SQL/HANA engine/catalog/TLS/grants/type
conversion, Windows COM activation/registration/RCW/STA and SDK Variant fidelity/licensing/company
access remain NOT RUN. REAL partner/customer/Finance/operational acceptance and original release
prerequisites remain open. Declared visibility/cutoff/stable extract references do not establish
observed SAP ACLs, replica consistency or silent-restore detection. Deterministic tested interleavings
are not arbitrary concurrency stress. Native timings do not close held ERP3.507275s/2s performance.

Each of three QA3 topology attempts records exact owned DB name/OID with post-catalog absence.
Before/after all79 preexisting container inventories match; both cutover attempts'14 network
inventories match. New owned containers/networks are absent. Initial preflight protected all actual
preexisting IDs/names/states and mutated none. Native supplemental five/six DB target catalogs and
temporary-role catalogs are empty afterward. Root reports final owned PG17 catalog is only defaults,
zero other clients and smart shutdown; Lead performed read-only proof review only. Donor branches,
failed receipts and immutable artifacts remain retained. No company database copy was made.

Final ten-field amendment: (1) package: final independent extension acceptance; (2) inspected:
actual final source/test bodies, original/corrected XML/pins/retirement and installed wheel;
(3) changed: this owned assessment only; (4) decision: defined OFFLINE profile accepted;
(5) new Lead tests: none; (6) executed: read-only source/AST/hash/XML checks, no duplicate suite;
(7) results: all stated intended paths and corrections pass at their exact levels;
(8) failures: original RED/setup/profile limits retained; (9) open: actual client/ENGINE/SDK/REAL,
Windows Python CLI and larger-history limits above; (10) custody: exact named pins/donors/receipts
and retirement reviewed. Root owns shared final records/integration. QA branch is clean after this
documentation commit; no push/PR or further permission needed for the completed local scope.
