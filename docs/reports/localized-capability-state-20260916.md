# Localized capability State — implementation and focused proof

Date: 2026-09-16. Branch: `codex/localized-capability-state`, based on
`74d7f813353dd4153ada627fec93d01930f8cdad`. Implementation was performed sequentially,
without agents, under the user's instruction to keep the design and testing small.

## Implemented

- Existing State versions optionally carry `capability = {strength, confidence}`. The specific
  question, owner, statement, support, lifecycle and history remain the existing State contract.
- Ratings require synthesized State and current Learning meaning assessment. Attributed claims and
  accomplishments remain ordinary observed State; low confidence cannot bypass admission.
- Learning proposal, receipt, transition, SQL, hydration, current targets and provider views carry
  the complete assessment. A changed rating changes the admitted proposal and mutation digests.
  An active capability revision cannot silently omit its rating; closure may omit it while the
  prior version remains historical evidence.
- Both native reconciliation views and compact QA/catalog/repair views preserve the rating.
  Ordinary Assimilation still has no authority to write synthesized entries.
- Existing State discovery returns the assessment and counts its serialized size against the
  existing character budget. QA guidance separates ability, confidence, current usability and
  unassessed leads. Original Evidence and the complete input closure retain release authority.
- Existing five-batch Learning scheduling and the existing QA application service remain the
  integration points. Goal-linked advisory does not change the diagnostic Goal Gap contract.

One observed routing defect was repaired: discovery normalization discarded all model-proposed
targeted reassessments when pending-work claims existed, even when those claims were unrelated
subject work. A new contrary observation could consequently leave an issued learned capability
unchallenged. Normalization now retains those proposals after mandatory challenges, still within
the four-question bound. Existing issued-target, source-reference, owner, support and publication
validation remains in force. No worker or scheduling subsystem was added.

## Storage and version boundaries

`049_capability_state.sql` adds one nullable JSONB column with shape/enum/formation checks, and
extends the existing Learning contract-version constraint. The migration manifest now contains
91 migrations. Historical SQL and existing rows are unchanged; there is no inferred backfill.

Current versions are Scientific Learning `v20`, Learning prompt `v28`, hypothesis wire `v4`, and
QA prompt `v74-capability-advisory`. The default semantic configuration matches that QA prompt.
Old completed Learning receipts are preserved and old-contract work is not silently executed as
the new runtime. Absent capability fields remain omitted from historical serialization/digests.

Only ephemeral local test databases were migrated. Company/Neon databases, private connection
loaders and existing pilot processes were not changed. Adoption requires applying the forward
migration to the selected database and using the matching runtime; inspect existing unfinished
old-contract work before operational rollout.

## Evidence

The final focused selection passed **33 tests in 9.25 seconds**, with no failures or skips.
See `artifacts/localized-capability-state-20260916-01/validation.txt` and the source manifest.
The checks cover:

1. Closed payload shape, observed-writer denial, Learning assessment requirements, omission and
   retirement rules, and rating-sensitive proposal/mutation digests.
2. Native Learning material, opaque-handle round trips, strict wire schema, native reconciliation
   delta, compact repair and catalog presentation.
3. Original Slack-shaped source capture/import, binding and observed State, five completed batches,
   the real Learning worker, actual Learning Search, admitted capability publication, an explicit
   Goal declaration through the application API, State discovery, original-Evidence Search and
   released QA. The Goal owner is different from the discovered capability owner.
4. Exact answer replay without another model invocation. Resuming five further batches from the
   same frozen capture supplies contrary observations, triggers the existing worker again and
   produces a confidence-only version change with unchanged statement text. Both ratings remain
   in SQL history and a fresh advisory sees the new rating.
5. A simulated loss of access to an **uncited** model-visible input prevents cached reauthorization
   without invoking the model. A separate existing document-entitlement test verifies actual
   State-support citation revocation during release.
6. Legacy no-payload digests, ordinary learned-State publication, preservation/nonexecution of an
   older completed Learning contract, mandatory challenge ordering, prompt-version consistency,
   and an upgrade from the retained 78-migration baseline without rewriting prior SQL/checksums.

The integration fixture uses twenty original synthetic source messages in one frozen capture;
its second stage is resumed processing of that capture, not a claim of live connector polling or
an independently refreshed capture. Model responses are scripted. The test verifies application
service Goal creation/QA, not a new HTTP endpoint or UI. It demonstrates a channel's scoped ability;
it does not establish real-model accuracy for person/team attribution or ordinal calibration.

Focused lint/format, type checks on the ten changed source modules selected for checking, public
contract snapshot and architecture checks also pass; see `static-checks.txt`. No full suite,
large benchmark, live-model campaign, scale claim or production-operation claim is made.

## Failures and corrections retained

- The first database attempt found that the new migration was missing from the explicit manifest;
  the manifest was corrected before further database proof.
- The initial scripted QA fixture assumed every citation must be newly returned by Search and
  used a plural query term absent from the simple lexical source text. It now consumes both issued
  context and Search results, using the actual record wording.
- A follow-up fixture attempted to re-import an already-processing trial capture. The existing
  guard correctly refused it. The fixture now resumes the remaining frozen batches through the
  supported controller; the guard was preserved.
- That follow-up exposed the real targeted-reassessment normalization defect described above.
  Audit reports about one repair period are grouped as one contrary case, not manufactured into
  independent failures or used to bypass the twelve-case bound.
- Review found that compact provider rendering dropped the new assessment. Both catalog and
  detailed renderers were repaired and included in focused provider tests.
- Final version checks caught the SQL constraint not yet accepting Learning v20 and the default
  QA configuration still naming v73. Both were corrected. The failed run is preserved in
  `validation-failed-01.txt`; the later passing run has its own receipt.

All of these runs were provider-free; no external model processes or paid model tokens were used.

## Lifecycle and remaining boundaries

Added: one small value contract, one nullable column/forward migration, focused tests and records.
Modified: existing Learning/State/read projections, provider schemas/prompts, discovery budgeting,
targeted reassessment normalization and public snapshots. Current wire/prompt versions supersede
their prior active versions. The test source model now correctly excludes Learning-owned entries
from ordinary KEEP operations when processing later batches.

No parallel capability service, graph, current-state table, worker, inference flag, ranker, planner,
action API, automatic backfill, compatibility writer or disposable prototype was introduced.
No historical migrations, failed receipts or unrelated user changes were removed. No feature
cleanup shim remains to retire.

Live semantic qualification, larger-scale measurement and deployment remain unproven. The planned
native-conversation fail-fast control for classified host metadata defects remains a prerequisite
to a future paid campaign; no provider cancellation machinery was added to this capability change.
That campaign needs its own bounded call/spending authorization. A standalone HTTP advisory
adapter is outside this delivery; consumers use the existing QA application service.

Records updated: implementation plan, current position, journey, material decisions, reusable
lessons and the explicit live-qualification deferral. Existing unrelated edits in the current
position/journey and existing Goal/Neon artifacts were preserved.
