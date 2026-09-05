# Longitudinal coherence qualification: 1,000-signal stop

Date: 2026-09-05  
Exact runtime commit: `b9ecf0facd672f9381da07d94176e9e7668bb582`  
Provider calls: `0`  
Result: **failed at the 1,000-signal checkpoint**

## What ran

The current `main` runtime processed the exact 18,000-signal CompanyYear qualification corpus in a
fresh PostgreSQL database. The run was stopped after the second checkpoint made the final gate
irreversibly negative. At interruption the database had consumed 1,030 native records and persisted
1,015 unique Evidence rows.

The earlier compact Learning fixture initially failed because it predated native signal-type
admission. The fixture alone was repaired to declare workflow decisions as
`architecture_decisions.adr.decision` and operational observations as `monitoring.event.text`.
Its exact PostgreSQL integration tests then passed, and the fresh run's companion Learning write and
replay completed with no failed invariants.

## Result

State itself remained compact and temporally coherent:

- 376 immutable State entry versions: 76 adds, 241 revisions and 59 closes;
- 17 active scopes and exactly 17 active entries;
- maximum one active entry per scope;
- zero duplicate revisions, temporal regressions, stale-only writes or ambiguous-only additions;
- zero assimilation or reconciliation failures; and
- both periodic CompanyYear Learning checkpoints returned `no_candidate` with zero provider calls.

The end-to-end system nevertheless failed longitudinal coherence at the 1,000-signal question:

- Current State correctly said Project `0BE61D` needed follow-up.
- Current State correctly pointed to Evidence `ev_305527202140e813b7fcd5bfe8ffbd20`, which contains
  `Operational metric 14`.
- Retrieval instead cited older Evidence `ev_42dfc501db85791a7c49ed31f74eb735`, which has the same
  Project and status but contains `Operational metric 471`.
- Exact replay reproduced the same wrong citation.

The 100-signal checkpoint had cited its exact State basis correctly. The failure therefore appears
only after enough similar history accumulates. The world model retained the correct current belief,
but the answering path did not preserve exact State-to-Evidence basis fidelity under longitudinal
retrieval competition.

## Evaluator drift

The old 18k evaluator also counts every currently required `Attributed report:` statement as
unexpected because its regex predates epistemic qualification. That metric is stale and is not
treated as a semantic failure here. The wrong Evidence citation is independent of that evaluator
issue and is the real stopping condition.

## Preserved evidence

- Run directory:
  `artifacts/evaluation/state-learning-companyyear-18k-v2/runs/provider-free-20260905T200115Z`
- Retained database: `fyralis_state_learning_18k_31d3dede1b8f`
- Corpus digest: `6a43bc222e2f4d7b1f3a3211759f0851e3636d86e81a92bf667e9a1ae12ddf83`
- Partial database dump SHA-256:
  `835abf35cdbd2d20c39f0a75deda678cf5c84b951aba419dcab7f54404867dd6`
- Partial closeout: `partial-closeout.json` in the run directory.
- Partial closeout SHA-256:
  `80dafa35d7dd22d8997acfbbd835a64939d1bf379a93aaab58280f3e31052e31`

## Proof boundary

This run proves coherent State lifecycle mechanics through 1,000 signals and exposes a real
longitudinal basis-retrieval failure. It does not qualify 18,000-signal completion, live-model
quality, deployment or production operation.

## Post-investigation correction and repair

A frozen-snapshot investigation subsequently disproved the original Retrieval diagnosis without
altering this historical run. Retrieval had returned both records and ranked the correct current
State basis above the older lookalike: `ev_305527202140e813b7fcd5bfe8ffbd20` scored
`29,999,999,999`, while `ev_42dfc501db85791a7c49ed31f74eb735` scored `29,999,999,995`.
Both were visible to the provider-free answer control.

The actual defect was the control's fallback word-overlap scorer. It treated the `14` in the older
record's date, `2022-01-14`, as satisfying the requested phrase `Operational metric 14`. The two
records therefore tied on ten distinct query tokens, and the scorer's shorter-text tie-break chose
the 180-character older record over the 210-character correct record. The checkpoint-100 control
had passed because its correct record scored eight matching tokens against six for its runner-up;
the numeric collision appeared only after more lookalikes accumulated.

The provider-free control now treats the narrowly defined `Which visible Evidence contains ...`
question as exact: every quoted clause must appear contiguously after normalization. Among matches,
active State support is preferred; if no record contains every clause, the control abstains. General
question behavior, Retrieval, State, schemas, migrations, prompts and production composition are
unchanged.

A regression reproduces the exact date-versus-metric collision. The repaired path was also executed
against a disposable clone of the retained database using the original Evidence/object/binding
watermarks and original access-scoped question ID. It cited the exact current State basis with metric
14, remained read-only, used one semantic call and zero Searches or repairs, and replayed with the
same citation. The retained database and original failed receipt remain unchanged.

This corrects the earlier proof boundary: the preserved run exposed a provider-free qualification
control defect, not demonstrated longitudinal incoherence in State or Retrieval. The complete
18,000-signal composite qualification still requires a fresh current-byte run.
