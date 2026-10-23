# Preserve prepared identity context across Goal lookup

## Core and lifecycle

V42 spent 12.093s rebuilding context because three Goal reads changed the preparation
signature. Reuse the prepared identity/State view for Goal pages only after checking the
unchanged input signature and canonical row-version stamp inside a short repeatable-read
publication scope. Reapply the tentative identity plan there and require identical result
and snapshot; roll back all tentative effects. Merge fresh Goal pages into a copied execution
state and carry that preparation forward. Persist receipts before updating the session cache.
Final publication keeps its existing identity, input, snapshot, access and row-version checks.

Add one prepared Goal-read core, with the ordinary lookup API delegating to it. Modify batch
session wiring and regression tests; supersede discarding the resolved preparation after every
Goal page. Preserve full preparation on misses, ordinary/staged providers, recovery without
an in-memory cache, and all frozen receipts/databases. No schema, migration, provider contract,
configuration, model, background worker or compatibility flag changes. No deferred cleanup.
Use explicit timing phases for reused Goal preparation versus fallback preparation.

## Gates

Prove repeated/batched Goal reads and final publication avoid additional broad preparation;
prove tentative identities never persist, receipt persistence precedes cache advancement,
invalid queries leave cache unchanged, canonical changes and recovery refresh, and revocation
still rejects. Compare ordinary/prepared page results. Run focused integration and static gates
before one fresh isolated batch126 from the same V35 checkpoint, gpt-6-sol/high, one invocation,
stop before repair, no batch127. Keep V42 baseline immutable. No answer-quality review or broad
continuation. Report final refresh separately from provider/tool/whole-batch time.

## Closeout

136 focused tests and static gates passed. Runtime c703d50d frozen in V43. One live batch126
stopped before the changed path on an unissued document Evidence handle: no repair, no publication,
no final-refresh timing. See ../reports/goal-preparation-continuity-20261001.md. No broad continuation.
