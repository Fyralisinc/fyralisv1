# Founder overload repair — 2026-10-18

## Requirement

The founder can recognize their next useful contribution, access the relevant evidence, give input,
and return without remembering which requests they already answered. Goal progress and personal
contribution remain distinct. Repair the six findings in the October18 overload audit.

## Method and lifecycle before implementation

Use visibility of system status, recognition over recall, consistency, and progressive disclosure
from Nielsen's usability heuristics (https://www.nngroup.com/articles/ten-usability-heuristics/).
These guide the changes; they do not establish scientific proof of this product's usability.

- Extend the existing private session receipt with the exact request context used to submit an
  answer. Read it through a shared selector on Home, request/detail and company cards. Acknowledge
  exact question/assessment receipts; preserve independent requests and edited/failed input.
- Reduce initial Home card content to the goal, saved condition and personal ask/timing. Move full
  situation, counts and evidence into labelled disclosure. Preserve all requests and saved ordering.
- Inline authorized evidence in the shared request flow and offer an explicit missing-material
  request with an editable message quoting the request. Preserve native decisions/questions and authority.
  Do not infer artifacts, recipients, decisions or completed work from an action's wording.
- Split existing summary destinations into their actual subsets. Remove obsolete mixed destination.
- Make pending assessment copy reflect saved queued/running/failed/idle states across surfaces.
  Remove stale-goal next-step disclosure that can only repeat the missing-assessment warning.
- Lead outcome presentation with saved evidence sufficiency and observation disposition; retain the
  actual positive/negative effect summaries. Do not infer evidence absence from prose or erase failure.
- Modify existing UI components, shared selectors, component CSS and affected checks. Add a scoped
  executable proof and browser evidence. Retire duplicate initial-card prose and misleading pending
  wording. No API/schema/migration, model call, worker activation, durable handoff subsystem or new
  persistence/configuration/compatibility layer. Existing session lifetime remains explicit.
- Publish only fictional5187. Preserve real5176/5188, company data, budgets, pauses and dirty work.

## Gates

Pure selectors/production rendering: exact reply association, partial/multiple questions, edit,
failure, new assessment/version, unrelated action/decision, current/stale assessments, outcome
positive/negative/observing, distinct summary lists. Build the affected frontend normally.
Browser: save→Home→catalog→reopen, source→missing-material draft→return, decision with independent
request, stale recovery view, both summary shortcuts, desktop/mobile agenda and focused answer.
Do not retry the recorded stalled Vitest infrastructure; use the bounded executable checks and
mounted native frontend/client journey. No live execution is authorized by this plan.
