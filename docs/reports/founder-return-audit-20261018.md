# Founder return and interruption audit — 2026-10-18

## Scope

Continued hands-on use of the current production frontend against the isolated fictional API at
5187 after the overload repairs. The task was to keep using the product, not to introduce another
subsystem. No application code, API, database, worker, allowance or pause changed. Ask responses in
this preview are authored; this audit does not qualify model reasoning or real Alpen operation.

Evidence: `artifacts/founder-return-audit-20261018-02/`.

## Journeys executed

- Home → company updates → mark Acme read → leave and reopen.
- Decision requests → hiring decision → source → explicit choice confirmation → receipt → Home.
  The count settles from five goals/two decisions to four goals/one decision; hiring becomes a
  recorded choice. The receipt explicitly says no message was sent. Copy acknowledgement was
  exercised; clipboard contents were not qualified by this audit.
- Ask attention shortcut → growth goal → goal-scoped authored question → return → catalog.
- Search Acme → goal → Review blocker → expand explanation → pin → return to preserved search →
  clear search → Pinned → global updates → All goals → global updates.
- Start and edit an unsent Acme material request → close it → use the explicit synthetic later
  evidence control → open resolved Acme → inspect details → attempt sign-out → Keep working.
- Explicitly discard this audit's fictional draft through sign-out, then reset the entire demo.

## Findings

### 1. An unfinished draft becomes inaccessible when its request disappears

**Priority: high. Requirement:** protecting unsent text must include a way to recover it after the
company situation changes. The founder should not have to choose between losing their writing and
remaining in a workspace that cannot show it.

**Observed:** wrote a custom Acme material-request draft, then introduced the existing October 20
resolution scenario. The goal correctly moved out of the agenda and showed all three checks met.
Its request editor disappeared. Neither the resolved goal nor its expanded details exposed the
draft. Sign-out still displayed “Keep your unsent work”; Keep working returned to the same resolved
goal with no recovery entry. The text is retained in session state but unreachable through the
tested UI. See `orphan-draft-exit.txt` and `orphan-draft-exit.png`.

**Underlying paths:** `GoalFollowUp` keys the private draft by person, goal, version and assessment.
`PersonalGoalHome` and `GoalBrief` only expose that editor for a current eligible request/check.
`GoalDraftProvider` retains the old entry and `useUnsavedGoalDrafts` still counts it; App's exit
dialog offers only Keep working or discard/sign-out. The same private owner also holds factual,
outcome and generic next-step text, so a repair must inventory those producers rather than address
only the Acme editor.

**Smallest repair direction:** keep a recoverable, clearly outdated draft entry when its originating
request is replaced. Allow reading, copying or explicitly discarding it without restoring obsolete
submission authority. Reuse the private session owner; cross-session storage is a separate existing
limit. Required gate: draft → replacement/resolution → recover exact text → copy/discard → clean
exit, with no stale question/decision submission enabled.

### 2. A catalog filter changes the global updates panel

**Priority: high. Requirement:** a company-wide panel must preserve its scope and navigation when
the founder changes a local catalog filter.

**Observed:** pin Acme and select Pinned. Company updates still contains growth and Atlas updates,
but their goal titles become long excerpts of the update itself and their Open goal buttons vanish.
Acme retains its title and link. Select All goals and reopen: all goal titles and buttons return.
No company evidence changed between those views. See `updates-under-pin-filter.txt/.png` and
`updates-unfiltered.txt`.

**Underlying paths:** App's `useCompany` receives catalog search/pin filters while the company view
is active; that same result is passed to `GoalUpdates`. The update list comes from
`material_changes`, but its label/link lookup uses the filtered `goal_index.goals`. A missing lookup
falls back to the update summary and suppresses navigation. The synthetic company projection
exposes this combination; the shared production consumer contains the dependency. Real-server
filter behavior was not requalified in this pass.

**Smallest repair direction:** make the updates panel's data scope independent of the catalog
filter, reusing the existing authorized company read. Do not erase the user's search or pin filter
to obtain the broader context. Required gate: global updates from Home, All goals, search, Pinned,
zero matches and partial pages; same accessible update-to-goal navigation and return context.

### 3. Goal detail obscures why a supporting goal's decision appears here

**Priority: medium. Requirement:** when a decision belongs to supporting work, explain that relation
where it is presented so the founder does not have to reconstruct the dependency.

**Observed:** growth's Your part section includes “Choose Atlas's certification route.” The company
card explicitly labels this “Decision on supporting work”; goal detail renders it as another direct
personal item without the corresponding relationship label. Atlas is a recorded required supporting
goal, so this is not an invented or unrelated decision.

**Underlying paths:** `goalDecisions` deliberately includes descendant goals; `GoalBrief` renders
all returned waiting items with one `decisionItems` template. The catalog already distinguishes the
relationship. Smallest direction: preserve that existing distinction in detail, using recorded IDs
and relations. Gate: own decision, supporting decision and unrelated decision, including filtered
catalog entry. This does not resume the deferred shared-blocker project.

### 4. Review blocker adds a click without revealing the explanation

**Priority: lower. Requirement:** a specific review action should reveal the information it names.

**Observed:** Acme's Review blocker scrolls/focuses the completion-check section, where Executive
commitment is still collapsed behind Why this status. Opening that second control reveals the
reason and source. See `blocker-jump.png`.

**Underlying path:** GoalBrief's summary control focuses and scrolls `checksRef`; it does not expand
the matching condition. Smallest direction: open the targeted relevant check(s) as part of the
existing action while retaining intentional disclosure elsewhere. Gate: blocked, verification,
earlier-assessment and keyboard paths.

## What worked and what was ruled out

The read update does persist: on reopening, Acme no longer has Mark latest read. An immediate
post-click snapshot initially looked unchanged; this is not evidence of a failed write. The filtered
context bug above is the reproducible problem. Search survives goal entry/return, pin filtering works,
decision recording withdraws the completed personal request, and later evidence removes the resolved
goal's intervention. Ask preserves a visible route back to its answer while exploring.

Two automation locator mismatches were corrected from the fresh DOM (pressed filter buttons versus
native AX checkbox descriptions, and main versus region). Native AX interaction opened the unsent
work dialog after the Playwright click did not leave it visible. These are audit-method limits, not
standalone product-failure claims. No browser console errors were returned in the checked sample.

## Records and next proof boundary

This pass adds the report/evidence and updates current/journey plus the recoverability lesson.
No implementation, schema, test or runtime was added or retired. No new architectural decision or
deferral was adopted, so decisions/TODO remain unchanged. Existing shared-blocker and durable-handoff
deferrals remain in place. No application tests were run for documentation-only changes.

The strongest next repair is draft recovery plus independent update-panel scope. Controlled browser
use establishes the failures above; it does not establish emotional relief or broad usability.
