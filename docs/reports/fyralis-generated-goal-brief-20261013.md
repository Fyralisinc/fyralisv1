# Automatic Goal brief backend — 2026-10-13

The expanded Goal view now consumes the existing native assessment and Next pipelines. The
three authored Alpen reviews are removed from the active preview. This implements the capability;
live semantic quality on Alpen and production activation are not qualified by this work.

## Requirement → affected paths → executed proof → remaining gaps

| Requirement | Active paths | Executed proof | Limit |
| --- | --- | --- | --- |
| Generate a short outcome title and useful current position from original evidence | `semantic_loop/goal_gap.py`, provider `goal_gap_wire.py`, Gap admission and authorized read | Native decoding, length/line/word limits, issued and factually cited basis, invalid heading → explicit correction → admission | Citation/reference checks do not establish semantic adequacy |
| Present completion conditions, blockers and unknowns from assessments | Existing Gap condition contract, `GoalBrief`, `GoalHome` | Original pending source discovered by Search; new State/Evidence connection → assessed condition; corrective Evidence → old brief withheld → new position/condition, with unchanged Goal version | Injected semantic responses; no new live company inference |
| Obtain an assessment and useful Next through one explicit interaction | `app/goal_briefs.py`, `GoalGapHttpApp` `/goals/{id}/brief/refresh`, native Gap and Next journals | Actual PostgreSQL/HTTP release, exact retry with no additional model turns, partial Next permission failure → authorized recovery without reassessing, wrong version/auth/budget injection denied before inference | Proposed pursuits still require existing adoption authority for Next; no assignment, messaging or execution |
| Display the same saved result in cards and Focus | Native product projections, browser model/client/query, card and brief consumers | Actual browser login/cookie/CSRF → unassessed Goal → explicit refresh → short title/position/Next → original source → draft edit/copy → updated card → reopen saved brief | The browser company is controlled and explicitly labeled as using injected responses |
| Keep updates and retries legible | Existing refresh states, selected Focus polling, retained client command IDs | Pending/failed/indeterminate UI states; current version/assessment pins; draft resets on assessment/Next change; stale proposals cannot prepare an actionable draft; failed reads hide cached brief | No company-wide latency or unattended reliability claim |

The scoped selections pass **78 distinct backend checks**: the 76-check combined run in
[native-checks.xml](artifacts/fyralis-generated-goal-brief-20261013/native-checks.xml), plus the
historical serialization and revision-race gates in the adjacent XML receipts. The latter proves
canonical intent revision between the first read and enqueue rejects the old request before
inference, then an explicitly corrected version completes through the native HTTP pipeline.
The selection covers the new command plus existing Next, Gap HTTP, source/worker/correction,
provider admission and public contract paths. All model responses in these checks are injected.
Seven affected native source files pass scoped mypy; owned Ruff and formatting pass. TypeScript
and the Vite production build pass. Browser checks cover the actual authenticated host rather
than fixture-mode API substitution; desktop width is 1280/1280 and mobile width is 390/390, with
no browser warnings/errors. Copy was verified and the initially empty clipboard restored.

Frontend Vitest remains **unverified**: its threads workers timed out before collecting either
the GoalBrief or API client tests. Browser checks and a successful build do not substitute for
those automated tests. No paid model call or original Alpen write/continuation occurred.

## Lifecycle and consumers

- Added `GoalGapBrief`, its read projection, and an explicit brief refresh request/result. The
  title is at most 96 characters/14 words; the position at most 500 characters. The same Gap
  invocation produces it, with no extra summarization/planning invocation.
- Modified native schema/parser/guidance/admission, the existing Gap read, HTTP command routing,
  public exports/snapshot, browser API/query/Focus/card consumers and their affected checks.
  Current native generation/capture is `goal-gap-v5`. Original and uncited input authorization,
  canonical Goal/State authority, existing worker limits and model allowances are preserved.
- Removed active `brief_review`/`display_title` fields, preview response interception and authored
  JSON loading, the corresponding injection-only test, and narrative-to-progress extraction.
  Searches find no obsolete current producers/consumers in `src`, `web`, `scripts` or `tests`.
- Preserved the three old reviews as
  [a historical artifact](artifacts/fyralis-goal-brief-20261013/authored-preview-briefs.json),
  original records/history, full assessment text, source reading, existing acceptance/decision
  commands, immutable receipts, paused runs and the read-only Alpen launcher.
- Schemas/migrations: no change. Persistence: existing Gap/Next journals and receipts only.
  Configuration: no grant/budget/cadence change; one explicit authenticated command is added.
  Selected active Focus polls saved reads every 30 seconds, faster during pending work; GET
  never runs a model. No second writer, backend scheduler, compatibility flag or task executor.
- Historical saved assessments deserialize with `brief=None` and keep their original serialized
  metadata shape for receipt/replay identity; they are never upgraded into
  invented concise analysis. This is permanent historical decoding, not an active legacy
  generation path. Explicit refresh can generate a new v5 assessment.

## Failed approaches and guardrails

Preserve the local import/read stall sample. Startup of the original integration run was slow;
an attempt to reuse an earlier verified SQL cache failed because the temporary directory had
been removed. The successful final run uses the current migration files; none is changed.
The first integration run exposed two qualification setup mistakes: missing graph read authority
and reading `Evidence.content` instead of `Evidence.candidate.content`. Correct only the scoped
fixture grants/assertions. An older Next assertion assumed only one State read; current wiring
has bounded orientation plus explicit Search. Assert both existing bounds and retain the
no-additional-model-call replay checks. The controlled browser launcher also initially used the
wrong host grant field; correcting it to the existing `refresh_owner_object_ids` changes no
production policy.

## Remaining qualification

A small live Alpen run must assess completeness, date/attribution preservation, conflicting
updates, useful conditions and next moves against independently reviewed original sources.
Mechanical admission cannot decide whether the model overlooked an important source or wrote
a misleading position. The controlled browser provider intentionally supplies no condition list;
the UI reports that absence rather than inventing stages or treating it as achievement. A live
brief with an omitted source-established prerequisite would fail the semantic rubric.

Paid inference needs separately authorized calls under the repository instructions; old closed
ledgers and human-paused runs remain untouched. No agreement to defer this qualification or to
activate company-wide processing is inferred. Current/journey/decisions/learnings are updated;
TODO needs no new status because no explicit postponement agreement was made.

![Controlled native browser flow, with injected model responses](artifacts/fyralis-generated-goal-brief-20261013/native-browser.jpg)
