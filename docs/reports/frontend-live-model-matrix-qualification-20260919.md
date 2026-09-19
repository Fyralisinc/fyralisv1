# Frontend live-model matrix qualification

Date: 2026-09-19

Branch: `codex/frontend-full-ux`

Candidate: `04b85722` plus the preserved tested patch

Model: `gpt-5.6-sol`, medium reasoning

## Verdict

The expanded local live-model qualification passes. A later Engineering and Sales record was
ingested into the preserved Atlas company, revised three existing State entries, reused the same two
Objects and left the declared Goal at one version. Three independent questions then passed through
the real React application and cookie/CSRF product host:

1. current readiness, forecast, customer promise and launch status;
2. the dated change from the September 16 decision to the October 2 update; and
3. whether completed Legal approval authorized launch or an exception.

The released answers kept company intent, Engineering forecast, Sales promise, execution progress
and launch authority separate. They correctly reported the rollback drill and checkpoint fencing as
passed, the forecast as October 15 to October 10, the promise as September 30 to October 12, the
declared Goal as unchanged, and launch and exception approval as absent. Every factual segment had
canonical Evidence citations. The browser returned HTTP 200 for all three questions and emitted no
console warning or error.

## Defects found and repaired

The first update fixture used the invented signal type `project.status.update`. Signal catalog
validation rejected it before any model call. The original database was restored from its verified
dump and the successful retry used the registered `architecture_decisions.adr.decision` type in a
separate clone. The zero-call failure receipt is preserved.

The first three-question browser run found a subtler orchestration defect. Goal reading appends
trusted history guidance to the user question. `_question_requires_evidence_search` classified that
combined string, so ordinary Goal questions always matched the internal word `history` and were
forced to Search. In the historical comparison, the model satisfied that forced tool round with an
irrelevant question about the answer schema. Its final answer was correct and cited both Evidence
records, but the Search itself was not semantically useful.

The classifier now removes the appended Goal-orientation block before classifying the user's text.
A regression proves ordinary current-status questions may answer from complete visible State and
Evidence while a user-authored historical question still requires Search. In the final live rerun,
the current-status and authority questions each answered in one call. The explicit original-source
comparison issued one focused Search for the September 16 and October 2 records, then answered in a
second call. This reduced the three-question path from six model calls to four while improving the
Search question.

## Persisted semantics

The final database contains two Objects, seven State versions, one Goal version and two Evidence
items. The October update produced three version-2 revisions with predecessor links:

- Engineering: failed checkpoint fencing and October 15 forecast → passed repeat drill and October
  10 forecast;
- Sales: September 30 promise not renegotiated → October 12 renegotiated promise; and
- authority/readiness: Legal complete without launch or exception → Legal still complete, fencing
  passed, and launch/exception still absent.

The ownership entry remained unchanged. The update created no Object and no Goal version. Repeating
the exact update returned the existing completed result in 30 ms, used zero model calls and left all
counts unchanged. The custom-format database dump restored successfully to the exact
2-Object/7-State/1-Goal/2-Evidence shape.

## Usage

| Phase | Calls | Input | Cached input | Output | Reasoning output | Model time |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| October update assimilation | 1 | 129,321 | 97,920 | 2,050 | 538 | 52.67 s |
| Final three-question React matrix | 4 | 55,404 | 0 | 2,783 | 1,394 | 74.05 s |
| **Expanded final phase** | **5** | **184,725** | **97,920** | **4,833** | **1,932** | **126.72 s** |

The pre-fix diagnostic browser run used six calls, 82,227 input and 2,711 output tokens. The invalid
signal attempt and exact update replay used zero calls. Including the original source phase from the
prior qualification, the final source-to-update-to-three-answer path used eight calls, 276,942
input tokens, 141,056 cached input tokens and 8,405 output tokens. Failed and superseded attempts
remain separate rather than being counted as final-path proof.

## Verification

- live update: 2 Objects before/after, 4 → 7 State versions, 1 Goal version before/after;
- final browser matrix: three HTTP-200 answers, four model calls, one relevant Search, every factual
  segment cited, zero browser console warnings/errors;
- idempotent update replay: acknowledged and replayed, zero calls, zero writes;
- database dump restore: exact 2/7/1/2 Object/State/Goal/Evidence counts;
- semantic runtime: 68 tests passed;
- answering and product backend: 26 tests passed;
- frontend: 24 tests passed, strict TypeScript, Prettier and production build passed;
- Python Ruff, Ruff format and `git diff --check`: passed.

The dump SHA-256 is
`af93a050e9f843ac265f570d297d22fe1366d75d320c5bc4e2b39022140309df`.
Exact prompts, schemas, model responses, telemetry, released HTTP answers, database summary, tested
working-tree patch and manifests are under:

- `artifacts/frontend-live-model-matrix-20260918-01/`;
- `artifacts/frontend-live-model-matrix-20260918-02/`;
- `artifacts/frontend-live-model-browser-matrix-20260918-01/`;
- `artifacts/frontend-live-model-browser-matrix-20260918-02/`; and
- `artifacts/frontend-live-model-matrix-replay-20260919-01/`.

## Lifecycle and proof boundary

Added: one classifier regression, five immutable receipt bundles, a restorable database dump and
this report. Modified: only the question Search classifier plus current plan/status records.
Superseded: classifying internal Goal-reading guidance as user intent. Retired or deleted: none.
Preserved: both failure modes, the pre-fix correct answers, all historical migrations and receipts,
the source database and unrelated working-tree artifacts. No schema, migration, feature flag,
compatibility path, worker, product/core authority split or public contract changed. Temporary
servers, browser tab and restore-check database were removed; the matrix database is deliberately
retained as evidence.

This proves one synthetic two-record company trajectory across three materially different frontend
questions, current/history separation, authority restraint, relevant Search, citation release,
replay and restore. It does not prove broad-corpus repeatability, live connector freshness, deployed
TLS, multi-user load, continuous production operation or semantic quality outside these frozen
facts.
