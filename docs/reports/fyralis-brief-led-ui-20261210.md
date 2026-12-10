# Fyralis brief-led UI redesign — 2026-12-10

The user selected Brief-led in the previous backend-informed proposal, then requested implementation
using the supplied Frontend Design, UI UX Pro Max and Design Handoff Brief skills. This delivers an
isolated local application redesign for review. [Design brief and references](../plans/fyralis-brief-led-ui-20261210.md).

## Remote check

Base: `origin/codex/shaurya-live-pilot-preflight`, `3cd7973c54e5623d8ab09a949c246c18d333315e`.
This has the linked dealer-order and signed follow-up UI that is separate from the consolidated line.
The source comparison found no UI difference between local consolidated `b1dfa01f` and its remote
`edc79a3e` in their product/web paths. This branch uses the preflight UI; it does not merge the two backends.

## Local check

Checkout: `feat/fyralis-brief-led-ui` in the attached `fyralis-ui-redesign/fyralis` worktree. Other checkouts
and the original uncommitted package-lock change were preserved. No backend, schema, migration, package,
runtime operation flag, worker, ERP or model configuration changed. No push, deployment or external send.

## Requirement → affected paths → proof

| Requirement | Owning paths | Executed proof |
| --- | --- | --- |
| One coherent Swiss system | `web/src/design/{tokens,priority-surfaces,workspace,workspace-reading,ask-reading,ask-dock,workflow-case-reading,morning-brief}.css` | Production build, desktop/phone screenshots and numeric contrast below |
| Today, Company, Work and contextual Ask remain reachable | `App.tsx`, `ShauryaNavigation.tsx`, `PersonalGoalHome.tsx` | General navigation, unsent Ask → Company → Ask browser journey, existing Goal-navigation and Ask suites |
| Personal obligations precede meeting material | `MorningBrief.tsx`, `morning-brief.css` | Exact-installation/recovery test now asserts Decisions precede Meeting agenda; rendered requested follow-up above agenda |
| Native source and record custody remain visible | Existing `WorkflowWorkspace`, source drawer and follow-up detail | Browser case → exact accepted revision → close and focus return; requested follow-up → addressed detail; existing workspace/Shaurya suites |
| Review without live backend activation | `preview/main.tsx`, `preview/operations.ts`, `scripts/preview-ux.mjs` | Actual App with three explicitly fictional workflow records; closed fetch router, no backend/model fallback; production entry excludes preview fixtures |

Other test-file edits only align exact navigation selectors with Today/Company/Back to Today.
One new Ask navigation test verifies retained unsent text and no Ask POST. No assertion of business
meaning, source/permission custody or review outcome was removed.

## Executed checks

- Baseline and redesigned TypeScript checks passed. Final `npm --prefix web run build` passes;
  Vite retains its existing large-chunk warning (approximately 1.21 MB minified JS).
- Focused initial run: HomeGoalNavigation, HomeRefinement, AskEntry, ShauryaShell, MorningBrief and
  WorkflowWorkspace: 80 passed, 3 failed. Two were 15-second whole-App timeouts. Running the affected
  Ask/Goal journeys with a finite 45-second deadline passed 17/17, including the new Ask navigation case.
  The repository timeout configuration was not changed.
- HomeRefinement’s “keeps other goals behind one disclosure” still expects a `Needs you` region with
  three articles. The current base has one featured request and an `Also needs you` region. The same
  failure was reproduced from an untouched `git archive HEAD web` at the base revision. Left unchanged.
- The specific MorningBrief installation/recovery test, with the new DOM-order assertion, passed
  separately (1 passed, 11 unrelated tests skipped).
- Browser: desktop 1440, tablet 1024, phone 390 and narrow phone 320. Relevant measured document
  widths equaled viewport widths; no horizontal overflow. General Today and operational brief,
  native case, follow-up and accepted-source reading were inspected. Phone source close returned
  focus to its exact originating evidence link. No browser console errors observed at closeout.
- `git diff --check` passed. No broad backend or unrelated application suite was run.

### Contrast measurements

WCAG relative luminance calculation, opaque pairs (normal text minimum 4.5:1):

| Foreground / background | Ratio |
| --- | ---: |
| Ink `#17181C` / white | 17.74:1 |
| Secondary `#62656D` / white | 5.83:1 |
| Secondary / canvas `#F7F7F8` | 5.45:1 |
| Action blue `#002FA7` / white | 10.69:1 |
| Action blue / `#EDF1FC` | 9.46:1 |
| Warning `#87511C` / `#FBF2E7` | 5.88:1 |
| Error `#AC3239` / white | 6.42:1 |

## Review preview and limits

Start with `FYRALIS_PREVIEW_PORT=5189 npm --prefix web run preview:ux` from this worktree.
General workspace: `http://127.0.0.1:5189/`; operations: `http://127.0.0.1:5189/?preview=operations`.
The entry imports the production shared design styles and retains an explicit fictional banner.
Unknown stock variance, physical arrival versus signed acceptance, and Finance posting versus staff
acceptance remain separate in the sample. Samples demonstrate presentation, not real company position.

Screenshots are retained in the workspace’s `.claude/docs/ai/fyralis-ui-redesign/` directory:
`operations-desktop.jpg`, `operations-phone.jpg`, `today-desktop.jpg`, `today-phone.jpg`, `source-phone.jpg`.
Browser and component checks do not qualify live SAP data, staff delivery, live-model behavior,
production accessibility across every route, or a pilot deployment. The known inherited assertion
failure remains open. Backend consolidation and runtime rollout are outside this design change.
