# Ask to goal continuity — 2026-10-17

## Requirement and lifecycle before implementation

A founder should be able to continue from an answer into the goal's current status and next move,
then return to the same answer without asking again. Current Ask destroys its result on goal/view
navigation and quick answers expose only citations. The released contract contains citation IDs and
optional goal/visual IDs; authorized Goal and matching assessment reads contain the same source IDs.

- Add a small deterministic source-to-goal selector and bounded reusable answer-goal links. Match
  exact Evidence IDs only; never infer references, ownership, urgency or a shared blocker from prose.
  Label this weaker connection explicitly as goals using the same source. Current loaded authorized
  Goal records and matching-version assessment citations are the only inputs. Failed read snapshots
  do not establish new derived links. Explicit released goal/visual IDs remain native navigation.
- Modify existing App Ask rendering/navigation: keep the answer during explicit goal exploration,
  offer a return control, preserve sources and question, restore focus/reading position, and retain
  ordinary main-view navigation dismissal. Reuse current Goal detail and its next-move preparation.
- Collapse duplicate source inventory beneath per-paragraph citations; preserve access to the full
  answer/coverage and all sources. Improve only affected Ask layout/controls at desktop/mobile.
- Update all Ask goal navigation paths (quick answer context, source links, goal attention, goal
  focus and change records). Preserve proposed-action confirmation and native reauthorization.
- Add focused selector/rendering and App interaction regression checks. Execute scoped local proof,
  type/build, and synthetic native browser answer → source → goal → prepare → return; include missing
  links, multiple goals per source, wrong versions/failed reads and mobile. No unrelated suite repair.
- Preserve backend API/schema/migrations/configuration, Question service/release, synthetic answer
  authorship, canonical company data, real preview on5176, model spending guards and paused runs.
  No model calls, external messages, contract extension, semantic inference or persistent storage.
- Supersede destructive reset only for explicit exploration from an Ask result. Existing dismissal
  on unrelated main navigation remains intentional. No temporary compatibility path or migration.
  Preserve historical proofs; remove obsolete duplicate Ask markup if replaced. Record actual limits.

The existing simulator ignored typed Ask modes and always returned a quick answer. Extend only its
existing mode branches to mirror navigation, saved visual results and confirmation-required proposals,
so the changed real frontend paths can be exercised. No production contract or answering behavior changes.
