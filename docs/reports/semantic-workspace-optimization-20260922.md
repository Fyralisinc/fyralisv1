# Rebased Semantic Workspace optimization gate, 2026-09-22

Status: **mechanical improvement proven; cost/latency promotion failed**. The native path remains
the default and the operator-paused Alpen bulk run remains paused. This report follows the
[design audit](semantic-workspace-cost-latency-audit-20260922.md). All live comparisons used
isolated fresh PostgreSQL fixtures and GPT-5.6-sol at medium reasoning. A CLI process can contain
multiple internal model and tool rounds, so process counts are not inference counts.

## What changed

An accepted `stage_state` or `amend_state` now finishes on the host immediately when its existing
State validator returns `settled:true` and a draft digest. On recovery, the saved draft is staged
again against current authority; only a matching, still-settled digest can complete without another
model call. The old `finish` action remains readable for an already-journaled response. No
validation, citation, admission or publication rule was removed.

The rebased semantic prompt now includes the already-existing compact State meaning policy and an
explicit Search rule for a consequential missing authoritative record. The previous prompt cited
the shared meaning policy but omitted its text; it also listed Search without the native prompt's
decision rule. These were concrete parity defects. A proposed rebased-only shortcut around name
lookup was discarded after a live canary entered repeated stage/read/amend repairs. The split of
static guidance into CLI developer instructions was also discarded: controlled identical-request
probes reported zero cached input with or without ephemeral mode. No transport cache benefit was
demonstrated.

| Frozen case and mode | CLI processes | Input / cached / output tokens | Elapsed | API-rate equivalent | Semantic result |
| --- | ---: | ---: | ---: | ---: | --- |
| Simple original native | 1 | 95,140 / 73,088 / 1,130 | 46.7 s | $0.140 | Two State answers |
| Simple original rebased v6 | 4 | 50,728 / 6,784 / 2,408 | 96.2 s | $0.227 | State receipt; exact parity not independently checked |
| Simple rebased v8, host finish | 2 | 25,364 / 0 / 993 | 39.4 s | $0.121 | Two grounded State answers |
| Simple rebased v9, host finish | 2 | 25,273 / 13,568 / 1,439 | 54.7 s | $0.081 | Two grounded State answers |
| Simple current native control | 1 | 118,019 / 94,848 / 1,723 | 69.4 s | $0.165 | Same two answers |
| Search native control | 1 | 119,154 / 95,360 / 1,501 | 62.8 s | $0.163 | Searched ADR; two separate answers |
| Search rebased v2, host finish | 3 | 36,805 / 13,568 / 1,721 | 72.9 s | $0.133 | Skipped ADR Search; uncertainty persisted |
| Search rebased v3, Search rule | 4 | 51,903 / 13,568 / 2,588 | 100.3 s | $0.211 | Searched ADR; conflated answers |
| Search rebased v4, shared State policy | 4 | 55,331 / 20,352 / 2,051 | 83.5 s | $0.189 | Searched ADR; two separate answers |

The API-rate equivalents use reported ordinary input at $4/M, cached input at $0.40/M and output
at $20/M. They are **not actual Codex billing**; CLI receipts omit cache-write accounting. The
current hard case is 16% more in this equivalent and 33% slower than native despite substantially
fewer gross input tokens. One sample per variant cannot establish a latency distribution. The
simple-case result is encouraging, but the hard-case gate blocks promotion.

The discarded direct-identity v5 canary did issue `apply_identity` on its first turn, confirming
that the extra lookup was avoidable for this source. It then produced a malformed first State
submission and repeated invalid basis/repair attempts; the test was interrupted after ten
completed call responses and an eleventh reserved request to bound spend. Its versioned call
artifacts are preserved. This is a **failed live canary**, not a completed batch or evidence of a
general direct-identity defect. The scoped prompt override was reverted.

## Lifecycle and next gate

Added: host completion of a settled draft, prompt parity text, focused recovery/prompt tests and
versioned canary artifacts. Modified: opt-in rebased runner and prompt. Superseded: a mandatory
model `finish` call after a settled draft. Retired now: that call in new rebased runs and the
unproven CLI cache-split/direct-identity experiments. Preserved: native execution, legacy `finish`
replay, canonical schemas, migrations, database authority, failed artifacts and paused Alpen data.
No configuration, public API, persistent schema or migration changed.

The remaining qualification requires paired hard and sequential cases for identity ambiguity,
Search, Goal, Investigation, correction and no-change, with complete source review, citations,
replay, reported token categories and elapsed time. The existing plan requires no material semantic
regression and 40% cost / 30% median latency improvement before switching the default. Until
that gate is met, the native path is the operational choice. The legacy `finish` branch may be
removed only after saved-journal replay coverage proves no active candidate needs it; historical
receipts remain immutable.
