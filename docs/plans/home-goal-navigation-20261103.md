# Home leads to the relevant Goal — 2026-11-03

Requirement: Home is a bounded list of Goals needing the founder's attention. Each row has one
navigation path into its real Goal, revealing the exact native decision, condition/request or
next guidance. Actual review/confirmation remains inside the Goal; navigation grants no authority.
Use Impeccable distillation and Product Design rules preserve-mental-model, one-primary-action,
smallest-intervention and preserve-user-input. The overloaded founder must identify a Goal and why
it needs them without interpreting generic Review details controls.

Modify HomeGoalCard and PersonalGoalHome: one full-row Goal entry, brief native reason, count only
when multiple requests; Decisions filters the same Goal list. Preserve bounded expansion and every
independent request ID. homeAgenda's explicit-link grouping remains; no inferred condition binding,
new priority or automatic Goal assignment. Requests without available Goal context remain in a
compact Other requests fallback; no silent deletion or invented Goal. DecisionRequests becomes
that fallback and read-status/retry surface. Keep normal failure/unconnected/empty behavior honest.

Add a one-shot typed Home navigation intent in App and consume it in GoalBrief only after relevant
native reads. Decision targets use actual request IDs; condition targets bind Goal version and
assessment plus exact condition/intervention key. Reveal/focus the actual item, retain context and
all other requests. A changed/removed target produces an honest latest-state notice, never a stale
form. Polling must not repeat navigation or take focus from writing. Back restores the Home filter,
expanded list and clicked row. Preserve all existing GoalFollowUp/draft/decision/source/Ask custody.

Added: scoped navigation intent type/helper only if needed, focused App regressions, owning CSS,
plan/report and compact browser receipts. Modified: Home producer/cards, App handoff, GoalBrief
anchors, affected tests and meaningful design/current/journey/decision records. Retired: Home's
separate Review controls and GoalFollowUp host; Decisions' separate linked-request card layout.
Preserved: native requests, server contracts, authorization, drafts/history, Work, source readers,
existing dirty work/data, workers, pauses, budgets and frozen hosts. No schema, migration, backend,
dependency/configuration, model/company command, data copy or temporary flag changes.

Proof: focused failing regression → patch → successful Home-to-condition and Home-to-decision with
actual native review/source/correction, multiple/unknown/unlinked requests, stale/read-failure
recovery, Home return and private writing. Run directly affected frontend gates and TypeScript/build;
use current synthetic preview for mutations and existing saved data only through GET-only proxy if
needed. Actual browser desktop/phone geometry, focus, console, selected accessibility/performance
checks. Keep strict full UX Audit Incomplete unless all required phases truly run. Preserve before-
images and all prior tests with explicit behavior mapping. Retire only owned audit resources after
compact receipts; refresh regular5187 after verified identity. No unrelated broad qualification.

Preservation findings during implementation: Home's scoped confirmation previously carries a native
request_key; the generic inline Goal form does not. Use the existing exact condition Review
confirmation/GoalFollowUp inside Goal for these requests, retaining its existing draft and receipt
keys; retire the unscoped inline confirmation presentation when personal interventions exist.
Generic factual reporting remains for Goals without interventions. Also keep independent waiting
requests reachable on closed Goals, and carry supported Home suggestions into optional Goal
context only when the current native Goal version/assessment matches. No new execution authority.
