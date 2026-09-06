# Outcome-first demo UX — 2026-09-02

## User problem and change

The user reported that, after processing, the UI made it hard to understand what
changed. The existing view exposed the current State database, left changes scattered
among many cards, buried answering below that explorer, and only subtly labelled
the frontier of old answers. The live session had already reached forty signals and
four model calls when this work started; its saved answer was still from signal 20.

The new flow is **process → review changes → ask a grounded question**:

1. A batch overview shows new, updated and closed stored answers and affected Objects.
2. Select an affected Object to see exact before/after wording, followed by source links.
   Revised answers appear before additions; the grouping uses stored identity and dimension,
   not case-specific semantic patterns or invented business-importance scores.
3. Revisit any completed batch, or return to latest. Earlier reviews exclude future data.
4. Prepare contextual questions about current knowledge or source-backed changes. This fills
   the editable form; only **Ask the LLM** submits work to the existing real answering path.
5. Saved answers from an earlier ingestion frontier carry a prominent stale-answer warning.
   Questions explicitly use latest live memory even while the review shows an older batch.
6. The unchanged explorer is available under **Explore all company memory**. Source clicks
   open its inspector, and **This batch only** filters the source list to the reviewed batch.

The overview is deterministic presentation of what the real LLM committed. It is not
an additional LLM summary or a new semantic artifact. Newly recorded is not necessarily
newly true; unchanged is not reconfirmed. Counts concern stored answer changes, not
SUPPORT-edge events that the existing viewer does not project.

## Current data and validation

Read-only checks used the existing session `live-b29b1fa378314875b74373758b766800`,
not a new test run. Its second batch contains eight revised answers and eight new
answers across eight Objects, with sixteen earlier active entries unchanged. The
new entries describe approval wait duration; the revised entries describe release
readiness. The original saved answer has frontier 20 and correctly qualifies as
stale against frontier 40. The live allowance remains four used / six total.

Fourteen JavaScript view/markup checks pass, including exact before/after values,
new/revised/closed/no-change/empty cases, non-fabrication of missing predecessors,
future-data exclusion, stale-answer detection and unique DOM wiring. Thirty focused
existing reader/HTTP checks pass. JS syntax, Ruff and diff checks pass. A read-only
projection check covers the real live batch and all eleven recorded checkpoints.
No browser interaction/screenshot QA was performed this turn; the local preview
open request was queued by the app. No new model calls, source processing, question
submission, live test, server restart or complete repository suite was performed.

## Lifecycle and handoff

Changes are confined to the isolated `codex/recorded-run-demo` worktree. Modified
existing HTML/CSS/JS and view tests, README, plan, journey, decision and reusable
lesson records. Superseded the explorer-first landing flow and insufficiently obvious
old-answer labelling. Preserved the explorer itself, real live action endpoints,
recorded reference, current session, model allowance, original checkout and artifacts.
No new runtime, API contract, prompt, store, schema, migration, dependency or temporary
compatibility path. Nothing was deleted. The TODO ledger did not need a meaningful update.

Refresh `http://127.0.0.1:8765/`. The latest completed batch appears first in Live
system mode. The existing forty-signal results are sufficient to demonstrate the
new review flow; another processing run is not needed to see it.
