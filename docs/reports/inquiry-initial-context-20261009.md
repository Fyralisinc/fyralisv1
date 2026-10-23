# Initial inquiry research already survives — 2026-10-09

The proposed lost-working-context defect was a mistaken diagnosis. A newly opened Learning
inquiry already stores its complete account in `materiality` and its next evidence in
`resolution_need`. Empty `working_state` / `next_needed` columns mean that no later revision
has been published; the next pass uses the initial fields as its working notes.

The earlier live report, current position and journey treated empty revision columns as missing
research. That claim is superseded by this investigation. The actual saved EE inquiry contains
all 2,810 characters of its durable Learning outcome and a 330-character next-evidence test.
Read-only inspection confirms the preserved snapshot and current qualification database match
exactly. No duplicate storage or runtime fix is needed.

## Requirement -> paths -> proof -> limits

Requirement: preserve the full account, uncertainty and next evidence between sessions, then
persist useful progress on the same inquiry through restart and replay.

- Opening: `_apply_final_output` / `_new_inquiry_effect` in `scientific_learning.py` sends the
  full finalized explanation and resolution test to `PostgresInvestigationStore.apply_effects`.
  The shared publisher serves standalone, batched and native question paths. Existing durable
  opening fields contain the initial account; later decision fields contain its revisions.
- Resumption: `_claim_frontier` chooses `working_state or materiality` and
  `next_needed or resolution_need` for eligible Learning-created inquiries. The discovery request
  is durable. Question preparation loads that exact issued inquiry from the discovery request.
  Provider material projection and MCP structured output retain the complete inquiry text.
- Executed workflow: the new regression opens a native inquiry with a complete account longer
  than 2,000 characters, starts a fresh loop/model after actual later observed State revisions,
  and selects the same inquiry. The full initial account and next evidence match exactly in
  discovery, question preparation, the first selection response and an explicit
  `prepare_learning_question` response over actual local MCP HTTP. The scripted provider reads
  required State material, checkpoints its explanation and publishes progress normally. Initial
  fields remain intact, later revision fields contain the new account/test, and no duplicate
  inquiry is opened. Another fresh model replays the accepted pass with no model invocation.
- Existing native transport, explanation continuity and failed-worker resumption checks also
  pass. These exercise the same shared paths without additional runtime changes. The saved Alpen
  check is exact record preservation; the regression supplies subsequent delivery proof with
  controlled fixtures. No new live Alpen session or production operation is claimed.

27 distinct scoped tests pass (26 existing checks and the final MCP continuity regression),
along with scoped Ruff, formatting and changed tracked-document whitespace checks. The first
combined run also passed the new test using direct native callbacks; the final regression then
replaced that delivery portion with actual local MCP HTTP and passed after the harness correction.

The first MCP test script submitted its assessment before reading the required State material.
The host returned `needs_material`; the full notes had already reached the tool client. Correcting
the script to perform normal reads permits successful publication. The failed test XML remains
preserved separately. This is a test-harness correction, not a runtime defect or a paid retry.

These results do not demonstrate future live selection or deepening of the EE inquiry, hidden
company-wide discoveries, broad opening quality, initially unknown-payoff clue rediscovery or
assimilation-created inquiry scheduling. Earlier Goal-context replay freshness is a separate,
unchanged boundary. Per-pass budgets, canonical Alpen and paused workers are unchanged.

## Lifecycle and records

Added one workflow regression, this report, its scoped plan and aggregate saved-record/proof
artifacts. Updated current position and appended corrections to journey/learnings and the earlier
live report. Superseded the mistaken gap diagnosis; removed no runtime path. Preserved the earlier
live/failed bundles, databases, receipts and versioned artifacts as evidence. Runtime, contracts,
schemas, migrations, configuration, dependencies, defaults and capacity have no change. Added no
duplicate fields, compatibility layer, flag, worker or second writer. No database continuation
or source-worker run was launched; no paid call was made.

Decisions/TODO remain unchanged: this corrects an evidentiary conclusion without a behavior
decision or an explicitly agreed deferral. Repository-wide gates were not repeated because no
runtime changed; their previously reported unrelated findings remain outside this proof.

Evidence: [saved Alpen preservation](../../artifacts/inquiry-initial-context-20261009/saved-alpen-preservation.json),
[verification](../../artifacts/inquiry-initial-context-20261009/verification.json),
[regression](../../tests/semantic_loop/test_learning_initial_inquiry_context.py), and
[scope](../plans/fyralis-v1-inquiry-initial-context-proof-20261009.md).
