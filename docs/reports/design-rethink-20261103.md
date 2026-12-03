# Founder workspace: visual and interaction redesign — 2026-11-03

The founder rejected the previous Ask header despite its passing functional gates. This pass
reassessed Home→company goals→Goal→Ask→source→follow-up as one product. Existing requests, company
truth, exact prose/citations, private writing, currentness and authority remain the product boundary.

Applied external guidance: [Anthropic Frontend Design](https://github.com/anthropics/skills/blob/main/skills/frontend-design/SKILL.md),
[UI/UX Pro Max](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill/blob/main/.claude/skills/ui-ux-pro-max/SKILL.md),
and [Emil Design Engineering](https://github.com/emilkowalski/skills/blob/main/skills/emil-design-eng/SKILL.md).
Sources and hashes are saved locally. These are public design instructions, not an external human
consultation. No private company context was uploaded. The catalog's landing-page pattern and
unrelated spatial-UI suggestions were rejected; its context-matched accessibility/motion guidance
was useful. Font/palette choices are a design direction, not objective usability defects.

## Findings, decisions and executed proof

| Before | After | Requirement / affected boundary / proof |
| --- | --- | --- |
| Ask expands the header and displaces the task | One compact bottom dock grows in place | App entry/composer/follow-up, ask-dock CSS. Header stays68px through pointer motion; Cmd-K/Escape are0s, exact multiline writing retained. New2-case gate fails before/passes after. |
| Question and follow-up occupy different places | Persistent composer at the same workspace edge | Answer body scrolls independently above its footer; new replies reset the actual reading container. Native send→source→contextual follow-up→Home→return preserves exact Unicode writing/source scope. |
| Home/Goal/Ask start at different horizontal positions | Shared760px content alignment | Both entry roots load shared workspace composition;24 native layouts across4 surfaces ×6 widths375–1920 have no document overflow or dock escape. |
| Generous Goal spacing consumes the briefing | Compact toolbar/title; optional reasons share the desktop request row | Independent review caught the regression. At1280×720, Review blocker y555.8–599.8 is44px and above resting dock top632. Full current-position paragraph y438.5–491.3 remains above open dock top532. |
| Same-Goal return and goal chip repeat a destination | One return; retain independent goal links | Exact same-Goal assertion and independent/company/Home-detour cases pass. Sources and answer prose stay exact. |

Identity now uses self-hosted variable Instrument Sans, readable ink, a neutral canvas and the
retained forest accent. Headings, request rows, status, optional depth and writing have distinct
roles. Removed the redundant Home kicker and duplicate global Ask controls. No nested textarea
card, decorative motion, new UI library or runtime font service. [Visual ownership](../../web/DESIGN.md).

Fresh independent screenshot critique kept3 of4 draft findings (one narrowed); it rejected the
serif/cream preference as a generic usability claim. It then identified the Goal viewport regression,
which was corrected and re-reviewed. Final review found no concrete remaining visual blocker in the
supplied corrected stills. This is a visual judgment, not founder comprehension or production proof.

## Gates and limits

Full364 tests in51 files pass. After the final composer/reading/duplicate-link adjustments,
affected16 tests pass; earlier affected28 also pass. No prior test case was deleted. Placement tests
map header→footer; prior top-entry follow-up checks map to Cmd-K at the persistent composer. Exact
scope, correction, draft, source, pending, modal and authority assertions remain. Normal TypeScript/
Vite build passes, including the static font; existing >500kB chunk advisory remains.
The native host's JS/CSS-only whitelist initially rejected that production font. Added exactly one
WOFF2 MIME entry. Actual host and two existing static/cached-release test bodies fail against the
before source and pass after via the recorded dependency-free AST harness. The actual built font
returns200/font/woff2 with exact29,904 bytes/SHA, no API entry and traversal404. Full pytest invocations
stalled before producing results and were stopped; this is isolated ASGI-body proof, not a full runtime import
or live hosted qualification. No frozen host was restarted.

Four nominal selected screens have axe violations0, console errors/warnings0 and API5xx0. Local
unthrottled observations are LCP692ms, CLS.000034, INP32ms in the final answer journey. FontFaceSet
confirms Instrument Sans400–700 loaded. Pointer motion has intermediate geometry frames; keyboard
entry has native focus and0s transition. Phone multiline writing grows and keeps Send visible.

Declared phone failure preserves writing and explicit correction completes200→503→200. Its
inherited fixture also issues an unsupported saved-request GET501; this is separately recorded and
is not a nominal failure-free claim. An attempted404 observer substitute was not qualified against
the native receipt contract and did not reproduce the expected state, so it was withdrawn. No
production receipt/admission repair or successful native replay is claimed. Reduced-motion CSS
remains enforced; real OS preference and physical phone keyboard were not emulated.

A first font fetch returned static700 TTF from a generic user agent. The corrected asset is verified
WOFF2 from the variable400–700 face, with license and source receipt; final native font loading and
lighter reading weights are verified. This failure reinforces looking at the render rather than
trusting a filename or a declared font-weight range.

## Preservation and lifecycle

Preserved123 current source/preview/native-host before-images and all earlier dirty work, tests, evidence,
frozen5176/5190 and active saved-read5189. Retired header-only Ask CSS/controls and obsolete entrance
motion; the source before-image remains. Modified shared tokens/composition, App placement/scroll/
growing input, Home heading, preview font loader and only affected regression contracts. Added a
licensed font, design record and focused dock regression. The only native-host change adds font/woff2 to its existing static asset whitelist. No schema/migration/dependency,
budget/pause/authority change, company command, inference, data copy, commit or deployment.

Owned5188 observer/build and temporary tabs retire after evidence; ordinary5187 retains the current
review. Product purpose inventory remains56/56. Current/journey, decision, reusable lesson, frontend
README/design record and purpose map are updated. No TODO change: no new postponement agreement.

[Plan](../plans/design-rethink-20261103.md), [receipts and screenshots](artifacts/design-rethink-20261103).
Scoped implementation and affected local proof are complete. Strict full UX Audit is **Incomplete**:
this pass does not exhaust every app control/stress phase, qualify fresh model usefulness, measure
founder comprehension, exercise a physical keyboard/phone or establish production operation.
