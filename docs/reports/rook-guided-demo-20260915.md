# Inside Rook guided demo — 2026-09-15

The local guided demo is running at http://127.0.0.1:8791 on branch
`codex/rook-guided-demo`, based on main5d47259c. It presents the four supported story questions:
Harbor evolution, dependencies, employee responsibilities and unresolved deletion. Every paragraph
has clickable source excerpts. The two optional questions retain their actual partial/failed quality
labels. The surface is explicitly labeled simulated company and recorded answer.

`demo/rook/recording.json` packages the exact six qualified answers and41public cited sources from
the preceding evaluation, with its manifest hash. No generated replacement answers or invented
source excerpts. A separate follow-up box invokes current QuestionAnsweringService only on explicit
submission. It uses a fresh clone, public access, existing provider/prompt/Search, serialized jobs,
request-ID deduplication and a20-call server-session cap. Failures remain visible; saved answers are
never substituted. No startup/model calls, ingestion, identity, Learning, or original database writes.

Six provider-free checks pass: public recording/citation integrity, restricted-source refusal,
original-database protection, duplicate/concurrent submission handling, HTTP route/origin/host
boundaries, and exact packaged-recording equality. JavaScript syntax, Python compilation and diff
checks pass. The live local HTTP endpoint returns200and the browser preview was queued in Codex.
All83original database fingerprints still match. No browser interaction/screenshot qualification
or new paid live-endpoint test is claimed. The underlying QA service was live-qualified in the
preceding nine-call evaluation; this packaging test does not extend its semantic coverage.

Added: local reader/controller/server, native HTML/CSS/JS, public recording, six focused tests,
README, plan and this report. Modified: journey and a presentation-boundary decision. No runtime,
provider, prompt, public contract, schema, migration, dependency or production-default changes.
No path retired/deleted. The archived demo remains historical, with no duplicate ingestion runtime
introduced. Current QA artifacts, failed receipts, original databases and prior dirty documentation
are preserved. Learning/TODO records need no new lesson or deferral for this presentation change.
No remote publication, commit, push, or merge. See `artifacts/rook-guided-demo-20260915/verification.json`,
`tests.txt` and `session.json` for retained local verification and process setup.
