# Live demo Scientific Learning gate v2 — 2026-09-05

## Outcome

The single separately authorized fresh gate failed after a successful Assimilation call and a
successful Learning discovery call. It was not retried. The server was stopped, the isolated
database and complete raw receipts were retained, and the source corpus remains byte-identical.

- Runtime commit: `94afac6a9398aa96191feb5453dc1bf0e2fd1584`
- Provider-free follow-up repair: `3d2b1129859c1ce51f53c59472c75fe4d4dd2d21`
- Execution: `live-3d6cb77dd3324faa81f38e7a16e95646`
- Database: `fyralis_demo_live_77211b25e73d` (retained)
- Model: `gpt-5.6-sol`, medium reasoning
- Authorized session cap: 12 physical calls
- Consumed: 2 physical calls: one Assimilation and one Learning discovery
- Retry count: zero
- Question calls: zero
- Action wall time: 148.1 seconds
- Action receipt digest: `2b2963fa83ddde0d09d737f300e4cb65624d4a4ffe356743c8ddc7056bca4e0d`

This does not qualify live learned writes. It does confirm that the activated demo reaches the
production Assimilation-to-automatic-Learning boundary on the merged branch.

## Durable result

Assimilation completed one exact 20-signal batch in one provider call with no Search or repair.
PostgreSQL contains 20 Evidence rows, one completed Assimilation batch and 24 observed State-entry
versions. The durable runtime cursor is 21.

Learning discovery then received those 24 observed State versions and returned three hypotheses:

1. whether missing rollback-owner assignment still permits entry into active review;
2. whether missing ownership is associated with longer approval time; and
3. whether missing ownership is associated with longer recovery after rollback-triggering releases.

The discovery call completed normally and its response is stored in the Learning call log and the
`model_completed` Learning batch. Validation stopped before seed persistence, so PostgreSQL has
zero Learning seeds, synthesized State versions and Investigations. The Learning checkpoint remains
zero. Because the combined batch-and-Learning action failed, the API's completed-signal projection
remained zero and no visual checkpoint was published even though Assimilation is durable underneath.

## Exact failure

The third seed cited eight Project-owned rollback-owner State entries. Its hypothesis naturally
described those Projects as users of Vendor BF83C1's standard review, and its routing focus included
the eight Projects plus Vendor BF83C1. None of that seed's cited entries owned or grounded the
Vendor, so trusted validation raised:

`ValueError: Learning seed focus must come from its source entries`

The first two seeds were structurally valid. The failure was an all-or-nothing routing-metadata
rejection, not a malformed hypothesis, provider failure, timeout, source-reference fabrication,
Search failure, database failure, call-budget failure or scientific admission result.

## Follow-up repair

Commit `3d2b1129` changes only the existing trusted discovery normalizer. Executable focus is now
derived from the seed's cited issued State Objects and grounded Objects; if the model supplies no
usable focus, trusted code derives primary Objects from those sources. A targeted challenge still
inherits only its issued active belief owner. Raw provider output remains immutable.

The repair does not alter the prompt, provider schema, source membership, hypothesis text, target
identity, Search, State store, migration, scheduler, access, grounding, falsification,
independence, provenance, admission or persistence rules. Unissued source and target references
remain invalid. No compatibility path or retry behavior was added.

Provider-free closeout passes 131 focused tests covering Scientific Learning, provider contracts,
CompanyYear lifecycle and demo projection/recording, plus Ruff and strict mypy for the changed
Learning module. A complete repository suite was not repeated because the executable change is
isolated to the already-covered discovery normalizer.

## Preserved identities

- `authorization.json`: `1419bf53478ba3ed83f2a3470ca663bd1f78fd9e949e86294d50b21510dfa22d`
- `semantic-model-calls.jsonl`: `6acf03dc0ee4e8495f423d7ed072694045e29ee94761c733355149a11fa06ac8`
- `learning-model-calls.jsonl`: `4c8a3aa16d356796f1d3aaf416ecf3c8770c0528b6ca69b786367815e7c3e905`
- `provider-progress.jsonl`: `7d4de42efff5fb1c379c5b84e7d1bc9bfa41d9161f8c7e147691399ad2060e86`
- `failures.jsonl`: `ae2fd7d5e1f0904fd37a79bd16cb888a370338a96a3f7ea9eb1d9078db01997c`
- `state.json`: `7638d9c4fde82686132ef84375f3d86c4a8c91650365c4a76b0031f4045d14f0`
- Action receipt file: `c2a3fbcd9cd4806f8643e8f3519f17c0fc167fa38dfd6eacf6eca3c1c479ecfb`

The canonical action receipt digest verifies. Both provider processes exited successfully, their
start/completion accounting is present, and the recorded input hashes still equal the four source
files:

- entities: `cdc426624a0995fef29e723a300473c6e779e951d37cebdeecc838495e4562ca`
- native records: `22864613feac51323e9d09ef7a96787a82b3079ff938005ddff430844cae2eb4`
- signals: `4e9fb95b8f010cbf0f8e84c187127405f86f49fdfc9ba9975cda666c4712ffad`
- sources: `284bd76a57fc098230b0bdcfebd2e3ab6227876096d5efd0e5620724f2613e39`

## Next gate

Do not retry this database. The provider-free repair is complete, but the one-run live authorization
has been consumed. A separately authorized fresh run is required to qualify the complete live
Learning outcome and visual checkpoint. It should retain the same one-batch, twelve-call, zero-retry
boundary and stop without a question call.
