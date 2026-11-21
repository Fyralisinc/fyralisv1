# 03 — End-to-end journey maps

Final audit documentation, 2026-11-09 America/Los_Angeles. These maps reconstruct the major founder
and operator journeys from the current [product model](01-product-experience-model.md),
[surface/action inventory](02-surface-interaction-inventory.md),
[state graph](04-state-interaction-graph.md), challenged reviews and
[interaction manifest](evidence/interaction-manifest.json). No additional browser run, test,
application edit, company command or model contact was performed to author this document.

Each map contains the eleven required journey elements. An implemented route or a successful click
is not the business outcome. Completion is stated separately from the narrower audit result.
The maps describe current behavior and unresolved gaps; they do not authorize later execution.

## Evidence language and scope

| Evidence tier | Meaning in these maps | Does not establish |
| --- | --- | --- |
| Source | Current producers, consumers, handlers, types and wiring inspected. | Rendered usability, actual transition success or founder comprehension. |
| Native saved-read browser | Current React reading authorized saved company records through the audit's read boundary; `N…` receipts. | Fresh model quality, company mutations, real source acquisition or production operation. |
| Fictional browser | Current React handlers exercised against authored local API behavior; `S…`/`E…` receipts. | Native issuance, persistent backend effects, real permission changes or business delivery. |
| Controlled component/client | Actual components/client functions with simulated HTTP; `AQ…` characterizations and reused focused checks. | Browser geometry, native server authorization or full native correction/recovery. |
| Native handler, fictional inputs | Actual optional onboarding handler/service/builders with typed fictional discovery and memory-only output writer; `ONB-P01`. | External OAuth, real credentials, filesystem durability, capture, activation or deployment. |
| Separate prototype browser | Goal landscape with a source-bound saved snapshot, curated orientation and browser-local additions; `P…` receipts. | Native Goal edits, authoritative new requirements, live Ask, sends or Work. |

The retained [findings challenge](reviews/findings-challenge.md) governs interpretation. In
particular: E10 contains an available but unselected capability; N15 only closed the restored
source overlay, and N16 is the successful catalog return; S14/S15 were affected by an audit-only
overlay and S16 proves receipt dismissal; S26 is an initial cached agenda and S27 is the settled
incomplete-personal-view result. None of those earlier capture names overrides its corrected
observed state. The full-reload writing limit is deliberate; same-person reauthentication loss on
specific forms is a different defect.

## Journey register

| Journey | Actor and desired outcome | Audited outcome / principal limit |
| --- | --- | --- |
| J01 | Operator connects and selects trial sources. | Formatter/selection UI and bounded native post-save response probed; external consent and real output files unexecuted. |
| J02 | Operator prepares individual access and controlled operation. | Current source/runbook reconstruction; no real roster, grant, deployment or restart operation in this audit. |
| J03 | Founder signs in and opens an available destination. | Native saved session and restricted deep links observed; fictional same-person login exercised. |
| J04 | Founder discovers what needs attention. | Empty native and populated/partial/error/recovered fictional Home sampled; Work waits are omitted. |
| J05 | Founder finds a company Goal and its connections. | Native search/filter/preview/open/return sampled; all graph/data permutations and founder mental-map comprehension unproved. |
| J06 | Founder understands a Goal's current position and remaining work. | Native saved Goal read; no reassessment or achievement transition executed. |
| J07 | Founder checks an original, asks in context and returns to writing. | Native source/read/search and unsent writing recovery observed; no native Ask submitted. |
| J08 | Founder asks a company question and follows up. | Fictional cited answer/follow-up observed; Home→Updates detour breaks Return to answer visibility; live semantics unexecuted. |
| J09 | Founder supplies clarification or drafts a follow-up. | Fictional failed-save→retry→saved contribution; derived progress remains earlier. Draft-copy/send branch only partly inspected. |
| J10 | Authorized founder records a Decision. | Fictional cancel/conflict/refresh/explicit commit/receipt/return succeeds; no native commitment or message. |
| J11 | Founder declares or revises Goal intent. | Fictional creation with draft recovery succeeds; pending focus escape observed; revision native flow unexecuted. |
| J12 | Founder reviews and adopts a next recommendation. | Source-reconstructed type-specific lifecycle; native generation/adoption unexecuted. |
| J13 | Founder interprets outcome evidence and Goal completion. | Source reconstruction; no full observation→assessment→achievement journey executed. |
| J14 | Founder compares proposed approaches/routes. | Fictional empty/populated/review comparison observed; acceptance/rejection not committed. |
| J15 | Founder reviews delegated authority. | Fictional scope/validity/confirmation reviewed; authority not accepted/revoked. |
| J16 | Founder understands company changes over time. | Fictional search and settled native saved feed observed; saved-answer return fails after a Home detour; comprehensive causal understanding unproved. |
| J17 | Founder initiates Work and reviews/corrects/reuses a method. | Source lifecycle and controlled correction-error decoding; autonomous preparation/trial/reuse unexecuted. |
| J18 | Founder answers waiting Work and finds its result. | Fictional same-case reply/return/result succeeds; actual business effect unproved. |
| J19 | Founder defines and reviews a delivery Request. | Fictional required-field/review/dirty-switch flow; no contract created. |
| J20 | Provider/requester commits, delivers and accepts a Request. | Source lifecycle only; existing minimal fixture is not native commitment/delivery proof. |
| J21 | Founder reads Request evidence through switching and permission changes. | Fictional race and denied-cache defects reproduced; current source/read restoration observed. |
| J22 | User imports a walkthrough to teach company practice. | Fictional narration and missing sign-out/relogin recovery observed; no demonstration saved. |
| J23 | Work user handles files, advanced tools and comparisons. | Fictional file preview; upload/download/tool/comparison outcomes unexecuted. |
| J24 | Founder interrupts, reauthenticates, changes identity or signs out. | Mixed positive recovery and specific loss cases; full multi-user native lifecycle remains open. |
| J25 | Founder explores the separate Goal landscape and local additions. | Browser-local save/link/return/reload and saved-source read observed; native integration unexecuted. |

## J01 — Connect and select trial company sources

Evidence: [optional onboarding source](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/app/trial_onboarding_http.py:51),
[native formatter](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/app/trial_onboarding_http.py:171),
[O02 selection UI](evidence/O02-onboarding-selection-ui.jpg),
[native post-save probe](evidence/onboarding-selection-probe.json),
[qualified review](reviews/onboarding-findings.md). Tiers: Source, fictional formatter browser and
native handler/service with fictional typed inputs and an in-memory writer.

| Element | Journey |
| --- | --- |
| 1. Entry point | Operator launches `run_trial_onboarding.py` separately and opens its authenticated trial page; it is not a React Home/onboarding route. |
| 2. Initial context/knowledge | Operator must know the approved tenant/resources, OAuth applications, credential handling and disposable-service procedure. Founder app login is a different session. |
| 3. Required steps | Bootstrap operator session → connect Slack/Notion → external consent/callback → discover resources → select exact conversations/pages → save disabled configuration → review outputs separately. |
| 4. Decisions/uncertainties | Which private/public resources are approved? Does consent expose the intended subset? Did selection save, and is this a one-time flow or editable settings? |
| 5. Information needed | Workspace/page names and kinds, selected IDs, disabled status, output locations and the next review/stop action. External consent must match approved scope. |
| 6. System actions/feedback | Native handler checks session/Origin/body and service builds allowlisted disabled payloads. Probe succeeds with 303, but redirected HTML is unchanged and checkboxes are unchecked; no saved-result receipt appears. |
| 7. State changes | Probe captures exact selected-ID `enabled:false` payloads in memory. Actual writer has write-once/idempotence semantics. Browser audit copy deliberately blocks OAuth and native save targets. |
| 8. Interruptions | Consent denied/expired state, unavailable discovery, invalid selection, writer conflict or operator leaving before reviewing output. These branches are mostly source-only. |
| 9. Recovery | Native probe rejects empty selection, preserves captured outputs and accepts explicit identical reselection. Actual file conflict/cookie recovery and external consent correction were not executed. |
| 10. Completion conditions | Operator can identify exact saved disabled sources and approved next step. Audit proves native response/readback ambiguity, not actual persisted files or a connected/ingested company. |
| 11. Immediately afterward | Review/activate protected copies only under separate authorization, then stop the disposable service/tunnel. No automatic capture, ingestion, Think, model run or founder data appears merely from selection. |

## J02 — Prepare a matching release, individual access and controlled operation

Evidence: [operator host/release runbook](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/runbooks/alpen-hosted-pilot-20261102.md:47),
[roster/restart boundary](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/runbooks/alpen-hosted-pilot-20261102.md:106),
[source workflow](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/docs/runbooks/company-sources-local-v1.md:67),
[inventory's operator boundary](02-surface-interaction-inventory.md). Tier: Source/documentation only
in this audit; prior release qualification is not rerun or promoted to production proof.

| Element | Journey |
| --- | --- |
| 1. Entry point | Operator CLI/configuration and deployment runbook, outside the founder app; no `/admin` screen is mounted in the current React shell. |
| 2. Initial context/knowledge | Operator knows existing approved principals/Persons, source entitlements, selected source/runtime bytes, database/schema and preserved ledgers/pauses. |
| 3. Required steps | Prepare matching release → configure individual roster/read owners/secrets → select approved data → verify startup/read boundaries → deliver individual access → run separately authorized operation/recovery gates. |
| 4. Decisions/uncertainties | Who may read which originals and Goals? Which operations are allowed? Which data/release is current? Are hosting, backups and live models separately authorized and qualified? |
| 5. Information needed | Exact tenant/principal/actor/policy, allowed owners/compartments, release and migration manifests, restore provenance, model/write settings and responsible recovery operator. |
| 6. System actions/feedback | Source specifies release/roster validation, native per-person runtime/policy, read-only masking and disabled providers. Failures must not silently grant or migrate. |
| 7. State changes | An actual approved launch would create sessions and expose selected data. Roster/credential changes require controlled restart; this audit performed none of those operational mutations. |
| 8. Interruptions | Mixed release/schema, wrong profile, lost secret, native entitlement withdrawal, restart, indeterminate dispatch, backup/restore failure or paused work. |
| 9. Recovery | Use reviewed exact configuration, restart/relogin and native recovery receipts. Do not reset accounting or create new grants to bypass a rejected continuation. Real restore/deployment recovery is unexecuted here. |
| 10. Completion conditions | The intended people independently reach permitted current originals/Goals, cannot cross identities, and have a proven operating/restore boundary. Source presence and local browser access alone do not meet this outcome. |
| 11. Immediately afterward | Founder enters J03. Operator remains responsible for source freshness, credentials, entitlement changes and bounded maintenance; no recurring automation or paid continuation was introduced by the audit. |

## J03 — Sign in and open a destination appropriate to the session

Evidence: [session gate](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/App.tsx:148),
[session/route inventory](02-surface-interaction-inventory.md),
[E23 same-person login](evidence/E23-same-person-sign-in.jpg),
[N19 restricted Work](evidence/N19-denied-work-deeplink.jpg),
[N20 restricted Requests](evidence/N20-denied-requests-deeplink.dom.txt). Tiers: Source, native
saved-read restricted routing and fictional reauthentication.

| Element | Journey |
| --- | --- |
| 1. Entry point | App URL/bookmark, including `view=work` or `view=requests`; SessionGate runs before ProductApp. |
| 2. Initial context/knowledge | Founder has an individual access secret supplied outside the app, or an existing session. They need not know principal IDs or native policy revisions. |
| 3. Required steps | Open → wait for session → if needed enter secret → Continue → inspect available navigation; return through Home/Company goals when a target is unavailable. |
| 4. Decisions/uncertainties | Is the service unavailable, the secret rejected or the feature not enabled? Is this the same Person as the suspended writing owner? |
| 5. Information needed | Workspace identity, understandable credential error, current destination availability and a safe return path; old URL presence does not confer access. |
| 6. System actions/feedback | Loading/outage/retry/login states exist. Operation bits hide Work/Requests navigation. N19/N20 settle to an unexplained blank main area for unavailable direct links. |
| 7. State changes | Accepted session binds identity/context/CSRF; a different identity resets navigation/reads after required writing review. Native audit began already authenticated; E23 is fictional same-person login. |
| 8. Interruptions | Rejected secret, unreachable session, cross-tab/session change, permission change or operation removal between visits. |
| 9. Recovery | Retry session or correct secret; global Home remains reachable from blank restricted routes. No native permission restoration or initial external credential delivery was executed. |
| 10. Completion conditions | Founder reaches meaningful permitted content and understands an unavailable destination. Login rendering alone is not success; N19/N20 expose the missing availability explanation. |
| 11. Immediately afterward | J04/J05 or permitted Work/Requests begins. Reauthentication must not replay a company command or expose another Person's private text. |

## J04 — Decide what needs attention without mistaking a blind spot for an obligation

Evidence: [Home attention selector](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/homeAttention.ts:79),
[coverage disclosure](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/PersonalGoalHome.tsx:558),
[N01 native Home](evidence/N01-home.jpg),
[S27 settled incomplete view](evidence/S27-home-incomplete-settled.jpg),
[S28 failed read](evidence/S28-home-read-error.dom.txt),
[S29 recovered read](evidence/S29-home-read-recovered.dom.txt),
[E04 Home with waiting Work](evidence/E04-home-missing-work-attention.jpg).

| Element | Journey |
| --- | --- |
| 1. Entry point | Home, default `/`, or `home=decisions`. |
| 2. Initial context/knowledge | Overloaded founder wants to know whether anything requires their judgment; they may have no personal relevance data, or active Goal and Work cases. |
| 3. Required steps | Read agenda → distinguish requests from company context → inspect relevant Goal/Decision → use more/other/coverage disclosures or browse company when personal priorities are absent. |
| 4. Decisions/uncertainties | What truly needs this Person? Is an item current? Does empty/incomplete mean no request or unknown coverage? Which subsystem might separately be waiting? |
| 5. Information needed | Exact request, reason/goal, currentness, scope/coverage, relationship and independent read-error state. A missing fact alone must not become a personal assignment. |
| 6. System actions/feedback | Current matching assessments supply Goal attention; Decision waiting is independent. S27 shows the settled missing-personal-priority fallback with a remaining Decision. S28 separately names personal-read failure; S29 restores it. |
| 7. State changes | Filters/visible count and attention target change; reading does not assign, pin, complete or authorize Work. Non-current assessment obligations are not promoted as current. |
| 8. Interruptions | Personal/waiting reads settle at different times, background evidence changes, previous Decision/report makes overview earlier, or Work asks for a human answer. |
| 9. Recovery | Retry failed projection, open current Goal, review saved context or use company catalog. E04 shows Work input still requires navigating to Work because Home does not aggregate it. |
| 10. Completion conditions | Founder can distinguish actual current requests, absent requests and incomplete knowledge. Sampled Home flows work, but a company-wide/all-Work attention guarantee and founder comprehension are not established. |
| 11. Immediately afterward | Open the exact request or leave with a qualified understanding. S26 is cached transition evidence, not the final incomplete state; S13 proves an unrelated staffing request survives recording a Decision. |

## J05 — Find a company Goal and understand its relationships

Evidence: [catalog source](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/GoalHome.tsx:296),
[related Goal source](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/GoalConnections.tsx:22),
[N04 typed search](evidence/N04-search-docs.jpg),
[N05 preview](evidence/N05-catalog-preview.dom.txt),
[N07 verification filter](evidence/N07-needs-verification.jpg),
[N16 successful catalog return](evidence/N16-browser-back.dom.txt).

| Element | Journey |
| --- | --- |
| 1. Entry point | Company goals from navigation/Home fallback, `view=company`, or a related Goal link. |
| 2. Initial context/knowledge | Founder has a business concern or partial phrase, not necessarily a known Goal ID; personal priority data may be absent. |
| 3. Required steps | Search → optionally filter/group/pin lens → preview a record → open Goal → inspect parent/supporting context → return to the prior catalog. |
| 4. Decisions/uncertainties | Which similarly worded Goal is intended? Proposed or declared? Does a relationship mean required or helpful? Are loaded results complete? |
| 5. Information needed | Outcome/title, current assessment label, parent relationship, source/preview, Goal identity and loaded-scope limits. |
| 6. System actions/feedback | Search/filters update URL/component state and fetch directory data; explicit graph links group supporting Goals. Native search, preview and verification filtering were observed. |
| 7. State changes | Query/filter/visible count/selection change. Catalog organization does not change native Goal priority, responsibility or lifecycle; pin is a separate preference mutation. |
| 8. Interruptions | Slow/stale assessment reads, pagination, denied/missing Goal, source/Ask detour or browser Back. |
| 9. Recovery | Retry, clear/search another term, load more, open authorized related Goal, or return to preserved browse state. N16 proves the filtered catalog return; N15 alone does not. |
| 10. Completion conditions | Founder locates the right outcome and understands relevant connections. Sampled find/open/return succeeds; exhaustive discovery, large-data scanning and a coherent company mental map remain unqualified. |
| 11. Immediately afterward | J06 begins; returning should preserve search/filter context. Relationships are meaningful existing support, not proof that every cross-team mechanism is represented. |

## J06 — Read a Goal's position, checks, requests and connected work

Evidence: [Goal composition](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/GoalBrief.tsx:1426),
[check/work wiring](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/GoalBrief.tsx:328),
[N08 entry/loading](evidence/N08-expanded-goal-loading.dom.txt),
[N09 native assessment](evidence/N09-assessment.jpg),
[N09 DOM](evidence/N09-assessment.dom.txt), [S34 earlier checks](evidence/S34-settled-reply-context.dom.txt).

| Element | Journey |
| --- | --- |
| 1. Entry point | Open Goal from Home/catalog/related Goal/answer/update; selected native ID is carried in `goal`. |
| 2. Initial context/knowledge | Founder needs the outcome, latest known situation, what remains and whether their involvement is requested. |
| 3. Required steps | Read outcome/scope → situation → choose completion check → inspect exact request/connected work → disclose assessment/sources/history when needed → act or return. |
| 4. Decisions/uncertainties | Unknown versus blocked? Current versus historical assessment? Proposed versus declared Goal? Optional inquiry versus a request to this Person? |
| 5. Information needed | Assessment/date/source basis, exact check summary, current-person request, connected work scope, prior decisions/replies and limitations. |
| 6. System actions/feedback | Exact-version focus is loaded; stale/failed states are qualified. Native N09 displays real saved checks and originals, and duplicates assessment paragraphs. Generic factual inquiry is separate from personal-request logic. |
| 7. State changes | Selected check/disclosures/drafts change; reading is not adoption, assignment or completion. A report/Decision can make the displayed assessment explicitly earlier. |
| 8. Interruptions | Focus loading/failure, new Goal version, assessment change, source detour, Work activity or private writing in another check. |
| 9. Recovery | Retry current focus, use saved history where permitted, review changed scope before reusing writing, close source/Ask and return to the current check. |
| 10. Completion conditions | Founder can explain this Goal's established position, blocker/uncertainty and legitimate next contribution. Native reading is observed; no new assessment or participant comprehension proof was executed. |
| 11. Immediately afterward | Proceed to source/Ask, clarification, Decision, optional follow-up, Next or Work. Met saved checks do not close the Goal; no request recorded does not suppress optional factual help. |

## J07 — Check an original and preserve contextual writing through a detour

Evidence: [source drawer](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/App.tsx:4060),
[reading-context composer](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/App.tsx:1666),
[N11 original](evidence/N11-goal-source.jpg), [N12 source search](evidence/N12-source-search.dom.txt),
[N13 contextual Ask](evidence/N13-source-to-ask.dom.txt),
[N17 writing recovery](evidence/N17-draft-recovery.jpg),
[N18 resumed question](evidence/N18-resume-private-ask.dom.txt).

| Element | Journey |
| --- | --- |
| 1. Entry point | A Goal/check/assessment/answer/update citation opens an authorized original. |
| 2. Initial context/knowledge | Founder wants to verify the claim or ask about a particular passage without losing Goal context or unfinished wording. |
| 3. Required steps | Open source → read/search → choose contextual Ask → type private question → dismiss/return → navigate away → reopen Unsent writing → resume exact question/context. |
| 4. Decisions/uncertainties | Is this the cited original and relevant date? Does Ask retain this Goal/passage? Has anything been sent? Which overlay currently owns Escape/Back? |
| 5. Information needed | Original locator/identity/timestamps, exact text, search result context, selected reading context and private-draft scope. |
| 6. System actions/feedback | Native saved-source reading/search and contextual composer are observed. Closing Ask restores its source origin; Unsent writing exposes exact retained text and resume controls. |
| 7. State changes | Source selection/search and page-memory draft change. Native source records are not edited; no native Ask was sent in N13–N18. |
| 8. Interruptions | Source denial/failure, stacked reading/review context, browser navigation, Goal revision or session lock. |
| 9. Recovery | Retry authorized source, close foreground layer, return via catalog/Goal/draft recovery. N15 only closes the restored source; N16 returns to catalog with search/filter preserved. |
| 10. Completion conditions | Correct original is read and exact private question can be resumed in context. This sampled native reading/return succeeds; async error announcement and full-reload draft recovery are separate limits. |
| 11. Immediately afterward | Founder can explicitly send the question later or keep reading. Leaving the page with a before-unload confirmation is not durable saving. |

## J08 — Ask a company question, read a cited answer and follow up

Evidence: [Ask interpretation](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/product/ask.py:37),
[effects/receipt consumer](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/ConversationReceipt.tsx:14),
[S22 composition](evidence/S22-ask-before-send.jpg),
[S24 answer](evidence/S24-ask-answer.dom.txt),
[S25 contextual follow-up](evidence/S25-ask-followup.jpg),
[S43 return entry](evidence/S43-ask-return.jpg),
[S44 answer behind Updates](evidence/S44-answer-behind-updates.dom.txt),
[return-through-updates control](evidence/updates-answer-return-vitest.log),
[AQ-05 delayed-answer control](reviews/adversarial-findings.md).

| Element | Journey |
| --- | --- |
| 1. Entry point | Ask dock/shortcut from Home, Goal, source, update or selected Work. |
| 2. Initial context/knowledge | Founder has an outcome question or uncertainty; scope may be company, Goal or Work. They should not need to reconstruct it on each follow-up. |
| 3. Required steps | Inspect scope → type/send → observe progress → read answer/qualifications → inspect citation or related Goal → follow up → return to original answer/context. |
| 4. Decisions/uncertainties | Is this a question, factual report, work instruction or proposed control? What changed? Is a reply ready or still running? Are citations sufficient? |
| 5. Information needed | Current scope, full question, answer/source basis, limits, actual effect receipt and recoverable saved request identity. |
| 6. System actions/feedback | Native source supports typed auto/answer/navigation/action/Work modes and native effect receipts. S22–S25 exercise actual React with authored fictional answers; AQ-05 preserves newer writing when an older answer arrives. |
| 7. State changes | Fictional Ask receipt and continuation state change; actual commands depend on native interpretation/authority. A report can be saved separately from answer text or Work preparation. |
| 8. Interruptions | Slow answer, stop request failure, transport interruption, newer typing, source/Goal detour, Home→Company updates detour, session expiry or browser reload. |
| 9. Recovery | Same-ID saved read/retry, return banner, scoped draft recovery and explicit stop. In S43/S44, answer→Home→Updates→Return to answer hides the banner but leaves Updates visible; closing Updates reveals the answer. Failed logout separately clears recovery pointers/event continuity (ST-01). |
| 10. Completion conditions | Founder receives useful supported understanding and can visibly return/continue. Initial fictional answer/follow-up succeeds, but the exact Updates return sequence fails; native autonomous semantics remain unqualified. |
| 11. Immediately afterward | Founder opens a relevant Goal/source, supplies a correction or explicitly initiates permitted Work. A natural-language answer alone is not evidence an external action happened. |

## J09 — Contribute missing information, correct a report or prepare a follow-up

Evidence: [clarification component](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/GoalFeedback.tsx:24),
[follow-up wiring](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/GoalBrief.tsx:1900),
[S31 personal confirmation](evidence/S31-personal-confirmation.jpg),
[S32 failed save](evidence/S32-confirmation-save-error.dom.txt),
[S33 successful retry](evidence/S33-confirmation-save-recovered.jpg),
[S34 settled report state](evidence/S34-settled-reply-context.dom.txt).

| Element | Journey |
| --- | --- |
| 1. Entry point | Exact Goal intervention/inquiry, Draft follow-up on a check, or conversational report/correction. |
| 2. Initial context/knowledge | Founder knows a fact, knows that it is still unknown, or needs a private message to obtain it. A factual contribution is not necessarily an assigned task. |
| 3. Required steps | Review exact question/check → write attributed information or unknown status → save → handle failure explicitly → retry → inspect saved report; alternatively draft/copy a follow-up without sending. |
| 4. Decisions/uncertainties | Is help optional or specifically requested? Which check is affected? Is the statement observed or uncertain? Does Save change progress or merely record input? |
| 5. Information needed | Question/resolution need, native Goal/version/assessment scope, current draft, save receipt and pending reassessment distinction. |
| 6. System actions/feedback | S32 reports an authored save failure with text retained; S33 retry records the fictional contribution; S34 says answer saved while assessment remains earlier. Generic optional inquiry labeling remains ambiguous in native N09. |
| 7. State changes | Attributed input/receipt is saved in the fictional adapter; the native design queues evidence/clarification independently of derived progress. Clipboard drafting does not send or assign work. |
| 8. Interruptions | Save error, changed Goal/assessment, source/Ask detour, navigation or session expiry while writing. |
| 9. Recovery | Retry same contribution where safe, review current scope before reuse, resume private draft, or edit the saved answer through permitted controls. Full native correction/processing was not run. |
| 10. Completion conditions | Correct attributed input is recorded and, for the full business loop, reflected in current understanding after authorized reassessment. Only the fictional save/recovery portion completed here. |
| 11. Immediately afterward | Progress stays qualified until reassessment; S34 selected another saved check and displayed earlier context. This is not proof that the original factual uncertainty was resolved or the Goal achieved. |

## J10 — Review, correct and record an authorized Decision

Evidence: [Decision UI](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/App.tsx:3288),
[native waiting producer](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/app/decisions.py:231),
[S05 confirmation](evidence/S05-decision-choice-review.jpg),
[S08 conflict feedback](evidence/S08-decision-conflict-feedback.dom.txt),
[S11 recorded choice](evidence/S11-decision-recorded.jpg),
[S13 preserved staffing](evidence/S13-home-all-after-decision.dom.txt),
[S16 proper dismissal](evidence/S16-receipt-dismissed.dom.txt).

| Element | Journey |
| --- | --- |
| 1. Entry point | Home Decisions filter, Goal Your part, or recorded Decision link. |
| 2. Initial context/knowledge | Founder has decision/approval/delegation authority for this exact scope and needs to understand options, constraints and what the choice changes. |
| 3. Required steps | Open request → inspect basis/options → select → review consequence → cancel or explicitly commit; if stale, read feedback → refresh → review current version → commit → return. |
| 4. Decisions/uncertainties | Which option is appropriate? Is this current? Does recording the choice approve a broader launch or notify someone? |
| 5. Information needed | Exact question, authority binding/scope, options, constraints, version, related Goals and no-send consequence. |
| 6. System actions/feedback | Fictional cancellation works; stale commit returns 409; current refresh/review/commit succeeds with receipt. It states that no message was sent and supports copying a handoff. |
| 7. State changes | Fictional Decision becomes committed; its waiting item is removed; Goal overview is qualified as needing update. Independent Atlas staffing remains on Home in S13. |
| 8. Interruptions | Newer Decision while review is open, network uncertainty, source detour or another modal layer. |
| 9. Recovery | Refresh/version-specific explicit correction, safe same-command behavior and receipt return. S14/S15 did not dismiss because an audit overlay intercepted; S16 confirms ordinary dismissal succeeds. |
| 10. Completion conditions | The intended current scoped choice is recorded once and its consequence understood. Fictional mechanics complete; real native authority/effect and external handoff were not exercised. |
| 11. Immediately afterward | Return Home/Goal, share the decision separately if needed and reassess derived progress. Recording one choice does not silently close unrelated work or authorize every later action. |

## J11 — Declare or revise a Goal without losing the statement

Evidence: [Goal editor](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/GoalFeedback.tsx:911),
[S17 creation entry](evidence/S17-add-goal.jpg),
[S19 recovered editor](evidence/S19-goal-editor-resume.dom.txt),
[S20 pending save](evidence/S20-pending-goal-save-focus.jpg),
[S21 created Goal](evidence/S21-goal-created.dom.txt),
[pending-focus review](reviews/accessibility-findings.md).

| Element | Journey |
| --- | --- |
| 1. Entry point | Add goal on Home/catalog when permitted; Edit goal statement from Goal options when revision is permitted. |
| 2. Initial context/knowledge | Founder knows the desired outcome and allowed owner; intent wording should remain their attributed declaration. |
| 3. Required steps | Open editor → choose owner if applicable → write outcome → optionally interrupt/resume → save → observe exact created/revised record or conflict correction. |
| 4. Decisions/uncertainties | What should be true at success? Who owns the intent? Is this an edit or a new Goal? Will progress be inferred merely from saving it? |
| 5. Information needed | Statement, attribution, owner options, expected version for revision and explanation that assessment is separate. |
| 6. System actions/feedback | Fictional draft survives interruption and creation returns 201/Goal detail. Pending save disables fields; the parent's direct focus probe observed Tab escaping to BODY before successful completion. |
| 7. State changes | Fictional Goal declaration is created; actual native create/revise would preserve original Evidence and version/CAS semantics. No real Goal was changed in this audit. |
| 8. Interruptions | Close/cancel, auth loss, changed current version, slow save, validation failure or uncertain response. |
| 9. Recovery | Resume tracked draft, review latest version for conflict, correct explicit input and retry safely. Pending reverse traversal/failure correction and full native revision flow remain unexecuted. |
| 10. Completion conditions | Exact intended declaration/revision is saved under the right owner once and remains findable; creation is not current progress or achievement. Only fictional creation completed here. |
| 11. Immediately afterward | Open Goal; assessment is separately needed before current checks/next action. Do not claim one successful synthetic creation proves every revision/lifecycle branch. |

## J12 — Generate, review and adopt a Goal next recommendation

Evidence: [Next types/acceptance](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/model.ts:143),
[type-specific confirmation](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/GoalBrief.tsx:833),
[acceptance receipt](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/GoalBrief.tsx:921),
[Goal Work launch](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/GoalWorkLaunch.tsx:142).
Tier: Source; saved prototype suggestions do not qualify native generation/adoption.

| Element | Journey |
| --- | --- |
| 1. Entry point | Suggested next action/Review next step or permitted next generation on an active declared Goal with current assessment. |
| 2. Initial context/knowledge | Founder needs useful guidance and must distinguish a suggestion, a commitment, an investigation and executable Work. |
| 3. Required steps | Obtain current recommendation → inspect rationale/scope → choose type-specific review → explicitly adopt/open question/create supporting Goal/open Decision; separately start permitted executable Work if available. |
| 4. Decisions/uncertainties | Factual question or owner choice? Supporting outcome or one action? Missing authority requirements? Existing work or separate case? |
| 5. Information needed | Exact Goal/version/assessment, current run/digest, recommendation rationale, expected effect, acceptance status and existing related work. |
| 6. System actions/feedback | Types and currentness gate acceptance; missing owner-choice requirements are named. Confirmation says what will be recorded and that it does not send/carry out work. |
| 7. State changes | Native acceptance can create/reuse child Goal, open inquiry/Decision or record recommendation-only adoption. Work issuance is another guarded transition, not implied by adoption. |
| 8. Interruptions | Stale assessment/run, denied grants, no next/insufficient context, failed/indeterminate generation or existing job requiring attention. |
| 9. Recovery | Read saved current request, refresh only when permitted, review latest assessment and reuse existing job controls. No fresh generation/spending/resumption occurred here. |
| 10. Completion conditions | Correct native acceptance record exists; actual business progress additionally requires the resulting investigation/Goal/Work outcome. Neither native acceptance nor downstream completion was executed in this audit. |
| 11. Immediately afterward | Follow the exact destination, share recommendation separately if needed, or monitor the existing Work. Parent Goal still needs new supported evidence/reassessment. |

## J13 — Judge outcomes, correct observations and understand Goal completion

Evidence: [outcome model](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/model.ts:545),
[outcome observation/evaluation UI](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/GoalFeedback.tsx:384),
[Goal completion distinction](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/GoalBrief.tsx:1572),
[history/record surfaces](02-surface-interaction-inventory.md). Tier: Source; no full native outcome
or Goal-close transition was executed.

| Element | Journey |
| --- | --- |
| 1. Entry point | Goal Outcomes/observations, prior expectations or closed/historical Goal record. |
| 2. Initial context/knowledge | Founder wants to know whether the result actually happened, whether it helped and whether the Goal can be regarded as complete. |
| 3. Required steps | Read expected outcome → inspect recorded observations/source → contribute or correct a permitted observation → separately request evaluation if allowed → inspect current assessment/lifecycle. |
| 4. Decisions/uncertainties | Reported versus independently supported outcome? Execution versus usefulness? Are all saved checks met, or is native Goal closure actually recorded? |
| 5. Information needed | Expected effect, attributed observations, correction authority, evaluation layers, dates/sources, assessment freshness and native closure reason. |
| 6. System actions/feedback | Source exposes separately permitted observation/evaluation controls and historical records. Goal copy explicitly separates met checks from achieved/closed intent. |
| 7. State changes | Native observations/corrections/evaluations have their own records; they do not automatically rewrite original intent or prove real-world completion. |
| 8. Interruptions | Missing/contradictory evidence, stale inputs, denied observation/evaluation operation, changed Goal version or pending assessment. |
| 9. Recovery | Read history, correct only an issued eligible observation, supply attributed evidence and seek separately authorized reassessment. No hypothetical missing fact is silently filled. |
| 10. Completion conditions | Founder can distinguish supported effect/usefulness and recorded native lifecycle. No observation→evaluation→updated checks→Goal achievement journey was completed here; a visible met-count is insufficient. |
| 11. Immediately afterward | Return to priorities or review remaining uncertainty. Existing saved/closed Goals stay readable under current access; successful Work/Request does not by itself close a parent Goal. |

## J14 — Compare a proposed route or scenario

Evidence: [utility composition](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/App.tsx:3522),
[route confirmation](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/App.tsx:3791),
[S36 no approach](evidence/S36-approaches-empty.dom.txt),
[S37 saved proposal](evidence/S37-approaches-populated.jpg),
[S38 comparison](evidence/S38-route-comparison.dom.txt). Tier: Fictional browser reads/review plus Source.

| Element | Journey |
| --- | --- |
| 1. Entry point | Goal More goal tools → Review proposed approaches. |
| 2. Initial context/knowledge | Founder is considering how to pursue the selected Goal; a saved alternative is not execution or launch approval. |
| 3. Required steps | Open approaches → inspect empty state or proposal → compare current/proposed route/affected Goals → review consequence → cancel or explicitly accept/reject when permitted. |
| 4. Decisions/uncertainties | Is an alternative available? What changes relative to current route? Which Goals are affected? Does route acceptance perform work? |
| 5. Information needed | Proposal/rationale/status, current/proposed entries, affected Goal context, exact version/allowed actions and explicit execution distinction. |
| 6. System actions/feedback | S36 shows no saved proposal; S37/S38 expose a fictional saved alternative and confirmation explaining that work still needs to be carried out. |
| 7. State changes | Review/cancel surface state changes only in the audit. Native acceptance/rejection would transition the exact reviewed scenario/route; no such transition was committed. |
| 8. Interruptions | Proposal/version change while reviewing, comparison read failure, access loss or source/Goal detour. |
| 9. Recovery | Refresh latest proposal, review changed comparison, cancel/close to Goal and preserve writing. Conflict/error completion branches are source-only here. |
| 10. Completion conditions | Founder understands and deliberately records the intended route decision. Audit reaches comparison/review, not acceptance/rejection or real pursuit progress. |
| 11. Immediately afterward | Return Goal; any accepted route still requires separately authorized work and evidence. Do not equate this route utility with the Decision-choice journey J10. |

## J15 — Review and accept or revoke delegated authority

Evidence: [delegation model](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/model.ts:527),
[delegation confirmation](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/App.tsx:3791),
[S39 permission scope](evidence/S39-delegated-permissions.jpg),
[S40 confirmation](evidence/S40-delegation-review.dom.txt). Tier: Fictional browser review plus Source.

| Element | Journey |
| --- | --- |
| 1. Entry point | Goal More goal tools → Review delegated permissions. |
| 2. Initial context/knowledge | Founder needs to know who can decide/approve/delegate for this exact Goal and during which validity window. |
| 3. Required steps | Open saved proposal → read parties/scope/Goals/dates → inspect acceptance or revocation consequence → cancel or explicitly confirm under current native authority. |
| 4. Decisions/uncertainties | Who grants/receives authority? Is it current and applicable? Does accepting one scope permit broader actions or source access? |
| 5. Information needed | Delegator/delegate, parent binding, exact scope/Goals/validity, current status/version and allowed actions. |
| 6. System actions/feedback | S39/S40 display a fictional proposed decision delegation, validity dates and confirmation that recorded limits are accepted. Its dated fixture is not proof of real current authority. |
| 7. State changes | Audit opens/reviews only. Native accept/revoke would change the exact authority record; no actual permission was expanded or revoked. |
| 8. Interruptions | Expiry/version change, access loss, native rejection, source detour or unanswered consequence. |
| 9. Recovery | Read current delegation, use latest-version review, cancel/close to Goal; reauthorization stays native. Correction/success/revocation were not exercised. |
| 10. Completion conditions | Correct bounded delegation is recorded and understood. Audit proves reviewability, not native acceptance, usable delegated authority or successful downstream action. |
| 11. Immediately afterward | Only separately permitted scoped actions may be taken; no spending, Goal completion or unrelated source visibility follows automatically. |

## J16 — Read company developments and follow their Goal impact

Evidence: [updates source](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/GoalUpdates.tsx:71),
[S41 feed](evidence/S41-company-updates.jpg),
[S42 update search](evidence/S42-update-search.dom.txt),
[N22 settled native feed](evidence/N22-native-updates-settled.jpg),
[N22 DOM](evidence/N22-native-updates-settled.dom.txt),
[S44 retained Updates](evidence/S44-answer-behind-updates.jpg),
[return-through-updates characterization](evidence/updates-answer-return-vitest.log).

| Element | Journey |
| --- | --- |
| 1. Entry point | Company updates from top navigation/Goal, `panel=updates`. |
| 2. Initial context/knowledge | Founder returns after time away and wants material changes, original basis and consequences, not an undifferentiated notification count. |
| 3. Required steps | Open feed → distinguish company developments/Goal updates → search loaded records → expand full text/history → inspect source or affected Goal → return. |
| 4. Decisions/uncertainties | When was this event versus when was it recorded? Is a Goal impact currently established? Are there more unloaded records? Is this new meaning or only a Goal record edit? |
| 5. Information needed | Current/previous statement, dates, original sources, relevant Goal impacts, loaded-scope/pagination and update type. |
| 6. System actions/feedback | Fictional search/impact navigation is sampled. N21 began a native read; N22 is the settled populated saved feed, including more-history controls and explicit recorded-date/Goal-impact qualification. |
| 7. State changes | Search/filter/reading order/acknowledgement preferences may change; feed reading does not revise State or create assignments. |
| 8. Interruptions | Independent developments/Goal-update pages, read failure, source/Ask detour, changing records, incomplete loaded history, or a saved answer already in exploration state after a Home detour. |
| 9. Recovery | Retry failed source/feed, load more, clear search or close to base. S43/S44 Return to answer leaves Updates visible and removes the banner; explicit Close Updates reveals the retained answer. Direct fresh-answer→Updates has no banner and is not this reproduction. |
| 10. Completion conditions | Founder understands relevant changes and returns to their prior work. Saved native feed rendering succeeds, while the exact saved-answer return sequence fails; broader synthesis remains unproved. |
| 11. Immediately afterward | Open affected Goal, ask about the update or inspect its original. Do not label the settled native feed empty from its earlier loading capture. |

## J17 — Describe Work, review/correct a method, run it and approve future reuse

Evidence: [conversation Work preparation](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/src/fyralis/product/conversation.py:132),
[workflow phases](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/api/workflows.ts:78),
[review/case-method correction](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/WorkflowReview.tsx:752),
[future reuse approval](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/WorkflowReview.tsx:1347),
[ST-05 controlled error-path evidence](reviews/state-findings.md). Tiers: Source and bounded
controlled client/component checks; no current audit live-model preparation/trial.

| Element | Journey |
| --- | --- |
| 1. Entry point | Ask outcome instruction from Work/Goal/company, or saved method review in an Ask receipt. |
| 2. Initial context/knowledge | Founder knows what result they need and company-specific nuances; they may be a use-only employee rather than a method author/promoter. |
| 3. Required steps | Describe outcome → select applicable saved method or propose approach → resolve typed case inputs → review outcome/method/checks/limits → explicitly run → inspect result → separately approve future scope if appropriate. |
| 4. Decisions/uncertainties | Is a saved method appropriate? What is this-case input versus a future behavior change? Is the user authorized to author/promote, or only continue a case? |
| 5. Information needed | Exact inputs/authorized references, applicability/exclusions, actions/checks/limits, required current examples, trial result and future reuse scope. |
| 6. System actions/feedback | Native selection/preparation/authoring own admission. UI supports this-case/future-case correction. Shared client drops native 422 `detail`, exposing an opaque code; structured preparation feedback is a separate functioning path. |
| 7. State changes | A real approved journey would create authoring revisions, exact Work and separately reusable method publication. This audit executes no such native sequence and no allowance increase. |
| 8. Interruptions | Missing/denied/unavailable inputs, stale example/version, blocked/indeterminate stage, budget/pause boundary, long trial or interrupted correction. |
| 9. Recovery | Read exact saved review/stage, explicitly correct case or method, retain writing and use safe same-command recovery. Workflow epoch-resume mismatch remains a hypothesis, not proven deleted text. |
| 10. Completion conditions | Intended case effect/checks succeed; method reuse additionally requires separately reviewed successful scope. Source/read/error decoding alone does not establish autonomous task reliability. |
| 11. Immediately afterward | Result remains in Work; user can stop teaching or approve bounded future reuse. Saving a method never authorizes unrequested autonomous Work. |

## J18 — Answer waiting Work, leave and return to its result

Evidence: [Work controls](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/WorkReceipt.tsx:133),
[E03 reviewer question](evidence/E03-waiting-work-detail.jpg),
[E04 Home omission](evidence/E04-home-missing-work-attention.dom.txt),
[E05 retained reply](evidence/E05-work-reply-resume.dom.txt),
[E06 fictional result](evidence/E06-work-reply-sent.jpg).

| Element | Journey |
| --- | --- |
| 1. Entry point | Permitted Work navigation, exact `work` query selection, Goal related job or saved Ask Work receipt. |
| 2. Initial context/knowledge | Founder previously initiated or can respond to this case; a job now needs a reviewer answer rather than a new task. |
| 3. Required steps | Choose waiting job → read exact question → type reply → optionally leave/return → send → inspect same-case status/result. |
| 4. Decisions/uncertainties | Which case and current wait? Is an attachment actually required? Does replying continue this job or start another? |
| 5. Information needed | Outcome/case identity, current wait/question/version/key, private reply, available files and result/check evidence. |
| 6. System actions/feedback | E03 asks who should review packet A but also gives a generic file-request instruction. E05 retains text through navigation; E06 returns authored completed/result state after explicit reply. |
| 7. State changes | Only fictional Work wait/result changes in this audit. Real native reply admission must retain exact case/wait authority and independent business-effect checks. |
| 8. Interruptions | New wait while typing, source/file detour, access denial, offline response, needs-attention/budget boundary or returning through Home. |
| 9. Recovery | Review changed question before reusing draft; retry authorized read; respond through same case. Home does not list the two fictional Work waits, so user must navigate back to Work. |
| 10. Completion conditions | Correct human input continues the same job and the intended checked result is available. Fictional mechanics complete; no real packet, external effect or native execution/restart proof. |
| 11. Immediately afterward | Read/download appropriate result if available, return Goal or leave while work continues. File upload is optional in the observed text-only case and was not required for the successful fictional reply. |

## J19 — Define and review a formal delivery Request

Evidence: [Request workspace](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/CapabilityRequests.tsx:344),
[Request terms](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/CapabilityRequests.tsx:1254),
[E10 new form](evidence/E10-new-request-empty-catalog.dom.txt),
[E11 required details](evidence/E11-request-required-details.jpg),
[E12 terms review](evidence/E12-request-review.dom.txt),
[E13 dirty-switch guard](evidence/E13-request-unsaved-guard.jpg).

| Element | Journey |
| --- | --- |
| 1. Entry point | Work requests navigation, or Goal follow-up Prepare Request when capability-request permission/provider options exist. |
| 2. Initial context/knowledge | Founder wants a provider/team to agree delivery terms. This is distinct from asking Fyralis to execute one assistant Work case. |
| 3. Required steps | Choose provider → New request → choose evidenced capability → specify outcome/quantity/unit/destination/specification/criteria/deadline as appropriate → review → explicitly create. |
| 4. Decisions/uncertainties | Which provider/capability? What exactly constitutes delivery and acceptance? Are required delivery details hidden? Does creating mean provider commitment? |
| 5. Information needed | Current capability/catalog, scope, complete terms, requested deadline versus unknown, acceptance criteria and requester identity. |
| 6. System actions/feedback | E10 has one authored available capability, not an empty catalog. E11 validation exposes required delivery details; E12 reviews complete fictional terms; copy explicitly says provider has not committed. |
| 7. State changes | Audit changes an unsaved fictional form/review only, then discards it deliberately to switch. No simulated or native Request creation was issued in this browser journey. |
| 8. Interruptions | Missing capability, no request role, switching provider/record, invalid required fields, response uncertainty or session loss. |
| 9. Recovery | Keep editing or explicitly discard on switch; correct fields without retyping; pending-command retry preserves identity. Same-person expiry loses some Request form writing (J24). |
| 10. Completion conditions | Intended exact Request is saved once and its non-commitment status is understood. Audit reaches validated review/dirty-switch recovery, not contract creation or delivery. |
| 11. Immediately afterward | Provider assessment/commitment begins J20. A new Request is not the same object as a queued Work job; no observed founder-comprehension study resolves the entry terminology. |

## J20 — Assess, commit, fulfill, accept and learn from a delivery Request

Evidence: [human commitment](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/CapabilityRequests.tsx:735),
[Work preparation/execution](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/CapabilityRequests.tsx:826),
[delivery report](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/CapabilityRequests.tsx:948),
[acceptance](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/CapabilityRequests.tsx:1000),
[learning](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/CapabilityRequests.tsx:1139).
Tier: Source. Existing E14–E20 minimal `in_progress` fixtures are not native commitment/delivery proof.

| Element | Journey |
| --- | --- |
| 1. Entry point | Saved Request under current request/plan/execute/accept roles, which can differ between people. |
| 2. Initial context/knowledge | Requester and provider need a shared agreement, actual scheduling/resources and an acceptance standard; neither a capability record nor a request is a delivery promise. |
| 3. Required steps | Assess → answer named human question/revise terms → confirm real reservations/resources/deadline → commit → record start/execute scoped Work → report cumulative delivery → accept or request rework → learn/reassess. |
| 4. Decisions/uncertainties | Are conditions/capacity sufficient? Who can commit/execute/accept? Which report is current? Is delivery independent evidence or attributed report? |
| 5. Information needed | Current assessment, commitment/reservation reference, stock evidence, exclusive resource window, promised time, exact delivery/report/criteria and participant roles. |
| 6. System actions/feedback | Native statuses and role gates separate commitment/start/fulfillment/report/acceptance. Structured Work feedback can ask for correction; human reports remain distinct from independently verified performance. |
| 7. State changes | A complete native journey would persist terms, assessment, commitment/bookings, Work, delivery, acceptance/rework and learning. None of that full backend lifecycle was executed by this audit. |
| 8. Interruptions | Missing info, overlapping resources, changed terms/evidence, suspension/failure/withdrawal, denied role, stale report or exhausted/paused Work. |
| 9. Recovery | Explicit current reassessment/reconfirmation, permitted corrections, same-command retry and exact-report acceptance; preserve history and don't reopen grants/pauses. |
| 10. Completion conditions | Agreed delivery is genuinely fulfilled and accepted, with supported outcome learning. A visible Execute button or fictional status cannot establish this result. |
| 11. Immediately afterward | Request history/source remains readable; parent Goal still requires warranted progress reassessment. The missing commitment in the minimal audit fixture must not be reported as a native lifecycle contradiction. |

## J21 — Read Request evidence across switching, denial and restoration

Evidence: [source/history handlers](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/CapabilityRequests.tsx:1172),
[retained detail consumer](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/CapabilityRequests.tsx:302),
[E17 late A source under B](evidence/E17-late-source-on-B.jpg),
[E19 denied current read](evidence/E19-request-read-denied.dom.txt),
[E20 restored read](evidence/E20-request-access-restored.jpg),
[AQ controls](reviews/adversarial-findings.md).

| Element | Journey |
| --- | --- |
| 1. Entry point | Selected Request → Original evidence and history, captured Work source or Refresh work and answers. |
| 2. Initial context/knowledge | Founder compares agreements and expects the displayed original to belong to the selected current Request under current access. |
| 3. Required steps | Open A source → switch B while read is pending → read B/current source; refresh after access change → handle denial → explicitly restore fictional permission/retry. |
| 4. Decisions/uncertainties | Which Request does this source support? Is cached detail still current? Are commands usable after a denied reread? |
| 5. Information needed | Selected Request/evidence identity, locator, current read/authority state, unsent text and clear recovery. |
| 6. System actions/feedback | E17 shows late A content inside B details. E19 shows a failed-read alert plus retained B/source/Execute control. E20 successfully reloads B after simulated restoration; normal AQ-03 sequential switching is a positive control. |
| 7. State changes | Fictional read permissions/async completions and component cache change. No incorrect native association, new unauthorized server disclosure or Work POST is established. |
| 8. Interruptions | Delayed original/history response, provider/Request change, source close, denied detail or independent list/catalog responses. |
| 9. Recovery | Open correct B source, close/reopen, restore simulated permission and retry. Current defects require correlating completions and withholding denied cached authority while preserving private writing. |
| 10. Completion conditions | Only correctly bound currently readable evidence/affordances are released, and permitted restoration succeeds. Audit proves two failures plus bounded read recovery, not native revocation/execution. |
| 11. Immediately afterward | Continue the correct Request or return; sibling history/captured-source races remain source-inventoried, not separately interaction-proven. |

## J22 — Import a walkthrough and preserve company-practice narration

Evidence: [walkthrough teaching](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/WorkHub.tsx:903),
[E25 advanced import](evidence/E25-teaching-advanced.jpg),
[E27 narration](evidence/E27-untracked-teaching-writing.dom.txt),
[E28 sign-out without review](evidence/E28-teaching-signout-loss.dom.txt),
[E29 empty after login](evidence/E29-teaching-empty-after-login.jpg),
[ST-02 component controls](reviews/state-findings.md).

| Element | Journey |
| --- | --- |
| 1. Entry point | Work → Teach Fyralis or import a walkthrough → advanced existing-walkthrough import. The preferred Describe the work entry instead starts J17. |
| 2. Initial context/knowledge | User has observed company practice and exact actions/files to share; an observation/example is not automatically a reusable approved method. |
| 3. Required steps | Start capture → perform/share eligible actions/files → stop → choose artifacts → explain scope/action/rationale/example → save demonstration; separately author/review/trial/promote if needed. |
| 4. Decisions/uncertainties | What belongs in the shared example? What was actually observed versus a hypothesis? Does save teach a reusable method or only record evidence? |
| 5. Information needed | Exact artifact revisions/action receipts, omissions, scope, narration, attribution and correction of prior demonstration if applicable. |
| 6. System actions/feedback | Source explicitly says importing does not create a method itself. Browser reaches narration; nonempty text does not appear in global Unsent writing or sign-out review, and E29 returns an empty form. |
| 7. State changes | Audit creates only local narration/recording state; no demonstration/evidence/native method was saved. Sign-out/relogin discards untracked text in the fictional session. |
| 8. Interruptions | Navigation, insufficient artifacts, upload/action failure, source changes, explicit sign-out or involuntary same-person expiry. |
| 9. Recovery | Existing tracked draft recovery does not cover observed teaching narration. Source/component proof identifies the producer gap; no automatic reconstruction or tool replay is authorized. |
| 10. Completion conditions | Exact intended observed practice is saved with its sources and user can recover interrupted narration. Audit establishes failure of recovery/accounting, not successful demonstration admission/reuse. |
| 11. Immediately afterward | A saved demonstration would become source evidence; reusable company behavior still needs the separate J17 authority/review lifecycle. |

## J23 — Handle Work files, advanced operations and comparisons

Evidence: [files/preview/download source](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/WorkHub.tsx:775),
[upload UI](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/WorkHub.tsx:588),
[comparison/advanced source](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/WorkHub.tsx:1111),
[E07 fictional file preview](evidence/E07-work-file-preview.jpg),
[Work surface inventory](02-surface-interaction-inventory.md).

| Element | Journey |
| --- | --- |
| 1. Entry point | Work files section, current Work reply attachment support, or Advanced tools & comparisons. |
| 2. Initial context/knowledge | User needs to supply/read a relevant artifact, retrieve results or inspect an installed comparison; advanced tools are not required for ordinary Ask use. |
| 3. Required steps | Choose workspace/view → preview exact file/revision or explicitly upload/download → if needed open installed comparison/current native tool → inspect result/source and return to case. |
| 4. Decisions/uncertainties | Current result or source/reference? Which workspace/revision? Is upload optional or requested? Which qualified operation/comparison is applicable? |
| 5. Information needed | Artifact role/revision, current access, upload limits/expected revision, exact tool/version/resources/arguments, comparison evidence/limits. |
| 6. System actions/feedback | Source provides preview/download/upload/retry and native comparison/tool controls. E07 previews a fictional CSV; no download, upload, comparison read or tool effect was executed. |
| 7. State changes | Browser preview/selected file state only is observed. Actual upload/tool execution would have its own native records/receipts and independent authority. |
| 8. Interruptions | Missing/foreign artifact, changed revision, upload uncertainty, workspace change, denied tool, incorrect arguments or comparison unavailable. |
| 9. Recovery | Retry exact pending upload/read under current scope, use current head/version and preserve same-case reply. Never retry an unknown effect as a new command. Most branches remain source-only. |
| 10. Completion conditions | Correct allowed file/result is available or intended qualified operation independently succeeds. Only fictional preview completed in this audit. |
| 11. Immediately afterward | User explicitly submits any related Work answer; uploading alone does not reply/continue the job. A measured-comparison screen does not establish improved company outcomes. |

## J24 — Interrupt, reauthenticate, switch identity and sign out safely

Evidence: [identity-bound draft provider](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/GoalDrafts.tsx:24),
[identity switch](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/app/App.tsx:165),
[logout client](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/api/client.ts:531),
[E21 unsaved note](evidence/E21-request-note-before-expiry.jpg),
[E24 lost after same-person login](evidence/E24-request-note-lost.dom.txt),
[state recovery proof/limits](reviews/state-findings.md),
[native private-writing return](evidence/N18-resume-private-ask.dom.txt).

| Element | Journey |
| --- | --- |
| 1. Entry point | Any writing surface, session expiry/other-tab change, Account Sign out or returning after absence/restart. |
| 2. Initial context/knowledge | Founder expects private writing to remain private and recoverable under the promised app-lifetime boundary; saved native records differ from unsent drafts. |
| 3. Required steps | Write → interrupt/navigate/lock → same-person login/resume; or review unsent work before sign-out; different-person login requires explicit discard/cancel; reopen saved record under fresh access. |
| 4. Decisions/uncertainties | Same Person? Was input sent or merely typed? Did sign-out succeed? Is a record still current? Will full reload discard unsent text? |
| 5. Information needed | Current identity/scope, exact private draft, pending/saved receipt IDs, explicit loss boundary, clear sign-out result and safe recovery control. |
| 6. System actions/feedback | Tracked N17/N18 writing survives navigation. E21–E24 loses attributed Request note on same-person expiry/login; E27–E29 teaching bypasses review/loses text. AQ-04 confirms failed logout clears recovery pointers/stops event subscription while server session still authenticates. |
| 7. State changes | Identity/context fences/cache resets protect cross-account reads; Map retains only registered writing. Full reload deliberately loses page-memory drafts. Native saved work/answers have separate server custody. |
| 8. Interruptions | 401, different account cookie, rejected credential, cancelled switch, failed DELETE, service restart, stale native target or browser/process loss. |
| 9. Recovery | Same-person tracked draft recovery, explicit account-switch cancellation/discard, safe native saved-read retry. Missing teaching/Request producer registration and failed-logout continuity remain defects; workflow epoch-resume remains unconfirmed. |
| 10. Completion conditions | Exact same-person work resumes, new identity receives no old writing and sign-out state is coherent. Audit establishes specific positive/negative slices; no full native two-user/restart/multi-tab campaign was performed here. |
| 11. Immediately afterward | Reauthorize current records before action; resume only explicitly and within existing budget/pause authority. Do not promise durable full-reload recovery or automatically replay a model/company command. |

## J25 — Explore the separate Goal landscape and add browser-local missing work

Evidence: [separate entry](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/prototypes/goal-landscape/main.tsx:8),
[explicit preview boundary](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/prototypes/goal-landscape/prototype.tsx:653),
[local schema](/Users/rachinkalakheti/Documents/ChatGPT/fyralisv1/web/src/prototypes/goal-landscape/additions.ts:26),
[P02 wording review](evidence/P02-addition-review.jpg),
[P06 precise parent return](evidence/P06-parent-return.dom.txt),
[P07 reload retention](evidence/P07-restored-after-reload.jpg),
[P08 original source](evidence/P08-prototype-native-source.dom.txt).

| Element | Journey |
| --- | --- |
| 1. Entry point | Separate Goal-landscape host with curated saved key (`docs`, `erpc`, `funding`, `bridge`), not native `App` Goal routing. |
| 2. Initial context/knowledge | Founder/design reviewer reads curated orientation over unchanged saved assessments and wants to note missing requirements/supporting Goals/actions. |
| 3. Required steps | Read whole-Goal orientation → select requirement/check → Add something missing → natural wording → review kind/required-helpful placement → save local item → optionally link saved Goal → visit/return → reload/read source. |
| 4. Decisions/uncertainties | Requirement, supporting Goal or action? Required or helpful? Existing native Goal link versus local draft? Is the addition authoritative/company-visible or only local? |
| 5. Information needed | Native check/source basis, curated-copy limitation, exact tenant/person/Goal local scope, relationship/placement and browser-only persistence. |
| 6. System actions/feedback | P01–P09 exercise local save/link/precise parent return/reload and allowlisted saved-source read. Four saved Goal orientations were inspected. Ask/follow-up retains writing but explicitly cannot obtain new answers/send. |
| 7. State changes | Isolated browser-local additions/drafts/history change; native assessments/Goals/requests remain unchanged. An audit-only helpful link tests navigation, not actual business necessity. |
| 8. Interruptions | Source detour, linked-Goal navigation, reload, local storage failure, competing tab/revision, changed assessment attachment or missing saved link. |
| 9. Recovery | Return to exact local parent/item, read prior wording, archive/restore and rebase only dirty writing under local guards. Reload/link retention is observed; every storage/conflict/edit/archive branch was not re-executed in this audit. |
| 10. Completion conditions | Reviewer understands the Goal and preserves a clearly local addition through supported detours/reload. Native authoring/integration, semantic necessity, live Ask and founder comprehension remain unqualified. |
| 11. Immediately afterward | Continue design review or return to saved source/check. Nothing is adopted, sent, assigned or executed in the native product because the prototype local record exists. |

## End-to-end completion accounting

The recorded journeys establish useful actual reading/interaction slices and several recoverable
fictional success flows. They also expose current frontend failure mechanisms with successful
controls. The audit does **not** complete source acquisition → autonomous company understanding
→ founder judgment → native Work/contract delivery → independent effect verification → updated
Goal understanding → durable production return as one chain.

In particular, these outcomes remain separate and incomplete: real external OAuth/source intake;
actual individual credential delivery/production operation; unfamiliar-founder company-map
comprehension; fresh native Ask/model quality; native method trial/reuse and Request commitment/
delivery/acceptance; a correction reflected in current derived understanding; Goal achievement;
native multi-user restart/restore; and full assistive-technology/device task qualification.
Source/route inventory, screenshots, authored replies and test counts cannot substitute for them.

These are audit coverage boundaries, not requests to execute broader gates now. No authority,
spend, continuation, deployment or company-data change follows from this document.
