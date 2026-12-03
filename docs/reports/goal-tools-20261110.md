# Contextual goal tools — 2026-11-10

**Requirement:** remove the catch-all More goal tools section while preserving its useful flows.

**Affected paths:** App loads saved scenarios after Goal selection and filters them to that Goal.
GoalBrief places their review beside the next action, with a visible fallback after checks for
historical/absent actions. Empty results add no entry; failures offer retry. Goal options opens the
existing delegated-permissions workspace. Removed the obsolete disclosure and its unused CSS.
Native reads/writers, schemas, permissions, model configuration and confirmation flows are unchanged.
No saved record was deleted. Existing transition/draft assertions were retained at the new controls;
the old lazy scenario-read assertion was explicitly replaced by the new contextual read requirement.

**Executed proof:** the three focused GoalToolsJourney checks first failed, then passed: review detour
preserves exact follow-up writing, empty result adds no clutter, failed read retries successfully
without creating a proposal. Five existing checks pass for scenario accept, delegation accept/revoke,
query/mutation failures and deferred unrelated reads. TypeScript/build and consolidation pass.
The packaged native gate reads authorized saved scenarios and rechecks saved-answer/draft/continuation
and unchanged write boundaries, with zero provider calls. Actual desktop/390px interactions open both
workspaces and return; no overflow. Saved Alpen verifies the final package without company writes.

**Preserved:** same database/OID643360055,633 requests,4 threads,4 turns, exact saved writing; same
approved Ask allowance/usage/held requests. Original tabs, requests and human pauses remain. Only
three runtime files differ from r8. Source-bound r9 uses the existing allowance; no new grant.

Evidence: [runtime delta](artifacts/goal-tools-20261110/runtime-delta.json),
[journey proof](artifacts/goal-tools-20261110/ui-core.json),
[preserved transitions](artifacts/goal-tools-20261110/ui-preservation.json),
[native gate](artifacts/goal-tools-20261110/handoff/native-preflight.json),
[activation and saved-data equality](artifacts/goal-tools-20261110/activation.json),
[phone](artifacts/goal-tools-20261110/approaches-phone.png).

**Limits:** local component/native and sampled desktop/phone proof only. No new live-model,
production, broad accessibility or physical phone-keyboard qualification. Work/Learning/sync remain
off. No database copy or temporary compatibility path was introduced. The synthetic UI host is
retired after checks. Current position, journey, decision and DESIGN records changed; no new reusable
lesson or deferred work required learnings/TODO changes.
