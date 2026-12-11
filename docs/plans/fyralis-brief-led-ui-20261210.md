# Fyralis brief-led UI redesign

User request: refer to the supplied Frontend Design, UI UX Pro Max and Design Handoff Brief skills and redesign Fyralis's UI. The user selected Brief-led in the previous proposal.

## Design brief

**User goal:** “Before my meeting, I want to see what needs me, inspect the basis, and take the next permitted step without losing my place.”

**Context and emotional state:** the executive is interrupted and short on time; the employee needs an unambiguous addressed request. The interface should make the priority legible while preserving the actual record, original deadline, source scope and review consequence.

**Direction:** Swiss, following Ilm-Alan's named anchor. White and neutral `#F7F7F8`, Helvetica Neue with neutral system fallbacks, one deliberate Yves Klein Blue `#002FA7` action accent, aligned reading columns and 1px rules. Existing business semantic error/warning colors retain their meaning. The signature is a strong current-position headline attached to the record, named action and original source.

UI UX Pro Max's `enterprise operations dashboard` design-system query matched Minimalism & Swiss Style and an application shell with scan/detail emphasis. Use that structure and its accessibility/navigation advice. The palette/type suggestions are recommendations; Ilm-Alan's coherent single anchor supplies the chosen tokens. No marketing hero, KPI fabrication, scroll reveal or decorative effect is appropriate for this reading/working surface.

## Engineering constraints confirmed in code

- Base is `origin/codex/shaurya-live-pilot-preflight` at `3cd7973c`; its separate order/follow-up implementation is preserved. This is an isolated design branch, not a consolidated runtime promotion.
- Keep server APIs, authorization, session identity, review tokens, versions and native command custody unchanged.
- General Goals and signed Shaurya workflows remain distinct configured surfaces.
- Opening a page, history, source or review does not submit a model request or activate Work.
- Existing forecast, unknown, partial, historical and read-only qualifications stay visible.
- Use current React 19/Vite/CSS stack and native accessible controls. No dependency additions.

## Lifecycle inventory

Added: this brief, a frontend design report and an explicitly synthetic operational browser preview if needed to inspect the real app components without live backend activation.

Modified: owning design tokens, shell/navigation styles, founder reading surfaces, morning-brief composition, contextual Ask/source styling, relevant navigation labels and their existing affected assertions; project design and learning records.

Superseded: competing cream/teal/vermilion surface palettes, gradient button treatments and the old forest visual direction within the redesigned app. Preserve the behavior, focus/draft/recovery styles and all native owners. Remove visual declarations at their owning rule rather than add an override stylesheet.

Preserved: routes, business amounts, ranking/membership calculations, scoped status enums, conditional operation availability, backend code, schemas, migrations, packages, live data and paused operations. No compatibility flag, duplicate store or migration is introduced.

Explicitly out of scope: backend consolidation, changing agenda ranking, real SAP sync, ERP write-back, worker activation, model calls, external messages, hosted deployment and a universal Done operation.

## Feature-specific edge cases

- A signed account loses the source: withdraw cached detail without losing the safe return path.
- A source/review version changes while writing: preserve the draft and use the existing correction path.
- An employee reply is saved but Work is pending: retain both states.
- Physical arrival lacks signed acceptance: do not imply missing physical delivery.
- A physical stock count is missing: unknown variance stays distinct from zero.
- An executive request has a late acceptance: keep the original deadline.
- Small screens and open source/composer: keep the reading/action area reachable with 44px controls and source-return focus.

## Observable acceptance

Build/typecheck succeed or inherited source failures are pinned and reported. Existing affected app journeys preserve Goal navigation, unsent Ask writing, source return and signed Shaurya scope. Render the real components at desktop and phone widths; inspect navigation, sources, read states and contrast numerically. UI-only previews label fictional records and cannot fall through to a backend or model.

Assumptions: the selected Brief-led structure remains preferred; this turn authorizes applying a new visual treatment to the application. No delivery date or separate design team was provided; this isolated local implementation is for the owner's review.

## Requested references

- https://agenticskills.io/skills/frontend-design (indexes Anthropic's Frontend Design)
- https://github.com/anthropics/skills/tree/main/skills/frontend-design
- https://github.com/Ilm-Alan/frontend-design
- https://www.ui-skills.com/skills/nextlevelbuilder/ui-ux-pro-max (indexes UI UX Pro Max)
- https://github.com/nextlevelbuilder/ui-ux-pro-max-skill
- https://github.com/mohitagw15856/pm-claude-skills/blob/main/skills/design-handoff-brief/SKILL.md
