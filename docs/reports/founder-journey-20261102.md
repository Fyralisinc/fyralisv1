# One continuous founder journey — 2026-11-02

**Scoped implementation and affected local verification complete. Strict full UX Audit: Incomplete.**
Persona: overloaded founder/executive, interrupted frequently, wanting to find the request, understand
its goal, ask and return without holding context in memory. Operate/Read, existing visual identity.
No human-comprehension, live answer-quality, model-latency or production claim.

## Journey and result

Home remains the single personal starting place, with Decisions as a filter. Company goals is the
searchable directory. Goal detail explains the person's requests and saved position. Ask carries the
question, explicit scope, writing and evidence across those views. Prior requests, source identities,
workflow receipts, authority/version/admission safeguards and optional detail remain reachable.

### Ranked findings — four, without filler

| ID / layer / severity | Reproduce and observed founder cost | Requirement → affected path → smallest correction | Proof |
| --- | --- | --- | --- |
| H1 Interaction / High | Company goals → Atlas → Ask → type follow-up → Home → Return: goal scope changes to company and exact draft vanishes behind Unsent writing. Inverse company-answer → inferred Goal → Return silently narrows scope. | Conversation owns submitted scope; browsing owns a separate new-question scope. App keeps goal/work/thread-start by native conversation identity, preserving private draft/context keys. Never infer selected scope from an answer's output goal. | Native01 before,12/16 after; first2 regression failures→successful exact text/goal/version/company payloads. Method native GET and selected-Work recovery retain original scope. |
| H2 Architecture / High | Ask about Atlas → Home → ask a new hiring question → follow up: the first new send excludes old dialogue, but the next send silently reimports Atlas. | Keep model excerpts within the explicitly continued thread. App starts a new context boundary for an independent question, retains it for explicit source continuation, and keeps all older messages readable. Shared latest-two-turn/2,200-character helper is unchanged. | Third failing regression→pass. Context includes new hiring question and excludes old Atlas question; native16 completes broad company follow-up. Earlier messages remain readable. |
| M1 Visual / Medium | Record Atlas choice → open Goal: full receipt repeats the same question/choice above Goal acknowledgement, plus View related goal while already there. | Show exact choice once; retain unique consequence/share/recovery duties. App compacts the global receipt only when the same decision qualifies through the actual Goal version/assessment rendering contract. Copy, no-message-sent and Dismiss remain. | Native06 before,11 after. Test proves one commit, full receipt on Home, full receipt on controlled failed focus, explicit retry→compact acknowledgement. |
| L1 Feedback / Low | Read an answer → Home → new unrelated Ask: old reply is announced as ready again, competing with the new question. | Notify only for a genuinely newly deferred reply. Existing focus/read marker and Return distinguish read replies; newer-writing focus protection applies only to foreground completion. | Native15 before. Failing notice/deferred-inline gates→pass; newly deferred inline→other composer preserves exact new writing/focus, offers Read reply and sends nothing extra. Final ordinary preview verifies already-read notice is absent. |

Owning location: [App](../../web/src/app/App.tsx); regression:
[FounderJourneyContinuity](../../web/src/app/FounderJourneyContinuity.test.tsx). Product Design:
rule/preserve-mental-model, rule/no-redundant-entry, rule/preserve-user-input,
rule/name-object-scope-consequence, rule/keyboard-complete-flow, rule/smallest-intervention.

Fresh independent critique: **Drafted5 / Kept4 / Generic0 / Duplicate1** (inverse scope transition
merged into H1). Critique finds two consequential edges: saved method reads must use conversation
identity rather than a last-scope singleton; receipt suppression must match actual Goal rendering.
Both receive successful correction/recovery proof. Final notice critique exposes inline completion
in a different composer being marked read; a failing→passing sixth regression fixes that exact edge.
No further concrete concern in the final narrow review. [Critique](artifacts/founder-journey-20261102/findings-critique.md).

## Executed proof and exact limits

- **Local mechanics:** full48 files/354 tests pass with2 workers (`frontend-bounded-final.log`).
  The final small notice correction then passes32 affected checks; its last deferred-inline guard
  passes16 final checks, including the6-case new journey suite (`final-feedback-gate.log`). No claim
  that the full suite was repeated after that final notice-only guard. Final normal TypeScript/Vite
  build passes (`build-final-feedback.log`); existing >500kB chunk advisory remains.
- **Native founder flow:** Home Decisions2→explicit wrong choice→Cancel→correct choice→Confirm→1;
  exact no-message-sent receipt; catalog search shows the same choice and honest old-assessment limit;
  Goal carries independent remaining request; final compact acknowledgement; Goal Ask→mixed-script
  unsent thought→Home→Return→Cmd+K→one successful follow-up; original source→same conversation;
  new company question→inferred Goal→Return→broad company follow-up on a375px phone. No regeneration
  on reading/return. All Ask/decision operations here use fictional Rook, not company/model services.
- **Visual/accessibility:**24 final-scope Home/catalog/Goal/Ask samples across375/768/1024/1280/1440/
  1920 have no horizontal overflow. Selected four surfaces and phone conversation have axe
  Critical/Serious0, console warnings/errors0, unexpected API403/404/5xx0. Final ordinary handoff
  also has console0. Final notice-only correction changes no layout/CSS; reverified in ordinary UI.
- **Performance:** fresh Home before resizing has local LCP840ms/CLS0.000696; no qualifying INP
  sample yet at that point. Later resized-session event/CLS values remain raw receipts, not a
  representative performance certificate. Synthetic API delay is250ms; no live generation speedup.
- **Reachable states:** new6-case suite covers successful roundtrip, exact scope/text, independent
  threads, native saved-method read/focus, receipt failure→retry and deferred writing. Existing
  source/Work/actor/currentness/consent/cancel/denial/partial/stale/volume/time-shaped gates survive
  the full run. Those reused tests are not fresh exhaustive browser proof for every specialist pane.

[Manifest](artifacts/founder-journey-20261102/manifest.json) ·
[Layouts](artifacts/founder-journey-20261102/layouts.json) ·
[Final feedback gate](artifacts/founder-journey-20261102/final-feedback-gate.log).
[Final screenshot](artifacts/founder-journey-20261102/18-final-delivery.jpg).
All11 scenario families are considered through fresh affected proof and existing contracts, but
full control exhaustion, every pane combination, role/browser/OS assistive testing, fresh live
models and founder comprehension are not exhausted. Strict UX Audit remains Incomplete; scoped
journey implementation and stated local verification are complete.

## Failed approaches and preservation

The first new test reused an existing filename. The116-file before-image inventory exposed this:
restore the original7-case FounderJourney suite byte-for-byte and move all new checks to a distinct
FounderJourneyContinuity file before the accepted full run. The full run now includes every original
assertion. Preserve incorrect early/partial receipts; they are not accepted preservation proof.

An unrestricted full test run under concurrent load hit21 failures, predominantly5s timeouts; it
also preceded the filename repair. Preserve that failed run. The bounded2-worker full run passes
with original assertions restored, without increasing timeout limits or changing test/runtime policy.
An isolated existing method-resume test had already passed4/4. Early selector failures (native filter
accessible description, whitespace in option names, quoted JSON matcher) and a too-early native GET
focus assertion are retained as tooling corrections, not product defects or successful gates.

## Lifecycle

Added one6-case regression suite and scoped proof. Modified App's scope/thread/read/receipt wiring,
three dependent history labels, existing saved-Work detour assertion and meaningful records/README.
Retired navigation-derived returned scope, cross-thread excerpt borrowing, redundant same-Goal
receipt text/destination and stale ready notices. No production component or source record deleted;
no new persistence/compatibility path/feature flag. Existing56-unit purpose map remains applicable.

All116 before-image hashes verify:6 existing frontend/README files modified,1 distinct suite added,
110 byte-identical and0 deleted. Preserve all independent dirty work, original tests, actual requests/sources and
frozen5176/5190 hosts. No backend/API/schema/migration/dependency/configuration/policy/budget/pause
change, model call, real company write, DB copy, commit or deploy. Own audit host/build/tabs are
retired after hashes and receipts; ordinary5187 serves final source and a fresh review tab remains.
[Preservation](artifacts/founder-journey-20261102/preservation.json) ·
[Retirement](artifacts/founder-journey-20261102/retirement.json). Current/journey/decision/reusable
lesson/README change meaningfully; TODO is unchanged because no user-agreed deferral was added.
Quick and structural fixes above are complete; no speculative advanced-polish backlog is invented.

The product now behaves more like a place that holds the work for you. Home offers a starting point;
goals provide the surrounding picture; Ask can be interrupted without quietly changing what your
words refer to. Evidence and consequences remain close, while repeated explanations step aside.
That is the desired everyday experience. These local interactions support the direction; actual
founder use must establish how much attention it saves.
