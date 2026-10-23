# Shared goal assessments → personal attention

## Requirement and result

A founder should see which goals need them, why their involvement matters, what they can do,
and what that would advance. The answer must come from maintained company understanding, with
source support, current authorization and honest uncertainty. No CEO rule, person-specific
semantic repair or authored Alpen result is permitted. Historical participant repair is deferred.

The shared assessment-to-product implementation is complete and deployed to the existing preview.
The real Simanta outcome is **not yet demonstrated**: this preview contains three saved assessments,
none with intervention metadata, and the protected personal read returns zero goals. The user chose
“Finish implementation without live calls.” No new inference or source-to-person backfill ran.

## Affected producers, contracts and consumers

- `GoalGapCondition` now carries optional per-Person interventions: why this person, proposed action,
  intended effect, action versus confirmation, priority/rationale and original Evidence. One shared
  assessment considers all materially supported people, including people without a canonical Goal
  participant tag. This changes derived understanding, not ownership or assignment.
- Native Goal Gap v10 schema/decoder and admission require issued Person Objects and factual cited
  Evidence. Invalid metadata receives the existing bounded semantic correction feedback before
  publication. The established selected-Goal original-source acquisition profile includes v10;
  later evidence remains available through ordinary Search. No repair allowance was raised.
- Existing immutable assessment JSON, worker, released input/citation closure, change routing,
  staleness, read reauthorization and durable recovery remain the storage/lifecycle path. Empty
  new fields are excluded from old serialization so historical receipt digests remain valid.
- The existing personal read selects saved assessment candidates for the requested actor, then
  rereads the current protected Goal/assessment. It orders by saved assessed priority, then action
  versus confirmation. It never interprets source prose or invokes a model. Canonical/graph
  connections remain independently available; a supported inferred goal remains labelled inferred.
- Home filters interventions to the authenticated host actor and displays why/action/effect plus
  timing and evidence. Goal details reuse the same component so opening a goal preserves the
  guidance. Current version, freshness, access failure and actor controls apply. Ordinary source
  inspection and editable follow-up are reused; no message is sent or commitment adopted.
- Active preview runtime is a copy of the previous frozen host with only seven changed backend
  files overlaid. New frontend assets are published. Existing database, principal, actor, owner
  scope, token, Ask host settings and cumulative 3/6 allowance are preserved. No scheduled or paused
  worker was resumed.

## Executed proof

Evidence directory: `artifacts/goal-intervention-core-20261017-01/`.

### Provider-free core and native HTTP

`final-core-tests.xml` records the successful scoped admission, native decoding, correction,
existing personal graph and brief publication checks. The v10 source acquisition follow-up is
covered by the three source-profile tests and corrected `native-http-final.xml`.

The controlled integration starts with original synthetic Evidence and three real fixture Person
Objects, with no Person–Goal tags. Its scripted semantic provider first supplies an issued
Organization as the person. Native feedback corrects that mistake, the normal worker publishes,
and the protected HTTP read exposes the inferred Goal and person-specific action for two people.
An incidental attendee receives none. Denying the assessment reader removes the result; restoring
it restores the read. A bad bearer is rejected. Repeated reads do not call the provider. A later
source invalidates the old attention, ordinary Search retrieves it, and the satisfied reassessment
removes both interventions. Canonical Goal records and the separate personal semantic view table
are unchanged. Native HTTP Goal focus and source inspection also succeed.

These are scripted semantics, not evidence of autonomous model judgment or delegation quality.
The source prompt explicitly preserves delegation/resolution, but its real-world accuracy remains
unqualified.

### Real existing Alpen, no provider

`check-existing-alpen.py` uses a PostgreSQL read-only connection and a provider that raises if
called. The new frozen runtime reads Simanta through the actual product HTTP app. It preserves
Goal/State aggregate hashes and database OID 517453042. Repeated personal reads are fast and return
zero items, correctly reflecting absent saved intervention data. Existing saved assessment reads
verify historical compatibility. Exact results/timings are in `existing-alpen-result.json`.

No external model calls, canonical writes, assessment writes or changes to Ask usage occurred.
The prepared live bundle is closed at zero calls. This is a data-availability result, not proof
that Simanta has no relevant goals or that his real Home is complete.

### Frontend and serving boundary

`components.txt` verifies that the actual controlled native HTTP payload renders why/action/effect,
shows only the current actor's proposal, labels inferred standing and preserves server ordering.
Stale, closed, changed-version, missing-actor and failed-read cases remove personal action claims.
The same guidance survives opening a Goal and initial detail loading.

The full App and native frontend client were exercised against those captured HTTP responses:
Home → evidence → original passage → return; Home → exact-condition editable follow-up → return;
Home → Goal details → the same personal guidance. The page is visibly labelled fictional and not
Alpen. `controlled-home.jpg` records that view. TypeScript and the production build pass;
`contract-snapshot.txt` passes. Scoped Ruff and formatting checks pass. Vitest was not rerun:
this change uses executable component assertions plus the affected full-App browser interaction.

The real port5176 preview was restarted from the isolated overlay and checked in the browser.
Its protected Simanta view is available after session renewal; company context loads independently. It is not populated with the controlled examples.
See `publication.json`, `preview-runtime-freeze.json` and the ledger verification receipt.

## Failures retained and lessons

- A stale local Python bytecode read stalled early test imports. A separate pycache directory
  allowed the same interpreter/source/tests to run. No test infrastructure change was made.
- The initial synthetic source omitted its owner name, preventing ordinary source grounding; the
  controlled source was corrected. This was a fixture deficiency, not proof about Alpen quality.
- The first v10 follow-up missed the existing source-profile version list. Adding v10 restored
  selected-Goal original support. That exposed a fixture assumption that later evidence must be
  in bootstrap; the corrected test now uses ordinary Search and completes the reassessment.
- Extending the HTTP consumer check exposed the fixture's missing graph-reader policy. Matching
  the actual preview's existing authorized graph wiring completed focus reads without changing
  runtime authority.
- Browser opening exposed a real consumer omission: detail hid the new personal action behind
  its old inferred-goal generic message. Home/detail now reuse the same saved guidance; component
  assertions check that it survives navigation and disappears after failed or stale reads.

- The first preview publication copied Vite's hashed asset paths into a host that mounts only
  `/main.js` and `/main.css`, producing a blank page. Repackage at the established paths and check
  every HTML asset reference returns the expected content type and nonempty body. The existing
  protected browser session was renewed after restart. No host admission was widened.
- A read-only compatibility harness initially queried a JSON field as a SQL column. Correct the
  query to `record->>'goal_id'`; no runtime code or data was changed for this harness error.

## Lifecycle and remaining gaps

Added: intervention contracts/shared rendering, one integration check, generic bounded qualification
harness (not executed live), captured provider-free proof, new frozen preview overlay and report.
Modified: shared assessment prompt/native schema/admission/correction/source acquisition, protected
personal/read DTOs, Home/detail selectors/components, current active maintenance assertion and public
schema snapshot. All snapshot differences are the intervention fields/dependent schema definitions.
Superseded: v9 for new shared assessment requests; personal action discovery requiring an existing
canonical participant tag. New generation uses v10. Historical v9 receipts and frozen runtimes are
preserved, not reprocessed.
Removed now: duplicated Home intervention rendering (shared with detail); contradictory generic
next-move message where a current personal intervention exists. Temporary controlled server/tab are
closed after verification. No production table, migration, queue, daemon or permission is added.
Preserved: all canonical data, old JSON/digests, failed receipts, prior static assets, old host
runtime, original Ask allowance/settings and paused runs. Old assessment reads remain permanent
history support, not a temporary dual-writer path. The existing preview-retirement owner/gate in
TODO remains this chat and the end of the user's preview review.

Still open: generating and independently qualifying real Alpen interventions; actual delegation,
priority and historical-freshness judgment; complete goal coverage; canonical participant repair
(explicitly deferred); broad reliability and production operation. Finishing implementation does
not fill those data/semantic gaps. No new allowance is requested by this closeout.

Records updated: current position, journey, this report/plan, one architectural decision, one
reusable lesson, and TODO for the user's explicit no-live qualification deferral.
