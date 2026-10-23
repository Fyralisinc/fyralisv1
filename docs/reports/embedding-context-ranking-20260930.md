# Embedding relevance and pathway agreement

Date: 2026-09-30. Branch: `codex/embedding-context-ranking-20260930`.
Base runtime: `11519f724418213cf2b4e6eed5e848edb5c16fba`.

## Implemented behavior

Current State detail selection uses cosine similarity for each incoming source or
inquiry, replacing question/answer word overlap. Only a source's own positive,
bounded semantic hits contribute to its ranking. Object, relationship and correction
paths remain. Entries reached through more distinct pathways rank first; within a
pathway, stronger similarity ranks higher. Repeated program variants count once.
Exact requirements, correction protection, deduplication and per-source packing
remain intact.

Explicit Object seeds not already attributed to a source have their own structural
need. A pronoun-only source can therefore receive State requested through an Object
lookup, without pretending every Object belongs to every source. Known identity-only
text is removed before semantic ranking; punctuation alone creates no embedding.

Existing State discovery now also uses semantic plus structural agreement, without
its lexical vote. Zero/negative cosine abstains. The old global semantic hit list no
longer grants the same relevance vote to every source in a batch.

Evidence candidate fusion advances to v6: pathway agreement precedes content-only
rank, while exact references remain first. Explicit v5 ordering remains available
for frozen snapshots. Separate historical-window selection and lexical Evidence
candidate generation keep their existing contracts.

## Existing module and activation

The existing `OpenAIEmbeddingTransport` uses `text-embedding-3-small`, 512 dimensions.
It had previous live tests and an ignored credential setup. No new provider was added.
The shared vector helper batches/deduplicates misses and caches authorized State
and query vectors in the existing tenant/model/text-hash table. Cache hits avoid new
embedding requests; vectors do not confer authorization.

Callers enable it through `compose_runtime(..., state_embedding_transport=...)`.
The composed retrieval fingerprint includes the model/ranking version, and shared
batches preserve that fingerprint. Unconfigured composition explicitly identifies
structural-only ranking; configured provider failure rejects without lexical fallback.

The frozen V31 worker never injected this transport and remains unchanged and paused.
These code changes do not activate embeddings in that worker. A new continuation
must configure the transport and qualify source-size limits, relevance and complete
batch latency. No company data was embedded during this work.

## Proof

- 144 focused tests passed: Retrieval, access/snapshot controls, State discovery,
  current State routing, actual preparation/cache reuse and both pronoun-only shared
  Object lookup controls. Receipt: [focused tests](../../artifacts/context-ranking-20260930/focused-tests.txt).
- 55 additional shared-batch publication/recovery and joint identity tests passed
  (199 tests in total). Receipt: [shared-batch tests](../../artifacts/context-ranking-20260930/shared-batch-tests.txt).
- Ruff, strict mypy on ten changed source files, architecture and public contract
  snapshot checks passed. The public snapshot changes only fusion defaults v5→v6.
- One real embedding request, six synthetic texts, **1.548 seconds**, zero semantic
  model calls. Two predefined paraphrase controls passed:

| Query | Relevant similarity | Word-sharing distractor similarity |
| --- | ---: | ---: |
| Security signed off, so we can ship | 0.449 | 0.208 |
| Customer leaves unless service is restored | 0.375 | 0.319 |

[Embedding receipt](../../artifacts/context-ranking-20260930/embedding-smoke.json).
The existing adapter does not expose usage; token count and cost are unavailable,
not zero. Two synthetic cases are not a production semantic-quality evaluation or
an Alpen speedup measurement.

## Failures found during implementation

The original controlled discovery fixture gave its paraphrased query zero cosine;
the old implementation nevertheless assigned that hit a semantic vote. Corrected
the fixture's intended meaning and made nonpositive similarities abstain.

Two existing shared tests then failed: an explicit Object lookup on “our milestone”
lost State when word matching disappeared. Added the independent structural need
and reran the unchanged before-identity delivery assertions. This was fixed in the
runtime, not by weakening the test or enabling an unrelated provider in the fixture.

A test that deliberately selects one State entry now supplies controlled semantic
vectors rather than relying on an unavailable provider's incidental word overlap.

## Lifecycle and limits

Removed: State lexical voting, pooled semantic-hit attribution, unused router
metadata argument and content-first precedence for new Evidence fusion.

Preserved: identity aliases and citations, exact/hard constraints, temporal and
structural candidates, lexical Evidence retrieval, historical-window contracts,
all failed/live bundles, databases and receipts. No prompt, publication logic,
migration, table/index, background worker or new configuration switch.

Retained compatibility: explicit v5 fusion only. Retrieval maintenance owns removal
once no activated or resumable snapshot requires it; historical evidence remains.
Current, journey, decisions, learnings and todo records document the change and gate.
