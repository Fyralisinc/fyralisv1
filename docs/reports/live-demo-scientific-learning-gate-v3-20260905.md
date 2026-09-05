# Live demo Scientific Learning gate v3 — 2026-09-05

## Outcome

The single separately authorized fresh gate crossed the previously repaired discovery-routing
boundary and durably opened one Investigation. It then failed while persisting a second valid
Investigation because a 554-character terminal explanation was used as a question whose shared
contract permits 500 characters. The run was not retried. The server was stopped, and the isolated
database, durable partial outcome and complete raw receipts were retained.

- Runtime commit: `bb90b8ca76a9769391f8e9b61504e9b0bf94bb88`
- Provider-free follow-up repair: `f0541c7e3c2331836e04e64b3e1f8add4c71225c`
- Execution: `live-12e0538d40614872bcf8a7a985d57662`
- Database: `fyralis_demo_live_aa0b8cdeda63` (retained)
- Model: `gpt-5.6-sol`, medium reasoning
- Authorized session cap: 12 physical calls
- Consumed: 6 successful physical calls: one Assimilation, one discovery and four hypothesis calls
- Retry count: zero
- Question calls: zero
- Action wall time: 191.3 seconds
- Action receipt digest: `efa86cf86fd216dfa8f7a1d1a19788a8a66ad272883012b6fd9612fbcacff711`

This qualifies live routing normalization and one complete Search-to-Investigation path. It does
not qualify the combined demo action or its visual checkpoint.

## Durable result

Assimilation completed one exact 20-signal batch in one provider call with no semantic Search or
repair. PostgreSQL contains 20 Evidence rows, one completed Assimilation batch and 17 observed
State-entry versions. The durable runtime cursor is 21.

Learning discovery completed and persisted three seeds. The first seed used one hypothesis call,
searched observed State histories once, used one final hypothesis call and opened Investigation
`inv_46514a223d09fbb67253f57968c0ce87`. It asks whether entering review without a rollback owner is
associated with longer approval time and a greater chance of remaining unapproved at a common
checkpoint. It explicitly asks for at least two Projects in each ownership group and treats equal
or reversed results as weakening or falsifying the hypothesis.

The second seed also searched once and reached a valid Investigation decision. Persistence failed
before that Investigation was written. The third seed remains queued. The database therefore has
three seeds, one completed seed, one testing seed, one queued seed, one open Investigation and no
synthesized State. The Learning frontier and checkpoint completed through State sequence 17.

Because the combined batch-and-Learning action failed, the API's completed-signal projection stayed
at zero and no visual checkpoint was published even though Assimilation and the first Investigation
are durable underneath it.

## Exact failure

The second seed's issued hypothesis is a clear 217-character question about whether active-review
admission is materially less frequent without a rollback owner. After Search, the model returned a
554-character proposal that restated the question, summarized the observed cohort limitations and
stated how future evidence should change the expectation. It also returned a separate 358-character
resolution test.

Scientific Learning incorrectly passed the 554-character explanatory proposal into
`InvestigationOpenEffect.question`. Pydantic correctly enforced the shared question contract and
raised:

`String should have at most 500 characters`

This is a field-mapping failure after a scientifically conservative result, not a provider failure,
timeout, Search failure, database failure, call-budget failure or unsupported write attempt.

## Follow-up repair

Commit `f0541c7e` maps the already-issued seed hypothesis to the durable Investigation question. The
terminal reason remains materiality, `resolution_test` remains the resolution need, and the complete
proposal remains in the immutable model-call receipt. This matches the semantic roles already
present in the existing contracts.

The repair adds no truncation, prompt change, response schema, migration, store, retry, judge or
compatibility path. It changes no source membership, Search behavior, access, grounding,
falsification, independence, provenance, admission or persistence authority.

Provider-free closeout passes 131 focused tests covering Scientific Learning, provider contracts,
CompanyYear lifecycle and demo projection/recording, plus Ruff and strict mypy for the changed
Learning module. A complete repository suite was not repeated because the executable change is a
two-field adapter correction covered by the focused PostgreSQL regression.

## Preserved identities

- `authorization.json`: `dc0e15b00421e03ebefccc4b13639c107bb13a0764e0c946e3e2cd62a17b94d3`
- `semantic-model-calls.jsonl`: `efac5132dc4e5d7df5cf5d38a622009b88664ab9614e3d97c51f551392ac9093`
- `learning-model-calls.jsonl`: `c8ce3bebdd91e0c1aec385394881738fb0d3d70502c0f83d615dfe7640be2359`
- `provider-progress.jsonl`: `4579fd2155e41f04a2727eff63fe9c046a90834fc738c8536510811344071038`
- `failures.jsonl`: `db33323f746b909f548e9805340bf02f6625057e3c924be2859711b6a64ddb1b`
- `state.json`: `4e35b76937f6713706ad0a0e5074b0fc74ae1d05996a0a1bb3521d56c105d0e6`
- Action receipt file: `50484c21558dc88bbe11b60f79d0b70e085cf873f0b677c192178d7100912386`

The canonical action receipt digest verifies. All six provider processes exited successfully, and
the recorded input hashes still equal the four source files:

- entities: `cdc426624a0995fef29e723a300473c6e779e951d37cebdeecc838495e4562ca`
- native records: `22864613feac51323e9d09ef7a96787a82b3079ff938005ddff430844cae2eb4`
- signals: `4e9fb95b8f010cbf0f8e84c187127405f86f49fdfc9ba9975cda666c4712ffad`
- sources: `284bd76a57fc098230b0bdcfebd2e3ab6227876096d5efd0e5620724f2613e39`

## Next gate

Do not retry this database. The provider-free field-mapping repair is complete, but this one-run
authorization has been consumed. A separately authorized fresh run is required to qualify the
complete combined action and visual checkpoint. It should retain the same one-batch, twelve-call,
zero-retry boundary and stop without a question call.
