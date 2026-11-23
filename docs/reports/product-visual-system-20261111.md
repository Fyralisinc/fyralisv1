# Fyralis visual-system audit and correction — 2026-11-11

The repeated visual roles were inconsistent, rather than the brand needing a new identity.
The same content became a small muted label, a reading paragraph or a large title depending on
its component. This made the founder repeatedly work out what deserved attention. The correction
keeps Instrument Sans and the existing forest/neutral palette, assigns consistent roles and removes
competing rules in their existing owners. Frozen r21 is active at <http://127.0.0.1:5294/>.

## Requirement and scope

Make repeated content equally legible and equally important across the current founder product;
preserve literal company content, every request, writing, source identity, permission and existing
Ask allowance. The main successful journey remains Home → company Goals → selected requirement →
contextual Ask → original source → return to the same work. Supporting dialogs must feel like the
same product without taking attention from the work.

Source inventory covers 22 surface/dialog families and all 24 loaded product stylesheets. Two
independent assessments distinguish declared CSS from rendered findings. The Impeccable typeset
detector was attempted once and failed with permission denied (exit126); it was not bypassed.
The fallback inventory and computed-style/browser checks are evidence, not a clean-detector claim.
[Independent design assessment](artifacts/product-visual-system-20261111/type-assessment.md),
[mechanical assessment](artifacts/product-visual-system-20261111/mechanical-assessment.md),
[source inventory](artifacts/product-visual-system-20261111/mechanical-scan.json).

## Findings and corrections

| Finding | Before | Current correction and purpose |
| --- | --- | --- |
| Equal Goal sections looked unequal | Where things stand14px/muted; Path18px/ink | Both18px/600/25.2px leading and reading ink, measured on real Alpen desktop and375px. Keep the date tooltip. |
| Title scales competed in several old layers | Superseded Goal/Home declarations and oversized supporting titles | Current page28px/phone24px; compact/dialog24px; section18px. Remove overridden title properties where their current owner is established. |
| Company updates changed the product identity | Georgia35.2px page; cards rendered30px/500 | Same Sans28px page and18px/600 cards. Narrow generic modal h2 selectors to direct children; retire resets targeting the wrong tags. |
| Important explanations looked like metadata | Some constraints/record prose10–14px; source claims13px | Actual explanation, claim, instruction and source reading16px with comfortable leading. Dates, IDs and status metadata13px. |
| Source title dominated its evidence | Title34px/500; original15px | Title24px/600, original and claim16px. The source title selector no longer affects headings inside the original. |
| Forms inherited small label typography | Some editable text inherited14px | Actual text inputs/areas16px independently of14px labels. Native empty requirement form measured16px. |
| Mixed or invalid style tokens | Unresolved canvas/ink-muted; 750/800 weights beyond the declared face | Use existing paper/muted and supported role weights. Keep factual amber/red states distinct. |
| Small inconsistent controls and glyphs | Text arrows, close characters, stars; several undersized controls |42direct rendered glyphs use the shared authored SVG family; primary controls/phone targets44px. Preserve accessible names, IDs and callbacks; update only affected literal-name test queries. |
| Updates put Ask before the work | Flattened display:contents tree put the dock before the page | Move the exact existing utility sibling before legacy-workspace. Same parents/keys/hooks; page now precedes the unchanged mounted Ask dock in DOM and visual order. |
| Account menu could sit under the dock | Navigation stacking level below a peer footer | Raise navigation within the existing stack; dialogs and source reader retain their higher levels. |
| Sending Ask from Updates left two pages visible | Updates remained visible beside the promoted conversation | Hide the mounted updates page during full conversation; return restores its filter/reading state and exact follow-up writing. |
| Settings tabs shifted the surface | Scripted cumulative shift0.39276 | Stable bounded panel height; repeated fixture capture0.01754. This is a fixture measurement, not production Web Vitals. |
| Long phone purpose link stranded its arrow | Label/link wrapping used a fragile inline layout | Existing owner uses icon/content/arrow columns; full literal title can wrap without an orphaned affordance. |

The palette remains near-white canvas, white surfaces, dark green-gray reading ink, readable muted
ink and restrained forest actions. Source arithmetic gives ink/canvas13.80:1, muted/canvas5.71:1
and white/forest9.16:1. These base pairs do not certify every overlay, state or rendered contrast.
Technical logs/code and compact file-type markers retain intentional density; body text does not.

## Rendered coverage

- **Actual saved Alpen:** Home, searched company Goals, expanded ERPC Goal, native empty correction
  form, desktop/375px headings and layout; no company input saved and no Ask sent.
- **Isolated fictional workspace:** Home/Goals/Goal, selected checks, decision review, correction
  writing, private follow-up, sources/search, continuous Ask/follow-up/history, company updates,
  account, draft recovery and goal editor. Source-return and exact Unicode draft preservation were
  exercised. Phone375px and320px sampled for overflow and action reachability.
- **Isolated galleries for gated surfaces:** Work/teaching, request review, workflow/utility
  surfaces, pilot settings and sign-in. These use actual current components/styles with fictional
  data; they do not prove native operational Work, settings writes or provider execution.
- Remaining family variants have source-role inventory, not an assertion that every possible
  permission/error/pending combination was rendered. No50-scenario or full WCAG claim is made.

The real-data screenshot shows the current literal outcome and situation; the audit did not rewrite
company evidence or create new summaries to make the layout shorter.

![Current real-Alpen Goal](artifacts/product-visual-system-20261111/native-goal-final.png)

## Executed proof

| Requirement / affected boundary | Executed proof | Limit |
| --- | --- | --- |
| Goal/reading roles → shared tokens and actual component owners | Before/after computed roles; real375px has matching18px/600/ink headings,16px empty input and375px scroll width | Responsive viewport, not physical phone keyboard or text-only zoom certification |
| Updates → mounted composer → chronological Send → follow-up → return | New failing baseline; successful focused composition/custody cases after fix; exact Unicode writing retained | Fictional model answers/native writes |
| Source and icon consumers → original source identity/actions |17affected cases pass; old source-glyph query failed and was corrected without dropping assertions; separate2source-action cases pass | Retained failed log is explicitly not an all-green run |
| Shared glyph name change → existing action/URI/context consumers |19exact affected test bodies pass in10files;130other bodies intentionally skipped | No whole-suite claim |
| Goal history/recovery and keyboard/source return | Included affected existing component checks and interactive source/draft return | No new autonomous semantic qualification |
| Source contract and packaging | TypeScript, frozen production build and consolidation preservation checks pass | Existing >500kB Vite chunk warning remains |
| Sampled accessibility/layout |10final fixture scenes have zero axe violations; recorded incomplete contrast checks; new native/scripted console captures empty | No assistive-technology or comprehensive accessibility certification; event timing samples are not INP |
| Native/runtime/schema and physical dispatch gate | r21 native/schema/runtime bytes exactly equal qualified r16; retained source-bound preflight, denied and successful fake-runner probes | Reused native mechanics proof; no verification model call |

[Consumer proof](artifacts/product-visual-system-20261111/consumer-closure.log),
[source actions](artifacts/product-visual-system-20261111/source-actions-closure.log),
[exact icon consumers](artifacts/product-visual-system-20261111/icon-consumer-closure.log),
[typecheck](artifacts/product-visual-system-20261111/typecheck-shipped.log),
[frozen build](artifacts/product-visual-system-20261111/release-shipped.log),
[consolidation](artifacts/product-visual-system-20261111/consolidation.log),
[final browser receipt](artifacts/product-visual-system-20261111/browser-verification-final.json),
[source-bound qualification](artifacts/founder-refinement-20261111/qualification-visual-system.json),
[native equality](artifacts/founder-refinement-20261111/native-equivalence-r21.json).

Final axe scenes: updates, Home, Goal, sign-in, stable settings, empty Work, requests, phone decision,
phone Ask and phone source. Incomplete contrast items remain recorded for manual judgment. The
initial settings layout-shift failure is retained beside the corrected capture. Historical baseline
screenshots and intermediate frozen candidates are evidence, not active releases.

## Preservation and lifecycle

Same database `fyralis_ask_threads_alpen_20261110`, OID643360055, schema225. Final exact hashes equal
cutover for634saved requests,5threads,5turns and the private Goal-writing table. Authorization,
held requests, allowance and usage hashes are exact. No new model call, company feedback save,
database copy, migration, backend/API/prompt change, Work activation or deployment. The existing
bounded Ask-only demo remains available for the human; Work/Learning/source sync remain off.

Added only owned audit/proof artifacts, the focused composition regression and shared role tokens.
Modified current style/component owners and mapped icon-name consumers. Retired obsolete serif,
invalid tokens, superseded title properties and rendered text glyphs. No stored record or source
file was deleted. Existing schemas, native contracts, recovery adapters, receipts, grants and
pauses are deliberately preserved. The GoalConversation preservation witness was updated with
an explicit behavior mapping; its protected assertions remain.

The owned5298fictional harness and audit tabs are retired. r16 was stopped gracefully with zero
unknown/in-flight calls; only r21 remains the active5294host. The real Goal tab remains as the
deliverable. Candidate r17–r20 packages remain immutable evidence with no running host. No new DB
needed retirement. [Activation and exact preservation](artifacts/product-visual-system-20261111/activation.json),
[cutover](artifacts/product-visual-system-20261111/cutover.json),
[behavior mapping](artifacts/product-visual-system-20261111/preservation.json).

## Remaining findings and qualification gaps

**Open functional finding — displayed-title search mismatch (Medium).** In Company goals, search
`fail fast`: No goals match. Search `ERPC`: the existing row “Make ERPC fail fast when every upstream
ignores a method” appears and opens correctly. This makes finding known work harder. Reproduced
against saved native data; [screenshot](artifacts/product-visual-system-20261111/native-search-title-gap.png).
Suspected boundary: `ProductGoalBrowser.index` → Goal store `load_page(query=...)` versus the
assessment-derived displayed title. Exact normalization/index root cause is not established.
The native search implementation is unchanged by this task; no search repair is claimed.

Heavy native assessment reads still have the previously measured roughly7.4second limit; no new
latency claim. The final bundle retains its chunk warning. Physical phone/keyboard,200%text/400%zoom,
blocked-font/italic fallback, RTL/localization, every status pairing and physical assistive technology
remain unqualified. CJK exact-writing preservation was exercised, which does not prove localization.
Model semantics, native operational Work and production operation require their own authority/proof.

The audit harness initially failed to resolve JSX runtime from its external artifact directory;
its owned build now uses the existing web node_modules path. No product dependency was added.
Unsupported read-only DOM helpers were replaced with documented geometry/AX reads. Neither setup
failure was treated as an application defect. No unrelated test infrastructure was repaired.

Records: current position and dated journey, product/design guidance, this plan/report, a behavioral
decision and reusable cascade/field/order lessons are updated. No new postponement agreement was
made, so todo.md receives no task-specific edit. All prior dirty work and historical records remain.
