# One clear next action across Home and Ask

Requirement: Home visibly opens the exact goal needing attention; Ask gives the answer before its
goal action and clearly continues the conversation. Share the existing Goal type roles across Home,
Goals, Goal detail and Ask. Preserve all requests, original text/citations, scopes, draft keys,
pending receipts, source access, explicit review/confirmation and account isolation.

Change PersonalGoalHome/HomeGoalCard, Ask composition in App, and their existing CSS. Add only the
shared type-role tokens; use compact title size on phone. Retire chevron-only Home entry and
the pre-answer tiny goal pill. Known empty Home has one company-goal navigation action without
empty filtering. Do not rank goals or invent personal obligations. Keep all navigation callbacks,
request/source/provenance/history and writing recovery. No API/backend/schema/migration/provider,
model/budget/pause or dependency changes. Preserve existing Goal work and dirty checkout.

Gate before editing: fail a visible named Home action and answer-before-goal-action regression;
prove empty Home navigation, Home→exact request→return, source return, unsent follow-up return,
successful explicit follow-up with original context and saved-answer reads. Check the actual preview
producer's release environment definition (the same observed startup defect recurred), then desktop/
phone rendering, shared computed roles, primary action geometry and keyboard focus. Reuse current
saved read-only5192 and authored synthetic5187; no actual company/model sends. Scoped tests/build
only. Local mechanics/rendering are separate from founder visual/comprehension acceptance.

Completed: [executed proof and limits](../reports/home-ask-hierarchy-20261107.md). Phone interaction
also reproduced generic titles for short multiline messages; headings now keep their literal first
line while the full original remains available. The final return pass reproduced a known empty
Home reverting to attention/loading filters during reread; retained data now keeps its known state.
