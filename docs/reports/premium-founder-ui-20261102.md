# Founder attention and premium UI — 2026-11-02

Continuation: [the completed local verification](premium-founder-ui-verification-20261102.md) supersedes the tooling/proof gaps below. This first-pass record is preserved.

**VERDICT: Incomplete.** The implemented improvements have bounded browser proof; this is not an
exhaustive UX Audit Pass or production qualification.

Persona: founder/executive, comfortable with ordinary business tools, cognitively overloaded,
switching between fragmented company context and interrupted laptop/phone use. First-time lens:
Home identifies recorded needs; Company goals browses shared outcomes; open a Goal to review your
part, understand the current position and inspect its original evidence. No invented priorities.

Surfaces exercised: 9/15 families, with partial element/scenario coverage: Home, catalog, Goal,
decision, Ask, source, Updates, follow-up and draft recovery. Work, Requests, Goal editor, Route
records, Authority records and authentication were not walked in this pass. Work/Requests are not
enabled by this preview's session. An interaction manifest exists but does not fulfill every
per-surface primary-action/input requirement; no exhaustive element or role/volume matrix claim.

Hard gates: captured browser console warnings/errors **0**; network 5xx/auth failures **unmeasured**;
axe Critical/Serious **unmeasured**; LCP/CLS/INP **unmeasured**. Final tested Goal/header widths
375/768/1024/1280/1440/1920 have no horizontal overflow with an unsent draft present. Other layouts
are sampled, not exhaustively certified. Read-only browser evaluation does not expose Performance
API or script injection, and the browser has no network-inventory API. Missing gates remain missing.

Self-critique: **Drafted 9 / Kept 8 / Generic 1 / Duplicate 0.** Independent review removed the generic
navigation-semantics finding from the ranked list; that small accessibility repair remains useful.
Before repair: 2 High and 6 Medium bounded findings; all eight have implemented corrections.
Timing/capture statistics and provenance: [verification receipt](artifacts/premium-ui-20261102/verification.json).
Manifest plausibility is not used to upgrade this deliberately incomplete audit.

## Top five, ranked by practical effect

1. M3 — Reveal the decision review. A founder must see the consequence before confirming.
2. H2 — Keep recovery above Goal and Ask content. Preserved writing must be reachable.
3. H1 — Keep More on the phone screen after writing. Recovery must not break navigation.
4. M1 — Put the person's recorded need before supporting assessment. Reduce scanning for their job.
5. M2 — Keep a labelled Ask entry on tablet. Avoid an ambiguous sliver where the main entry belongs.

## Requirement → paths → executed proof → limits

| Requirement | Affected producers, consumers and wiring | Executed proof | Remaining boundary |
|---|---|---|---|
| Personal need first, context retained | GoalBrief uses the same waiting/intervention/admission data and callbacks; normal and pending branches lead with personal need. Optional steps remain after assessment; closed/stale gates remain. GoalConnections and owning title/section styles keep heading hierarchy. | Actual catalog/search → Atlas/Acme, first-screen phone decision, DOM order and current-location assertions in reusable gates. | Added component assertions could not execute; no founder comprehension study. |
| Consequence visible before commit | App option handler → existing choice state → named review region → existing explicit commit handler. A layout effect reveals/focuses review once per choice. Cancel restores the selected option. Current version, permission, conflict and pending controls remain. | Choose exception → Cancel → choose certification → Confirm; queue 2→1, saved receipt, Goal explicitly says overview needs updating. Final review gate measures y567.95–786.95 inside812px and correct focus. | Synthetic API semantics; native backend authority/version controls were preserved, not requalified. |
| Writing survives interruption and remains reachable | Existing GoalDraftProvider, GoalFollowUp and DraftRecovery; existing More-menu recovery entry. Remove obsolete mobile visibility override in draft-recovery.css. Ordinary inspector/Ask content uses layer8 below nav10, true dialog layers remain above. | Unicode draft → Escape → reopen exact text; Goal → More → recovery and Ask → More → recovery. Six-width header gates with draft present. | Reload/sign-out persistence is unchanged; no new browser storage or custody scheme. |
| Readable, coherent details | Existing tokens and owning catalog/Home/Ask/feed/brief/source/close styles; shared focus replaces local overrides. Existing Goal-conversation focus repair preserved. | Rendered 16px/27.2px Ask answer,800px maximum column;44×44 source Close; phone decision/Goal and desktop captures; scoped format/diff checks. | Not a complete contrast/axe/touch or assistive-technology certification. |

## Specific findings and smallest patches

All findings use the locked persona above. Evidence paths below are under
`docs/reports/artifacts/premium-ui-20261102/`; console captures are in `manifest.json`.

- **H1 · Interaction · High · phone Goal,375×812 · fixed.** Reproduce: (1) open Acme follow-up,
  (2) write a private draft, (3) close it. Header width becomes398px and More ends at398.4px.
  Expected: navigation and recovery fit375px. Cause: `draft-recovery.css` forced `.drafts-entry`
  visible despite the existing More entry. Smallest patch: remove that obsolete override and keep
  phone utility targets44px. Evidence: `29-phone-draft-header-final.jpg` is the stale pre-fix document;
  authoritative fresh result: `32-phone-header-final.jpg`, `responsive-gates.json`,
  `executed-regression-gates.json` (header375, Ask44, recovered text).
- **H2 · Interaction · High · phone Goal/Ask with More open · fixed.** Reproduce: (1) retain a draft,
  (2) open More over a Goal or Ask result, (3) try recovery. Content layers20/25 cover the nav10
  dropdown. Expected: the visible menu can open recovery. Smallest patch: ordinary content layer8
  in `app.css:473` and its phone inspector rule; preserve modal24/30/35/40+ layers. Evidence:
  `31-phone-draft-recovery-more.jpg` shows the covered menu; final `33-phone-more-final.jpg`,
  `34-draft-recovered-final.jpg`, `40-ask-more-final.jpg`, `41-ask-draft-recovery-final.jpg`.
- **M1 · Architecture/Interaction · Medium · phone Goal · fixed.** Reproduce: (1) search Atlas,
  (2) open its Goal. Supporting assessment precedes Your part; the decision requires scrolling.
  Expected: recorded personal need leads. Smallest patch: reuse the existing next-move JSX in
  `GoalBrief.tsx:363` before assessment for personal requests; retain optional placement. Evidence:
  `03-phone-goal-before.jpg`, `18-phone-goal-final.jpg`, final DOM-order gate.
- **M2 · Interaction · Medium · Home/Goal768px · fixed.** Reproduce: (1) open Home at768px,
  (2) inspect Ask. Text width is0 and the shortcut stacks. Expected: a readable entry. Smallest
  patch: existing compact Ask below1100px and wrapping main nav in `goal-home.css:723`.
  Evidence: `12-tablet-home-before.jpg`, `failing-browser-baseline.json`, `35-goal-final-768.jpg`.
- **M3 · Feedback/Interaction · Medium · decision375×812 · fixed.** Reproduce: (1) review Atlas
  decision, (2) choose exception. Confirmation sits at y781–1000 and focus stays on the option.
  Expected: visible, focused review before explicit commit. Smallest patch: review ref/layout effect
  in `App.tsx:521`, named review at `App.tsx:2332`. Evidence: `20-phone-choice-before-reveal.jpg`,
  `21-choice-review-revealed.jpg`, `22-corrected-choice-review.jpg`, `24-decision-roundtrip-settled.jpg`,
  final `44-final-choice-gate.jpg` and executable review gate.
- **M4 · Visual · Medium · catalog/feed desktop and phone · fixed.** Reproduce: (1) browse catalog,
  (2) read a decision footer/source link and update date. Decision footers10px, source links11px and
  pale timestamp text hinder scanning. Expected: readable supporting information. Smallest patch:
  existing muted/amber tokens,13px decision/source and14px summary, feed metadata12.8px in
  `goal-home.css` and `company-feed.css:68`. Evidence: `01-company-before.jpg`,
  `10-updates-filter-before.jpg`, `16-company-after.jpg`; final source and feed source review.
- **M5 · Visual · Medium · contextual Ask desktop · fixed within this scope.** Reproduce: (1) ask
  a Goal question, (2) read the result. Body14px occupies an880px column. Expected: a more legible,
  shorter measure. Smallest patch:16px/1.7 answer and800px content maximum in `app.css`.
  Evidence: `08-ask-answer-before.jpg`, final `38-ask-answer-final.jpg` and computed typography.
  This short authored answer does not qualify long-form comprehension.
- **M6 · Interaction · Medium · phone decision/source · fixed within this scope.** Reproduce:
  (1) open a decision/source, (2) close it. Shared Close is30×30; source Close lacks a44px box.
  Expected: forgiving interruption controls. Smallest patch: shared/source Close44px and primary
  controls44px in `app.css`, `goal-home.css` and `goal-brief.css`. Evidence:
  `05-phone-decision-loaded.jpg`, `19-phone-decision-final.jpg`, `39-source-final.jpg`, rendered
  source Close44×44. This is not a claim that every application target is44px.

## Verification and preserved failures

The [reusable browser gates](artifacts/premium-ui-20261102/regression-gates.mjs) execute through
cua_repl's Tab API. They fail on offscreen header controls, assessment-first personal ordering,
missing current location, an unfocused/clipped choice review, or unsuccessful private draft recovery.
[Final measured results](artifacts/premium-ui-20261102/executed-regression-gates.json) pass.
Home failure → explanatory state/Try again → restored reads → populated Home also completes;
`42-home-error-final.jpg` and `43-home-recovered-final.jpg`. Search and original-source return retain
their context. The original mistaken choice is explicitly cancelled/corrected and completes through
the current App's existing synthetic API. No real messages, providers or company writes occur.

Direct Vite production bundling passes; see [build log](artifacts/premium-ui-20261102/vite-build.log).
The existing >500kB chunk advisory remains; no speculative code-splitting was added. `npm run build`
stalled in TypeScript without diagnostics and its owned compiler was terminated. Vitest's default
fork workers and one-worker thread fallback both timed out before executing any tests. Added
Goal ordering/heading, navigation and review-focus assertions are unexecuted. No unrelated test
infrastructure repair or broad suite was attempted. Scoped TSX/CSS formatting and whitespace pass.

An old browser document did not take a later reload and navigation returned ERR_ABORTED. Early
captures30–31 reused that old handle and are preserved as failed provenance, not final proof.
Fresh tab3, explicit target capture, final source/build hashes and captures32+ establish final proof.
An early follow-up selector was retried only after observing the settled panel; no app defect claim
is based on that tool timing. See [source provenance](artifacts/premium-ui-20261102/source-provenance.json).

## Lifecycle, records and remaining qualification

Modified14 existing frontend source/test files; added this report, plan and compact proof. Removed
obsolete forced mobile draft visibility, unused next-move icon/CSS, two elevated content layers,
old focus overrides and the magnifier glyph. No second architecture, new dependency, schema,
migration, provider, flag, background work or operational configuration. Existing declarations,
requests, authority/admission/version guards, drafts, data, receipts, budgets and human pauses remain.
Alpen5176 and demo5190 are independent existing hosts and were not rebuilt or mutated. No database
was copied. The owned5187 host and three owned tabs are closed after verification; screenshots/build
outputs and the small baseline snapshot remain. No deployment or commit was made.

Current/journey updated. Decisions records the personal-need-first choice. Learnings extends the
existing offscreen-recovery lesson to complete-interaction geometry and stacking. TODO unchanged:
unexecuted qualification is recorded here, not represented as a human-agreed postponement.

Perfection roadmap: **Quick wins** above implemented. **Structural qualification** still requires
working component/type gates, axe, network/performance measurements and unavailable Work/role/
heavy-data/seasoning scenarios. **Advanced polish** has no demonstrated need for more animation or
new dashboard concepts; validate founder comprehension and long-form reading before further design.
These are remaining proof gaps, not production readiness or permission to spend on live calls.

If this were a physical object, I would want it to feel like a well-edited working notebook: the
request addressed to me first, context beside it when I need it, and my unfinished writing exactly
where I left it. This pass gets closer to that feel. Only real founders using real work can establish
whether it actually relieves their cognitive load.
