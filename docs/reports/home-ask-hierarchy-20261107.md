# Home and Ask: next action and shared hierarchy

2026-11-07. Extends the [Goal hierarchy correction](goal-action-hierarchy-20261107.md) to Home and Ask.
No product-wide redesign acceptance is implied.

| Requirement | Affected paths | Executed proof |
|---|---|---|
| Obvious Home action | HomeGoalCard, PersonalGoalHome, home-navigation.css | Visible Open goal inside each existing full-row control; exact request/Goal navigation and Decisions remain. Known empty Home has Browse company goals and no empty filter. Native keyboard entry reaches company Goals. |
| Answer → useful action → follow-up | App, ask-dock.css, CitedAnswer | Answer precedes the named goal action. Native summaries, when supplied, have their own18px reading role; original detail and all citations remain. Compact continuation composer reserves126px at1280×720; the goal action ends439.70px before composer top594px. |
| Preserve continuity | Existing Ask/draft/receipt/source paths, unchanged IDs and keys | Saved company answer → authorized original → exact draft intact → Home → return → same draft. Only QA text cleared. Phone fictional Ask → Goal → exact multiline draft → return → successful follow-up and earlier-message recovery. Automated request asserts original question/answer in continuation context. No actual company/model sends. |
| Consistent type and responsive hierarchy | tokens.css, workspace.css, goal-effortless.css and scoped Home/Ask CSS | Desktop Home/Goals/Goal/Ask title28px; phone Home/Ask24px. Heading/outcome18px, reading16px, action14px, metadata13px. Home/Ask390×844 have no horizontal overflow; the first Home action and Ask goal action clear their docks. |
| Do not lose the subject or invent urgency | App first-line heading, PersonalGoalHome cached state | Browser reproduced a short multiline follow-up becoming generic Ask Fyralis; literal first line now labels it, full original remains inline. Native return exposed known-empty Home reverting to Needs your attention on reread; final focused regression preserves its known empty state and browse action. |

Before/after source snapshots, rendered comparisons and [browser measurements](artifacts/home-ask-hierarchy-20261107/browser-proof.json)
are retained. The initial three [regressions fail before](artifacts/home-ask-hierarchy-20261107/failing-before.log).
[Main journey checks](artifacts/home-ask-hierarchy-20261107/frontend.log):28 passes across HomeAskHierarchy,
HomeGoalNavigation, AskCalm and FounderJourneyContinuity, including explicit correction, request focus,
context/source and draft/answer return. [Cited reading](artifacts/home-ask-hierarchy-20261107/cited-answer.log):6 passes.
[Selected empty-state contract](artifacts/home-ask-hierarchy-20261107/empty-state-contract.log):2 passes;
other nodes deliberately skipped. [Final regressions](artifacts/home-ask-hierarchy-20261107/final-regressions.log):4 passes,
including native multiline continuation and cached empty reread. These overlap and are not summed.
[TypeScript/Vite](artifacts/home-ask-hierarchy-20261107/build.log) passes with existing dependency-annotation
and bundle-size advisories. Captured saved/synthetic console warnings/errors are zero.

## Preservation and cleanup

Replaced only Home's chevron-only presentation, the pre-answer tiny goal pill and its unused CSS,
generic short multiline heading, and redundant empty filters. No ranking/assignment was invented.
Requests, source identities, factual text, citations, native summary/detail distinctions, review/
confirmation, draft keys, account isolation, pending/recovered receipts and all callbacks remain.
Two old test labels for empty Home and two Ask goal-navigation locators were mapped to new wording;
no substantive assertion was removed. Existing Goal behavior is unchanged; only shared type values
were substituted at its existing roles.

The recurring esbuild session startup defect also affected the normal synthetic preview producer
and its client checker. Both now explicitly define absent local release ID as undefined and use
strict non-DEV decoding. Actual normal preview startup and its existing
[producer/consumer check](artifacts/home-ask-hierarchy-20261107/preview-producer-consumer.log) pass;
the latter records zero model calls and zero real data writes. No production session fallback or
release/access check was weakened. The current saved-read host/wiring is reused unchanged.

No API/backend/schema/migration/dependency, model allowance, pause, connector or deployment change.
Existing5176/5192/5193 hosts and original tabs129/139/140/141 remain. Owned synthetic5187 hosts and
tabs144/146/147 are retired after checks. New saved Home143 and saved Ask145 remain, QA writing
cleared and viewport overrides reset. No user draft was refreshed, closed or discarded.

Updated scoped plan, DESIGN, current position, journey and decision. Existing typography/authority/
continuity lessons were applied; no duplicate learning or unagreed TODO. This is local rendering,
provider-free interaction and saved-data proof. It does not qualify real generation quality, work
execution, full axe/performance/whole-product coverage, durable cross-device drafts or founder taste/
comprehension. No backend output was rewritten to make the interface appear more helpful.

![Home](artifacts/home-ask-hierarchy-20261107/home-desktop.png)

![Ask](artifacts/home-ask-hierarchy-20261107/ask-desktop.png)
