# Live demo Scientific Learning gate — passing run — 2026-09-05

## Outcome

The fresh live demo gate passed end to end after the shared Investigation question capacity was
doubled from 500 to 1,000 characters. One exact 20-signal batch completed, Scientific Learning
tested all three discovered hypotheses, three Investigations persisted and the batch-1 visual
checkpoint was published.

- Runtime commit: `5c0c9f0583e7b1c57bf4eb81c5e2ca1e8a20568b`
- Execution: `live-e600365993b84c00b34f58ae413b795b`
- Database: `fyralis_demo_live_94b23accd217` (retained)
- Model: `gpt-5.6-sol`, medium reasoning
- Session ceiling: 12 physical calls
- Consumed: 8 successful calls: one Assimilation, one discovery and six hypothesis calls
- Learning Search: three, one per hypothesis
- Retry count: zero
- Question calls: zero
- Action wall time: 263.5 seconds
- Action receipt digest: `91029f3c9b6ba4999fbc7ed6cde8c3e4686e0f0b7c5622531c0a0c190ab10be5`

This qualifies the live demo's complete Assimilation-to-Investigation-to-visual-checkpoint path. It
does not qualify learned-belief persistence, deployment or production operation.

## Capacity change

Migration 025 replaces the Investigation question constraint with a 1,000-character ceiling. Four
active typed contracts, both provider schema builders, the public API snapshot, migration manifest
and current migration-pinned runners use the same limit. Historical migration 004 remains intact.

Scientific Learning also retains the clearer field mapping from the prior repair: the issued seed
hypothesis is the stable Investigation question, the terminal reason is materiality, and the
terminal `resolution_test` is the resolution need. Full model output remains in the immutable call
receipt.

The live questions in this run were 226–254 characters, so the run proves the migrated 1,000 limit
is active and the former failure path is gone, but does not itself exercise a question longer than
500 characters. The provider-free persistence regression exercises exactly 1,000 characters.

## Durable result

Assimilation wrote 20 Evidence rows, one completed batch and 24 observed State versions. The saved
runtime cursor is 21 and there was no quality stop.

Learning discovery persisted three seeds. Each seed used one initial hypothesis call, one bounded
State-history Search and one final call. All three completed as Investigations:

1. whether BF83C1 review is associated with reaching approval without a rollback owner more often
   than other review operators;
2. whether projects lacking rollback ownership have more post-release incidents and slower
   recovery; and
3. whether missing rollback ownership is associated with longer review-to-approval time.

These are conservative outcomes. The current observed frontier establishes review operator,
active-review status and rollback-owner assignment, but not the comparison outcomes needed to
support or falsify those relationships. Learning therefore persisted three precise questions and
their decisive evidence requirements instead of inventing learned beliefs.

PostgreSQL contains three completed seeds, three open Investigations, zero synthesized State
versions and a Learning checkpoint advanced through State sequence 24. Migration inspection
confirms `investigations_question_check` permits 1–1,000 trimmed characters.

## Visual and receipt proof

The completed visual checkpoint reports:

- through signal 20;
- 24 active and changed observed State versions;
- eight total calls: one semantic and seven Learning;
- three Searches; and
- three visible open Investigations.

Preserved file identities:

- `authorization.json`: `9f8cd23ca20abee19c2e6a880061e0570a7ee0669c3c4797a2578f0134a97462`
- `semantic-model-calls.jsonl`: `c619edbdeeaf6c13c50c3a68e1848dcd13a6ef8401a9c1c140e79970ff68f72e`
- `learning-model-calls.jsonl`: `79a4fa2163195e5e6188d698483056b5c83c58be46e9c7bc47199505ba860191`
- `provider-progress.jsonl`: `2d3572cb66dca5f6518e7fb5c525088a88f914d90ed92494bfbf63a7ecdbc623`
- `state.json`: `2eba5330da145495744f3383fc1b6f767ea34617c150494aa995070bdd5df5fd`
- tenant export: `839edc6f6028d8d2d6037920334b930c7fbca27d7a8fddcbea1cf940240e61cb`
- visual checkpoint: `b8367613dc2f3242c5a56771bf1a484357f91112b043dfc1fe4716375fa34d2a`
- action receipt file: `62134ad64122ce26eb31fdf6c128f2ea436ebe0cc621a04066ca27d2d7e95988`

The canonical action receipt digest verifies. All eight provider processes exited successfully,
and the four source files remain byte-identical:

- entities: `cdc426624a0995fef29e723a300473c6e779e951d37cebdeecc838495e4562ca`
- native records: `22864613feac51323e9d09ef7a96787a82b3079ff938005ddff430844cae2eb4`
- signals: `4e9fb95b8f010cbf0f8e84c187127405f86f49fdfc9ba9975cda666c4712ffad`
- sources: `284bd76a57fc098230b0bdcfebd2e3ab6227876096d5efd0e5620724f2613e39`

## Validation boundary

Before the live run, 154 focused migration, Investigation, provider, Scientific Learning,
CompanyYear, runner and demo tests passed, plus targeted Ruff and strict mypy. The complete suite
ran once because this is a shared persisted-contract change. Its expected public-contract snapshot
drift was updated and now passes; 49 unrelated or intentionally frozen-runtime failures remain.
Historical qualification receipts were not rewritten.

No further implementation or live call is required for this demo Investigation qualification.
