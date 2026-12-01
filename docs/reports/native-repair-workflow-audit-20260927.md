# Native validator and repair workflow — 2026-09-27

## Result

Implemented local native v136/batch v16. The full Alpen run and heartbeat remain
paused at nine batches/164 published records, 220 State versions and 43 Goal
versions. Frozen v135 and its failed batch-ten status are unchanged. Publication
counts do not qualify identity, State or Goal coverage.

The main remaining defect was the repair architecture. Earlier fixes removed
particular duplicated fields, but the host still rebuilt an expanded full context
for a fresh CLI conversation. Any sufficiently rich batch could overflow again.
The replacement continues the exact conversation and supplies localized rejection
feedback plus genuinely new authoritative context. Valid first-pass proposals
still publish with one invocation; there is one bounded exceptional repair.

## Findings and fixes

| Boundary | Cause | Current behavior |
| --- | --- | --- |
| Native terminal repair | Full initial prompt, expanded current snapshot and rejected proposal were serialized into another fresh conversation. | Resume the exact confirmed session UUID inside the same live MCP scope. Earlier source/tool/proposal history remains available. Send feedback and new delta only. Both native terminal repair branches use this path. |
| Locator feedback | A generic first error failed to identify its source or proposal and hid other malformed locations. | Validate all locations before identity commits; report exact source and field paths together. Reuse source bytes across validation/conversion rather than reading each source twice. |
| Invalid pending proposals | A rejected locator established no identity but became durable pending intent, creating a correction/withdrawal requirement. | Preserve its diagnostic record, allow correction or omission. Valid pending referents still require retention, supported uncertainty or explicit withdrawal. Accepted bindings remain durable. |
| JSON Schema versus host envelope | Nullable quote/occurrence fields can satisfy JSON Schema while both are absent. Pydantic rejects the joint locator. | Return localized identity-envelope issues without echoing the entire input as a parser error. No identity is applied. |
| Implicit occurrence | An unquoted ambiguous helper location could select the first prose occurrence silently. | Require uniqueness or explicit occurrence. Preserve identical target/label equivalence within one Jira link, raw offsets and explicit occurrence compatibility. The wire still requires a quote or occurrence. |
| Context delivery after host validation | Identity application computes a delivery delta before the final proposal's rejection reaches the model. A subsequent cursor update can be empty. | Carry the terminal identity delta into repair once. Do not confuse a computed delta with information the model already received. Preserve any distinct later delta. |
| CLI routing | The process adapter deliberately discarded stdout, including the conversation identifier needed for continuation. | Return only validated, bounded session metadata. Raw model/tool content remains excluded from this return value. Missing or changed session identity fails closed; no fresh-conversation fallback. |

The OL rejection itself remains correct: its selected sentence contains no OL.
The source's neighboring code paths are not permission to invent a different
anchor. The existing Jira equivalence fix remains covered by positive and negative
controls; distinct links, repeated prose, absent quotes and substring collisions
still reject.

## Intended workflow

1. Prepare bounded identity hints and source/context access.
2. One model conversation reads relevant material and proposes identity, State and
   Goals together. Staging tools remain optional.
3. The host checks executable shape, exact references/locations, authorized scope,
   current versions/catalogs and atomic publication invariants. It does not infer
   prose truth, mandatory pursuits, timestamps or owner identity from word matches.
4. A valid proposal publishes directly. A genuine mechanical rejection gets one
   continuation in that same conversation with precise feedback and new context.
5. Revalidate and publish, or stop with preserved failure evidence. Replay remains
   a zero-model-call operation.

Context history does not eliminate provider tokens or latency. The continued
conversation still contains earlier inputs. This change removes request rebuilding
and redundant repair serialization, not all model context processing. No universal
guarantee that future deltas fit the existing envelope is claimed.

## Proof and limits

Private proof bundle:
`/Users/rachinkalakheti/fyralis-company-trial-alpen/qualification-20260926-native-repair-v136/`.

- Production locator conversion against the unchanged captured batch-ten sources
  rejects exactly the malformed S16 OL location with its proposal path. Production
  repair rendering plus the original terminal schema measures **11,908 characters**
  versus the recorded **328,944**, under the unchanged 300,000 limit. No new delta
  is needed in this specific rejection: location preflight precedes identity commit,
  and preceding lookup/Search results were already delivered. This is a captured
  mechanical proof, not a full CLI request byte-for-byte replay or batch-ten
  canonical State/Goal publication.
- Scripted providers with PostgreSQL admission publish and replay State and Goals
  after locator, shape, citation and identity-envelope corrections. The valid
  first-pass case uses one invocation. Controls collect multiple locator issues,
  preserve valid pending referents and permit dropping invalid locations.
- Actual local MCP/provider tests prove newly exposed State survives host-side
  terminal apply into a resumed repair, retaining its prior meaning. Command tests
  preserve schema, model/high reasoning, deadline, MCP credentials and transport
  policy; missing session identity stops before another invocation and a switched
  UUID rejects.
- Isolated live GPT-6 Sol/high transport check remembers a random value from the
  original conversation without repeating it in the second request. Strict output
  schema and exact-session continuation pass. It does not exercise Alpen source
  extraction or prove live Goal coverage.
- The first isolated smoke attempt exposed discarded routing metadata after one
  paid call; the corrected two-call smoke passed. All **three** paid calls remain
  in the proof bundle/accounting, including that failed approach. No frozen Alpen
  database mutation occurred.

Final focused results, scoped static checks, contract verification, usage and
runtime hashes are recorded in `qualification-proof.json`, `final-focused.xml`
and accompanying logs. This is not a whole-repository test result. An earlier
new-context fixture expected a specific review code even though the existing owner
was already issued; its meaningful requirement is delivery and correct revision,
which the corrected fixture proves. It is not counted as a host defect.

## Lifecycle and consumer inventory

- Added native compact repair rendering, confirmed-session routing and continuation,
  localized locator/envelope feedback, regressions and qualification artifacts.
- Modified `codex_cli.py`, `codex_transport.py`, `shared_identity_batch.py`,
  `state_review_session.py`, `goal_wire.py`, prompt version and historical
  preflight reader, relevant tests and current/journey/decision/learning/TODO records.
- Retired native full-snapshot repair serialization in both exceptional branches.
  Deleted the repair-only `goal_wire.compact_repair_context` helper and its obsolete
  test. Full Goal catalogs, history, versions and pagination remain in the existing
  conversation/tool results; they were not removed from authoritative context.
- Preserved ordinary/legacy repair behavior, existing optional draft/amend tools,
  historical readers, migrations, source membership and every frozen run, failed
  diagnostic, receipt and paid-call ledger. The explicit v135 reader remains for
  preserved historical preflights; it is not a second current runtime.
- No schema, migration, public API snapshot, budget, configuration flag, model
  downgrade, semantic subsystem or production deployment was added by this change.
- Native CLI transcripts now use the existing private Codex session store under
  normal local retention. The UUID exists only within this provider/MCP context;
  never use `--last`, resume another batch, or recover a stopped session implicitly.
  No separate session journal, auth copy or private-home workaround was added.
- Consumer scan covers runtime producers/readers, scripts, company accounting,
  evaluation/test adapters, architecture snapshot and current documentation.
  Active native paths no longer consume the deleted Goal compaction helper or
  select v135 as the fresh prompt. Historical prose/artifacts are evidence and
  remain intentionally preserved.

## Remaining qualification

Keep the full worker and heartbeat paused. A future explicit resumption needs a
new frozen compatible continuation and ledger with unchanged source membership,
model/high reasoning and budgets. Batch-ten canonical correction/publication,
source-first checkpoint, downstream retrieval/answer usefulness and the full
26,351-record semantic/membership gate remain open. Component and transport proof
do not demonstrate complete company understanding or absence of every future
validator defect.

CLI continuation capability is also described in the
[official non-interactive documentation](https://learn.chatgpt.com/docs/non-interactive-mode).
