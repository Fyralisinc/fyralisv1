# SAP B1 G1–G3 QA Tester2 — bounded G3 audit

Recovery note 2026-12-06: historical authored content recovered from the exact authorized session log. Temporary worktree and full receipts disappeared. Referenced compact red/TLS/audit JSON was recovered from original tool output; the corrected-green summary survives but its full manifest does not. Historical commands and pass claims below were not rerun during recovery. Current persistent branch is `test/sap-b1-g123-lab-20261206`; final source-frozen proof remains required.
Date: 2026-12-05. QA checkout `/tmp/fyralis-sap-g123-qa-20261205`, baseline
`bb9a0d06`, branch `test/sap-b1-g123-lab`.

## scope

Independent DATA-01..07 LAB coverage audit only. No implementation, speculative API tests,
commit/push/PR, shared-record changes, schema/migration/dependency changes, allowance reset,
live SAP/real credentials, models, CI, G4 performance or G5 business mapping. REAL remains pending.

## inspected

Read repository AGENTS/git workflow and relevant current SAP journey/decisions/TODO/learnings,
complete amended main plan and main G1–G3 execution report. Main documents supply requirements;
all runtime/test inspection uses the QA checkout exclusively. Inspected native acquisition history,
SAP executor/native acquisition tests, sync owner/tests, simulator paging witnesses, normalizer
and adapter tests. Existing meaningful assertions are reused rather than duplicated:

| ID | Existing exact witness inspected | What remains unproved by that witness |
| --- | --- | --- |
| DATA-01 | `test_top_eight_is_only_a_subset_and_empty_page_is_not_a_collection_proof` checks terminal top8 is a subset and empty skip32 while32 records exist | Native evaluator independently verifies full exact membership/content; affirmative empty versus absent oracle |
| DATA-02 | `test_object_first_failure_recovers_from_immutable_bytes_without_new_contacts`, `test_changed_bytes_conflict_preserves_cursor_then_original_object_recovers`, Tester1 confirmed-receipt regression | Coverage remains incomplete during pending custody/reserved refresh; corrected full native evaluator/app consumer proof |
| DATA-03 | `test_mutable_skip_paging_does_not_claim_complete_snapshot` checks31members, missing A-009,12contacts, zero sessions for v1/v2 | That fixture models removal; independent insertion/edit/overlap and equal-count content mismatch controls at evaluator |
| DATA-04 | Sync `completed_resources` reports transport terminal resources only | Exact aware cutoff/control-window agreement across resources; old verified set cannot masquerade as current |
| DATA-05 | `test_exact_credential_free_replay_udf_cancellation_honest_authority` checks equal normalized replay, content and raw lineage; native acquisition recovery preserves contacts/custody | Native repeated-scan versus exact-replay observation identities and evaluator duplicate detection |
| DATA-06 | Same normalizer witness asserts canceled Orders/Invoices stay content and no source ordering/predecessor is invented | Full native absence/cancellation/access-loss/deletion distinction with retained old Evidence; no automatic deletion |
| DATA-07 | `test_adapter_rejects_source_and_active_authority_mutations`; native generation denial tests | Coverage source/endpoint/config/generation mismatch refusal and restore/clock-regression conflict; no history bridge |

These are inspected assertions, not independently executed passes or closure of entire IDs.

## changed

Added this audit and `tester2-sap-g123-audit-20261205.json` with inspected-source SHA256 pins.
No test file added: final data API is pending architecture approval. Existing QA-owned untracked
Tester1/lead files were preserved. No producer, consumer, runtime wiring or historical proof removed.

## decisions

Use current `cycle_attempt_history`/`completed_cycle_attempts` as history owners. History is not
coverage authority by itself: `cycle_attempt_history` selects completed attempts; after first-refresh
failure before prepare, an old terminal cursor can remain while a provider slot is consumed.
`test_completed_live_cursor_idles_without_provider_and_refresh_admission_is_cursor_last` already
asserts exactly this state: unchanged terminal cursor and slot1. The future evaluator must use
fresh native status including `provider_attempts_for_cursor`; a reservation/partial latest scan must
remain incomplete and cannot fall back to old verified coverage. Read current authority/status
before raw access and again after it; concurrent progress/revoke must prevent verified publication.

The following independent literals are proposed controls for approved API tests, not new API design
or executed results. Exact literal bytes are the oracle; never derive expected content from evaluator
output, normalized output or production fixture-generation helpers.

| Control | Independently declared input | Required expected outcome |
| --- | --- | --- |
| Complete | `b'{"value":[{"ItemCode":"QA-A","ItemName":"Alpha"},{"ItemCode":"QA-B","ItemName":"Beta"}]}'`; exact members QA-A/QA-B and per-record literal content | Verified only with exact custody SHA256/length, decoded membership/content, contiguous completed scan and supplied stable-extract/control references |
| Affirmative empty | `b'{"value":[]}'`, explicit independent expected empty membership, affirmative control reference | May verify zero; identical bytes with missing oracle remain unknown/unverified |
| Partial/extra | Omit QA-B, or add QA-C against the same expected QA-A/QA-B set | Unreconciled; count alone cannot validate |
| Same-count edit | Change literal Beta to Changed while retaining both IDs | Unreconciled despite equal count/membership |
| Duplicate/overlap | Repeat QA-A on same or later page, including differing content | Cannot verify by deduplicating to expected IDs |
| Integrity | Add one trailing byte, truncate bytes, or mismatch retained receipt length/hash | Refuse/unverified before content coverage claim; original retained bytes unchanged |
| Cutoff | `2026-12-05T00:00:00+00:00`, stable extract `qa-extract-01`, control window `qa-window-01`, expected start cursor version0 | Exact declared compatible controls required; naive/missing/different cutoff/window cannot verify combined resources |
| Freshness race | Reserve first refresh slot before prepare, or advance/revoke while raw reader runs | Incomplete/refused; no fallback to previous terminal verified scan |
| Source successor | Same native IDs under another tenant/source/install/generation/digest/endpoint/resource/lane | Refuse continuity; preserve old receipts/observations rather than bridge history |

## commands

Read-only `rg`, `sed`, `cat`, `git status --short`, `git rev-parse --short HEAD` and source SHA256
capture; report/receipt write; `git diff --check --` for this report. No pytest invocation: API/source
not ready and audit-only handoff explicitly requested. No database or infrastructure created.

## results

Bounded audit completed. Existing native failure witness directly establishes the old-terminal/slot1
trap; simulator and normalizer witnesses provide scoped reuse without equating transport completion
or exact replay with verified full coverage. Final native data consumer tests await approved API and
promoted frozen source. No passing test count is claimed.

## failures

No application check executed, so no new red/green classification. One exploratory filename search
for `tests/app/test_sap_b1_source_isolation_postgres.py` found no such file; it supplies no evidence.
The existing native confirmed-receipt raw-refetch failure remains Tester1's separately owned receipt.

## blockers

Approved final data API and complete implementation source freeze/promotion into QA are pending.
Requested readiness through QA lead; no mixed main/QA imports or invented placeholder tests.

## evidence

`tester2-sap-g123-audit-20261205.json` records baseline and inspected-source hashes. Main amended
plan and master lab report are requirements only. Native witness execution/cleanup belongs to the
original receipts; Tester2 created no synthetic database and performed no cleanup operation.

## status

AUDIT COMPLETE; DATA-01..07 EVALUATOR PROOF PENDING. Idle for progressive Tester3 and later
resume on approved frozen source. No commit/push/PR. Learning records unchanged because this
bounded independent audit is owned by the QA report and shared records are master-owned.
