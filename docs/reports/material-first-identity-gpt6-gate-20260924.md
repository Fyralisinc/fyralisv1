# Material-first identity: matched `gpt-6-sol` gate

2026-09-24 local time. **Decision: reject the optional material-intent ledger for
promotion.** Its isolated implementation and tests are preserved in the
[qualification bundle](/Users/rachinkalakheti/fyralis-company-trial-alpen/qualification-20260924-material-first/manifest-gpt6.json),
but its active-checkout wiring was removed after the gate. The native v6 exact
context path remains the active local path. The operator-paused Alpen v114 run
and every historical database, preflight and receipt were left untouched.

## Frozen comparison and proof boundary

Both arms started from independent clones of
`fyralis_alpen_fallback_preflight_20260924_01`, ran the same first 19 and next
22 Evidence records in order, used `gpt-6-sol` at medium reasoning, and used
the same source scope, 1,200-second per-call timeout and existing physical-call
ceiling. The new preflight SHA-256 is
`3f42f9d5c1cf3bba0ccc0b60049cc0101910a4bc9c27f450103648b21a25024a`.
The first two batch memberships are byte-identical to the historical v127
preflight; its `gpt-5.6-sol` model contract is not a matched control for this
gate. The control runtime digest is
`0555b9d6974ffc6275f21864b57b3f16c83b5ee8452a03b8dc4579206a11bd7a`;
the candidate runtime digest is
`a8a4012a4be4c60cf727d67a7d2e6233824bdf057514d7d15c4180645d927a1e`.
The manifest defines the digest method. The two completed databases are
`fyralis_identity_material_control_20260924_02` and
`fyralis_identity_material_candidate_20260924_02`.

An earlier `gpt-5.6-sol` control attempt failed at provider capacity. Its
database and `control/two-control.failure.json` remain in the bundle. Its time
and cost are historical failed work, not included in the fresh `gpt-6-sol`
pair below.

The candidate's bounded core was a source-backed working ledger inside the
existing native shared conversation. `prepare_material` retained exact-quote
State/Goal intents in batch recovery, looked up only their named owners, and
required declared intents to be represented in final cited State/Goals or
explicitly withdrawn. Existing identity, access, cutoff, State/Goal admission,
Search and replay authority stayed in place. Provider-free tests showed quote
rejection, source-specific lookup, new-Object creation, interruption/replay,
wrong-document-owner rejection for a **declared** Turnkey intent, and Goal
coverage mechanics. Those checks could not establish that the model declared
all important intents.

## Measured results

| Measure | Native v6 control | Material-first candidate |
| --- | ---: | ---: |
| Published routes / terminal batches | 41 / 2 | 41 / 2 |
| State effects, batch 1 + batch 2 | 11 + 14 = 25 | 8 + 10 = 18 |
| Goal versions | 1 | 0 |
| Turnkey / Morpho Midnight new Objects | Both | Neither |
| Accepted binding IDs, batch 1 + batch 2 | 10 + 5; one unresolved mention in batch 2 | 8 + 11; no unresolved mention |
| Physical CLI calls / completed MCP tool rounds | 2 / 20 | 2 / 20 |
| Batch wall seconds, batch 1 + batch 2 | 271.3 + 197.2 = 468.5 | 187.7 + 242.9 = 430.6 |
| CLI seconds, calls 1 + 2 | 261.8 + 185.9 = 447.6 | 178.7 + 234.4 = 413.1 |
| Reported input / cached input tokens | 1,680,428 / 1,523,968 | 1,508,611 / 1,370,368 |
| Reported output / reasoning output tokens | 14,606 / 4,545 | 12,657 / 3,339 |

The candidate's whole-batch wall was 8.1% lower. This is not a semantic win,
not a 2x gain, and not even the plan's 10% speed-claim threshold. Both arms
used 20 completed MCP rounds. In batch one, control's first identity apply at
56.1 seconds rejected an incomplete-novelty creation; its accepted apply was
at 82.1 seconds and its first State stage at 145.2 seconds. Candidate prepared
material at 23.0 seconds, accepted identity at 62.1 seconds, and first staged
State at 136.2 seconds. Batch two control accepted identity at 96.2 seconds
and first staged at 176.3; candidate accepted at 98.2 and staged at 171.3.
Candidate batch two also made one failed `prepare_material` call at 27.1 seconds:
its quote was not exact source text. The MCP server surfaced an unexpected-tool
error; the model retried successfully. That failed round is included in the
candidate's 242.9 seconds and token totals.

## Source-grounded semantic adjudication

The runtime identity cards reorder the frozen preflight list. Their S1–S4
refer to four sections of the July 2026 Turnkey meeting, including Evidence
`ev_05bd8f73a3c4f0d301985e900f26b476` (Morpho Midnight recipe discussion)
and `ev_e565ff2cb32f615e99f6aa175aef9f7d` (the planned native Earn product
with an explicit non-promise). S8 is
`ev_8d1fa8939aa382568d44558717830e7f`, the bitcoin-fullnode restart.
The saved control and historical v133 rendered requests confirm these labels;
the preflight membership order alone does not define them.

| Material case | Control readback | Candidate readback |
| --- | --- | --- |
| New Turnkey and Morpho Midnight | Created both Objects. Turnkey has cited State for its developer API, tentative recipe, chain-support constraints, and native Earn plan. | Created neither. Four meeting-section intents were all State under Alpen Labs; the ledger recorded no Turnkey or Morpho owner and no Goal intent. No later binding or State repaired the omission. |
| Morpho Midnight recipe pursuit | Turnkey State preserves Michael Lewellen's probable interest and discussion-stage conditions. One inferred Goal, owned by David Seroy, explores a Turnkey-supported borrowing integration/cookbook. | Alpen-owned State mentions David's possible cookbook; no continuing Goal or Turnkey/Morpho Object. |
| Turnkey native Earn pursuit | Turnkey State preserves planned product, selected EVM chains, possible later Alpen inclusion and the explicit lack of a promise. No Goal version for Turnkey's continuing Earn pursuit. | Omitted this product plan as durable State/Goal. |
| S8 operational owner | Restart was recorded under the Slack actor, with source support. Whether the node should instead own this State remains a semantic review question. | Restart was recorded under `bitcoin-fullnode`; this is a more direct operational subject, but cannot offset the missing meeting identity and Goals. |
| Second-batch material | Retrospective, EVM implementation note, external credit-market article, garbling tooling and Jira liveness/DoS concern all have attributed State. The article was not turned into an Alpen commitment. | These categories also have attributed State, with some different selection and ownership. The Turnkey meeting's later sections still produced no Turnkey identity or Goal continuity. |
| Explicit ambiguity | A batch-two `Prajwol` mention was unresolved in the control identity result. | `Prajwol` remained explicitly identity-unresolved in State even though the accepted identity result had no unresolved binding. |

The control itself does **not** pass the full product gate: it retained the
Turnkey Earn plan as State but did not admit its continuing Goal, and the
operational-owner question remains. The candidate is materially worse on the
central new-Object and Goal cases. State-effect and binding counts conceal
this difference. We did not run downstream Retrieval/correction or wider
captured cases, because the first two-batch semantic gate failed.

## Why the candidate failed and what remains

The host could protect **declared** intents, but the model's first material
agenda contained 14 State intents and zero Goal intents. It chose Alpen Labs
as owner for all four Turnkey meeting sections. A later exact-quote/review
repair changed a declared item, not the missing Turnkey/Morpho/Earn agenda.
The model and trusted admission then produced structurally valid, cited State
while the important absent intents were invisible to the guard. This is the
same self-report completeness problem in a new place. The source text and
control's new Objects show the failure was neither a missing exact candidate
nor an inability of the trusted identity service to create a new Object.

The next smallest meaningful core must expose **source material omitted from
the agenda**, especially continuing Goals and enduring external subjects,
using a review that does not merely trust the same optional list. It must still
leave semantic ownership to a model and exact spans, authorization and
persistence to the host. A separate independent review may cost another model
call; its value and cost need a frozen proof before implementing a new schema,
background resolver or production path. Do not promote the experimental ledger
or resume Alpen v114 from these results.

Lifecycle closeout: the candidate provider, MCP, working-ledger and runner
wiring was restored from the control snapshot in the active checkout. Its three
new focused test files were moved into the preserved candidate bundle and
removed from the active tree. No runtime path, schema, migration, configuration,
feature flag or dual write was retained. The active native v6 and separate
rebased contract, historical migrations, failed attempts, all receipts and
paused production remain. The frozen candidate runtime and databases are
retained for review, not execution promotion.

Verification: the candidate-focused PostgreSQL/provider tests, native shared
batch tests, Ruff check and formatting passed before snapshot. A broader test
selection had four `test_shared_state_readiness` failures asserting an empty
preidentity State catalog; one case failed identically against the frozen v6
control runtime, so these failures are not evidence of a candidate regression.
The active-runtime restore was checked byte-for-byte against the control
snapshot. The paired live receipts are the semantic evidence; the focused tests
only establish host mechanics.
