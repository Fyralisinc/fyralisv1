# Goal → Work completion

2026-11-12. Fixed scope: direct whole-Goal execution on the existing Work executor, synthetic data,
company accounts disconnected, no paid dispatch or deployment. Implementation is in the shared local
checkout; it has not been committed, published or activated on the company runtime.

## Delivered behavior

An explicit “Complete this goal” in Goal Ask admits or reuses one persistent Goal-version job. It
reads the Goal, current Gap, bounded related Work and native decision authority. Acceptance terms,
scope and limits are fixed; the plan can change. It uses installed tools, asks people, waits for
correlated replies, requests the exact native company Decision, resumes and verifies current original
results. A current keyed Goal assessment must cover every accepted criterion before Work completes.
The Goal receives that assessment; achievement does not redefine the existing `closed` lifecycle.

Repeated instructions do not duplicate the job, resume a pause or replenish its counters. Requester
messages cannot grant another person's decision authority. Approvals pin the action, results,
authority version and deadline; changes require a fresh Decision. A stale assessment at the final
transaction returns actionable continuation and preserves the known model response and usage.

This uses one executor, one Work journal, the existing worker, ordinary Evidence, the existing Goal
reasoner and existing company Decisions. There is no new scheduler or business-truth store. Direct
Goal admission does not depend on finding or authoring a saved method. Ordinary Ask, explicit Next,
Request and saved-method paths remain.

## Requirement → affected paths → executed proof

| Requirement | Affected boundaries | Proof |
|---|---|---|
| Explicit whole-Goal intent; one fixed admission | Message wire/interpretation → conversation → native preparation → WorkRequest/store; migration011 active ownership | Normal Goal API, repeat/concurrent starts, foreign active owner, cancelled replay, absent/restored tool, changed target/policy |
| Understand position without changing the target | Native `goal.read`, current Gap and related Work; immutable basis and criterion keys | Native Goal reads, typed provider codec round trip, exact reassessment criteria and current original sources |
| Ask and continue safely | Existing Slack operations → exact outgoing action → external expectation → reply intake → existing worker | Two different operational requests; wrong person denied; restart while waiting; ambiguous origin receives feedback, corrects without resending |
| Obtain the right permission | Existing authority/Decision service and API → native wait → repeated dispatch guard | Authenticated separate Bob reviewer; requester403 and wrong token401; authority renewal invalidates old request; revise artifact → new exact approval → one protected tracker write |
| Verify and finish durably | Tool readbacks → Evidence → ordinary Goal refresh → `goal.verify` → transactional completion fence | Independent original artifact/bytes and tracker readback; deliberate assessment invalidation at commit → reassess/verify same job → complete; fresh runtime reopens identical job without effects/counter changes |
| Preserve visibility and spending boundaries | Goal input/output custody; native source labels; admission/currentness; source-bound dispatch gate | Permission denied before observation publication; named-only document context blocked → valid sharing succeeds → revoked saved output denied; changed Goal/read permission denied; old/missing/failed proof cannot open allowance |

Primary native gates are [Goal admission and source custody](../../tests/execution/test_goal_completion.py)
and [normal Goal API journeys](../../tests/product/test_goal_completion_journey.py). These controls
script semantic/model choices explicitly; they exercise actual native services, PostgreSQL, durable
Work, artifact files, loopback provider adapters and authenticated APIs. They do not establish
autonomous model judgment.

Evidence: [final native run](artifacts/goal-work-completion-20261112/final.xml),
[raw Work journals](artifacts/goal-work-completion-20261112/final-receipts/),
[outcome and counters](artifacts/goal-work-completion-20261112/result.json), and
[exact synthetic handover](artifacts/goal-work-completion-20261112/verified-handover.md).
Earlier failed attempts and corrective receipts remain beside them.
The final ten-case gate passed in257.90s. Both ordinary and correction journeys completed; the
correction case retained24 controlled Work decisions/16 tool calls within its40/32 limits, six plan
versions, exactly two operational messages and one protected tracker write. These are scripted
decision counts, not physical model contacts.

Existing affected origin, requester-decision, unknown-effect recovery and operational-reply paths
passed their focused [native regression run](artifacts/goal-work-completion-20261112/existing.xml).
Provider/preparation/Goal-field/native-proof contracts passed
[their focused run](artifacts/goal-work-completion-20261112/contracts-final.xml).
The affected Work receipt component passed20 cases; TypeScript passed. The final five-file native
type gate, new-file lint and public contract snapshot passed. Broader changed-file type checking
still reports four existing borrowed-connection context-manager errors in `app/decisions.py:108–112`;
that unchanged implementation was not rewritten
([retained type output](artifacts/goal-work-completion-20261112/typing-existing-errors.log)).
These results are narrower than a full app suite.

Authorization reads now fetch fresh Goal identity/version without repeatedly materializing the full
Gap. Frozen assessment/source custody is still reauthorized wherever it contributes content, and final
completion still requires the current full assessment. The executable gate bounds those authorization
reads rather than treating output size or elapsed time as a complexity proof.

## Lifecycle and preservation

Added direct Goal origin/basis/native tools, Decision bridge, completion fence and tests. Modified the
existing preparer, worker/runner/store, provider contracts, optional reviewed configuration and receipt
controls. Migration `tool_execution/011_goal_completion.sql` adds one partial unique index for active
Goal-version ownership. Existing company databases were not migrated or copied.

Superseded only generic Ask admission for explicit whole-Goal completion and historical-message guessing
for explicitly correlated waits. No current explicit Goal-completion path uses saved-method authoring.
Legacy receipts, unversioned company Decisions, non-Goal origins and prior migrations remain deliberate
supported contracts. No temporary dual write, compatibility flag or second executor was introduced.
Removed no historical data or receipts. Native proof is now G15; G14 is readable historical evidence,
and cannot authorize current dispatch. No complete G15 live-dispatch proof was issued in this delivery.

Owned synthetic fixture databases were retired by the fixture's exact-OID/active-client guard.
[Final catalog receipt and free space](artifacts/goal-work-completion-20261112/retirement.json)
records absence. Original company data, earlier evidence, human pauses and all closed ledgers remain.
The final catalog read found all31 recorded owned fixture names absent, with17,177,911,296 free bytes
at that check and no retained owned database.
[Source hashes](artifacts/goal-work-completion-20261112/source-final.json) pin the final affected files;
these hashes and this report are evidence, not spending authorization.

The implementation plan, current position, journey, material decision and reusable lessons were
updated. TODO records only the separate model/browser/production qualification boundary already
excluded by the fixed synthetic scope.

## Remaining qualification

No real model, browser walkthrough, real-company operation or deployment was exercised for this new
Goal flow. The reviewed Goal-enabled host configuration must be installed explicitly; company account
activation was not performed. Work can execute only its admitted tools/resources and current limits.
Missing capability/authority, unresolved uncertainty, changed target or exhausted limits must leave a
visible wait/attention state, not a fabricated completion.

Zero new physical model contacts; zero company-account contacts; no allowance opened, reset or
reallocated. Prior accounting remains75/80 contacts used,5 remaining in the original lanes and27m13s
execution remaining; contact5's unknown usage and all prior charges remain. The representative
correction case requires more model decisions than those remaining contacts, so a partial paid run
was not substituted for end-to-end autonomous qualification. No new budget is requested here.
