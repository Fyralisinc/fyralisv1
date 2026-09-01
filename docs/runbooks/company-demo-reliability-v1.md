# Company demo reliability v1 runbook

> Status: closed at the accepted 18,000-signal provider-free scale boundary. Bounded Retrieval,
> exact mid-signal replay, the fresh 200-signal rehearsal, v4 preflight, authorized v4 live canary
> and partial-scale v3 pass their separate gates. Preserve all v1-v3 failures and do not resume any
> scale or historical live run. The unprocessed 34,047 records are deliberately outside the closed
> provider-free proof boundary. The later live-scale v1 stopped at cursor 71 on universal repair
> and unsafe State attribution/reconciliation; do not resume it. Current provider-free bytes use
> fused-State prompt v27/protocol v12 and CompanyYear configuration v8. State epistemic observations
> remain in
> the journal, but the hard stop is disabled by explicit user direction. A fresh v24 live canary produced
> semantically safe State in two clean calls, but exposed literal evaluator false positives and the
> still-v6 persisted configuration label. A second clean canary persisted v7 and safely attributed
> all nine effects to named actors, but exposed that the evaluator implemented only the named-source
> half of prompt v24's source-or-actor rule. State-entry prompt v25/protocol v9 later passed a fresh
> provider-free rehearsal and bounded live canary. The separately authorized live-scale v3 crossed
> the prior formation-authority failure but stopped normally at 650 signals on two consecutive
> canonical-Memory selectivity windows. Preserve that database and all 2,423 unused calls as closed;
> do not resume it or claim 18,000-signal live qualification.

This runbook records operation of the open `massive-company-native-v5` partition after the reduced
provider-free rehearsal and bounded live canary gates passed. The user shortened the scale gate
from 52,047 to 18,000 signals. The sealed partition remains out of scope.

## Accepted v4 live canary

Historical passing command only; do not rerun it without changed, provider-free-proven bytes and
fresh authorization for a new frozen cap:

```bash
PYTHONPATH=src:. uv run --no-sync python scripts/run_company_demo_live_canary.py \
  --contract-version v2 \
  --preflight artifacts/evaluation/company-demo-live-canary-v2/provider-free-preflight-v4.json \
  --run-root artifacts/evaluation/company-demo-live-canary-v2/runs-repair-v4 \
  --receipt artifacts/evaluation/company-demo-live-canary-v2/live-canary-receipt-repair-v4.json \
  --authorize-live \
  --model gpt-5.6-sol \
  --reasoning-effort medium \
  --physical-call-limit 8 \
  --timeout-seconds 180
```

Do not continue if the preflight/runtime digest check fails or executable bytes change.

## Preserved provider-free scale command

Historical command only. Do not resume it. The state, run manifest, configuration digest, runtime
digest and database identity prevented a changed execution from silently resuming.

```bash
PYTHONPATH=src:. uv run --no-sync python scripts/run_companyyear_corpus.py \
  --partition open \
  --corpus artifacts/evaluation/phase9-long-horizon-v3 \
  --manifest src/fyralis/evaluation/phase9_long_horizon_manifest_v3.json \
  --run-dir artifacts/evaluation/companyyear-executions/open-demo-reliability-v3 \
  --state artifacts/evaluation/companyyear-executions/open-demo-reliability-v3/state.json \
  --execution-id open-demo-reliability-v3 \
  --batch-size 10 \
  --bootstrap-max-characters 25000 \
  --search-max-results 30 \
  --search-max-characters 24000 \
  --max-records 5000
```

The accepted run stopped at `next_ordinal=18001` after an explicit user direction to shorten the
gate. Four completed invocations preserve receipts at 5,001, 10,001, 15,001 and 18,001; the event
journal also preserves the operator interruption after durable ordinal 16,924 and exact resume.
The final export and database dump are retained. This lane made zero external calls and its
deterministic control emitted `no_change`, leaving source meaning in Evidence. The bounded live
canary, not this scale lane, qualifies semantic write quality. Runner fields `completed=false`,
`status=partial` and `system_quality_claim=false` are correct and must not be rewritten.

## Inspect progress

Read these files without editing the database:

- `run.json` for status, frozen identities and the latest receipt;
- `state.json` for the next ordinal, counters and quality stop;
- `analysis.json` for authoritative counts and diagnostics;
- `events.jsonl` for the append-only operational trace; and
- `receipts/` for immutable invocation results.

The compact accepted-boundary record is `partial-scale-closeout.json`. Its artifact hashes bind the
final saved bundle without modifying any immutable runtime receipt.

## Failed 18,000-signal live attempt

Historical failed command family only; do not resume
`artifacts/evaluation/companyyear-executions/open-demo-live-18k-v1`. It was authorized for
`gpt-5.6-sol` at medium reasoning with a hard cumulative cap of 2,500 calls. The first 70 fully
completed signals used 14 recorded calls. Every completed batch required semantic repair for
unresolved pronouns, and the admitted repairs produced 53 Object-State effects from 69 routine plus
one duplicate signal while producing zero Propositions.

The operator stopped during the next model call. Saved state remains at `next_ordinal=71`; the
database contains append receipts through ordinal 80 because Evidence for the claimed in-flight
batch committed before semantic completion. This is valid replayable state, but it must remain
unreconciled and unresumed. `operator-quality-stop.json` binds the call journal, event journal,
state, mutable failed manifest, tenant export and database dump.

Current bytes count semantic repair independently from topology drift and stop after two consecutive
repaired batches. Prompt v24/protocol v8 also require standalone State text, explicit attribution of
source-limited perspectives and preservation of unresolved independent views. Configuration v7
derives State quality from persisted lineage and stops the first durable batch containing an
unqualified perspective, unresolved multi-status context, copied noise, redundant write or
unexplained active-dimension loss. Routine-role State is allowed and observed rather than rejected.

The retained failure reconstructs exact adjudication totals and would now stop after batch 1 at
`next_ordinal=11`. Before any new live-scale run, require a fresh capped 20-signal canary on clean
committed bytes. Do not reuse the historical call authorization or database.

The first such v24 canary is preserved under
`artifacts/evaluation/companyyear-executions/open-demo-live-state-canary-v24-v1`. It processed 20
signals in two successful calls, required zero repair, Search or Proposition write, and persisted
16 State effects. Its immutable gate stopped after batch 2 because the v1 evaluator required exact
source-name substrings and a narrow list of grammatical/status forms. Provider-free adjudication
confirms all 16 effects were attributed and both differing-status contexts were retained. Current
bytes use bounded token/inflection normalization and correctly declare configuration v7, but those
bytes have not made a provider call. Never resume this canary: a new capped canary must use a new
execution ID, database and run directory.

The second canary is preserved under
`artifacts/evaluation/companyyear-executions/open-demo-live-state-canary-v24-v2`. It stopped after
the first batch and one successful call because all nine summaries named actors rather than source
systems. Exact persisted person bindings prove every contributing actor was present, including the
two-actor Datadog effect. Current evaluation bytes accept either all source types or all actor names
and still fail a partial multi-actor attribution. Preserve the raw stop and never resume this
database. The seven unused calls are not authorization for another execution.

Current configuration v8 serializes `state_epistemic_violations_hard=null`. State counts and
violation samples remain diagnostic only and must not stop ingestion. Historical configurations
that explicitly contain `0` retain their original replay meaning and receipts must not be rewritten.
All non-State stops remain active. Re-enabling the State semantic stop requires explicit user
authorization and a stable evaluator proof under TODO-20260821-041.

## State-entry live canary v1

The post-migration-009 canary is preserved under
`artifacts/evaluation/company-demo-live-canary-v2/runs-state-entry-v1/live-20260823T015035Z`.
It ran from clean commit `0c63188` and runtime digest
`d6ce312a134160bea7276931d8fe0ae2b18c3692f939288c17ea3812da29bff0` in a fresh database.
The frozen v2 corpus contains 40 signals, not 20: four exact ten-signal assimilation batches plus
two public questions used six successful calls of the eight-call cap. The two unused calls are
closed and authorize nothing.

The raw evaluator failed all four target lifecycle stages because the canary timeline reader
converted the nullable legacy `summary` field on State contract v2 into the text `None`. The
database itself is sound: it contains 40 Evidence rows, four completed batches, 27 Object effects
and 58 entry versions. Product 01D98D has four State versions and 15 evidence-bound operations: six
adds, four revisions and five closures. They represent suspected network saturation, unknown cause,
confirmed expired credential and final closure. Only `Product 01D98D is operational, with no
availability-incident remediation pending.` remains active. The two answers are cited, public and
read-only; no episode-only Product Proposition exists.

Current reader bytes project active entry statements for v2 effects while preserving legacy v1
summaries. Evaluator v3 accepts the bounded qualified negation and treats stable entry revisions as
the required correction; old `historical_state_inputs` remains diagnostic because the live plan
requires correction or historical reactivation. The zero-provider adjudication at
`artifacts/evaluation/company-demo-live-canary-v2/state-entry-adjudication-v1.json` passes with
receipt digest `c515dd3e2d44f0f9353025255272164eff678b74099cf650ffe8c858a99c5502`.
Preserve the raw failed receipt, retained database `fyralis_demo_live_7fc36285cc2f`, dump, export and
journals. Never resume this database. Any later live run requires a new clean-byte preflight and
fresh authorization because evaluator/reader bytes changed after the live call.

## Live 18,000-signal v3 quality stop

Do not resume `artifacts/evaluation/companyyear-executions/open-demo-live-18k-v3`. It ran from clean
commit `b9fb851`, runtime digest
`3434aaf7889c797d6d7d81c91ea0769bc118624c7c190b822ed9bd146fad8ac9` and configuration digest
`cc4cf4d1c71268f684a6e48a0c34fd1f3e43a3781ddfe90143fe82d7ba531d61` in fresh database
`fyralis_companyyear_ee1b052ebf6e`. The preceding current-byte rehearsal and scale preflight made
zero provider calls and passed.

The run stopped normally at `next_ordinal=651`: 650 append receipts, 641 unique Evidence rows, nine
duplicates, 65 exact assimilation batches, 504 Object-State effects, 715 State entry versions and
34 current Propositions. All 77 physical calls succeeded, every assimilation batch completed with
zero repair, all four reconciliations succeeded and all three checkpoint questions returned cited
answers. The State-entry formation-authority defect from v2 did not recur. The 2,423 unused calls
are closed and authorize nothing.

The stop is a real canonical-Memory selectivity failure. Windows 591-640 and 601-650 retained
22/47 (46.8%) and 29/48 (60.4%) routine Evidence items as Proposition basis, above the 40% hard
threshold, and every Proposition in those windows had one basis Evidence. The database has 34
current Propositions and 34 basis links; four arose from the long document and 30 restate generic
single-record source templates. Meanwhile all three checkpoint questions passed from Evidence but
none of the three expected current facts was captured as canonical Memory. Do not weaken the quality
threshold or treat correct answers as proof of correct Memory selection.

The complete immutable closeout is `operator-quality-stop.json`, receipt digest
`bae8992e0b04566a8085a2c56f51ae9a448d594470b5725d70facd8b5a91d70f`. Preserve its run manifest,
runtime receipt, state, events, call ledger, export, database dump and retained database. Before any
new live-scale attempt, repair and prove canonical-Memory selectivity provider-free, rerun a capped
canary on clean committed bytes and obtain fresh authorization.

## Failed live 18,000-signal v2 attempt

Do not resume `artifacts/evaluation/companyyear-executions/open-demo-live-18k-v2`. Configuration v8
correctly kept State semantic observations advisory. The fresh execution processed 100 signals in
ten durable batches with 14 successful calls before the separate consecutive-repair gate stopped at
`next_ordinal=101`. Database accounting is intact: 100 append receipts, 99 unique Evidence rows,
one duplicate, 81 State effects and zero Propositions, Investigations, Searches or workflow
failures.

The three repaired batches all failed initial trusted admission on
`person_identity_not_authorized`; batches 81-90 and 91-100 were consecutive. As prior State grew,
the model followed prompt v24 by carrying earlier attributed perspectives and canonical people into
replacement State. Those older people were visible in prior State but were not authorized by the
new batch's formation Evidence. Repair removed the Person names and retained source-level wording.
This is a formation-authorization contradiction, not the disabled semantic evaluator. Preserve the
raw stop, database, export and call journal. The unused 2,486 calls authorize nothing.

## Fused Object-State provider-free qualification

Commit `b61c5c2` replaces actor/source-shaped State with one fused active entry per stable
Object-local dimension and introduces explicit revision support modes. Migration 013 is additive;
legacy dimensionless entries remain readable and close-only.

The clean 200-signal rehearsal receipt is
`artifacts/evaluation/company-demo-reliability-v1/provider-free-belief-dimensions-v1.json`, with
receipt digest `5c4ee938bf957d3bb7c513b322d54d5052ece9b7d3765e724d96135231114840`.
It processed 20 exact batches with zero provider calls, matched uninterrupted control, recovered the
integrated fault, kept questions read-only and replayed exactly. The separate database adjudication
records six dimensioned versions, one active fused entry, zero dimensionless versions and zero
active normalized-dimension collisions. Retained database: `fyralis_demo_4f0f035c32be`.

This is deterministic provider-free proof, not live-model quality. Do not resume any historical live
database. A future live run starts fresh from clean committed bytes at a 200-signal cap; larger scale
requires that compact quality gate to pass first.

## Ask a saved question

Provider-free is the default:

```bash
PYTHONPATH=src:. uv run --no-sync python scripts/query_companyyear_state.py \
  --run-dir artifacts/evaluation/companyyear-executions/open-demo-reliability-v3 \
  --question 'What is the current status?'
```

A live question is a separate, explicitly authorized action:

```bash
PYTHONPATH=src:. uv run --no-sync python scripts/query_companyyear_state.py \
  --run-dir artifacts/evaluation/companyyear-executions/open-demo-reliability-v3 \
  --question 'What is the current status?' \
  --authorize-live \
  --model gpt-5.6-sol \
  --reasoning-effort medium \
  --physical-call-limit 8 \
  --timeout-seconds 180
```

Each question writes an immutable receipt and compares canonical table counts before and after.
Live calls also write a separate per-call journal. A question failure does not resume ingestion.

## Stop conditions

Stop and preserve the bundle if the runner reports a configuration/runtime/database mismatch, a
quality stop, a failed receipt, non-monotonic state, a question that changes canonical counts, or
any restricted citation. Configuration v6 now stops mechanically after two consecutive repaired
batches. Also stop if live output systematically turns routine Evidence into Object State; that
surface remains outside the current mechanical selectivity gate. Never repair a retained run by
manually editing database rows.
