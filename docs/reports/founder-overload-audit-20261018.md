# Overloaded founder walkthrough — 2026-10-18

## Judgment

The latest UI makes requests easier to recognize, but still leaves too much work in the founder's
head: comparing priorities, finding the material needed to act, remembering an answer already given,
and checking whether the system will ever update. A reliable form is insufficient if the next screen
turns the same contribution back into an apparent obligation.

This is an expert walkthrough of the current production frontend components against the fictional
Rook API at5187. Emotional effects are design judgments, not measured founder responses or scientific
usability results. The earlier real Alpen previews were not used or modified. No application code,
backend, database, runtime policy, worker, spending guard or paused run changed. No model calls or
external messages. Shared-blocker understanding and durable handoff tracking remain deferred.

## Executed journey

At1280×800: Home → Acme request → original source → message draft; buyer-priority request → source;
Birch factual answer → save → Done → Home → later reopen; Atlas decision → select → confirm → receipt
→ goal → Home; Need updates → stale SOC2 goal → Explore next steps; Company updates; Company goals;
Ask's authored attention shortcut; team-owned retention → outcome explanation; Add goal → cancel.
At390×844: inspect the initial Home and measure the five actual rendered goal cards.

Saved one explicitly synthetic unknown-date answer and one fictional certification choice. Both
were reset by reloading this audit tab after collecting evidence. The viewport override was removed.
The second synthetic tab and real5176/5188 were preserved. Evidence is in
`artifacts/founder-overload-audit-20261018-01/`.

## Findings in priority order

### 1. Home does not acknowledge an answer I already gave

**Observed:** The Birch request explicitly permits reporting that its first-value date is unknown.
I did that. The form says “Your answer is saved” and correctly removes repeat Save on reopening.
Home still says “Confirm Birch’s first-value date ... or tell her it is still unknown,” still offers
Review request, and still counts five goals needing involvement. There is no contribution receipt on
the card. Company goals likewise presents missing confirmation without acknowledging the report.

**Likely effect:** “Did that count? Do I need to do it again?” The founder must retain a mental list
of completed contributions separate from the product's list.

**Cause / paths:** `GoalFeedback.tsx` retains exact answer and assessment receipts in `GoalDrafts`.
`PersonalGoalHome` → `homeAttention` / `homeAgenda` → `HomeGoalCard` derives the agenda from assessments
and pending decisions without that acknowledgement. Decision acknowledgements already have a separate
propagation path. This is a missing consumer boundary, not a lost answer or justification to mark the
goal complete. Exact question linkage is necessary; a goal-wide receipt cannot hide unrelated asks.

**Smallest repair direction:** Show the acknowledged contribution and its actual processing state
at the point of re-entry. Keep independent requests and the unresolved goal visible. Reconcile the
headline with outstanding personal input; never claim an unknown fact became known.

**Required gate:** Answer → saved receipt → Home → catalog → reopen; another unanswered question and
an independent decision remain actionable; edited input, failed saves and a new assessment do not
inherit an obsolete acknowledgement. Session behavior and durable backend recovery need separate
proof. Evidence:06,07,19,20 and21 in the bundle.

### 2. Review and choice requests still lack the means to finish them

**Observed:** Acme asks for review of recovery commitments. The linked Document says the plan is
ready and Maya needs review; it contains no commitments. The fallback draft asks for context/material
and repeats the imperative. The buyer request asks me to choose between Helix and Northstar. Its
source supplies dates, but the opened request flow offers source review and a draft, not a native
choice submission. This differs from Atlas's working explicit decision flow.

**Likely effect:** The product finds the obligation and then sends me back into coordination work.

**Cause / paths:** Saved intervention → shared `GoalInterventionDetails` → `GoalFollowUp`. The latter
offers a direct input only for a confirm intervention with an admitted question. Other interventions
share source/draft presentation. An evidence ID supporting an ask is not necessarily the artifact
needed to carry it out. The fixture proves this failure case, not that all real review artifacts are
missing or that every action should acquire decision authority.

**Smallest repair direction:** Connect existing explicitly linked material or the existing native
decision/question when present. Otherwise name exactly what is unavailable before promising a
review, and make the request for that material specific. Do not infer authority, recipients or a
decision link from wording. Evidence:02–05. This persists from the October17 audit despite clearer
source-first presentation; relabeling the entry did not supply the missing material.

### 3. The agenda still requires too much reading to decide where to start

**Observed:** Two desktop cards fill most of the first1280×800 screen. On mobile the five card tops
are346,806,1265,1746 and2228px; each is441–469px tall. The first action is at712px. The first two
requests both say Suggested now; their detailed timing/impact explanations require separate
disclosures. The mobile synthetic banner adds height but does not account for most of this depth.

**Cause / paths:** `HomeGoalCard`, `personal-goals.css` and `GoalInterventionDetails` repeat full
situation, request, reason, counts and dates on every card. `homeAttention` preserves input order
between entries that both contain interventions; `homeAgenda` appends decision-only goals. The
walkthrough does not establish that hiring should outrank any other goal. Ranking cannot be repaired
by inventing a frontend urgency score.

**Smallest repair direction:** Make the first scan expose the goal, the specific personal ask and
its existing reason/timing in compact cards. Expand the fuller situation in place. Preserve both
Atlas requests and clearly distinguish saved priority from unknown relative priority. Gate with the
same data and founder comprehension, not just fewer pixels. Evidence:01,15,16.

### 4. Update warnings lead to an unavailable recovery

**Observed:** SOC2 says Update needed. Its maintenance text explicitly says no update is queued or
running and this workspace cannot request one. Explore next steps opens “A current assessment is
needed before recommending a next move.” After the Atlas decision, its detail also reports no queued
assessment while Home says awaiting update.

**Likely effect:** I am asked to monitor a gap I cannot resolve. “Awaiting” can suggest progress that
is not actually occurring.

**Cause / paths:** `GoalBrief` correctly exposes the unavailable saved maintenance state but still
renders the optional next-step disclosure for this stale assessed goal. Home uses generic pending
language. This test establishes the unavailable state in this preview, not a universal missing worker.

**Smallest repair direction:** Make every surface agree on whether an update is active, failed or
unavailable. Do not offer an empty next-step exploration. A real resolution requires verifying the
authorized worker/recovery path on the intended deployment; wording alone cannot provide it. No
worker activation or paid execution is authorized by this report. Evidence:09–11.

### 5. Summary links do not take me to the promised subset

**Observed:** Need updates ·2 jumps to Beyond your current requests, whose first item is the current
team-owned retention goal. SOC2 and ARR appear further down. No request ·1 targets that same section.

**Cause / paths:** Both callbacks in `PersonalGoalHome` call `jumpTo("home-other-goals")`; the section
renders a mixed `otherGoals` list. These are section shortcuts, but their distinct labels imply more
specific destinations.

**Smallest repair direction:** Land on the matching items with a matching heading, using the existing
current/uncertain subsets. Keep the route and return simple. Gate both links with a mixed list rather
than a fixture containing only one category. Evidence:10 and inspected consumer code.

### 6. Absence of outcome evidence still reads like a negative judgment

**Observed:** Retention says Maya is running reviews, the metric is96%, and the next review is
October22. Its outcome section leads with “No demonstrated benefit,” then explains that there are
no later renewal results and lack of support does not mean failure. The evaluation checkpoint is
under another disclosure.

**Likely effect:** A founder can read the heading as criticism and feel compelled to intervene in
work the page otherwise says Maya is handling.

**Cause / paths:** `GoalFeedback` maps `not_supported` directly to that heading. The fixture basis
explicitly contains absent later results. This repeats the earlier label/basis mismatch; changing
“Expected benefit not supported” to “No demonstrated benefit” did not resolve it.

**Smallest repair direction:** Present the actual evidence basis prominently: no outcome evidence
yet versus evidence that the action did not help. Preserve genuine negative findings and the backend
distinction from inconclusive. Do not blanket-relabel every not_supported result as pending. The
producer and consumer must be reviewed together. Evidence:17.

## What worked and should be preserved

- The direct confirmation reaches the real frontend answer form immediately and retains its saved
  acknowledgement through navigation. The defect is the missing acknowledgement on Home.
- Atlas's explicit choice confirmation works. The old decision withdraws, the independent staffing
  request remains, and the earlier assessment is labelled. Five goals after this choice is not by
  itself a count bug: Atlas still has another request.
- The decision receipt accurately distinguishes a recorded choice from a sent message. Durable
  handoff tracking is an existing deferral, not newly authorized work.
- Sources open and return to the request. Team-owned work now explicitly says no personal request
  is recorded and keeps voluntary next-step exploration secondary.
- Add goal starts with one plain-language goal statement and owner selection; no new flaw was
  established there. Creation was not submitted. Ask returned the authored goal list; this does not
  qualify its live reasoning or demonstrate that it can prioritize a founder's morning.

## Scope, proof and records

Requirement → personal contribution should reduce repeat work and uncertainty. Affected paths →
Home/agenda/card, request/source/form, decision receipt, goal freshness, outcome labels and mobile
hierarchy. Executed proof → the mounted fictional journeys above, saved DOM/screenshots/geometry and
focused producer/consumer inspection. Remaining gaps → all six findings, actual founder observation,
real-data material/authority linkage, deployed maintenance and durable acknowledgement recovery.

This audit adds this report and its evidence bundle, updates current/journey, and records the reusable
re-entry acknowledgement lesson. It adds, replaces, retires or deletes no runtime path, API, schema,
migration, configuration, feature flag or application test. No compatibility path was introduced.
Decisions and TODO remain unchanged: repairs are proposals, and no new work was explicitly deferred.
Only documentation/whitespace checks apply; no application suites were run for an audit-only change.
