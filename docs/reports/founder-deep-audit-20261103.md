# Founder journey: deep interaction audit — 2026-11-03

```text
VERDICT: Incomplete (strict exhaustive audit); evidenced UI repairs verified
Persona: overloaded founder/executive working through fragmented company context
Surfaces: 16 mapped and visited; four principal surfaces exercised deeply
Interaction manifest: partial element exhaustion; 196 screenshot/state records
Nominal gates: console errors 0 / warnings 0 / unexpected API 5xx 0
Selected final axe: Critical 0 / Serious 0; additional contrast checks remain unresolved
Recorded walkthrough:59.01min; total elapsed was not instrumented
Synthetic measured: LCP .476s / CLS .000735 / INP 40ms
Saved-company measured: LCP 8.216s / CLS .006788 / INP 40ms
Performance thresholds: 4s / .25 / 500ms — saved first read fails LCP
Self-critique: original 12 drafted / 10 kept / 2 pruned / 0 duplicates;
  one pruned item retained separately as Low explicit user requirement compliance;
  later preview-contract and interrupted-scope findings independently reviewed
Manifest plausibility: 59.01-minute recorded span / 0.912s median state gap;
  196 screenshots and console reads, including final preview handoff
```

This pass reduces reconstructing, retyping and guessing. Home still opens the relevant Goal; the Goal
shows position, remaining checks and the exact personal request; Ask preserves the selected thread;
private writing, native sources and explicit commitments remain separate. A source question now
leaves the protected review cleanly and returns to its exact draft or unconfirmed choice. No request,
Goal, saved answer or original source was removed.

The full audit is **Incomplete**, rather than an exhaustive Pass: arbitrary input sequences and all
conditional tool/upload/teaching/evaluation actions have not been qualified, physical keyboards and
OS accessibility settings were not emulated, and the saved-data first read remains slow. All observed
UI defects below were repaired and the affected successful/correction flows were executed.

## Top five

1. **H1 — Source to Ask is unobstructed.** The founder can ask about evidence without an old review
   covering the composer or answer; its draft/choice returns intact.
2. **M10 — Interrupted replies retain their selected scope.** A recovered Goal follow-up stays about
   that Goal; a company question remains company-scoped even when an answer mentions Atlas.
3. **M5 — Tablet navigation fits.** Existing More navigation now handles the crowded header through
   1100px; two- and four-destination headers have no intersecting control rectangles at all six widths.
4. **M2 — Home keeps your place after completion.** When the completed decision removes its row,
   focus moves to the next remaining Goal rather than the document body.
5. **M6 — Pinning tells the truth.** Goal options reads the saved preference even when entered from
   Home; the busy control keeps keyboard position and rejects duplicate submission.

## Requirement → affected paths → proof

All findings use the locked founder persona. Evidence names below refer to
[the artifact directory](artifacts/founder-deep-audit-20261103/); each numbered state includes a JPEG,
AX snapshot, geometry/control JSON and timestamp in `interaction-manifest.jsonl`.

| ID / layer / severity | Reproduce; observed → required behavior | Owning paths and smallest repair | Executed proof |
|---|---|---|---|
| H1 / Interaction / High | Goal request or decision → original source → Ask. Origin modal covers Ask → one foreground reading task with exact return. | App Ask visibility, GoalBrief/GoalFollowUp, GoalHome investigation; suspend reviews while Ask/answer owns the surface, retain state and native validity checks. | Before018/034;055–059,126–127,143–144; request draft, unconfirmed choice and company-change regression. |
| M1 / Interaction / Medium | Send from source → Back from actual answer. Delayed background Goal focus overrides resumed dialog → focus stays in restored review. | App `leaveAnswer`, shared dialog cleanup; honor explicit foreground focus. |057 before;136 textarea,137 Tab within review,138 Escape closes;186–187 final exact request opener return. |
| M2 / Feedback / Medium | Home Decisions → Atlas → confirm → immediately Back. Refreshed queue removes opener → focus next remaining entry/main only if focus was lost to body. | PersonalGoalHome focused-row recovery; preserve explicit navigation/writing. |008 before;061 focuses Hire; focused queue-removal regression. |
| M4 / Feedback / Medium | Open a new unassessed Goal with assessment updates unavailable. Instruction promises Assess without a control → guidance matches actual admission. | GoalBrief freshness/summary; preserve active-update and saved-reply messages, remove unsupported source promise. | Settled039 before;135 corrected; unavailable-assessment regression. |
| M5 / Visual / Medium |768px header with Unsent writing overlaps utilities → navigation remains distinct. | Existing app/workspace CSS compact header through1100px; content-sized desktop columns. |067/073/079/085 before;141 and172–185 final; both `final-*-header-geometry.json` files report no collisions/overflow. |
| M6 / Interaction / Medium | Home → Goal options → Pin. No preference read means stale Pin label; disabled pending button loses focus → current saved state and stable control. | App options explicitly requests existing company read; loading/error/retry, aria-disabled duplicate-submit guard. No new endpoint. |039 busy focus before; real-adapter regression first exposed stale preference;139–140 native Unpin/focus; catalog pin round trip042. |
| M8 / Feedback / Medium | Confirmation save gets declared503. Text survives but focus falls to body → actionable retry or current-assessment review. | GoalFeedback QuestionReply restores focus only when lost, without taking it from newer writing. |045–047 before/correction;145–146 final503→201 and exact preserved text; scoped native regression. |
| M9 / Interaction / Medium | Review optional next → Adopt. Confirmation inserted before focused trigger, Tab skips it → focus new inline review; Cancel returns to trigger. | GoalBrief confirmation region; hide repeated trigger during confirmation; acceptance contract unchanged. |149 before;161–164 final review/cancel/explicit native save; next-step regression plus prior FounderJourney assertions. |
| M10 / Interaction / Medium | Second Goal Ask is accepted but transport fails; resume receipt → follow-up silently becomes company-scoped. | App binds interrupted issued receipt to captured original scope/first turn; resume copies that identity, never infers selected scope from output Goal. |171 before; `recovery-scope-before.log`;178–179 phone recovery and third successful scoped send; `final-scope-measurements.json`; strengthened Goal/company/newer-writing regressions plus186–188 final closure. |
| L1 / Interaction / Low | Account remains open after navigation; phone More→draft recovery can return to hidden opener → dismiss on leaving/Escape and return to More summary. | Account details plus shared focus cleanup. |024 before;062–064 final; three focus-hook assertions cover ordinary close, explicit handoff and collapsed menu return. |
| L2 / Feedback / Low | Review/source layers expose duplicate contentinfo landmarks → one global footer landmark. | GoalFollowUp action footer uses presentation semantics. | `desktop-source-measurements.json` moderate findings before; `final-dialog-measurements.json` violations0. |
| L3 / Architecture / Low requirement cleanup | Expand Goal record → second Ask shortcut violates the user's explicit sole-sticky-Ask decision. | Delete only legacy advanced-record Ask button; keep contextual sticky Ask, Explain, requests and drafts. |054 AX; sole-entry regression. No claim of participant confusion. |
| L4 / Feedback / Low preview contract | Lost-response synthetic replay displays full appended prompt → original human question exactly. | Preview API typed result and authored answer use `message_text ?? question`, matching native product/ask.py issuance/read behavior. Native production query handling is unchanged. |167–168 before, focused failing receipt regression;170–171 final clean heading; preview contract tests preserve literal markers in question/source and citations. |

The independent review pruned a speculative visible-scope-label finding: its launcher was inert and
collapsed; the visible composer already named company scope correctly. That unnecessary predicate
patch was removed. It also distinguished the duplicate shortcut from empirical confusion; its
removal follows the user's explicit requirement. A transient230ms decision snapshot was not treated
as a stale completed-state bug: the settled010 state correctly qualified the earlier assessment.

A first attempt to parse recovered prompt text was superseded after inspecting the actual native
producer. Native receipts already return `user_message or question`; the drift belonged to the
synthetic preview. `readingContext.ts` and `useProductData.ts` are byte-exact to the before-turn
snapshot. Superseded source/test copies and failure receipts remain in the artifact directory.

## Reachable journey and control coverage

The existing [product-purpose map](product-purpose-map-20261102.md) remains the component-purpose
inventory. This turn's [live control inventory](artifacts/founder-deep-audit-20261103/live-control-inventory.json)
records395 distinct exposed tag/role/label combinations, including changing record labels and audit
controls. It is an exposure inventory, not a claim that every instance was clicked. Native event
traces are retained in measurement JSON; the original main journey alone contains105 input/click/
toggle events and136 API requests.

| Surface / purpose | Actual thread and control coverage | Evidence |
|---|---|---|
| Home / choose where attention is needed | All/Decisions, Show more, Other goals, coverage, Goal arrival, native commit and return focus |001–010,060–061 |
| Company goals / find the right Goal | Search/clear/empty; all seven filters, Preview, show more, pin/revision round trip;0/1/1000 records and last result |024–042,129–135 |
| Goal / understand position and advance work | Count map, blocked/remaining/unconfirmed/met checks, exact personal requests, earlier/unassessed/after-choice states, related Goal, records/work/context/source disclosures |053–054,122–127,147–156 |
| Ask / question, answer, continue | Company/Goal scope, Unicode, current source quotation, send, result, follow-up, source, Goal return, later writing, lost response and same-receipt recovery |011–022,055–059,165–171,178–179 |
| Source / inspect original support | Original text, source details, source Ask, nested review and return; actual saved transcript |017–020,096–102,125–127 |
| Request review / exact private contribution | Request material, edit private message, source detour, copy feedback, Done/Escape; original request retained |015–022,055–057,136–138 |
| Decision / make an explicit choice | Source, choose, cancel/correct, confirm, receipt, copy feedback, Goal/Home return; second unconfirmed choice preserved |003–010,033–034,058–061 |
| Updates / understand a recorded change | Empty search, company/Goal filters, full update, impact disclosure/check source, read receipt, Ask, relevant Goal |048–053 |
| Draft recovery / resume interrupted writing | Company and message drafts, goal creation, Work reply, phone More return; sign-out protection |021–023,036–037,063–064,105–106 |
| Goal editor / create or revise an outcome | Empty save disabled, mixed scripts, interrupted resume, native create/revise and catalog return |035–042 |
| Route / examine a proposal | Contextual empty state, linked proposal, comparison, Cancel and exact fixture acceptance |150,152–154 |
| Authority / review consequences | Contextual empty state, linked proposal, consequence preview and Cancel; no real grant |151,155–156 |
| Work / follow ongoing work | Waiting question, interrupted reply/resume, successful fixture completion, filters/refresh/files index |103–108 |
| Work requests / agree and accept delivery | Validation, create, revise, reasoned cancellation, acceptance criteria/correction, exact delivery acceptance, evidence/history |109–119 |
| Login / protected entry | Synthetic logout, empty Continue disabled, sign-in recovery |157–159 |
| Sign-out guard / preserve private work | Interrupted writing warning, Keep working and retained drafts |023 |

Uploads, tool execution, teaching/import and benchmark/evaluation operations were inventoried but
not executed: they are not admitted in the actual saved-company session, and the optional fixture
does not supply those native successful contracts. No actual message, company command, authority
grant, model call or file upload was performed. These limits prevent an all-buttons-complete claim.

## Eleven scenario categories

1. **First contact:** no blind participant claim after reading the code. Actual guides: Home→Goal→
   recorded request→review/answer; company goals→search→Goal→check/source; sticky Ask→question→
   answer→follow-up. Each has a visible completion/return state in the evidence above.
2. **Interruption:** exact company question, message draft, Goal creation and Work reply resume.
   Refresh/tab exit remains session-private with warning/copy recovery; durable draft persistence
   across a browser restart is not claimed.
3. **Wrong turn:** empty search/clear, all filters, wrong option Cancel/correct, source/Goal/Ask return.
4. **Returning user:** earlier/saved/after-decision qualifications and actual saved mainnet search,
   roadmap checks and source; no invented assigned task or fresh assessment.
5. **Keyboard:** Cmd+K, review/source focus, restored textarea, Tab containment, Escape, queue removal,
   busy pin, retry and inline adoption; physical phone keyboard remains untested.
6. **Heavy data:**0/1/1000 catalog and last-record search/open on375px; bounded eight-card list and
   native20-record paging. Not every list at every volume.
7. **Destructive confidence:** explicit decision/next confirmation, Cancel correction, sign-out
   protection and reasoned cancellation of an owned synthetic request. Real deletion was not needed.
8. **Second role:** viewer operation flags remove create/write availability and retain readable Goal.
   No permission policy was changed.
9. **Lifecycle:** unassessed, current, earlier, recorded decision, saved reply and completed/cancelled
   fixture work/requests. Native version/assessment rejection guards remain in existing tests.
10. **Round trip:** Goal/source/Ask/review/search and request history; successful correction after503,
    accepted-response recovery through GET and successful next Goal-scoped follow-up.
11. **Data seasoning:** dated sources and actual saved company history were read; authored7/30-day
    parameters and mixed international input were exercised. No claim of full locale/RTL UI support.

## Visual, accessibility and performance proof

Thirty-six sampled states cover Home/catalog/Goal/Ask/review/source at375/768/1024/1280/1440/1920.
Final header proof repeats all six widths with unsent writing and with four admitted destinations.
No final header collisions or document overflow; actual screenshot review caught the original tablet
failure that DOM presence alone missed. Desktop and phone source/answer/review transitions were
operated, rather than only inspected.

Final measured phone Ask/recovery, tablet confirmation and optional Work have axe violations0,
console errors/warnings0 and no unexpected API failure. The selected saved catalog has violations0
and console errors/warnings0. Axe reports unresolved contrast checks on some screens; zero Critical/
Serious does not establish complete contrast or screen-reader qualification. The initial nested
footer's two moderate landmark findings were repaired. Declared503 and synthetic sign-out401 are
fault/control observations, not nominal zero-failure evidence.

`final-scope-measurements.json` records the exact sequence: Ask200, accepted-but-lost Ask503,
GET of its existing issued receipt200, then a distinct follow-up200 with `goal_id=atlas` and both
prior turns. Two original sends are not replayed as a third send. Nominal synthetic LCP .476s,
CLS .000735 and INP40ms are green; the actual saved first read remains **8.216s** and fails4s LCP.
It is not repaired by a smoother interface. Native clipboard Copy feedback succeeded, but Browser
Use's separate virtual clipboard could not verify native clipboard bytes; no OS workaround was used.

## Implementation, tests and preservation

- Added focused `FounderDeepAudit`, `useDialogFocus` and preview API regression files; no existing
  regression file or assertion was removed or modified. Final strengthened two-scope tests prove
  successful follow-up after recovery and company-scope non-inference.
- Changed only the owning UI components, three existing CSS files and two preview response fields.
  No schema, migration, dependency, configuration, backend/worker, provider, authority or budget change.
- Shared focus-hook consumers inventoried: decision/source/utility/sign-out, Goal follow-up,
  catalog investigation, draft recovery and Goal editor. Ordinary return, explicit handoff and closed
  menu recovery are covered; native source/review/draft/editor/sign-out paths were walked.
- Final changed-boundary run43 passed. Affected run86 had82 passing assertions and four5000ms test
  deadlines; those four completed unchanged with a bounded15000ms CLI recheck. Final continuity run28
  passed, then the final four-case custody recheck passed, including Goal/company recovery, acknowledged-input clearing, preserved newer writing and original request focus return. Test counts overlap; they are not summed
  into a reliability claim. TypeScript/Vite build passes; Vite retains its existing large-chunk warning.
- `preservation.json` and `turn-diff.patch` compare against140 before-turn files. No baseline file
  deleted and no baseline test changed. Existing dirty work, original data/receipts and user tabs
  remain. No commit, deployment, DB copy, model/company command or paused-run resumption.

Removed now: the advanced Goal's duplicate Ask shortcut and the superseded speculative display
parser. Origin reviews are temporarily suspended during Ask, not migrated into a second storage
architecture. No new compatibility flag or dual contract remains. Owned audit hosts/tabs/generated
bundles are retired after evidence; normal5187 preview is refreshed. Frozen5176/5189/5190 hosts stay.

Records updated meaningfully: current position, dated journey, behavioral decision and reusable
focus/producer lessons. No new TODO entry: no explicit new postponement agreement or operational
policy change was made; existing performance/qualification gaps remain identified here.

Final custody recheck: all four targeted cases pass at the standard timeout. Native186–188 verifies
exact private writing, original request focus after Escape, and an empty composer/disabled Send after
acknowledged recovery with Goal scope retained. Newer unsent writing survives the delayed-receipt
regression. [Closeout and preserved-host receipt](artifacts/founder-deep-audit-20261103/closeout.json).

## Remaining qualification and roadmap

**Completed quick repairs:** all thirteen concrete fixes/requirement cleanups above. No filler
redesign or decoration was added. **Structural next gate:** diagnose saved-read latency against an
authorized current runtime, separate from these UI changes and frozen hosts. **Advanced qualification:**
first-time founder comprehension, physical-device/OS accessibility, full contrast resolution and the
conditional tool/upload/teaching/evaluation operation matrix. No extra motion or text is required to
qualify those gates; they need actual successful interaction and evidence.

The product now feels more like a calm work surface: one Goal to open, the relevant request beside
its evidence, one place to ask, and a dependable way back with writing intact. I would want to use
that object when interrupted. Its value still depends on truthful company understanding and timely
reads; neither a polished frame nor this audit proves the founder feels understood or that the whole
system is production-qualified.
