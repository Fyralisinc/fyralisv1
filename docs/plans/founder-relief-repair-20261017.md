# Founder relief repair — 2026-10-17

## Requirement and evidence

Implement the ten observed gaps in [the audit](../reports/founder-relief-audit-20261017.md):
consistent closure and after-decision behavior, context before action, restrained presentation of
team work, fast agenda scanning, visible saved maintenance state, protection of unsent writing,
plain language, goal-scoped tools and stable identity through transient read failure.

Use recognition, progressive disclosure, feedback and error prevention as design methods. The
[CHI2019 Human-AI guidelines](https://www.microsoft.com/en-us/research/publication/guidelines-for-human-ai-interaction/)
were evaluated with49 practitioners across20 products; this supports using the guidelines, not a
claim that this UI has scientifically proven emotional benefit. Apply their clarity, explanation,
correction and consequence principles. [Progressive disclosure](https://www.nngroup.com/articles/progressive-disclosure/)
guides putting the relevant task first and optional detail behind a clearly named disclosure.
Validate task completion and contradictory states in code/browser; actual founder comprehension
and perceived relief still require a usability study.

## Lifecycle and affected paths before implementation

- Modify existing shared goal presentation selectors, GoalBrief, catalog, Home, Ask/utility entries
  and their tests. Retire all-met primary generation prompts and pre-decision generic follow-ups;
  preserve native Goal status and independent saved personal requests. No semantic string matching.
- Modify GoalFollowUp and its Home/detail consumers into context-first preparation, exposing cited
  material and the existing factual reply boundary before optional message drafting. Retire the
  imperative copied verbatim as a message. Preserve authorized source reads, explicit decisions,
  factual report attribution, clipboard-only sharing and assessment binding.
- Simplify HomeGoalCard markup and owned styles; make every request discoverable, retain saved
  urgency explanations and expose no-request/checks-met/unknown sections through compact navigation.
  Remove superseded display markup/styles rather than keeping a second Home architecture.
- Use existing Gap refresh states, coverage reads and session operation permissions for maintenance
  presentation. Preserve admission, worker policy, retry authority and human pauses. Reads do not
  infer, promise an active operator, schedule work or consume a model call.
- Extend the existing authenticated in-memory draft owner with unsaved-state tracking and unload/
  sign-out protection across draft producers. Preserve the explicit privacy boundary against browser
  storage. Retire silently destructive exits; do not add a separate persistence subsystem.
- Scope scenario/delegation lists using existing exact goal IDs and show honest empty states. Retain
  company-wide access only where explicitly named. Preserve native authority/confirmation paths.
- Keep only previously authorized identity labels across transient read failures, keyed to the
  authenticated actor; clear on authority loss or actor/session change. Never retain failed action
  data for use as current guidance.
- Improve outcome/receipt/Ask wording while preserving every status distinction and execution limit.
- Add a scoped proof/report bundle and update current/journey plus meaningful decisions/learnings.
  No schemas, migrations, backend mutations, runtime policy, worker activation or new model budget.
  Existing real5176/5188 runtimes/data, source receipts, closed campaigns, pauses and dirty work stay.
  Publish only the fictional5187 frontend. No temporary flag, dual path or new deferred subsystem.

## Executable gates

All-met/no-request versus independent decision; current/stale/missing/failed assessment; recorded
decision across Home/detail/catalog counts/Ask and later reassessment; preparation source → factual
reply or optional draft; preserved independent intervention; interrupted writing and explicit exit;
transient read failure versus authorization/actor change; relevant/unrelated utility records;
desktop/mobile scan and keyboard/source return. Use current production components/client with the
explicit simulator for browser proof. Qualify pure selectors/rendering separately. Attempt bounded
scoped Vitest once; a known stall does not justify infrastructure repair or unrelated tests.

The data may lack the actual plan or an assigned recovery operator. Surface that limitation and
use the existing source/reply path; do not synthesize absent material or promise background work.
Shared blockers and durable message delivery remain under their prior explicit deferral.
