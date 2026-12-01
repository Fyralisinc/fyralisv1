# Founder journey and attention — 2026-10-23

## Delivered experience

Original Alpen on5176 now serves release
`0d5ee900a4976d175df90c4ebe2f02f6fb58c1a8e4f2065bcdb077bac748e0c6`.
The review followed the founder's effort: get oriented, find a Goal, understand it, ask or correct
something, check the original, make a deliberate choice, and return without reconstructing work.

The most consequential repairs protect writing and access to useful work:

- Contextual Ask no longer erases a same-Goal unsent message. Global messages use the existing
  private draft/recovery/sign-out boundary, and an older reply cannot erase a newer edit.
- Completion offers a ready reply when the user has moved or started writing another thought.
  It preserves the current composer/focus and Goal; owned pending-request recovery also stays
  quiet until the user returns to the answer. This was prompted by the real fresh completion,
  then verified with held responses, explicit return and recovery on the final UI.
- Both composers accept multiline writing. Long pasted text stays intact, with an actionable
  length explanation; Enter, Shift+Enter and IME composition retain their distinct behaviors.
- Waiting includes elapsed time, a truthful longer-wait explanation, a way to stop, and permission
  to browse elsewhere. It does not invent retrieval stages or a completion estimate.
- If a saved contribution makes the old assessment unavailable, the user's message and native
  save receipt remain visible. The unavailable answer and actions remain hidden until the current
  read succeeds. Retry still uses existing native request/report identities.
- Original sources offer contextual Ask, including selected passages. The source reference is
  carried in the quotation metadata; quoted text cannot become a new user-authored report.
- Home gives useful entry points when personal connections are absent. Updates can be searched
  within loaded records; filter/search state survives leaving the feed, and empty Goal-impact
  caveats no longer repeat on every card. Links still require native assessment evidence.
- Unopened route/authority workspaces are not read in advance. Personal Home reading is disabled
  during unrelated Goal/company browsing, with the existing trusted actor available to specific
  Goal interventions. The catalogue read remains because pins and relationships consume it.
- Mobile route actions stack beneath their description. Unsent-writing and sign-out controls
  remain reachable, and conversation targets have larger touch areas.

## Two native failures found by actual use

### Bulk reads crowded out interactive work

Static/session reads returned in26ms/1ms while brief Focus exceeded45s. Eight connections were
running repeated read authorization queries. Several portfolio readers can occupy the shared
executor and connection queue, including workers needed to authenticate a Goal/source request.

The existing local preview host now admits one bulk reader at a time. Queued disconnected readers
are discarded before execution. Active native reads retain the lane through completion. Goal,
source, Ask, session, static and write routes keep their existing dispatch. No extra pool, cache,
permission, database query shortcut or inference stage was added. This protects interactive
capacity; it does not make every bulk portfolio traversal cheap.

### Multi-tab cookie/CSRF drift looked like lost source access

The first real inline submission failed with csrf_required after a serving restart. Tabs share
the browser cookie but can retain different CSRF values. The generic access-denied copy hid the
real problem. The central client now refreshes the session once for this specific pre-execution
rejection and replays the identical body and command ID. A different actor stops the replay;
ordinary permission denials and a second CSRF rejection still fail. Same-person token renewal
preserves private writing. Logout/unmount and actor replacement still clear it.

## Requirement → affected paths → executed proof

| Requirement | Affected producers/consumers | Proof |
| --- | --- | --- |
| Protect unfinished work and context | App, GoalDraftProvider consumers, ReadingContext, both composers | Contextual source/Ask, multiline, newer-edit, collapse/return, sign-out, same-person refresh and different-person reset checks |
| Preserve contribution confirmation without stale truth | GoalConversation, shared ConversationReceipt | Save → unavailable assessment → running/failure/retry → current assessment; original receipt stays visible while unavailable prose/actions stay hidden |
| Make waiting and expected failures usable | Both composers, AnswerProgress, native client session boundary | Controlled long wait, stop/error/retry, current-message limits, bounded CSRF correction and actor-change rejection |
| Keep a source-to-question journey intact | Source drawer, ReadingContext, existing Ask API and source reader | Real Alpen saved question/answer/source; contextual source composer preserves an existing draft; selected text/unit custody checks |
| Reduce unnecessary reading/attention | PersonalGoalHome, GoalUpdates, existing query hooks | Empty/populated Home, explicit loading, update filtering/search/return, lazy route/authority reads, pins and catalog continuity |
| Keep interactive work available during bulk reads | Existing preview host dispatch | A held bulk read under a two-worker executor permits successful Goal/source/Ask/static responses; all eight bulk paths queue, disconnected work never runs, connected queued work completes |
| Retain deliberate actions and recovery | Existing Decision, Next, inquiry/outcome, editor, route and delegation views | Controlled preview/API checks and browser decision → confirmation → receipt → Goal return; route comparison/confirmation, mobile layout |

The final frontend run passed158 cases, TypeScript and production build. A separate native admission
scenario exercises the actual ASGI wrapper and worker boundary without a database or provider.
These are finite contract/interaction checks; the earlier failed assertions and native timings
remain in the proof root. Older tests expecting the retired Ask/update split and notification UI
were migrated to the current native contribution/feed contracts. Standalone component checks reuse
the existing product query boundary rather than changing production behavior to satisfy a fixture.

Actual use included original Alpen Home/company/Goal/source/updates/draft interactions and a
separate fictional workspace for consequential choices. No fictional update or business decision
was submitted to original Alpen. The fictional browser is explicitly labelled; its state changes
do not prove native business operation. Native session/admission/citation proof is recorded
separately from controlled component behavior and prior live-model quality.

## Latency and preservation

After admission repair, the real native Goal took0.63s, saved cited Ask0.45s and original STR-4366
0.002s, with zero new model calls. The final session-correction repeat is recorded separately.
These are observed local timings, not a throughput guarantee. Generated Answer behavior and
Luna/xhigh are unchanged: the prior campaign's13–115s generation range remains a limitation.
One fresh selected-source question used one existing Luna/xhigh physical call. It completed in
66.38s; the provider reported57s between creation and completion, with the remaining time outside that provider window, including retrieval, embeddings, native
checks and transport. Its six cited paragraphs correctly retain Draft versus shipped,
attributed measurements, conflicting chart pins, staging/human promotion, eligible-method
routing and separate-owner work. The original opened in the real browser. The next draft survived;
its completion exposed the focus interruption repaired by the final quiet-completion gate.
The original answer ledger appended call20 to its existing19 calls. The separate embedding ledger
advanced from3 to6 calls during qualification. No allowance or history was reset.
Saved reads and the explicit native CSRF rejection → same-command correction used zero calls.

Original Evidence, Goal heads/versions and State-entry versions remain hash-equal. Existing model
and embedding ledger files/allowances are preserved; inherited pending request361d8ac4 and every
campaign pause remain untouched. No independent database copy, company-schema migration, source
backfill, scheduler or new execution authority was introduced.

Added: one small waiting presentation and scoped regression checks. Reused: private drafts,
quoted context, native Ask/reports/actions, source authorization, existing query cache and product
preview API. Retired: component-local global draft maps, silent message truncation and eager
closed-workspace reads. No temporary dual-write, feature flag or parallel truth architecture.

Remaining limits: finite flow coverage cannot establish every possible human interaction or
founder comprehension. Company understanding/assessment coverage is not created by better UI;
processing remains under existing worker policy. Generated answers can still be slow. Historical
answer quality findings, source dates, external ingestion and production operation remain their
existing separate qualification boundaries.

Proof root:
`/Users/rachinkalakheti/.local/share/fyralis/previews/fyralis-founder-journey-20261023-01`.
Key receipts: `manifest.json`, `candidate.json`, `final-quiet-ui-tests.json`,
`native-admission.xml`, `real-native-flow.json`, `real-native-csrf-correction.json`,
`fresh-reading-question.json`, `host-handoff.json`, final browser captures and `final-preservation.json`.

Records changed: current position, journey, material decisions, reusable learnings, the scoped plan
and this report. TODO has no meaningful change: no new postponement agreement or temporary
compatibility path was introduced. The independently held company-harness scope remains held.

The final UI-only completion change does not alter provider/request construction, semantic release
or sources. The fresh call belongs to the preceding UI closure with the same native Answer bytes;
final qualified UI uses controlled held/native-shaped responses and the completed native answer
is reauthorized/replayed separately. This is explicit reuse of unchanged Answer behavior, not a
claim of a second fresh final-generation run. Drafts and in-page transcripts remain private to
the authenticated app lifetime; no new cross-session conversation-history subsystem was added.

Final release validation: native/TypeScript source matches the frozen delivery manifest and the
working repository; the last change styles ready/source/search actions. Canonical hashes and all
ledger bytes were exact across that final handoff. The earlier completed native answer replays
exactly in0.14s and its original remains hash-exact. The final real browser shows the inline Goal
composer; the controlled browser proves quiet completion retains input focus. Temporary preview
5187 was stopped after proof. One unregistered blank Chrome tab could not be closed by the browser
session tool and was left intact; other owned test tabs were closed. Existing user tabs remain.
