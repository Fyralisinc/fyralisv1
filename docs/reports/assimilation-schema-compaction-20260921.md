# Assimilation schema delivery audit — 2026-09-21

## Saved-request audit and smallest change

The prior two-record canary sent113,613 prompt characters plus6,944 terminal-schema characters.
Its context payload includes44 State objects,68 catalog objects and128 identity candidate cards.
The cards contain111 distinct exact values; deduplicating them would save only about1.9KB before
reference overhead. No new reference format or semantic State selection is introduced for that.
The initial semantic policy precedes the request payload at roughly40.8KB; removing policy based
only on repeated words would not establish preservation of behavior.

The evidenced redundant payload is the terminal schema's unreachable full-submission definitions:
mandatory staging permits only a reviewed_draft digest there, while full submission definitions
remain available in the staging schema. Remove terminal $defs only in this mandatory case and
compact whitespace in all three staging-schema producers. Optional direct/fallback schema retains
its definitions and references. Every instruction, Evidence/State string, candidate, schema
constraint, permission, validation and tool contract remains intact.

Offline replay of saved bytes: prompt112,303, terminal schema265, combined112,568 versus120,557;
7,989 characters saved (6.63%). Decoded staging schema and terminal validation properties match.
Native/ordinary prompts become v99/v98; v97/v96 are historical-readable only and need fresh preflight.
96 focused tests pass, plus a targeted actual-provider rendering check. Ruff, focused mypy and
contract snapshot pass. Current global architecture scan reports a concurrent unrelated fake.py
private Learning import; frozen candidate architecture passes. No claim that the whole dirty
checkout passed architecture.

## Matched bounded live comparison

Fresh clone of paused run5: `fyralis_alpen_schema_20260921_01`. Same two source records as baseline,
same model/medium reasoning, one physical call,300-second timeout, no retry. Prior runtime snapshot
is copied and changed only in four source files for this reduction/version history, excluding
concurrent Learning work. Fresh preflight digest:
`702c8d0c8b00e99f0610ee3145b0cd20336ef929bc39214c25c428df88d773ee`.
Private artifacts: `~/fyralis-company-trial-alpen/schema-compact-canary-20260921-01`.
The actual saved request matches the offline sizes exactly. A preparation replacement assertion
caught an overly broad two-match source pattern before a model call; it was narrowed before freezing.

Live result: completed; zero-call replay passed. This comparison is one stochastic sample per version, not proof of causal
latency or semantic superiority. No bulk Alpen resume, schema/migration, provider replacement,
cache abstraction, new telemetry or source-content pruning.

## Live result and honest comparison

| Metric | Prior v97 | Compact v99 |
|---|---:|---:|
| Model session seconds | 208.502 | 182.603 |
| Reported input tokens | 269,170 | 348,651 |
| Cached input | 213,760 | 294,400 |
| Uncached input | 55,410 | 54,251 |
| Output tokens | 4,724 | 3,939 |
| Reasoning tokens | 2,835 | 1,753 |
| Native tool calls | 3 | 5 |
| New State versions / Goals | 2 / 1 | 2 / 1 |
| New investigations | 0 | 1 |

Both completed in one physical model session with no staging repair. The compact run additionally
used identity lookup and inquiry lookup, and its Search contained two questions rather than one.
It saved an appropriate investigation into whether the operator proposal had been accepted. This
variation adds useful work and repeated conversational input; total input rose29.5%, while uncached
input fell2.1%. The observed session was12.4% shorter, but a single stochastic comparison cannot
attribute that improvement to schema reduction. Only the6.63% initial-envelope byte reduction is
established mechanically. Overall token optimization remains unproven.

Source-specific inspection passes: deployment closure supersedes its earlier testing blocker;
ongoing tests and optional auto-sync remain distinct; operator numbers stay proposals, not company
approval; the inferred Goal belongs to the original Slack actor; the unresolved governing target
becomes an investigation. Dates in both trigger-derived statements match source metadata. Exact
route membership publishes, and replay makes zero calls/mutations. All frozen runtime hashes verify;
original run5 stays566 State versions, paused. All model processes ended.

## Lifecycle closeout

Added offline size/parity receipt, focused schema tests, frozen candidate and proof artifacts.
Modified terminal-schema construction, three staging-schema renderers and prompt-version history.
Retired unreachable terminal definitions only for mandatory staging, plus insignificant JSON
whitespace. Retained full staging schema, optional fallback definitions, historical preflight
readers and every failed receipt. No new API, schema, migration, flag, provider or compatibility
branch. Active producer/consumer search leaves v96/v97 only in historical contract readers.
Updated current/journey/decisions/learnings. TODO records the user's explicit decision to set aside
additional timing instrumentation. Concurrent Learning work is preserved; its unrelated shared
checkout architecture failure is recorded above rather than attributed to this candidate.
