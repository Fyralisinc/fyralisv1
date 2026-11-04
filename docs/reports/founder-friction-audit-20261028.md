# Founder friction and visual engineering audit — 2026-10-28

## Judgment

Fyralis can perform useful local work, accept corrections, verify results and reuse a taught
method. The product still asks its user to coordinate those capabilities: find the right job,
interpret internal states, find its output, distinguish several similar actions and restore
context after moving between pages. That coordination is the largest remaining burden.

The visual foundation is calm and consistent. The information hierarchy is less effective:
large cards repeat requests, small labels carry important state, completed work leads with its
execution machinery, and several buttons compete for attention. More decoration would not
resolve those problems. The next design should make the owned job, current need and usable
result immediately recognizable.

This is an actual-app diagnostic, not an implementation. Recommendations below remain unbuilt.
No production code, schema, contract, configuration, permission, allowance or integration changed.

## Method and boundaries

The audit used the actual served app on `codex/company-harness-20261023`, two fresh small synthetic
databases and ordinary UI/API/native service boundaries. The populated company scene supplied
six Goals, two Decisions, four initial Works and twenty files. A separate empty teaching scene
was necessary to exercise discovery before a supplier method existed. Neither database copied
real company data. The existing human demo on 5226 was left alone.

Controlled adapters supplied semantic responses. Native admission, authoring custody, local
artifact reads/writes, repository checks, Work state, source revision invalidation, Learning,
method binding and authorized saved reads actually ran. All snapshots report zero physical
model calls and zero external attempts. The authored R3 JSON is synthetic evidence; no real
Alpen test, reviewer approval, release, message or delivery occurred.

Desktop 1280×720, phone 390×844 and tablet 800×1000 were inspected. Screenshots, accessibility
trees, rendered geometry, typography, sampled contrast, keyboard focus and native receipts were
recorded. Checkpoints are observations, not independent tests or a measured usability study.
This is a finite audit of exposed journeys and selected mistakes, not every possible interaction.
Semantic generalization, organic company scale, live inference, external delivery, long-running
maintenance and full assistive-technology compatibility remain unqualified.

Evidence is in [the compact artifact directory](artifacts/founder-friction-audit-20261028-01/).
Full local journals remain at `/tmp/fyralis-founder-audit-20261028-01`; no full database backup
was created for retirement. The coverage and finding tables identify what each receipt proves.

## Priority 1 — Keep one recognizable job throughout the product

**Requirement:** A founder returning to a goal should find the existing job, its latest result
or exactly what it needs. A new assessment must not make a waiting job disappear.

**Observed:** The release goal already had a waiting F-77 packet job. After reassessment,
“Start this work” admitted a second job for the same outcome. Both performed six local tools
and waited. Their Work rows had identical long titles. I had to open the repository packet
receipt and inspect its artifact ID to identify the newer job, then stopped it through the app.
This was a new command against a new Next, not a double-click/idempotency failure.

Capturing the new packet changed Evidence coverage. The goal's current assessment/Next became
unavailable and the entire job-control card disappeared, although the job still existed and
was waiting. A success message saying “Assessment updated” remained beside unavailable state.
The original job subsequently completed through Work after explicit source/reviewer correction.

Work → Ask passes company scope without the selected Work ID. Ask → Work and Updates → Ask
preserve mounted selection, which is good; Work → Home → Work unmounts WorkHub and loses the
selected job. Ask's return label says “Your Goals” even when returning to Work.

**Affected paths:** `WorkHub.tsx`, `GoalWorkLaunch.tsx`, `App.tsx`, `state/ui.ts`, native Work
request origins, `app/goal_next.py` and `semantic_loop/goal_next.py`. GoalNextContext can expose
execution options, but does not carry the operational job list. Its semantic existing-work
State field is not the same thing as a native tool Work record.

**Smallest direction:** Reuse current authorized Work records and their goal/origin IDs. Show
the existing job independently of whether the newest Goal assessment is reusable. Preserve a
stable selected job in navigation and pass it explicitly to contextual Ask. Distinguish cases
with a short title, relevant case/source revision and status. Offer an explicit new case when
appropriate; do not silently reuse an unrelated job or weaken preparation/currentness checks.

**Acceptance:** Start a goal job, make it wait, navigate away, change an input and refresh the
goal. The same job remains discoverable and controllable; contextual Ask names that job;
continuation creates no accidental second job. An intentional second case remains possible.
Wrong-scope reads still fail. Evidence: browser 38–54 and 63–69, `duplicate-work.json`.

## Priority 2 — Lead with the result, then its evidence

**Requirement:** “Completed” should immediately answer what was produced, what was checked
and what the founder can do with it.

**Observed:** Completed Work leads with the full plan and tool identifiers. The output download
is inside the `table.reconcile` confirmed-result disclosure. Qualification outputs use long
opaque filenames. The adjacent flat Files catalog mixes original inputs, other jobs' outputs,
qualification labels and historical revisions. While viewing a seven-row qualification job,
I could preview a different five-row supplier report without a clear association to the job.
The bytes were correct; the presentation made me reconstruct which report I was looking at.

Even after successful R3 correction, the terminal release view continues to show the imperative
“Source revisions changed. Refresh affected inputs…” as a historical message above tool logs.
Historical rejection and current completion need distinct visual roles.

**Affected paths:** `WorkReceipt.tsx`, `WorkHub.tsx`, native ToolResult artifact references,
invalidated command markers and existing artifact read/download routes.

**Smallest direction:** Use those existing typed references to place a result summary and
named files first. Show the current verification and unresolved unknowns beside the result.
Keep plan, sources, old revisions and raw operations expandable. In Files, make job association
and revision explicit; default a selected job to its outputs. No new result ledger or model
summarizer is needed to expose information already present in native receipts.

**Acceptance:** From a completed supplier, release or document job, the primary result is visible
without opening a tool disclosure. Its file/revision belongs to the selected job, input/output
roles are clear, and historical invalidation cannot look like a current instruction. Original
receipts remain accessible. Evidence: 19–21, 52–54, 68–69, R05/R09.

## Priority 3 — Preserve orientation when evidence changes

**Requirement:** Freshness controls should remain strict while the user still understands
what was previously known, why it needs checking and how work proceeds.

**Observed:** Recording one supplier priority Decision raised Evidence sequence 50 → 51.
All six Goal Gap reads then returned `freshness: unavailable` with no assessment ID. The native
coverage rejection is correct. The personal Home consequently replaced five unrelated goals'
useful saved progress/actions with requests for updated information. Company cards said “No
progress assessment saved yet”, although assessment history existed. Goal detail said “No
update is scheduled”; the manual assessment action was inside Sources and update details.
Manually assessing the release goal restored that goal's current Gap/Next. Later packet Evidence
invalidated coverage again. This recurs after the finalization incident documented in the
[production-style demo report](production-style-demo-20261028.md).

**Affected paths:** `app/goal_gaps.py` authorized receipt re-read, answering current-coverage
checks, `GoalHome.tsx`, `GoalBrief.tsx`, personal Home and conditional `GoalWorkLaunch` rendering.

**Smallest direction:** Separate current authorization/freshness from orientation and operational
job state. Where current read authorization permits it, label the last saved view as historical,
show the reason for a fresh assessment, and provide an obvious bounded refresh action. Never
present historical progress as current, infer currentness from shared company ownership, bypass
coverage, spend calls automatically or resume a human pause. Dependency-scoped invalidation is
a separate architectural decision requiring evidence; it is not assumed necessary for this UI fix.

**Acceptance:** Commit a Decision, add an artifact and revise a Goal in separate cases. Current
receipt rejection still holds, historical existence is described truthfully, the current job
stays visible and an explicitly authorized refresh restores a usable current view. Evidence:
41–51, `decision-aftermath.json`. Prior incidents should become this combined regression gate
before another isolated freshness presentation fix is closed.

## Priority 4 — Make Home a short queue of decisions

**Requirement:** A tired founder should see what matters, why and one clear next action before
reading supporting detail. The page should help them choose, not display every producer equally.

**Observed visual measurements:** The settled six-goal Home contains 575 rendered text words and
30 buttons across its reachable content. Its scroll height is 2755px inside a 644px content area.
At 1280×720 the first card is 461.48px tall. Its left column is mostly empty below the title and
progress, while the right repeats the supplier request and shows three similar dark-green
actions: Review decision, Open request and Reply. Important later items are below the viewport.
These counts depend on the all-Preparer demo assignment; the repeated native composition is real.

At 390×844 the header is 159px high and the first card is 635.06px tall. A single card extends
below the first screen. The layout avoids horizontal page overflow, but stacking desktop content
does not make it an effective phone experience.

**Affected paths:** `PersonalGoalHome.tsx`, current decision/intervention presentation, shared
header/App composition and Home responsive styles. The producers are distinct native requests;
do not collapse their authority or claim they are semantically identical from text similarity.

**Smallest direction:** Group the user's related needs under one goal/case summary with one
primary action for the current stage. Keep distinct requests accessible inside that summary.
Use compact rows for the rest of the queue and reserve large space for the selected item.
Surface already-known completed/delegated work separately when backed by native state; avoid
invented “hours saved” or reassuring claims unsupported by execution.

**Acceptance:** In this fixed six-goal scene, the desktop first viewport exposes more than one
meaningful need and each item has one visually dominant action. On phone, navigation leaves
room for the first actionable summary without scrolling through duplicated requests. A clear
empty/completed state is tested as well. Evidence: 02, 13–16, `home-metrics.json`,
`phone-home-metrics.json`.

## Priority 5 — Make teaching feel like reviewing work

**Requirement:** Ask for an outcome, correct a short proposed approach, try it and explicitly
decide whether the method should be reusable. Each step should do what its label promises.

**Positive execution:** An unfamiliar supplier request opened a proposed method directly.
I corrected it in ordinary language: count accepted quantities, flag only past-due outstanding
lines and keep future/unknown dates visible. The revised trial produced the correct five-row
report. Explicit future-use consent triggered an independent seven-row qualification and native
Learning/binding publication. The teacher and a use-only second employee then reused it through
fresh Work records; the latter could not edit the method. Actual output bytes matched literal
independent labels. Reuse used the already-labelled seven-row fixture; this does not prove
unseen-case generalization.

Onboarding also completed after attaching the exact Word source and naming Ana explicitly.
Native verification confirmed complete original content, all three requested formats, owner
and current source lineage. Ending teaching afterwards kept the completed Work and output
artifacts while publishing no onboarding method. The resulting “Teaching cancelled” headline
is mechanically accurate but a poor description of finishing a successful one-off task.

**Observed friction:** “Review the revised plan” saves a correction and then requires another
“Create plan” click. Answering an onboarding clarification has the same extra stage. The review
repeats steps in its action list, its boundary's Declared changes and its Work plan. Two nearby
input areas leave the employee to choose between editing the method and asking a general
follow-up. Result discovery and future-use approval are below the repeated machinery.
“Cancel teaching” is an awkward ending after a useful one-off result. “Trial started” can remain
after the method is available for future use.

The fixture's future-use text describes a one-case/no-later-use proposal, an especially poor
example for a future consent screen. That exact wording is authored fixture content, not proof
of live-model output. Editing future scope correctly invalidates save eligibility until review
and trial; this guard should remain.

**Affected paths:** `WorkflowReview.tsx`, `execution/workflow_authoring.py` review projection,
native revision/trial/qualification/consent transitions, and phase-specific copy. Onboarding's
example chooser initially says no examples are available until Work file context loads; its
flat uppercase checklist includes internal qualification artifacts and has no source preview.

**Smallest direction:** One compact current method review: outcome, inputs, short actions,
important exceptions/limits and success condition. Keep sources/full contract optional. Have
the explicit correction submission generate the revised review in the same UI action while
retaining native version custody. Show “changed: accepted quantities” instead of repeating the
whole method. Put verified output before future-use consent; provide a clear one-off ending.
Load/search authorized examples directly, show file/revision and allow preview before attaching.
No new teaching engine, implicit reuse approval or permission expansion is required.

**Acceptance:** Request → proposed plan → plain correction → revised review → trial/result →
explicit future scope → qualification → saved method → second-employee reuse. At each step,
one obvious next action and a distinguishable current state. A changed scope still requires
fresh review. Evidence: T01–T15, R01–R09 and O01–O14; onboarding completion is recorded in the
final native summary and its confirmed-result checkpoint.

## Priority 6 — Make feedback local, persistent and truthful

**Requirement:** An expected mistake should yield actionable feedback beside the action and
remain visible until corrected. Loading must not report a known collection as empty.

**Observed:** Invalid tool JSON `[]` correctly produced “Use an argument object”; correction to
a valid object completed the actual native `artifact.list` call. In contrast, the always-visible
Measured improvement form requests an installed comparison ID even though this host has no
improvement manifest. Its error is `invalid_work_request`. The alert is placed near the page
top, 1805px above the viewport while the form remains visible, and disappeared after 1238ms
because an unrelated polling refresh cleared the shared error. Correction cannot succeed in
this configuration. The native rejection is containment, not a usable recovery path.

Every new Work mount initially shows “Your work 0 / Start with an outcome” before loading known
saved jobs. A captured first-paint-to-loaded observation spans 4954ms, including automation
round-trip time; it is not a precise network latency measurement. The incorrect empty state
itself is directly observed.

**Affected paths:** `WorkHub.tsx` initial items, refresh/polling and shared error state; comparison
form; native `read_improvement`; ProductWorkHTTP's generic ValueError mapping.

**Smallest direction:** Separate loading/empty/error states and action-specific pending/error
feedback. Polling reads must not clear mutation errors. Hide or clearly explain unconfigured
features using current installation capabilities. Give invalid/unavailable comparisons a
meaningful local message without weakening lookup/authority checks.

**Acceptance:** Known saved jobs never render the onboarding empty state while loading. Submit
an invalid argument and an unavailable comparison, wait through polling, correct the argument
and complete the native call. Feedback remains adjacent, keyboard reachable and intelligible.
Evidence: 17, 22–28, `transient-error.json`, `work-load-timing.json`.

## Visual engineering specification for the next iteration

These are proposed design constraints, not claims of measured founder preference or fixes.

| Layer | Current evidence | Intended treatment |
| --- | --- | --- |
| Hierarchy | Repeated primary buttons and full plans dominate cards | One primary action per current stage; result/need first, evidence secondary |
| Density | 461px desktop / 635px phone first Home card | Compact queue summaries with one selected detail surface; remove duplicated prose before shrinking type |
| Typography | Main Work title 48px, operational copy 13px, file badges 9px, metadata often 10–11px | Preserve display identity; make decision-bearing body/status text comfortable at ordinary zoom; use small text only for optional metadata |
| Contrast | Sampled 10px “Company workspace” is 3.92:1; teaching eyebrow 4.32:1; ordinary dark text/buttons are stronger | Darken small secondary labels where needed; do not fade important state; ratios are sampled computed colors, not full accessibility certification |
| Whitespace | Large empty left card column beside repeated right-column requests | Spend space on the decision/result; reserve generous spacing for distinct tasks rather than duplicates |
| Status | Similar green treatments, raw tool status, historical instructions remain active-looking | Label waiting/completed/failed/history distinctly with text and supporting shape, not color alone |
| Responsive behavior | No horizontal page overflow observed; 159px phone header | Prioritize main navigation and one Ask entry on phone; move utilities into a secondary menu; ensure current action/result fits the available space |
| Loading | False empty collection, partial Home surfaces rearrange as data arrives | Stable loading placeholders preserving expected structure; no “nothing exists” claim until a successful empty read |
| Focus/recovery | Tested button focus has visible 2px green outline; draft recovery works | Preserve this; keep errors beside their control and return focus predictably; inspect Goal editor's initial Close-button focus |
| Motion | Main observed disturbance is replacement/reflow during async state changes | Stabilize content and distinguish stages before adding animation; reduced-motion behavior was not qualified |

The palette, serif headings, restrained surfaces and existing controls can be retained. A large
new design system is not warranted by this evidence. Reuse the existing tokens and components,
then verify their behavior in dense, empty, waiting, error, completed and historical states.

## Coverage ledger

| Actual interaction | Executed proof | Remaining boundary |
| --- | --- | --- |
| Home and Company | Six-goal browsing, search/no matches, filters, display zoom, phone layout | Fixture-specific priorities/assignments; no founder time-on-task study |
| Goal/source reading | Detail, explanation, original source, contextual source Ask | Synthetic source metadata; not every external provider rendering |
| Draft interruption | Multiline/unsent text, two contexts, Resume, keep-working sign-out warning | Actual SSO/sign-out/relogin not configured/tested |
| Ask follow-up | Inline follow-up; Updates navigation while pending; completion does not steal foreground | Authored semantics, not open-ended model quality or production latency |
| Company Updates | Search/filter/no matches, Goal and Learning update details | Learning headlines expose internal proof strings; improve native projection copy |
| Decision | Explicit review/commit, queue decrement, saved receipt, no message sent | Genuine human decision quality and external distribution |
| Goal manual controls | Create, edit, pin, filter and unpin the audit-only goal | No manual archive/stop-tracking/reopen control found in current UI; native lifecycle may exist elsewhere |
| Work navigation | Select/preview, Ask/Updates return, Home return, refresh and status selection | Selected job lost on full Work remount; duplicate rows lack case identity |
| Release correction | Partial reviewer input retains wait; R3 file upload alone retains wait; explicit reply refreshes source, packet and verification to completion | Authored R3 evidence and reviewer; no real test execution/release approval |
| Stop | Identified and cancelled the intentionally created second release job | Not a browser/network crash recovery or external-effect cancellation test |
| Supplier teaching | Proposal, natural correction, revised plan, trial, scope edit guard, explicit save, qualification, teacher/second-employee reuse | Independent labels are finite; reuse case already seen in qualification |
| Saved access | Wrong-scope private receipt denied; owner reopens it successfully; no-grant execution request gets permitted-scope feedback | No live grant revocation/restore in this audit; no permissions changed |
| Tools | Schema disclosure, invalid argument feedback, corrected actual local call | Does not execute every one of the 26 installed tools |
| Improvement | Unconfigured comparison failure reproduced and traced | No installed comparison, so successful measurement/improvement UI is unqualified |
| Files/examples | CSV/source preview, versioned upload, source example selection and named-owner onboarding trial | Full Word/PDF visual layout, every upload type and very large files are not exhaustively qualified |
| Advanced import / building / ongoing outcomes | Current UI/source inventory only; advanced form exists | Not a completed app journey for arbitrary imported demos, tool construction, delegation or long-running maintenance |

Independent saved supplier byte checks cover six completed reports (5/7/5/7/7/7 rows), including
fresh teacher and second-employee Work. These check input coverage, accepted-quantity arithmetic,
due-date/unknown classifications and exact source-linked artifact hashes. They do not transfer
proof to live learning or future cases. Native summary receipts retain current vs invalidated
operations for release and the positive no-grant boundary.

## Ideal concrete Alpen interaction

The Home queue says: “F-77: packet prepared. Need R3 tests and a reviewer.” Its one action is
“Finish handoff”. Opening it shows the existing job, two missing inputs and the current packet.
The employee uploads R3 evidence and names the reviewer in that same context. An explicit
Continue reruns affected checks within the already-authorized job. Completion leads with the
named packet, exact R3 evidence and verification, with any real approval/delivery still explicit.

For supplier work: “PA and PE have 13kg overdue; PC has 4kg with an unknown due date.” The report
and source time come first. The employee says “Use accepted quantities.” Fyralis shows the short
changed rule, runs the reviewed plan, presents its verified report and asks whether to use this
method for the confirmed future scope. A later employee's request uses that method with fresh
inputs and their own permissions. The existing runtime already supplies much of this core;
the largest changes are continuity and presentation at its current boundaries.

## Lifecycle and records

Added: this report and compact diagnostic evidence. Modified: current/journey pointers and
reusable learning records. Decisions/TODO stay unchanged: no architectural commitment or agreed
deferral was made. No implementation, test contract, schema, migration, dependency, configuration or
compatibility path is added, replaced, retired or deleted. Existing dirty work and source
hashes are preserved. No application test suite was rerun for a documentation-only closeout;
actual-app interactions, native receipts and independent artifact bytes are the executed proof.
Recommendations are not recorded as an agreement to postpone authorized implementation.

The two audit hosts/databases are temporary owned test resources. Their native shutdown path
snapshots journals, retires owned checkouts, checks exact OID and zero active clients immediately
before PostgreSQL DROP, checks absence and removes private tokens. Final lifecycle and human
demo preservation receipts are saved beside the compact proof. The human demo remains a finite
current consumer; no other database, paused run or original receipt is removed.

Both native owner processes exited successfully. Database OIDs 593878257 and 593881841 are
absent; both had zero clients at their actual DROP. Two owned repository checkouts are removed,
all six audit ports are closed and both private tokens are gone. The retired databases measured
47,134,766 bytes before shutdown. Final available space was 24,173,375,488 bytes; concurrent
work means that change is not attributed entirely to this cleanup. Human demo OID 593821609,
all four original Work frames and loaded-source match are unchanged. See
[`lifecycle-final.json`](artifacts/founder-friction-audit-20261028-01/lifecycle-final.json).
