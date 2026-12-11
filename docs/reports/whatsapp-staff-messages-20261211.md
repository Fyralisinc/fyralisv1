# Readable staff workflow messages

Requirement: a CEO must be able to understand all six staff routine proposals,
confirmation receipts and later outcomes without reading internal plans, slots,
tool histories or capability identifiers. Approval must still bind the exact
delivered native review, and a finished report must not imply a resolved business
exception.

## Affected paths and lifecycle

- Added `app/whatsapp_staff_messages.py`: validated plan rendering, exact canonical
  rule-structure matching, detailed changed-rule fallback and brief confirmations.
- Modified `app/whatsapp_questions.py`: use it for natural Ask and explicit preset
  reviews/receipts; reuse readable staff outcomes for synchronous Work status after
  the existing complete native decision renderer has priority. Oversized and
  explicitly undisplayable reviews both lose pending approval; fresh readable
  publication is required before confirmation can activate the routine.
- Modified `product/workspace_actions.py`: keep `{subscription_id, method}` intact;
  add separately fenced display context from the exact reviewed plan. Native
  `ActivationReviews.confirm` still owns activation and reuse.
- Modified `app/whatsapp_workspace_outcomes.py`: discover existing Work from a
  confirmed owner's native subscription, recheck membership/method/plan and Work
  authority on release, retain thread/Work/version deduplication, and scope stale
  suppression to the Work identity. Render native measurements and verified report
  results instead of raw tool history. This reader never polls the case scheduler,
  submits Work, sends staff questions or executes business effects.
- Added focused renderer/link tests and strengthened retained native activation
  and six-workflow channel journeys. The existing native timing, delivery,
  recovery, idempotency and full decision-basis assertions remain.
- Retired recursive staff-plan/status dumps in these known paths. Generic nonstaff
  display and permanent historical receipts remain supported. Historical receipts
  without display context receive a brief generic confirmation; they keep the
  original exact native acknowledgement fence. This is retained history, not a
  second approval architecture.
- No schema, migration, configuration, dependency, source ingestion, permission,
  allowance, executor or runtime deployment changes. No owned data copies. No
  deferred cleanup, feature flag or alternative writer was introduced.

## Business meaning retained

| Routine | Actual opening and closure meaning |
| --- | --- |
| Collections | At least 15 days overdue and more than NPR 100,000 remains after posted NPR allocations; balance at most zero closes the exception, without claiming cash was collected. |
| Orders | Requested bags minus signed accepted bags; credit approval bounds valid progress, but does not replace the original requested quantity. |
| Lost Sales | Review sales below 75% of the six-period average; later posted sales establish recovery against that threshold. |
| Dispatch | Shipped quantity minus signed accepted quantity; unloading alone is not signed acceptance. |
| Management | Positive current kWh per posted tonne opens the review; no increase-over-baseline or cost-rise threshold exists. |
| Daily Reconciliation | Ledger stock exceeds physical count for the same yard and cutoff, with exactly one opening movement required. |

Displayed thresholds, groups, staff questions, channel, follow-up, end time,
confirmation expiry and total limits come from the actual validated plan. Scope
covers all eligible records in the reviewed inputs, rather than the previously
discussed invoice alone. Staff web inboxes are distinct from the CEO's WhatsApp
transport. Reused confirmation acknowledges the installation without asserting
that it is running or resuming a human pause.

Outcome facts come from completed, noninvalidated native measurement results.
Saved-and-checked report claims additionally require matching native verification
and its verified completion check. Source totals are unweighted; the sales recovery
threshold uses the actual source weight. Check timestamps are labelled separately
from source dates; the Daily cutoff is shown when present. Staff waits identify
the staff response, while human-decision waits keep the exact question, deadline
and full native review route. Oversized outcome text becomes safe detail guidance.

## Executed proof

The [rendered synthetic examples](artifacts/whatsapp-staff-messages-20261211.txt)
retain every proposal, reused confirmation, waiting update and completed update
for all six routines. A representative proposal says: “Open a case when invoices
are at least 15 days overdue with more than NPR 100,000 remaining after posted NPR
allocations.” Its brief receipt says: “Existing installation confirmed: Cash
collections; no second copy created.” A completed update reports the actual
outstanding balance and says: “Completing this investigation does not establish
that the business exception is resolved.” These are separate declared fixture
clocks, not physical WhatsApp sends or source-date assertions.

Executed provider-free checks:

| Check | Result |
| --- | --- |
| `tests/app/test_whatsapp_staff_messages.py`, `test_whatsapp_staff_outcomes.py`, and retained `test_whatsapp_questions.py` | 78 passed: 20 proposals/receipts, 19 outcome checks and 39 retained question checks. The final outcome subset also passed after strengthening all-six waiting/completed synchronous status-envelope assertions. |
| Native action, outcome, context timing, activation reuse and six-workflow WhatsApp/web-staff selection | 34 passed in 1266.22 seconds. All six confirmation-origin automatic report notifications and cold-notifier duplicate suppression passed, alongside the retained native controls. |
| Final native multi-case links and unreadable-review correction | 3 passed in 434.20 seconds: cached-unsent revocation, foreign Work/altered-plan denial, independent pending-version suppression and one-time delivery, then refusal → fresh readable correction → exact native confirmation. |
| Scoped Ruff lint | Passed for the four changed source files and five affected test files. |
| Scoped Ruff formatting | Eight files passed; unrelated pre-existing formatting in `whatsapp_questions.py` was deliberately preserved. |
| Active-path and consolidation-preservation static checks | Passed with the original fingerprints and witnesses unchanged. No manifest regeneration or test deletion. |
| Scoped strict mypy, four source files | One existing optional-tuple index error in `whatsapp_questions.py`; base shadow-file check reproduces the same error at original line 508. No new type findings. This is not a passing full strict-type gate. |
| `git diff --check` | Passed. |

The native batch imported its renderer before concurrent copy tightening and
synchronous staff display refinement. Its confirmation/subscription membership,
publication and deduplication paths already matched the final linkage; subsequent
link changes only validate the already typed native subscription identity. Final
component checks exercise the finished business text and native status-envelope
composition. The final native link/correction checks run a fresh process against
the finished linkage and newly discovered undisplayable-review refusal boundary.
The later copy-only addition naming the signed Collections promise input is
covered by the final 20-case component subset; no native link or approval control
changed. Repeating all six native business journeys solely for copy changes adds
no distinct proof, so they are not repeated.

The existing private runner retained `whatsapp-readable-native2-20261211` and
`whatsapp-readable-links-20261211` logs, JUnit and cleanup receipts outside Git.
Both successful receipts report catalog equality, zero other clients and smart
stop exit 0 for the test cluster they started. Owned empty fixture databases were
retired by the exact-OID/no-client fixture; no source database was copied. The
active interactive lab and unrelated working trees were not changed.

These checks do not establish live-model quality, actual WhatsApp delivery, real
SAP qualification, deployment or production behavior. No provider was contacted.

The first native test attempt used the default PostgreSQL role, which does not
exist locally, and failed before fixture setup. A second attempt hit a renderer
import during concurrent implementation and failed collection. Both are retained
as setup failures, not passing proof. The existing private native test runner
creates only empty fixture databases and verifies their exact retirement, catalog
equality and lack of active clients; it preserves the active interactive lab.

## Remaining boundaries

No paid calls, actual handset messages, app/worker restart, push or PR was requested
or performed. The running pilot is not promoted by editing this checkout. Original
pilot failures, paused duplicate installations, historical receipts and existing
real SAP/partner/production/scale holds remain evidence and are unchanged.

Records: `journey.md`, `decisions.md` and `learnings.md` are updated on the same
branch. `todo.md` needs no new entry because no new work was intentionally
deferred. There is no cleanup obligation left by this change.
