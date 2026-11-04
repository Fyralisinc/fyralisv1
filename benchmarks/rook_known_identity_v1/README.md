# Rook with supplied identities

This lane tests downstream company understanding against the selected main runtime, without automatic
Object discovery or text/alias resolution. It is separate from the paused identity experiment.

238 unchanged source records, July 1–August 31, 2026; 25 employee authors; 66 original questions.
The supplied catalog contains 52 identities: 27 people, three organizations, seven workstreams and
15 native Notion pages. Workstreams are deliberately represented as projects for this controlled lane.
This is an experimental identity assumption, not discovered ontology or a quality result.

`identities.json` contains identity-only metadata and introduction cutoffs. `bindings.json` freezes
916 exact source spans with explicit Object keys. At execution, no regex, alias lookup or identity
LLM decides these bindings. The authoring script mechanically located declared names; this is not an
independently graded, exhaustive coreference gold set. Thirty-two records have no explicit catalog
mention; their full content, channel/parent context and native author remain available. Incidental
nouns and unclear references such as S070's “Alex's branch” are not assigned invented identities.
Do not score omitted pronoun binding as a downstream failure or call this identity completeness proof.

Runtime content is only the four files in the original source allowlist. Never ingest the sourcebook,
company story, expected answers, reference-evidence lists or this README. Plain question text and
cutoffs are in `questions.json`; evaluator expectations remain in the original evaluator directory.
`schedule.json` lists exactly the available records at each historical checkpoint. It does not
supply evidence suggestions to retrieval. Original identity questions can serve as identity controls,
but cannot count as evidence that automatic resolution works.

## Preparation command

From this worktree, with the project's Python environment:

```sh
PYTHONPATH=src:. python -m scripts.prepare_rook_demo
PYTHONPATH=src:. pytest -q tests/scripts/test_rook_demo_stage.py
```

Validation is offline. The tests use a disposable database, apply all records through main's real
Evidence/registry implementations with automatic text resolution patched to fail, then replay them.
They do not run assimilation, QA, Learning, embeddings or providers. The test database is cleaned up.

## Execution handoff

1. Validate the frozen source and identity manifests. Record the runtime and input hashes, bounded
   model/embedding budgets and a new isolated database before an explicitly authorized live run.
2. Load sources with `source_rows()`, fixed bindings by record ID and the identity catalog. Maintain
   one simulated availability clock shared by the ledger, registry and runtime.
3. For each available row call `scripts.rook_demo_inputs.append_fixed`. It registers only identities
   already introduced, maps the native author, appends original Evidence and binds explicit references.
   It creates normal route-outbox entries; it does not dispatch them. Keep worker dispatch after
   completion of that record's fixed bindings, including after interruption/retry.
4. Drive the ordinary assimilation worker, reconciliation, State embeddings, Retrieval/Search,
   answering and automatic Learning. Do not use the existing company runner's alias-binding loop.
   `scripts/run_rook_demo.py` now provides this orchestration over the existing runtime.
   Driver controls pass; live semantic execution remains unqualified.
5. Use 20-member assimilation batches where available. At historical QA cutoffs, never consume
   future records or pad data to fill a batch. Record any checkpoint/tail drain as a smaller batch;
   separate full-batch performance from those drains. Keep access groups distinct.
6. Ask the plain questions under their declared principal and cutoff. Retrieve evidence normally;
   do not inject evaluator references. Inspect saved State before answers: a correct searched answer
   can hide missing durable knowledge. Score ownership/evolution, dependencies, revisions, uncertainty,
   higher-order patterns and restricted-source separation independently.
7. Preserve original outputs, request/response logs, failures, checkpoints and replay results. Replaying
   an append command returns its original route receipt; do not interpret it as a new route event.
   The existing outbox provides dispatch identity. No historical Rook database is reused.

Source timestamps and availability are different. A later-uploaded standup cannot inform an earlier
as-known checkpoint even if it describes that earlier day. Final retrospective questions are governed
by their existing evaluator temporal contract. The authored fixture remains development data, not a
statistical estimate of real-company performance.

## Downstream driver (wired 2026-09-08)

`PYTHONPATH=src:. python -m scripts.run_rook_demo` writes an offline preflight with the runtime/input
digest and exact source/question schedule. It creates no live database and calls no provider.

Execution is a separate explicit step:

```sh
PYTHONPATH=src:. python -m scripts.run_rook_demo --authorize-live \
  --preflight "$PREFLIGHT_PATH" --max-calls "$MODEL_CALL_CAP" \
  --max-embedding-calls "$EMBEDDING_CALL_CAP"
```

Set those values to the current preflight and explicitly selected positive budgets. Resume adds
`--resume "$RUN_DIRECTORY"` with the same inputs, runtime and caps. Physical CLI attempts and
embedding attempts, including failures, count toward their separate caps across restarts.
No live call has been made during wiring. Provider-internal transport retries remain opaque.

The driver creates a unique database and preserves it, source-to-Evidence mappings, model input/output
files, embedding receipts, State snapshots before questions, per-operation execution counters,
Learning journal, failure records and a database dump. A failed operation stays at the cursor;
completed operations are skipped. Incomplete batches prevent checkpoint promotion. Historical
checkpoint/tail drains can form smaller batches; receipts retain actual batch sizes separately
from the at-most-20-record ingestion chunks. No identity resolver or existing alias-ingestion loop
is called. Driver tests use controlled backends and no-call real composition, not semantic answers.
