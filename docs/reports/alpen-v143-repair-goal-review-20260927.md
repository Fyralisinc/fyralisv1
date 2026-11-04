# Alpen batch nine: repair and semantic review

The user-authorized v143 continuation starts from a zero-call reconstruction of
the first eight original batches. The source-only checkpoint has 150 published
records, 206 State versions and 40 Goal versions; its semantic, support and owner
projection matches the historical v135 prefix exactly. The original v135 and
failed v142 diagnostics remain unchanged.

Batch nine published all 14 routes in 327.84 seconds with two Sol/high calls,
11 State versions and one Goal. Exact route readback and zero-call replay pass.
The calls reported 1,377,109 input tokens (1,189,120 cached), 21,425 output
tokens and 8,362 reasoning output tokens. These are reported usage; the older
v135 timed-out attempt has no reported terminal usage.

## Repair root cause

The first proposal added a company Goal while the owner's Goal catalog was
incomplete. Canonical admission returned `goal_catalog_incomplete`, which is
the existing owner-scoped duplicate-safety policy. The model then looked up
the company catalog; the lookup returned 27 Goals and `complete: true`.

The native host also returned a `repair_digest` for the rejected State/Goal
proposal, then unconditionally called
`restart_after_terminal_identity_rejection()`. That cleared the pending draft.
The model's `amend_state_changes` used exactly the issued digest, but the host
rejected it as stale. The model recovered by restaging the complete proposal
in the same second call, and publication succeeded. This stale-digest rejection
was a host bug, not a malformed model digest. The current code preserves the
draft when a State/Goal rejection includes `repair_digest`; it resets only a
terminal identity rejection without a repairable draft. The frozen v143 runtime
is unchanged. A provider integration regression fails against its old code and
passes on the corrected code; 50 relevant provider/Goal tests and scoped Ruff
pass. The broader provider suite has an unrelated existing scientific-learning
prompt assertion failure; type checking was interrupted after prolonged idle.

## Source-first quality

The saved State distinguishes Cumberland's exploratory offchain liquidation
outlet from a committed agreement, and the separate hypothetical CLO
secondary-market backstop from committed liquidity. It keeps borsh as a reported
feature-gate decision rather than shipped implementation, and separates
sequencer preconfirmation from Bitcoin finality. Those source conditions are
materially intact.

Goal coverage is weaker than the original v135 batch-nine result. V143 saved
the offchain liquidation pursuit, but omitted the separately supported company
pursuit to develop the onchain CLO concept and the chosen strata-common borsh
feature-gate implementation. Source Evidence
`ev_f5f3871b56cc1b94ec1c01faa9127b8f` and
`ev_a3c2866193201df7e2b502a66cc1c023` support those outcomes. The
original v135 response saved three Goals on the same 14 records. This is a
meaning-level omission, not a validator rejection. Current and v135 Goal
guidance is identical; one sample cannot isolate stochastic selection from the
extra Search context as its cause.

The v144 continuation freezes the host repair fix with unchanged v141 full-wire
prompt, Sol/high, batch membership and limits. It runs batch ten alone before a
larger sweep. Goal coverage remains an explicit quality watchpoint; published
routes do not certify it.

## Batch ten and v145 continuation

V144 batch ten published all 18 records in one Sol/high call: 15 State and two
Goals, exact routes and zero-call replay. Source review preserved Cumberland's
unsettled onboarding and proposal, Morpho/Circle/Agora expectations and the
STR-3161 code-review status. The driver correctly stopped because three
read-only Goal lookups returned `rejected`, despite no model repair or terminal
Goal rejection. Two recovered calls supplied `owner` and `limit` but omitted
the other documented optional query fields. The parser had required all fields
even though its typed call defines defaults. The corrected parser fills omitted
defaults and still rejects unknown keys, invalid scope and unissued handles;
focused tests and scoped lint pass. V144 remains frozen with its audit receipt.

V145 freezes that host correction alongside the earlier repair-draft fix. It
continues the same 26,351-record/1,313-batch plan from ten completed batches and
182 records, using the same v141 full wire, Sol/high, deadline and budgets. The
single sequential worker and 150-second monitor are active. This is a continuing
qualification, not completion or a claim that the Goal omissions are fixed.

## Lifecycle

Added one native provider regression and this report. Modified the active
native terminal repair branch. Retired the erroneous State/Goal-draft reset in
that branch. Preserved identity rejection reset, owner-scoped Goal catalog
admission, frozen v143 runtime, all databases and failed receipts. No schema,
migration, configuration, wire format, model setting or new service changed.
