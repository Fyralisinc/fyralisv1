# Founder-readable expanded Goal brief — 2026-10-13

## Requirement and affected paths

A frustrated founder must understand the outcome, the last known position, what remains, any
blocker or missing answer, and a useful intervention without reading the stored narrative.
The old inspector used the entire desired_state as its heading, led with an absent Gap and
expanded unrelated State context. Actual Alpen records expose this failure more clearly than
short mock titles: about 1,500 Goals, source narratives spanning multiple paragraphs, and zero
saved Gap assessments.

Producers: existing native Goal/Gap/history/work/Next/Waiting/Evidence reads, source dates and
company card pagination. The native records, authorizers and assessments are preserved.
Consumers: model.ts, API focus reads, React Query focus/context/SSE wiring, GoalHome headings,
Goal space and Ask context labels, the expanded inspector, original-source and decision dialogs.

GoalBrief.tsx now leads with a short outcome heading, last known position and date, completion
conditions/stages, blockers/open questions, and a useful next move. Paragraph-length records,
State trajectory, history, work, Next acceptance and other commands are behind a disclosure.
All original Goal/Gap source links remain available in supporting detail. The source dialog
distinguishes the original source date from its capture date, preventing a recent import from
appearing to be recent work. Full State is requested only for the selected Goal after that disclosure opens, and a returned
trajectory must match its Goal version. Publication events invalidate active brief/context reads.
Record-context extraction retains qualifications and excludes imperative verification requirements
from reported progress. It is an excerpt of a record, not semantic reassessment.

## Real source content and authority

The authenticated read-only preview has three manually reviewed presentation snapshots:

- **Publish the human audit reports**: most high fixes were reported addressed; Robin still
  requested fixes on September 15, with auditor reviews and publication to follow. Three stages
  remain clearly distinguished from verified completion. A draft asks Robin for owners/dates,
  auditor acceptance, publication and leadership help.
- **Align the path to announced mainnet**: Monika was assembling the integrated plan. The
  September 17 discussion explicitly left coordination authority unclear, with technical leads
  retaining execution/signoff. A draft asks whether the mandate is now agreed and what gates
  need leadership help. The older constraint is explicitly dated and requires a current check.
- **Prepare Alpen’s next funding round**: one September 7 recruiting conversation supports an
  inferred Goal, not an agreed fundraising mandate, investor commitments or measurable deal
  progress. The useful next move is to establish that actual plan first.

Sources were read through the existing authenticated native Evidence endpoint. Reviews are attached
only after native HTTP success, exact Goal-version matching, source membership and current native
Evidence visibility. They accompany matching cards for an immediate useful opening and matching
Focus responses. No company content is embedded in public frontend assets. Unauthenticated cards/
Focus return 401; the review JSON is not a static route (404). Inference/mutations remain 403.
Saved Gaps remain unassessed. A saved assessment supersedes reviewed stages, old open questions and
next-move copy; reviews cannot substitute for a saved assessment. Revision/source denial removes
review attachment. The preview keeps the existing tenant/principal/compartments and PostgreSQL
read-only connections. No worker, pause, model, allowance or company-data write is changed.

## Executed proof

- Eight scoped native projection/browser-session/preview cases pass. The preview case covers the
  successful review/card attachment as well as revision, missing basis and source-access denial.
  Native card/brief held-writer-lock, source identity and browser session boundaries still pass.
- Three actual Alpen brief HTTP reads take 4.247 / 4.371 / 4.432 seconds. Each returns the matching
  review, original unassessed Gap and null deferred trajectory. See the version IDs, source IDs
  and response hashes in [read-proof.json](artifacts/fyralis-goal-brief-20261013/read-proof.json).
- Actual authenticated card delivery includes the reviewed mainnet brief and preserves its Gap.
  Unauthorized read/static-file and mutation behavior is recorded in
  [authority-proof.json](artifacts/fyralis-goal-brief-20261013/authority-proof.json).
- A bundled React server-render check uses the real audit Goal snapshot and proves reviewed
  rendering, saved-assessment precedence (including a missing text summary), revision expiry, no promotion of imperative verification
  into reported progress, and retention of source qualifications. This is component proof,
  recorded in [component-proof.json](artifacts/fyralis-goal-brief-20261013/component-proof.json).
- Actual browser: audit card → immediate reviewed brief; dated position, three stages and no
  invented percentage; original September 15 source; editable update draft; edited copy matches
  clipboard; prior clipboard restored; no message sent. The assessed Atlas fixture still opens
  its required decision, expands State only on request, and accepts a saved Next after explicit
  confirmation. This last path is illustrative/provider-free, not live company execution.
- Phone breakpoint at 390 × 844: document and inspector content both match 390px, with no
  horizontal overflow. Desktop breakpoint checks ensure the update request is visible on the
  first screen. Desktop/mobile captures accompany this report.
- Static bundle, scoped formatting/Ruff and diff whitespace checks pass. TypeScript stalls before
  diagnostics and is interrupted. Vitest threads fail to start for three target files after
  worker timeouts (zero collected tests). Updated Vitest assertions are not claimed as executed.

## Failures, corrections and limits

The first bundle exposed a macOS case-insensitive resolution collision between GoalBrief.tsx and
an identically named helper; rename the helper to goalPresentation.ts. The first unselected browser
opening exposed an undefined-equals-undefined ternary selecting absent focus data; require the
focus value before comparing IDs. Both corrections are exercised by the rebuilt real browser.
The browser also exposed the next-move button below the initial screen; move it beside the title.
Do not treat those successful checks as broad frontend reliability or a qualified live synthesis
system. The extracted fallback remains conservative record context. Only three Alpen snapshots
have reviewed stage/action content; automatic source-grounded briefing across all Goals and fresh
live progress assessment are not implemented or qualified by this change. Detailed native State
expansion remains potentially expensive and is deliberately requested only on disclosure.

## Lifecycle and records

Added: GoalBrief component/helper/styles, three protected preview review snapshots and authority/
precedence checks plus proof artifacts. Modified: existing headings, focus/context reads/cache,
inspector and preview response enrichment. Removed now: raw paragraph heading, first-screen Gap/
State inventory, retired citation selector and long-title CSS. Preserved: full original records,
source reads, native publication/admission/access controls, history/work/Next and confirmation,
fixture preview and historical receipts. No native schema, migration, dependency or runtime model
configuration changes; no persistent projection, dual writer or compatibility rollout is added.

The UX workspace task owns the reviewed preview snapshots. They expire on Goal revision; remove
them with the preview launcher when native generated briefs pass the same semantic, clarity,
source-access and assessment-precedence gates. They are not a production fallback. No additional
cleanup is explicitly postponed in this task. Plan/current/journey/decisions/learnings are updated.
There is no new TODO agreement, so todo.md requires no change.
