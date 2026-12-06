# Independent extension QA Lead review — component and installed checkpoints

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
