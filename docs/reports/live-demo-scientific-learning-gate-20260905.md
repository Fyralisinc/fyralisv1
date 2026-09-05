# Live demo Scientific Learning gate — 2026-09-05

## Outcome

The single authorized live gate failed at the first Learning hypothesis response. It was not
retried. The demo server was stopped, the isolated database and complete receipts were retained,
and the original source corpus remained byte-identical.

- Runtime commit: `a7371963ecf9e29312ad014ca0d595fba2600f95`
- Execution: `live-aece9c74eace45e4b5992316a886dac7`
- Database: `fyralis_demo_live_b45501c0c73b` (retained)
- Authorized session cap: 12 physical calls
- Consumed: 3 physical calls: one Assimilation, one Learning discovery, one Learning hypothesis
- Retry count: zero
- Action receipt digest: `643d417498a0388076dde24a9e045a7bb89a061ac705294d92e472bc37356a0d`
- Action wall time: 175.694599 seconds

## Durable state

Assimilation completed one exact 20-signal batch in one call with no Search or repair. The saved
cursor is 21. PostgreSQL contains 20 Evidence rows, one completed Assimilation batch and 25
observed State-entry versions.

Scientific Learning discovery completed in one call and queued three hypotheses from that observed
State frontier. The first seed then failed terminally during provider response validation; the
other two remain queued. No Search occurred, and no synthesized State or Investigation was written.
Because the combined batch-and-Learning action did not complete, the demo deliberately did not
publish a visual checkpoint even though the Assimilation batch is durable underneath it.

## Exact failure

The first hypothesis response chose `learned_belief`, cited five grounding Object histories and two
falsification histories, and proposed the narrow belief that rollback-owner assignment was not a
universal prerequisite for entering this observed standard review. The proposal text included its
limits and a future disconfirmation condition.

The response also populated `proposal.resolution_test`. The current output contract requires that
field to be null for `learned_belief`; it is non-null only for `investigation`. Pydantic therefore
reported `learned_belief proposal is incomplete`, surfaced as
`CodexCliProtocolError: ... response:value_error`, and no trusted admission ran.

This is a response-shape failure, not a lack-of-evidence judgment, transport failure, timeout,
Search failure, database failure or call-budget failure. The raw response remains unchanged in the
Learning call log.

## Preserved identities

- `authorization.json`: `7e554a5a71b9e7f6d7d72d2f297cbbe1254a0a1584033fec61b654f9aa9bbeea`
- `semantic-model-calls.jsonl`: `9d9837c29866a5217088979e6b3a3b63ec33db76f4c2061e3a3452768d1ace32`
- `learning-model-calls.jsonl`: `f98d0eed325bf32a56ac8a0c8b4408df5a8bda3d501ab9797dbf90fc6b6ba475`
- `failures.jsonl`: `81727323a8c6fa761c396bb097af0e608e8f97955403ecd792882759258316f1`
- `state.json`: `25958e38aa5462a5419f97c1a3b3d2d94a51b96f2799f57bd15abf0b1fadccdf`
- Action receipt: `31e2ba194572e7d3cbb0a2c239a7b24a3eb89fe917ac8cb12b8693d17f4391e6`

The immutable receipt digest verifies, provider start/completion accounting is complete, and all
authorized input hashes still match.

## Next gate

Do not retry this database or spend another live call automatically. The smallest candidate repair
is to remove this redundant output-shape failure without weakening scientific admission—for
example, explicitly prohibit the field in the learned-belief response path or normalize the
irrelevant field before the conditional contract is applied while preserving the raw response.
That repair requires focused provider/contract tests and a fresh, separately authorized live run.
