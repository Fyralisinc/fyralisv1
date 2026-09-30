# Embedding similarity and agreement-first context ranking

## Authorized outcome

Replace State entry word-overlap relevance with embedding similarity. Rank agreement
across distinct retrieval pathways before single-path rank. Keep exact requirements,
access checks, canonical deduplication, per-source fairness and context budgets.
Alpen remains paused; its frozen code, databases and receipts are preserved.

## Lifecycle inventory

| Area | Change and preservation |
| --- | --- |
| State ranking | Replace lexical overlap with per-signal cosine similarity over question/answer text. Preserve Object, relationship, correction and retained-entry rules. Similarity is computed once per candidate/signal set and reused while packing. Explicit Object seeds without a source association receive a separate structural need. |
| Embeddings | Reuse the existing transport and tenant/model/text-keyed vector table; batch and cache signal vectors too. No new provider, index, migration or background projector. An absent transport must not silently invoke lexical similarity. |
| Retrieval fusion | Put distinct-pathway agreement ahead of content-only rank for new snapshots. Preserve exact-first ordering, one vote per pathway, per-need fairness and stable ties. |
| Compatibility | Preserve explicit v5 fusion dispatch for frozen snapshots. Retrieval maintenance owns it; remove runnable v5 dispatch only when no resumable snapshot needs it, preserving historical receipts. |
| Runtime / contracts | Wire similarity through the existing State embedding dependency. Update version markers and schema snapshots where required. Provider selection remains caller-owned. |
| Tests | Controlled vectors prove paraphrase ordering, repeated-path non-inflation, per-signal isolation, cache reuse and failure behavior; DB controls prove authorization and integration. These do not establish live embedding quality. |
| Removed | Word-overlap voting in the changed State selection paths; content-first precedence in new Evidence fusion. |
| Preserved | Exact identity/name lookup, lexical Evidence candidate generation, temporal/structural retrieval, corrections, citations, all publication checks, paused runs and receipts. |

## Activation boundary

The existing adapter is OpenAI text-embedding-3-small at 512 dimensions. The process
has no OPENAI_API_KEY, but the previously used ignored `.env.openai` supplies it.
One six-text synthetic embedding request passed both predefined paraphrase controls;
no company data or semantic-model request was sent.

Provider selection remains caller-owned: use
`compose_runtime(..., state_embedding_transport=OpenAIEmbeddingTransport(...))`.
The composed retrieval fingerprint records the actual vector model and ranking
version; the shared-batch runner preserves that fingerprint even when given a
separate caller configuration. Without a transport, the explicit fingerprint is
`state-ranking-structural-v1`: structural/exact paths remain available, with no
lexical substitute for semantic relevance. Configured provider failure rejects
instead of silently changing the ranking algorithm.

V31's frozen worker did not configure this transport. It and all prior bundles
remain unchanged and paused. A new continuation must inject the transport and
qualify full-batch relevance, input-size limits and latency before any claim that
Alpen benefits from this change. The small synthetic check is not that proof.

## Deliberate scope

Current State-entry selection and existing current/historical State discovery use
semantic similarity. Exact identity aliases, lexical raw-Evidence candidate
retrieval and the separate same-Object historical-window selector retain their
existing contracts. This change does not claim that every textual heuristic in
the repository was replaced. No prompt, identity citation, publication, worker,
persistence schema, migration or raw-Evidence vector index was changed.

The old pooled semantic hit list and State lexical voting have been removed.
The only new compatibility dispatch is Evidence fusion v5 for frozen snapshots;
its owner and removal gate are recorded in todo.md. Historical embedding rows,
discovery receipts and frozen runtime copies remain evidence. New discovery
requests use v4 and do not reinterpret the older result cache.

## Authorized activation preparation — 2026-09-30

The user authorized merging this branch and preparing an isolated embedding-enabled
Alpen continuation, while the side task owns batch 119 citation repair. Local main
fast-forwarded to `99ccc5af`. No live assimilation run is authorized by this step.

The first preparation clone correctly rejected the old batch's pinned retrieval
configuration before any provider request. Preserve that failed probe. A second
clone archives all 18 workflow rows for unpublished retryable batch 119, confirms
there is no semantic run/commit for it, and retires only those cloned workflow rows.
This creates a fresh checkpoint for the changed retrieval fingerprint. The original
V31 database, original workflow receipts, saved proposal and all canonical rows are
preserved. New source membership and route IDs remain exactly the frozen plan.

The context probe uses the real shared-batch seed selection and preparation path,
with a hard stop before provider generation. Run cold and warm preparations, record
input-size ceilings, embedding counts/timing and context digests, then verify
canonical data and pending routes. Copy only verified reusable vector cache rows to
the idle ready clone. No prompt, product code, migration, schema or monitor change.
See `embedding-preparation-20260930-02` under the Alpen trial directory and the
activation report for measurements and the next-run integration boundary.
