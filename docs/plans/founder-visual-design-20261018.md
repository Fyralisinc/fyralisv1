# Founder visual overhaul — 2026-10-18

## Requirement

Make the simplified experience feel calm, clear and capable. The visual hierarchy should guide an
overloaded founder from goal and status to their useful action. Preserve the accepted information
architecture, truthful uncertainty, direct answers and compact saved confirmations.

## Design and lifecycle

- Modify the existing design tokens and component styles: warm paper, deep evergreen actions,
  readable muted text, expressive system-serif headings, consistent spacing, borders and elevation.
  Keep dense operational text in the system sans-serif. No downloaded fonts or image assets.
- Restyle the existing navigation, Home cards, company catalog, goal detail, request/answer/decision/
  Ask/source dialogs and saved states together. Keep primary action contrast stronger than utility
  controls; use restrained status colors with text. Preserve responsive layout and reduced motion.
- Add presentation-only state attributes to Home status and GoalBrief status pills so the color
  follows their existing displayed status. No new fields, counts, data, interaction or product concept.
- Replace old palette values in their owning styles and retire the violet accent token in favor of
  the shared action accent. No parallel theme, feature flag, compatibility path or extra style layer.
- Modify the synthetic preview chrome to be visually quiet while keeping its fictional/no-real-action
  labeling. The preview API/data do not change. Both normal and preview entries consume the same styles.
- No backend contracts, schemas, migrations, workers, operational configuration, budgets, real Alpen
  records or paused runs change. Preserve unrelated dirty work and all prior evidence.

## Proof

Normal production build, scoped formatting/whitespace and existing simplification rendering gate.
Inspect the actual frontend at desktop and390px: Home, catalog, goal/answer, request, source, decision
and Ask. Check contrast for shared text/action tokens, keyboard focus and overflow. Exercise direct
answer/save/correction and explicit decision confirmation only in the fictional preview. Capture
before/after and final screenshots. No broad backend/Vitest run or paid model execution is needed.
Feelings and perceived quality remain design intent, not a scientifically measured outcome.
