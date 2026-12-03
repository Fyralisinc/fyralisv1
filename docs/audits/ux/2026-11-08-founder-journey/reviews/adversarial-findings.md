# Adversarial component and API audit

Audit date: 2026-11-08. Audit only; no application code changed. This review owns the two Request findings, saved-read retry finding, and Goal check reading-context finding below. Session/draft/error-contract findings are consolidated in [state-findings.md](state-findings.md), and the saved-assessment duplication is cross-referenced for the primary browser review.

## Evidence boundary

The isolated harness renders the **current production React components**, exercises their actual handlers and shared client, and supplies simulated HTTP. It is JSDOM proof, not browser rendering, native server authorization, autonomous-model behavior, company delivery, persistence/restart qualification, or production proof. AQ-09 alone uses an unchanged saved native Focus payload as read-only input; its rendering is still component proof. The primary reviewer owns browser evidence.

Current revision is `48b73198f638170cd516170805cf8aa2ed9c3643`, branch `codex/company-harness-20261023`, with pre-existing working changes. Exact affected source hashes and the saved Focus hash are in [adversarial-source-manifest.json](../evidence/adversarial-source-manifest.json). No historical claim was transferred from another checkout.

The final [adversarial-vitest.log](../evidence/adversarial-vitest.log) records eleven passing **characterization checks**: several assert that a defect is reproducible, so a green run does not mean the product is correct. [Reused focused checks](../evidence/reused-adversarial-vitest.log) record ten successful existing permission/correction/continuity cases; 21 unrelated cases in those selected files were deliberately not executed. A transient audit-harness reauthentication-selection failure is preserved in [adversarial-harness-timing-failure.log](../evidence/adversarial-harness-timing-failure.log). The final harness adopts the existing `IndividualAccess.test.tsx` pattern of awaiting user-event sign-in/clicks and query settlement; this was a harness change, not a product repair.

One additional permission dependency was then tested alone as AQ-12: [saved-read-retry-vitest.log](../evidence/saved-read-retry-vitest.log) records its successful characterization, with the unchanged eleven cases deliberately deselected. There was no second whole-suite run for this addition.

A final browser-observed Goal dependency was characterized alone as AQ-13 in two variants: [goal-check-context-vitest.log](../evidence/goal-check-context-vitest.log) records the auto-default selection jump and the explicit-selection control. The other twelve checks were deselected. This test supplies a controlled freshness change; the primary browser reviewer owns the actual save/settlement observation.

The subsequent Company updates/answer-return dependency was independently challenged as AQ-14 only: [updates-answer-return-vitest.log](../evidence/updates-answer-return-vitest.log) records one successful characterization with the other fourteen checks deselected. Its required exploration-state precondition is described in the addendum below; this does not claim another whole-suite run.

Rerun from `web/`:

```sh
./node_modules/.bin/vitest run --config ../docs/audits/ux/2026-11-08-founder-journey/scripts/adversarial.vitest.config.mjs --reporter verbose
./node_modules/.bin/vitest run --config ../docs/audits/ux/2026-11-08-founder-journey/scripts/reused-adversarial.vitest.config.mjs --reporter verbose
```

## AQ-F01 — A late original-source read appears under a different Request

| Field | Assessment |
|---|---|
| Severity | High |
| Confidence | Confirmed in current component with simulated delayed HTTP |
| Abstraction | State transitions, cross-record evidence context, trust |
| Affected users/journey | Request readers comparing agreements or inspecting original evidence while switching requests |
| Primary location | `web/src/app/CapabilityRequests.tsx:165`, `:468`, `:1174`, `:1212` |
| Evidence | AQ-01 and AQ-03 in [final log](../evidence/adversarial-vitest.log), [executable harness](../scripts/adversarial.audit.test.tsx) |

**Intended/expected:** the source shown in Request details belongs to the selected Request. Switching A → B must not subsequently attach A's source to B. A source can remain available through an explicit context-preserving viewer, provided its relationship is clear.

**Observed:** A's delayed source response renders in the same details region immediately beneath B's current outcome and terms. The source has its own locator, but the viewer is headed only “Original source” and is structurally part of B's Request. The UI gives no indication that it arrived from a prior Request selection. No incorrect backend association or unauthorized read is claimed.

**Reproduction:**

1. Open Request A and expand **Original evidence and history**.
2. Click its source and hold that GET response.
3. Select Request B; confirm B's heading is displayed and A's content is absent.
4. Release A's source response.
5. Observe B's heading and A's complete original-source content simultaneously.

**Root cause:** selection clears `source`, but `.source(...).then(setSource)` has no selected-request, evidence-ID, generation, or cancellation guard. The unscoped local source state accepts the old completion. Static inspection identifies the same setter pattern for captured Work evidence (`:883–891`) and version history (`:1187–1192`); those sibling races were inventoried but not independently runtime reproduced.

**User impact:** the founder can read evidence against the wrong agreement, misjudge why the current Request was made, or copy a source while believing it supports B. The normal sequential A → close → B path passes AQ-03; slow overlapping requests expose the failure.

**Recommended remediation:** bind each source/history read and accepted response to its issuing Request and exact source identity, discarding responses after selection changes. Keep source identity visible with its Request. Reuse existing session-epoch protection and local request guards instead of introducing a parallel evidence store.

**Tradeoffs/dependencies:** navigation should remain available while a read is in flight; globally disabling Request switching would add unnecessary delay. A repair must preserve source readability, original IDs, current authorization, and the normal close/return journey.

**Verification strategy:** A delayed → B selected → B source completes → A completes, provider switching, captured Work source reads, and history reads; assert final source belongs to B, then prove close/reopen and explicit retry. Check that stale responses cannot replace the newer source or reopen a closed viewer.

## AQ-F02 — A denied Request reread retains cached details, source text, and execution controls

| Field | Assessment |
|---|---|
| Severity | High |
| Confidence | Confirmed in current component with simulated detail GET 403 |
| Abstraction | Permission changes, read-state consistency, error recovery, trust |
| Affected users/journey | An already-open Request loses read access, or an explicit refresh fails while the user is preparing work |
| Primary location | `web/src/app/CapabilityRequests.tsx:160`, `:302`, `:434`, `:637`, `:859` |
| Evidence | AQ-02 in [final log](../evidence/adversarial-vitest.log), contrasting successful Work checks in [reused log](../evidence/reused-adversarial-vitest.log) |

**Intended/expected:** once a fresh read denies access, cached request content must not continue to be represented as currently available, and controls derived from its old permissions must not remain actionable. A transient failure can retain clearly labeled stale orientation if permitted, with commands unavailable until current authority is restored. Existing general product readers explicitly hide failed-read data, and WorkReceipt hides denied custody.

**Observed:** after **Refresh work and answers** receives 403 for the selected Request detail, the component adds “Records could not be loaded. Retry loading” but continues displaying the Request heading, complete original-source content, and enabled **Execute the committed request**. The harness deliberately issues no Work POST. This demonstrates stale presentation and stale affordances; it does **not** establish a native authorization bypass or new unauthorized delivery of data.

**Reproduction:**

1. Open Request A and read its original source successfully.
2. Change only A's detail GET to return `403 {error: "request_read_denied"}`; retain ordinary list/catalog reads.
3. Click the product's **Refresh work and answers** button.
4. Observe the load-error message together with A's heading, full cached source, and enabled Execute control.

**Root cause:** this workspace uses raw React Query results and reads retained `detail.data` after `detail.isError`; `r`, `roles`, details rendering, and execution affordances derive from it. The error banner is additive, and independent `source` state is not cleared on detail denial. This bypasses the presentation-level `readResult` discipline already used by `useProductData.ts:47` and the read-state handling in `WorkReceipt.tsx`.

**User impact:** the user cannot tell whether the Request is merely slow, inaccessible, or still actionable, and private source text remains on screen after the app has observed denied access. Clicking a remaining command is likely to add another error or uncertainty, even if the native server correctly refuses it.

**Recommended remediation:** explicitly classify Request read states, stop releasing cached denied details and original sources, disable affected commands, and preserve unsent private writing separately. Restore normal details and action affordances only after an explicit successful current read. Align the Request workspace with existing product-read semantics.

**Tradeoffs/dependencies:** do not discard unsent writing along with denied authoritative data. Scope the state transition to the selected record and avoid interpreting every transient network failure as permanent revocation. The native backend must continue to reauthorize commands independently.

**Verification strategy:** permission loss and explicit restoration through the real Request refresh/retry controls, stale cached catalog/list/detail combinations, source reread denial, and preserved unsent inputs. Assert no command is dispatched while authority is unavailable, then prove successful correction and completion under restored authority. Native server authorization and true role withdrawal remain unverified by this harness.

## AQ-F03 — A person allowed to read saved answers cannot retry that read while Ask is disabled

| Field | Assessment |
|---|---|
| Severity | Medium |
| Confidence | Confirmed in current App with simulated canonical session and HTTP |
| Abstraction | Permission model, error recovery, interruption continuity |
| Affected users/journey | A person opening an existing saved receipt when new Ask execution is unavailable |
| Primary location | `web/src/app/App.tsx:482`, `:2080–2105`, particularly `:2090` |
| Evidence | AQ-12 in [saved-read-retry-vitest.log](../evidence/saved-read-retry-vitest.log), [executable harness](../scripts/adversarial.audit.test.tsx) |

**Intended/expected:** retrying an authorized GET for a completed existing receipt should use the same read authority as its initial load. It should not require permission to start new Ask execution. New questions and write/control commands must keep their independent authorization gates.

**Observed:** with canonical session `operations.ask=false`, a valid saved URL automatically issues its receipt GET. If that GET transiently returns 503, the product displays **Saved work unavailable** and **Retry saved work**, but Retry is disabled. Clicking it issues no request. A fresh App mount with the same saved URL and unchanged Ask-disabled session successfully issues the same GET and displays the completed saved answer and its Work receipt. The characterization observes exactly two saved GETs total and zero POSTs.

**Reproduction:**

1. Open `?ask=<saved-receipt-id>` in a profile with `operations.ask=false` and authorized saved reads.
2. Return a transient 503 for the initial saved GET, then make that same receipt GET succeed normally.
3. Observe the disabled Retry control; an attempted click makes no second request.
4. Remount/reload the App without changing the profile or saved URL.
5. Observe the same saved receipt successfully open; Return to answer exposes its completed answer.

**Root cause:** initial saved recovery does not require `canAsk`, but its error-state Retry uses `disabled={!canAsk || ask.isPending}`. The handler itself performs the same resume-ID read via `ask.mutate`, so the retry affordance applies a stronger execution permission than the successful read path.

**User impact:** a transient read failure becomes a dead end for people whose new Ask permission is unavailable, even though the saved receipt is still readable. Reloading is an undisclosed workaround and may interrupt other work.

**Recommended remediation:** distinguish permission to read an issued completed receipt from permission to start an Ask. Give saved-read retry the same native authorization/error treatment as initial saved loading, while retaining pending-state and session guards.

**Tradeoffs/dependencies:** do not infer paid-call, continuation, cancellation, Work-control, or other execution authority from saved-read availability. The confirmed case is a completed receipt. Pending/running saved receipts and any native continuation semantics require separate qualification before changing their gates.

**Verification strategy:** Ask-disabled initial success; transient failure → same-ID explicit read retry → completed saved receipt; denied read → restored access → retry; Ask-enabled continuity; missing/expired session; zero new POSTs. The current check proves a fresh-mount workaround, not that the existing disabled Retry succeeds. Native read authorization and browser rendering remain outside this component proof.

## AQ-F04 — Opening a personal check flow does not preserve its reading context after freshness changes

| Field | Assessment |
|---|---|
| Severity | Medium |
| Confidence | Confirmed component transition with controlled freshness; independently prompted by actual browser save/settlement observation |
| Abstraction | Goal reading continuity, implicit versus explicit selection, completion feedback |
| Affected users/journey | Founder opens the automatically selected personal confirmation, records an answer, and returns to the Goal |
| Primary location | `web/src/app/GoalBrief.tsx:199–216`, `:318–324`, `:529–531`; `web/src/app/goalStructure.ts:117–140` |
| Evidence | Both AQ-13 variants in [goal-check-context-vitest.log](../evidence/goal-check-context-vitest.log); primary reviewer reports browser S30–S33 and owns the separate settled S34 capture |

**Intended/expected:** opening a check-specific confirmation should establish which check the user is working on. Once its assessment becomes historical, the action must close or become unavailable as required, while the same check remains selected for reading. A successful save must not silently redirect attention to a different satisfied check.

**Observed:** the current onboarding scenario automatically selects **Birch time to first value** (unknown), because it contains the current person's confirmation. Opening **Review confirmation** does not write that displayed selection to the draft map. A subsequent current → stale change, with the same goal version, assessment ID, condition IDs, statuses, and wording, closes the dialog and automatically selects **Checklist adopted** (satisfied). The Birch summary becomes hidden. If the user explicitly clicks Birch's already-selected map button first, the otherwise identical transition retains Birch and keeps its summary visible. The historical confirmation action is absent in both variants.

**Reproduction:**

1. Render the current onboarding Goal for its actual synthetic founder; leave its automatically selected Birch check untouched.
2. Open Birch's personal **Review confirmation**.
3. Supply a fresh read changing only `gap.freshness` from current to stale, matching the preview's saved-clarification transition at `web/src/preview/api.ts:657`.
4. Observe the dialog close, Checklist become selected, and Birch's summary disappear.
5. Repeat with an explicit click on Birch's check-map button before opening confirmation; observe Birch remain selected after the same freshness change.

**Root cause:** `selectedCheckId` defaults to undefined. The visible selection is derived from current personal interventions before falling back to the first condition. The personal-flow `onPrepare` records only `followUpRequest`; it does not commit the displayed check selection. Stale assessments correctly lose current personal interventions, so an implicit reading selection is recomputed to the first, satisfied condition. Explicit map selection already has the desired reading continuity.

**User impact:** the founder loses the check they just answered and must locate it again to inspect its resulting state. The apparent jump to a met check can obscure whether the earlier question was merely recorded or actually reassessed. The test does not show Birch becoming satisfied or any unauthorized action.

**Recommended remediation:** establish the selected check when a check-specific flow is opened, and retain that selection through freshness-only changes when its identity still exists. Keep historical/read-only labels, dialog invalidation, and all stale-action authority guards intact.

**Tradeoffs/dependencies:** a genuinely removed condition, different assessment, or changed Goal version needs deliberate fallback. Preserving reading context must not preserve obsolete submission authority or reopen a stale confirmation.

**Verification strategy:** auto-default → open personal flow → successful report save → settled stale read → same selected check with recorded response visible; compare explicit-selection control; test removed conditions and changed version/assessment separately. AQ-13 proves the current component selection transition and intact historical guard using controlled source state, not a new native end-to-end save. No production code was changed.

## Cross-review confirmations and successful controls

| Case | Transition and observed result | Owner/interpretation |
|---|---|---|
| AQ-01 | Source A pending → select B → A resolves → A source appears under B | AQ-F01 confirmed |
| AQ-02 | Detail/source current → actual refresh detail 403 → cached text and Execute remain | AQ-F02 confirmed; no POST |
| AQ-03 | Source A current → close → select B → source B → correct source only | Successful control |
| AQ-04 | Saved/global/scoped Ask receipt IDs + event subscription → logout DELETE 503 → session remains authenticated, recovery IDs erased, old event loop stops | State ST-01. Mock ignores abort; one already-scheduled fetch occurs, then no continued poll across 60 seconds |
| AQ-05 | Send company Ask → type newer text → old response arrives → newer writing remains, Return to answer available, one POST | Successful race control |
| AQ-06 | Nonempty Work teaching narration → Sign out → immediate DELETE, no unsent-writing confirmation | State ST-02 |
| AQ-07 | Nonempty teaching narration → session 401 → same-person sign-in → empty teaching form, no recovery entry | State ST-02 |
| AQ-08 | Nonempty attributed Request note → session 401 → same-person sign-in → empty note, no recovery entry | State ST-02 |
| AQ-09 | Exact saved native Focus → open Assessment & sources → all three paragraphs rendered twice | Primary browser N09; component independently pins whitespace mismatch |
| AQ-10 | Extended audit fixture controls, source delay/release, 403 restore, logout failure, reauth, Work reply | Fixture smoke only |
| AQ-11 | Shared request adapter receives `422 {error, detail}` → ApiError exposes only `workflow_needs_correction` | State ST-05. Current shared client confirmed; native correction-to-success not exercised |
| AQ-12 | Ask-disabled saved GET transiently fails → Retry disabled → same-profile fresh mount reads the completed receipt | AQ-F03 confirmed; two GETs, zero POSTs |
| AQ-13 | Auto-selected Birch → open confirmation → identical assessment becomes stale → selection jumps to met Checklist; explicit Birch selection retains reading context | AQ-F04 confirmed in two controlled variants; historical action remains unavailable |
| AQ-14 | Answer → Home → Company updates → Return to answer → banner removed while Updates remains and answer stays hidden; closing Updates reveals original answer | Primary UX22 confirmed with explicit exploration precondition; a fresh visible answer → Updates alone has no Return banner |

AQ-09 source: `web/src/app/GoalConversation.tsx:117–126` compares `gap.text.trim()` with segment text joined by **two** newlines. In the exact unchanged saved Focus, `gap.text` equals all three segment texts joined by **one** newline. The condition therefore treats the same prose as additional explanation, and `:268–279` renders both. Each full segment occurs exactly twice in the disclosed region. This is not missing semantic content or model repetition: the duplication is introduced by rendering. Preserve genuinely additional fallback text when repairing duplicate normalization.

The focused reused checks prove current positive paths that would otherwise be easy to misreport as defects: needs-clarification/denied/unavailable Request preparation feedback, permitted explicit input correction, Work read-denial hiding and authorized retry, offline draft preservation, version-conflict read/correct/resubmit, control-denial hiding and draft restore, saved Ask same-ID GET retry after access restoration, a Goal draft through Home/return with preserved scope, and a deferred inline reply without stealing newer writing.

## Focused addendum — UX22 Return to answer while Company updates is open

**Severity/confidence:** Medium; confirmed with current App and the existing authored synthetic API. This cross-review finding is owned by the primary reviewer as UX22, with independent component evidence AQ-14. It is not a second Request finding or native/model qualification.

**Sequence challenge:** a freshly visible Ask answer → Company updates alone has **no** Return banner in the isolated current App. The failing transition requires an existing exploration/saved-answer state. AQ-14 establishes it through actual UI navigation: authored Ask answer → **Home** → **Company updates** → **Return to answer**. The banner then disappears, but the Company updates main remains visible, `ui.utility` is still `notifications`, the URL retains `panel=updates`, and the original answer remains hidden. **Close notifications workspace** reveals that exact original answer; only one simulated Ask POST occurred.

**Expected/impact:** Return to answer should reveal the retained answer and leave the competing foreground destination. Currently it removes the user's explicit return affordance without reaching the named destination, forcing them to infer the unrelated close control. No answer loss or regeneration was observed.

**Supported root:** `web/src/app/App.tsx:2111–2121` clears `exploringAnswer` and attempts focus but leaves `ui.utility` unchanged; the answer surface at `:2876` remains hidden for `notifications` (`:2821` is the equivalent explanation surface). The Updates main at `:3522–3548` remains mounted. This is a disagreement between retained-answer state and the utility's foreground state, not a failed Ask response.

**Recommendation/verification:** make explicit answer return coordinate the foreground destination and URL with retained answer selection. Preserve drafts, original question/scope, citations, and no-regeneration behavior. Verify the valid sequence above, direct fresh-answer → Updates → close as a control, saved bookmarked answers, source/Goal return, and keyboard focus. This audit adds no application change; the primary reviewer owns browser S43/S44 evidence. [Focused log](../evidence/updates-answer-return-vitest.log) includes both the direct-path challenge and failing transition.

## Extended browser fixture handoff

[extended-api.ts](../scripts/extended-api.ts) exports `createAuditApi(base = createPreviewApi())` returning `{fetch, controls, base}`. [extended-main.tsx](../scripts/extended-main.tsx) renders current App with a clearly marked synthetic audit banner. Every request is handled locally or by the existing in-memory preview; there is no network fallback, company connection, model contact, DB, migration, or real external effect.

The banner exposes real buttons for delaying/releasing Request sources, denying/restoring Request detail, failing/restoring sign-out, and expiring the session. Session capabilities enable fictional Work and Work requests; Requests A/B have distinct original sources, Work A/B starts waiting for a reviewer, and a simulated reply emits explicitly fictional completion text. One fictional CSV permits teaching-form exploration. Unsupported commands return an explicit audit error instead of reaching a real service. This entry is an audit artifact, not an application feature or native integration.

After aligning fixture actor references with the base scenario's canonical `founder`, AQ-10 was rerun alone and passed; see [extended-api-smoke.log](../evidence/extended-api-smoke.log). This final fixture-only check does not broaden product qualification.

Fixture validity boundary: the authored Request records use `in_progress` while omitting a delivery commitment and `deliver_by`. These omissions are not evidence that production can reach that combination. No finding alleges that the resulting due-date or commitment copy is a production defect. The confirmed source-navigation and failed-reread findings do not depend on those omitted fields. The primary reviewer separately reproduced those two failures in browser evidence E17/E19 and successful access restoration in E20.

## Coverage challenge and remaining gaps

This is sampled, risk-weighted transition coverage, not exhaustive application coverage. Source review covered producer/client/composition paths for the observed Request source states, cached authority, shared Ask recovery, Work drafts, error decoding, and Goal check reading selection. Runtime checks cover the original eleven named sequences, one later focused saved-read dependency, two controlled variants of Goal reading context, and ten focused existing cases. Existing positive proofs were reused instead of treating historical repaired defects as current allegations.

Unverified here: real browser geometry/focus/keyboard behavior; native Request/Work permissions, writes and durable restart; multi-process production race behavior; real user role withdrawal; multi-tab workflow epoch-draft restoration; every form/type/large-data combination; autonomous semantics; provider behavior; and company operation. In particular, the possible same-person workflow-correction Resume/key mismatch remains a source hypothesis, not a confirmed finding from this lane.

Requirement → affected paths → executed proof → gap: keep evidence and actionable state bound to the currently authorized Request → Request selection, source/history handlers, cached detail/roles and execution rendering → AQ-01/02 plus normal control AQ-03 → native/server and remaining sibling-path runtime proof. Preserve private writing and useful recovery across interruptions → App/session/shared client, Work teaching and Request note forms → AQ-04/06/07/08 and current successful continuity controls → durable/browser/multi-tab qualification. Display each saved assessment explanation once → GoalConversation/CitedAnswer with actual saved Focus → AQ-09 → primary reviewer browser observation. No remediation was implemented.
