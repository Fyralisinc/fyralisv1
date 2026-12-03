# Goals, Ask and product journey qualification — 2026-10-31

The user's steering moved qualification from further Work exploration to Home, Goals, Ask Fyralis,
sources, decisions and human attribution. Those paths were exercised in the real built React app
against native loopback HTTP/PostgreSQL services. One additional Goal read defect remains open;
this is not a clean pilot-readiness result or a live-model quality qualification.

Branch remained `codex/fyralis-consolidated-20261030`, starting at
`bbef644acefa0cbca98d114a4e50f02f360241a9`. No branch, commit, merge, allowance, scheduler or
company connection was created. Concurrent Learning edits were preserved; this work edits no
Learning implementation. No LLM reviewer or physical provider was used. Original Alpen progress
is byte-identical and 1245+ remain held.

## Requirement → paths → executed proof → gaps

| Requirement | Existing affected paths | Executed proof | Limits / remaining gap |
| --- | --- | --- | --- |
| Understand personal/company Goals and their sources | PersonalGoalHome, GoalHome, GoalBrief, native product cards/focus, Evidence reader | Real Home showed six authored workstreams; company search `F-77` found the release Goal; original source confirmed R3 code, R2 tests and unconfirmed reviewer | Authored synthetic priorities and meaning; no claim about real company completeness |
| Ask about a selected Goal and continue the conversation | App composer, ProductAskHttpApp, Question service, native Search/release, source modal | Two actual submissions retained the exact Goal ID; the second request carried readable quoted prior question/answer; source opened the exact original | Authored choices, not live semantic reasoning; vague/pronominal follow-up quality was not tested |
| Ask company-wide without an inherited Goal scope | Company view → shared Ask → same native reader | Supplier question had `goal_id: null`; cited PA 6 kg / PE 7 kg overdue, PB future-due and PC unknown due date; source inspected | Scripted answer is a source excerpt; not proof of arbitrary synthesis |
| Recover a saved answer without new generation | Native persisted request, supported `?ask=` bookmark, App saved-answer surface | Browsing away and Return to answer succeeded. Exact native-ID bookmark reopened after navigation; separate-scope operator could not read it. Three requests completed, authored choices remained six after recovery | Ordinary completed prose answers are not automatically bookmarked on reload; the exact-ID bookmark was deliberately supplied using the native receipt. Conversation history across a full reload was not proved |
| Preserve human intent/attribution without asserting achievement | DecisionReview → native Decision service → Evidence route; GoalEditor → declaration service | Explicit hold choice confirmed and saved; native source says choice, not execution/effect. Private Goal draft survived close/reopen; save produced one attributed declaration; UI showed Not assessed yet | No external message, release approval or actual employee acceptance. New reports remained unprocessed; Learning was not invoked |
| Read recorded company updates honestly | Updates feed and native State/source projection | Actual feed opened and identified saved company records and their source controls | No fresh Learning or inferred new Goal impacts |
| Keep source/access checks and recover expected mistakes | Browser sessions/CSRF, saved-answer delivery reader, shared report boundary | Native 19-case cohort covered browser custody, scoped paging/search, report attribution/replay/conflict and source-withdrawal/restoration. UI separate-scope saved-read denial also observed | UI withdrawal/restoration of a Goal source itself was not exercised; native/component proof is separate |
| Keep saved Goal context usable when processing changes | GoalGapService `_get`, Question coverage/authorization, product Goal/Home projections | Real decision/new intake made all six saved assessments unavailable. Fresh process, server READ ONLY: strict reads raised QuestionCoverageChanged; complete historical reauthorization passed for all six. Focus HTTP returned freshness unavailable | **Open defect**: the current reader hides authorized saved assessments when there are no supporting inquiries/replies. No Goal freshness/authorization repair was made |

The three authored Ask executions recorded 548.745, 590.794 and 504.409 ms in the native request
store. These are backend execution measurements; they exclude browser/network time and are not
full host/model latency measurements or production speed claims.

## Open Goal read defect and executable reproduction

New human source intake changes the full processing-coverage fingerprint. Goal assessments use
strict current coverage. In `GoalGapService._get`, the QuestionCoverageChanged fallback permits
historical reauthorization only when supporting inquiries or relevant replies exist. A plain
assessment has neither, so the exception reaches the generic unavailable projection. Historical
reads already use complete authorization with `require_current_coverage=False`.

This is loss of useful saved context, not evidence of an unauthorized disclosure or lost data.
The six historical closures still authorize; the UI correctly avoids presenting them as current.
Making the historical context readable must preserve that distinction and all full-closure
authorization checks. Broad invalidation relevance and a successful fresh-assessment interaction
remain unqualified. Do not substitute a status-label change or silently allow stale Next execution.

`tests/goals/test_goal_coverage_product_gap.py` is a strict expected-failure diagnostic. It proves
current assessment → new pending original → strict coverage rejection → full historical
authorization success → current read incorrectly unavailable. Normal invocation reports one XFAIL.
Running with `--runxfail` fails exactly at `unavailable != stale` in 2.10 s, after its authorization
and zero-extra-authoring checks. It is deliberately **not** counted as a passing reliability gate.
This unresolved requirement is recorded here; no agreement to defer it or authority to alter
Learning is inferred.

## Earlier completed Goal → Work proof and bounded fix

Before the steering, the native/browser Goal → explicit launch → preparation → actual local tools
→ independently verified XLSX journey completed. One admitted job, six authored Work choices,
four tool calls. PO-1 has 5 kg outstanding/overdue; PO-2 has 7 kg outstanding/unknown due date.
All six native verifier checks passed; actual browser-downloaded bytes match the native artifact.
Permission withdrawal prevented advancement/read; restoration and a cold process recovered the
same saved job/actions. Explicit corrected CSRF/session launch replay returned the exact completed
frame without new effects. Protected Learning/capability table digests stayed unchanged.

An injected post-commit launch response loss returned 503; the UI discovered the already-admitted
job. It did not visibly submit a duplicate POST. Exact command replay was proved separately through
the native HTTP boundary. Interactive journey wall time is not a continuous execution latency.

The one production fix in this work is `web/src/api/work.ts`: validate native Work context before
rendering. A generic installation can return only `improvement_available`; WorkHub previously
called `.includes` on missing workspace IDs and crashed. The shared API reader now gives a
recoverable configuration error. Explicit correct host context opens the original admitted job.
WorkHub and WorkflowReview are the consumers; normal ReviewedCompanyWork already supplies the
required actor/provider/workspaces. No fallback identity or scope is invented.

The initial fixture also omitted graph-reader authorization; its setup was corrected to match the
ordinary company host. Another setup used Python dictionaries at a JSON validation boundary; it
was corrected to strict JSON decoding. These were qualification-support failures, not product
authority defects. Failed bundles remain preserved.

## Executed checks

- `make consolidation-check`: passes before qualification and at closeout; static preservation,
  not semantic proof.
- `tests/product/test_browser_product_e2e.py`, `test_product_read_repairs.py`,
  `test_ask_feedback.py`, `test_ask_delivery_authority.py`: 19 passed, 30.84 s.
- Actual API/frontend component cohort: AskConversationContext, AskWorkRecovery,
  SourceContextBoundary, GoalDrafts, GoalFeedback, workContext, WorkNativeContext:
  seven files / 16 passed, 5.25 s. A requested DecisionRequests test filename did not exist and
  contributed no test; the actual decision was exercised through the browser/native boundary.
- Earlier Goal launch/WorkHub consumer cohort: 33 passed. Final context guard/native-body
  regressions: five passed; the closeout cohort above also includes those final five.
- `test_native_goal_launch_local_verification_and_replay_without_learning`: passed, 46.64 s.
- Explicit holding browser fixture test: passed after actual interaction, 1602.83 s including
  human/agent inspection pauses. This is not execution latency.
- Frontend typecheck/build passed with the final dependency-free context guard; usual existing
  large-chunk warning. No dependency added. Final scoped Ruff/format/Prettier checks pass.
- New Goal coverage diagnostic: one strict XFAIL; explicit `--runxfail` reproduces its intended
  assertion failure. No clean Goal-currentness qualification is claimed.

## Lifecycle, preservation and receipts

Added only focused tests, disposable qualification support, a captured native queued-body fixture,
plan/report and compact proof artifacts. Modified the shared Work API reader. No backend runtime,
contract schema, migration, configuration default or background scheduling change. No production
path was superseded, no dual writer/compatibility flag added and no existing assertion removed.

Original Work fixture copies were retired after receipt capture. Goals/Ask used one empty synthetic
database, `fyralis_teaching_app_78e9ee7f5cab`, OID 606793276; the second host reopened that exact
database, without a clone. Both hosts stopped. Exact OID/zero-client checks preceded ordinary DROP;
final catalog absence passed. No owned Goals/Ask database remains; free space was 52,339,249,152
bytes at the final preservation check. Local fixture checkout was retired through its native
cleanup. Original sources, failure bundles and private receipts remain.

The first Ask send was blocked before semantic execution because concurrent Learning source edits
tripped the fixture's candidate fingerprint. The unsent draft survived. A fresh process reopened
the same database and completed the questions; the guard was preserved. Formatting the captured
native JSON fixture after interaction is a later source-only fingerprint change, not a relaxed
qualification lock or a new runtime.

Compact receipts: `artifacts/goals-ask-product-proof-20261031/`. Full private receipts:
`/Users/rachinkalakheti/.local/share/fyralis/qualifications/goal-work-app-flow-20261031-01`.
The Alpen control SHA-256 remains
`b9352bd9ae6b6497bd4259a54c7c4fa7b248599a9fda31426911c0aafaafebcb`.

Current position and Journey were updated; Learnings records the native-client and freshness
lessons. Decisions did not need an architectural change; TODO did not receive an invented
deferral. Existing concurrent records/WIP remain intact.
