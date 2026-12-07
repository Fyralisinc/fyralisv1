# Tester 3: offline G0 operations and reliability review

Date: 2026-12-05. Independent review; no selected partner.

## Scope

Review only the offline G0 checker input, fixed diagnostic and side-effect boundaries. No G1–G11 execution, broad suite, live SAP, credentials, model, database, production, CI, performance rerun or recurring activation. The QA Lead owns aggregate acceptance and any later source-pin mapping.

## Inspected

Read repository AGENTS, git workflow, the full hosted-ingestion plan, main's uncommitted execution register and relevant SAP journey/decision/TODO/learning entries. Inspected implementation checkout commit `4eb8b932d6d7070967ceba60f2ccb893aa312e42`: module SHA-256 `8cca372bcee7f0aa9c6615dc1bd783b3d5d0ce4f3a5977bb3274e06e27cc506f`, script `b815ea3226e6c05604d106c2c14d6cc65fe466e940a1c32ab5a2eb62c5412805`, runbook `503481d83c06c3a66e45184571631fe2f148f648ebaee79afd83740d8e44a07e`. Also inspected strict foundation Contract and native SapB1ConfigV1 validation. Subsequent public-facade import correction announced by QA Lead is outside these inspected module bytes; this review is predecessor evidence, requiring the Lead's final mapping.

## Changed

Only this report. No implementation, tests, fixtures, shared records or existing QA files modified. Temporary synthetic probe files, symlink and FIFO are automatically removed by TemporaryDirectory; bytecode writes disabled for probes. No commit or shared branch operation.

## Decisions

Keep findings bounded to offline declaration safety. A fixed `invalid_profile` rejection of a deeply nested top-level array satisfies rejection; `invalid_json` is also possible when parsing exceeds the process recursion limit. No claim of native lifecycle/grant activation, remote attestation, production support or complete-operation latency follows from these checks.

## Commands

Read-only `cat`, bounded `sed`/`rg`, `sha256sum`, `git status --short`, `git branch --show-current`, `git rev-parse HEAD`. Independent inline Python subprocess harness using main's `.venv/bin/python`, `PYTHONPATH=/tmp/fyralis-sap-partner-impl-20261205/src:/tmp/fyralis-sap-partner-impl-20261205`, `PYTHONDONTWRITEBYTECODE=1`, captured stdout/stderr and a corrected20s per-child watchdog. Each child invoked `scripts/check_sap_b1_partner_onboarding.py` with one synthetic path. No implementation/QA test fixture imported or copied; no pytest run.

## Results

Source inspection: CLI opens read-only with O_NOFOLLOW and O_NONBLOCK, then fstat requires a regular file before reading. It rejects declared size above65,536bytes and reads at most65,537bytes to reject growth beyond the cap. Descriptor ownership closes both successful and error paths. Duplicate object keys and nonfinite constants/overflowing floats reject; UTF-8, JSON, validation and recursion failures return fixed diagnostics. Evaluator has no native onboarding, credential, grant, provider-contact or persistence invocation. ZoneInfo validation may read local timezone data; this is no remote/native activation proof. Diagnostics are fixed codes/actions and never serialize validation exceptions or supplied values.

Executed ten independent cases: empty file→invalid_json; minimal {}→missing_declarations; duplicate canary key→invalid_json;1e999→invalid_json;2,000-level nested array→invalid_profile;65,537-byte regular file→invalid_json; final-component symlink, FIFO with no writer, directory and /dev/null character device→input_unavailable. All pass. All passing probes require exit2, activation_authorized=false, no stderr, expected fixed issue and no supplied path echo. Duplicate-key input includes a private-value canary and requires its omission.

## Failures

Initial empty-file subprocess exceeded an arbitrarily chosen3s watchdog before returning a report. Corrected20s watchdog passed; this is retained as harness startup limitation, with no performance qualification claim. A first harness required `invalid_json` for a2,000-level array and failed its assertion: rerun establishes safe `invalid_profile` rejection with empty stderr. The harness expectation was corrected; implementation unchanged. One read command referenced a nonexistent implementation-local `.venv`; probes use the existing main interpreter.

## Blockers

No partner, approved sandbox, permissions, independent real controls or live budget. Full G0 partner exit and all later native/live packages remain blocked. Native2048/2049 root boundary, actual block-device input, file mutation races, runtime syscall/network tracing and broad aggregate suite not executed by this reviewer. Source inspection supports regular-file filtering but is not executed block-device evidence.

## Evidence

QA checkout branch `test/sap-b1-partner-onboarding`, baseline/HEAD `2d1f7b438167aec322a0eec9b173bdb912628a1a`. Existing tester1/tester2/Lead reports and acceptance test were already untracked and preserved. No branch change, commit, push or PR. Learning records unchanged because ownership is master-only and review yields no new architectural decision. Historical ERP3.507275s/2s failure and human deferral preserved.

## Status

PASS for the inspected offline reliability subset and ten independent rejection probes; no material implementation finding. Final candidate mapping and aggregate acceptance remain with the QA Lead. Full partner G0 and later packages remain blocked; no live SAP or sustained reliability claim.
