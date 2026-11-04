# Alpen v114 qualification and 50% resumption — 2026-09-23

**Operational update, 2026-09-23:** the user paused this run after batch eight completed.
The database has eight complete batches and 150 published routes. The runner had already
started batch nine, which was interrupted and remains a durable `running` checkpoint; there
is no active Alpen worker or screen. The heartbeat monitor is paused and must not restart the
run without explicit authorization. The [read-only latency audit](alpen-v114-paused-latency-audit-20260923.md)
analyzes the five completed continuation calls and preserves all call/log/database evidence.

## Decision boundary

The earlier v108 production database `fyralis_alpen_full_20260922_v1` remains paused and
preserved with its failed and successful receipts. The new run uses a clone of an isolated,
qualified v114 database, `fyralis_alpen_full_20260923_v2`. The target is the **same exact first
13,158 Evidence records**, now packed as the first 873 batches of a new frozen plan rather than
the historical 1,746 batches. The remaining 870 batches were launched sequentially in detached screen
`fyralis-alpen-50-v114` and are now paused; this report records launch and bounded qualification, not target
completion. Its private provenance, preflight, call receipts and log are under
`~/fyralis-company-trial-alpen/` in `qualification-20260922` and `full-run-20260923-v2`.
The frozen preflight SHA-256 is
`3901989cbedde897b1570b850f1377789660db0935d73ce66dc670165603e6fc`; the continuation
provenance SHA-256 is `044dcc58f3d410e10349eb9a6275a5e204ed2d9a5afb8c1a4c2ed66445c0e0ef`.

## Finding and repair

The first v113 same-record attempt published all 19 routes with 12 State effects and one Goal in
one call. It still persisted instructions from the public documentation navigation page as State
and omitted the Turnkey meeting's TEE objection/recovery distinction. Inspection of the saved
rendered request showed the source-materiality rule was absent: the live native provider replaces
the full State policy with `state_meaning_compact.GUIDANCE`. The v113 prompt edit had changed the
full policy but not that actual rendered policy. The v113 request/response, database and receipt
remain preserved.

The smallest repair put the same source-materiality rule in the compact guidance, versioned the
native and State-only prompt contracts again, kept old contracts readable but not executable, and
added a provider test that checks the **rendered** compact prompt. The saved v114 request contains
the rule. No admission schema, Evidence authority, identity policy, model or reasoning level
changed. This is prompt guidance, not a deterministic semantic filter.

## Bounded live result

The v114 first batch used the exact same 19 Evidence IDs and order as v112/v113. It completed in
one physical `gpt-5.6-sol:medium` call, publishing all 19 routes with 12 State effects, 16 State
versions and two Goals. The navigation instruction did not become State. State retained the
Turnkey meeting's reported existing wallet work, Alpen's PII separation concern, possible TEE
partner objections and recovery options, prospective Morpho recipe, dated STR-4081 blocker, and
source-limited STR-3263 auditor report. It did not promote the one-off fullnode request to a
Goal. The BitVM Notion implementation caveats, an Alpen-owned verifier repository and Alpen's
credit-market article did become source-attributed State; these are company-specific technical or
research material, not the public navigation instructions. The first call took 483.5 provider
seconds and reported 1,081,163 input tokens (977,024 cached), 12,457 output tokens and 4,005
reasoning-output tokens. A single same-record comparison cannot attribute its latency change to
one sentence or establish representative quality.

The next two frozen mixed-source batches contained 22 and 21 records. They completed with no
abstention, partial or failed batch, adding 19 State effects. Across all three batches, exactly
62 planned Evidence IDs have exactly 62 published routes; all three batch rows are complete.
The database contains 38 State versions and four Goal versions with nonempty Evidence support.
The Goals distinguish Turnkey's tentative recipe work, David Seroy's prospective partner and
distribution pursuits, and Stefano Pepe's explicitly ambitious partner-deployment goal. State
kept the engineering retrospective, testnet/staging uncertainty, architecture details and later
Turnkey integration qualifications. Some document-specific planning and one-off operational
reports remain in State; their long-run value is still a quality watchpoint, not a proved
all-corpus result.

The three calls took 483.5, 417.0 and 346.8 provider seconds. Together they reported 2,370,362
input tokens, including 2,073,600 cached; 32,617 output tokens; and 10,716 reasoning-output
tokens. This is about 20.8 provider minutes for 62 records, before extrapolation or later-context
growth. The later 22/21-record calls each used about 0.65 million reported input tokens. The
v113 attempt was faster at 405.7 seconds and 1,002,169 input tokens for the first 19, but failed
the frozen semantic gate; speed alone was not promoted.

One current State version cites a pending Jira issue parent that was returned by authorized Search
while its comment was being processed. The citation is issued Evidence and out-of-scope support is
zero, but its own route has not yet published. This is visible cross-record retrieval, not a
claim that the parent was among the 62 processed routes. The final 50% audit must distinguish
processed route membership from cited retrieved support.

Focused prompt/source-trial tests and Ruff passed. Focused PostgreSQL restart tests cover
interruption after identity, State commit and batch receipt. A separate zero-call replay against
the actual three-batch v114 clone returned `replayed=True` for each batch and made zero physical
calls. The continuation command resumed at batch four. These are recovery and replay gates for
this boundary, not proof that every later batch will be semantically correct or interruption-free.

## Lifecycle

- Added: rendered compact guidance test, a new versioned preflight/provenance, private v113/v114
  qualification receipts and the new continuation database/log.
- Modified: compact State meaning guidance and prompt-version/readable-contract declarations.
- Superseded: the v113 attempt as a promotion candidate and the historical v108 batch packing for
  this new run. The v108 database and receipts remain historical evidence.
- Retired/deleted: no schema, migration, Evidence, State, Goal, Search or publication contract; no
  provider path or model quality was downgraded.
- Preserved: both v113 and v114 isolated clones, historical v108 data, all failed/successful
  receipts, the native shared execution path and exact Evidence authority checks.
- Still open: complete the 873-batch target; verify exact 13,158-route publication, no unfinished
  target batch, receipt/accounting balance, representative semantic quality, cost and latency.
  The quiet monitor is paused; safe resumption from the durable checkpoint requires an explicit
  user request.
