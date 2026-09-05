# Recorded-run visual demo

## Scope and core gate

Build a local, read-only explorer of `live-20260902T212315Z` on the isolated
`codex/recorded-run-demo` branch, based on its runtime snapshot `5d4d24c2`.
The current dirty implementation checkout and original artifacts remain untouched.
No provider, database connection, live ingestion, question answering, or Learning.

First prove one executable core: reconstruct batch 0 through 10 from persisted
State effects, entry versions, and workflow membership. At batch 1 there must be
16 active entries; at batch 2, 24; rewinding must never show later answers or bases.
Only after that core works, add the presentation layer.

## Lifecycle inventory

- Add: a standard-library artifact reader and localhost-only server under `demo/`,
  one HTML/CSS/JavaScript surface, pinned recording manifest, focused reader/server
  tests, launch documentation, and a closeout record.
- Modify: only branch-local journey and applicable decision/TODO/learning records.
- Supersede/retire/delete: nothing. No existing UI or runtime path is replaced.
- Preserve: all original run inputs, receipts, exports, databases, source checkouts,
  prompt versions, admission contracts, and historical migration bytes.
- Runtime paths, public contracts, schemas, migrations, production configuration:
  no changes. The demo is an explicitly separate local artifact viewer.
- Dependencies: no new Python or browser runtime dependency. Reuse existing test tools.
- Compatibility paths/flags: none.
- Later: live questions and new ingestion require separate scope and qualification;
  neither is a dormant production feature in this implementation.

## Presentation and safety

Use existing Python project structure and a native HTML/CSS/JS working surface;
no parallel web framework, hosted Site, generated social artwork, or publication.
Sites design guidance informs the compact accessible layout; local-only scope
takes precedence over hosted-site scaffolding and sharing defaults.

Show searchable Objects and signals, current State, exact source evidence,
before/after history, and play/pause/previous/next batch controls. Label playback,
accelerated timing, synthetic data, and non-exhaustive semantic coverage. Missing
State is not absence of a real-world fact. Full-recording review metadata must be
distinguished from State at the selected checkpoint.

Pin and verify the receipt, export, events, call metadata and semantic review.
Read only allowlisted artifacts, render source text as text, serve only allowlisted
routes on loopback, and provide no write endpoints. Do not serve raw filesystem
paths, credentials, private model prompts, or the complete tenant export.

## Proportional validation

Focused reader and HTTP checks, actual-recording checkpoint/digest checks, scoped
lint/type checks, JavaScript syntax, and the agreed browser walkthrough. No full
repository suite, semantic-model tests, LLM calls, or 200-signal rerun.

Confirm the source checkout's status/diff fingerprints and artifact hashes remain
unchanged at closeout. Leave the demo in its separate worktree; do not merge or push.

## 2026-09-02: authorized live extension

The user requested actual LLM calls and behavior as close to the real system as
possible. Resume TODO-20260902-DEMO-01. The executable core is one fresh native
20-signal batch through CompanyYearCorpusExecutor, followed by one question through
its existing QuestionAnsweringService and Search, with a hard six-call qualification
cap. Do not automatically run the remaining 180 signals or Learning.

Lifecycle: add one local session controller and focused tests; modify the existing
server, UI, README and learning records; supersede the read-only *default experience*
when explicitly launched with live authorization. Preserve recorded playback as an
explicit reference mode, all prior reports, original input/receipts/database and
the dirty source checkout. Delete no historical artifacts. No production runtime,
prompt, contract, schema, migration or dependency changes. No new provider wrapper,
queue framework, connector, authentication system or alternate answering prompt.

Reuse the existing real provider, response recorder, hard call-cap adapter,
database creation/migrations, CompanyYear executor and persisted-State projection.
One fresh uniquely named local database per server session; retain receipts and
failed work. A session starts only after a button click. Batch and question actions
are serialized and duplicate requests cannot launch duplicate work. Stop the
session on an action failure; never substitute a recorded answer. Reloading the
page reattaches to the running session; server restart creates no work automatically.
Restart/resume UI and arbitrary source onboarding remain outside this bounded slice.

The authorization flag is a permanent local safety boundary, not a temporary
compatibility path. The recorded reference has an explicit inspection purpose and
does not share write authority. Qualification is synthetic and local, not production
or a full source-to-recovery demonstration. Validate only affected demo tests and
the named small live integration gate; do not run the full repository suite.

### Observed integration failure and bounded recovery

The first live batch committed successfully (20 signals, one real call), but the
new viewer adapter treated the existing nested UsageAccounting model as a dict.
Read the already-serialized model-call log instead of introducing a serializer.
Add a regression using the real call-record contract. To recover without replaying
the successful batch, add an operator-only `--resume-session` option for quiescent,
fully accounted completed checkpoints. Reuse the existing saved cursor, model-call
loader and adapter prior-record allowance; never reset the cap or replay ingestion.
Reject incomplete provider accounting or incomplete persisted batches. Preserve the
failed receipt and write a separate restoration receipt. This evidenced requirement
does not authorize a resume UI, automatic retries or an interrupted-work recovery engine.

## 2026-09-02: outcome-first batch review

User feedback: after processing, the existing explorer makes it difficult to see
what changed or why the system is useful. Put the completed batch's results first:
plain-language change totals, affected Objects, exact before/after statements and
new evidence. Keep raw exploration as a secondary drill-down. Add completed-batch
selection and contextual question drafts; mark saved answers that predate newer
ingestion. Draft selection never submits a model call.

Lifecycle: modify only existing demo HTML/CSS/JS, focused view tests and documentation.
Add a small pure change-projection function over existing persisted checkpoint and
version data, not a new summary service or model prompt. Supersede explorer-first
presentation and subtle stale-answer labelling; preserve the explorer, source/history
inspector, recorded reference, live endpoints, session, receipts and call allowance.
No server/runtime/API contract, schema, migration, dependency or provider changes;
delete no artifacts. No temporary compatibility flags or duplicate runtime paths.

Counts distinguish new, revised and closed answers from unchanged active entries.
Newly recorded does not mean newly true; unchanged does not mean reconfirmed. These
summaries concern persisted answer changes, not unprojected SUPPORT-edge activity.
Select from completed batches only, never leak later versions/evidence into an earlier
review, and label questions as using the latest live memory even when reviewing history.
Use domain-independent grouping, not Project/Vendor-specific semantic rules.

Validate pure view logic against small add/revise/close/no-change fixtures and the
already-present live 40-signal data. Run only affected demo checks and static validation.
Do not restart the server, process more signals, send a question or spend an LLM call.
Preserve this existing local working surface; no hosted-site scaffold, social assets,
external publication or framework migration is relevant to the requested flow repair.

## 2026-09-05: Scientific Learning activation

The user authorized activating the qualified Scientific Learning loop already merged into the
demo branch. Reuse CompanyYear's existing post-assimilation scheduler; add no second loop, queue,
prompt, schema or migration. Live mode composes the scientific model and runs it after each
requested durable 20-signal assimilation batch. The immutable recorded reference remains
unchanged and explicitly labelled Learning off.

Use one shared session allowance across assimilation, Search, repair, Learning discovery and
hypothesis testing. Associate append-only Learning call receipts with the completed demo batch;
do not rewrite the qualified runner or its frozen proof artifacts. Project learned beliefs only
from persisted synthesized Object State, and project Investigations only from persisted rows.
The browser adds no interpretive model call. Learned State retains its transitive observed-State
and Evidence provenance.

Lifecycle: modify the existing live composition, durable projection, local UI, focused tests and
documentation. Supersede only live mode's explicit Learning-off composition and six-call default;
the shared default is twelve. Retire or delete nothing. Preserve historical playback, all source
artifacts, databases, receipts, runtime contracts and provider-free/live proof boundaries. No live
provider call, server restart, database creation, deployment or production activation is authorized
by this implementation change.
