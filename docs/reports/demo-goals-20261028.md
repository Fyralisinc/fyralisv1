# Goals in the controlled teaching demo — 2026-10-28

Requirement: the active demo should also contain useful native Goals for human app-flow testing.
The previous host seeded capabilities/files but no Goals and had no configured Goal declaration,
gap-read or graph-read authority. An empty catalog concealed that missing reader boundary.

Added three synthetic declarations, owned by the demo Person and grounded in its company:

- Overdue supplier order exceptions are reconciled and reviewed.
- F-77 is ready for release review with matching code and test evidence.
- New employees have complete onboarding guidance and a confirmed owner.

They are declared desired outcomes, not claims of completion. All remain unassessed with no
invented progress, blockers, Next, automatic update or employee commitment.

## Affected paths and lifecycle

`tests/support/workflow_teaching_browser.py` now uses existing `GoalDeclarationService.create`
with stable command IDs and owner-specific demo declaration authority. Its native gap/graph
readers authorize only the teacher's principal/tenant/owner. Graph writes, assessment refresh
and Next inference remain unconfigured. Goal create/revise metadata is exposed only for the
teacher; use-only sessions have no declaration owner in their host policy. Read-only continuation
configures the readers without creating Goals; repeated normal startup replays the same IDs.

This is fixture-only composition and seed data. Normal product APIs, native source custody,
Goal stores, Company projection/focus, editor and authority checks are reused. There is no
production runtime, API/schema/migration, frontend, tool, dependency or account change. The
empty-goal demo default is superseded. Existing teaching/work/source data, earlier adapters,
historical receipts and unrelated dirty work are preserved. Original copies of the two affected
existing test/support files are retained under `/tmp/fyralis-demo-goals-20261028-01/baseline`.
No compatibility feature flag or parallel Goal store is introduced.

## Executed proof

One focused PostgreSQL test passes native creation, Company projection and all three detail
reads; idempotent restart retains the same IDs; read-only setup changes neither Goal versions nor
Evidence; unauthorized graph/create calls reject, followed by a successful authorized detail
read. Assessment/Next and graph-write controls remain off. The semantic stub raises on every
inference. Ruff passes for both changed Python files. No unrelated Work suites or frontend build
were run because their executable contracts did not change.

The actual browser shows three Company goal cards marked **Progress unknown**, opens the supplier
detail as **Not assessed yet**, and opens the ordinary **Add goal** editor with human attribution
and assessment-needed guidance. No extra editor Goal was submitted during that check. Existing
tab control was unavailable; documented fresh-tab recovery succeeded. New test assertions first
used incorrect contract field names; only the test assertions were corrected.

![Three native demo goals](artifacts/demo-goals-20261028/01-goals-added.png)

See [native/app/source/authority receipt](artifacts/demo-goals-20261028/goals-demo-proof.json)
and [detail capture](artifacts/demo-goals-20261028/02-goal-detail.png).

## Human consumer and remaining boundaries

The updated interactive demo is <http://127.0.0.1:5206/?view=company>. It retains the same owned
synthetic database `fyralis_teaching_app_7b3afba40623`, OID `592920174`; no database was copied or
reset. The earlier owner on 5203 is worker-paused and its old source is superseded. The new
continuation expires before that owner's original two-hour deadline, approximately 18:05 PDT.
The original owner then snapshots receipts, stops its servers and performs ordinary exact-OID,
zero-client retirement. The database remains because it has an active human testing consumer.
No unattended scheduler or company integration is added. External attempts and physical model
contacts remain zero, and the current host matches its loaded source.

Users can browse and create declared Goals. Assessments, AI Goal reasoning, live company evidence,
real employee commitments and production reliability remain unqualified in this controlled demo.
Current/journey and a reusable fixture-reader lesson are updated. Decisions need no new entry
because existing authority contracts are reused; TODO has no meaningful new deferral to record.
