# State and question embedding setup

Date: 2026-09-06
Authority: the user approved State/current-history embeddings and embedding each QA/Search question,
with no bulk raw-Evidence or legacy-Proposition embedding.

## Executable core and lifecycle

One shared State discovery operation combines explicit participants, lexical matching and OpenAI
512-dimensional similarity. Embed individual immutable State statements with owner context, reuse
unchanged text vectors, and embed each distinct question independently. Historical hits recover
their source Evidence and supply Learning's existing trajectory loader; they never masquerade as
current State. Assimilation uses incoming text as a transient query, not a persisted Evidence vector.

Add one derived-cache migration, a State discovery module, integration tests and a bounded live
qualification. Cache entry vectors and freeze discovery results by full request/snapshot identity
for replay. No permanent searchable question-memory index is added. Exact scoring over all visible
State candidates is the initial core; physical large-scale performance is explicitly unqualified.
Do not add ANN generations, a background scheduler or a second semantic store before measuring need.

Modify the existing State-store search contract, runtime initial/Search enrichment, Scientific
Learning Search and application/CompanyYear injection. Preserve canonical State/Evidence, write
authority, lexical source search, existing migrations, failed receipts and frozen Rook artifacts.
Supersede the old provider setup's recommendation to project Evidence/Propositions; retain that
optional backend for its existing explicit callers/tests, never wire it into this State setup.
Retire the misleading `search_current` name when replacing its consumers; no compatibility alias.
Update snapshots and migration consumers as required. Add no prompt-authored ontology or duplicate
person/project summaries. Credentials remain only in ignored `.env.openai`.

## Gates

1. Provider-free tests prove independent query vectors, vector reuse, cross-owner discovery,
   historical/closed lineage recall, access and snapshot filtering before ranking, replay without
   provider calls, currentness distinction, and no raw Evidence sent as indexed material.
2. Wire all three callers and prove actual post-Search State/Evidence exposure, with one question
   embedding per independent need and unchanged correction authority.
3. One bounded synthetic live embedding check against a disposable database; at most ten physical
   embedding calls, no automatic retries, no semantic LLM call or company-corpus ingestion.
   Preserve a redacted receipt, then remove only its disposable database.

Failures stop live work; no repeated live tuning. Current/historical question coverage is still
limited by the bounded result budget and State admission completeness. Source search remains the
recovery route for information absent from State.

## Implementation closeout — 2026-09-07

The shared discovery core is wired into initial and iterative QA, assimilation, and Scientific
Learning. Migration retrieval/003 adds two derived caches. Existing canonical stores, raw lexical
Evidence retrieval, write authority, historical migrations and frozen fixtures remain intact.
All active `search_current` consumers now use `search`; no compatibility alias remains. Automatic
single-Object hard filtering during QA Search is replaced by soft Object anchors. Explicit source
filters remain supported. Composition and CompanyYear accept an opt-in State embedding transport;
no application database or company corpus was activated by this work.

Provider-free integration covers access/snapshot filtering before embedding, independent questions,
current and closed-history recall, actual QA/assimilation/Learning paths, reuse and replay. Initial
checks exposed strict JSON tuple decoding and optional formation-context serialization issues;
cache reads use JSON validation and writes preserve unset fields to retain historical digests.

The one bounded live check failed an assertion after two API calls (four texts, 444 characters).
Receipt: `artifacts/state-embedding-setup/20260907T041132903669Z.json`. The disposable database was
removed and no retries occurred. The receipt does not identify the exact assertion or retain ranked
candidates, so it cannot establish the complete failure cause. Inspection identified an independent
ranking defect: equal lexical scores received different rank votes by ID. Equal scores now receive
equal votes, with a deterministic regression test. This correction is not live-qualified.

Remaining gates: fresh explicitly authorized live qualification, real demo ingestion and answer
quality, and physical scale measurement. No ANN, background scheduler, raw Evidence vector
projection, or permanent searchable question index has been added. Existing optional legacy
embedding backends and all failed receipts are deliberately preserved.

Verification notes: targeted Ruff and mypy (six runtime source files) pass. The architecture checker
still reports the two previously existing private-import violations in `state_entry_routing.py`
and `scientific_learning_world_model.py`; neither is introduced by this setup. Secret-file checks
confirm `.env.openai` remains ignored and mode 0600 without reading its contents. Future live
receipts now record the active assertion stage and synthetic selected IDs to improve diagnosis;
the failed receipt is unchanged.

Final regression result: all 182 tests passed across State discovery/store/routing, QA runtime,
Scientific Learning, composition, answering, migrations, contract snapshot and OpenAI adapter.
Seven of these are the new State-discovery integration and ranking regression tests. No additional
live requests were made after the failed bounded check.

## Authorized retrieval-only recheck — 2026-09-07

One fresh live run passed after the ranking correction. Exact original and closure Evidence IDs
are now asserted by the check, alongside paraphrase, independent question, history and zero-call
replay. Four embedding calls, six texts, 548 characters; three State vectors and zero Evidence
vectors. No retries. Disposable database removed. Receipt: `artifacts/state-embedding-setup/20260907T042213550849Z.json`.
This qualifies only the three-State synthetic retrieval check. No assimilation or assimilation
tests ran; no semantic model, company corpus, end-to-end answer or physical scale was tested.
The earlier failure receipt remains unchanged. No runtime changes were made during this recheck.
