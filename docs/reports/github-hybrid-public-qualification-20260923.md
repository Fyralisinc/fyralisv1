# GitHub hybrid public-Repository qualification — 2026-09-23

## Outcome

CX-11 did not pass its representative-scale resource gate. The exact retained
`alpenlabs/alpen` snapshot at commit `3ff81c5b69ee3d791e11c62dc272ed5989b81e6c` remained
inside the local process for more than the frozen 1,800-second ceiling while generating vectors.
The operator terminated it at the ceiling. No generation was published, no quality receipt was
written and the `alpenlabs/gnark` lane was not started. Hybrid retrieval therefore remains disabled
and is not qualified for a company trial by this run.

This was a provider-free local run over the already retained public source tree. It used no
credential, company data, external model call or Think call and made no GitHub request or write.

## Frozen qualification contract

The committed V1 fixture binds both public Repository IDs and exact commits. It contains four
exact-symbol/lexical controls and four natural-language semantic probes per Repository. At 12
returned paths, the required hybrid result is:

- control recall `1.0`;
- semantic recall at least `0.5`; and
- no control or semantic recall regression relative to the lexical/exact-symbol/structural lane.

The qualification harness builds a fresh vector-enabled immutable generation, requires complete
vector coverage, proves an identical replay adds no embedding work, and executes both lanes through
the application snapshot selector and retrieval fusion. It rejects excerpts outside the exact
Repository, commit and generation and writes only content-free result metadata outside Git.

## Observed failure and diagnosis

The failed Alpen attempt used the digest-verified local Jina code model, the existing batch size of
eight and a clean disposable PostgreSQL database. At the ceiling it was still CPU-bound in ONNX
embedding, at approximately 390 percent CPU and 1.56 GB resident memory. Atomic publication left
zero generations and zero chunk embeddings visible. The process was interrupted with exit 130;
there is deliberately no fabricated success or partial quality receipt.

After interruption, a lexical-only rebuild of the same exact tree completed normally and reproduced
the earlier inventory: 885 selected files and 5,555 chunks. A read-only padding analysis over those
canonical embedding inputs found:

| Ordering inside eight-item batches | Useful characters | Padded characters | Padding ratio |
| --- | ---: | ---: | ---: |
| existing input-digest order | 7,329,675 | 9,277,108 | 1.266 |
| deterministic length then digest | 7,329,675 | 7,335,478 | 1.001 |

The comparison is a character-length proxy rather than a model-runtime result, but it identifies a
specific current inefficiency: random-length grouping makes each batch pad all eight inputs to its
longest member. The smallest next boundary is to order missing inputs deterministically by length
before the unchanged bounded batches, prove cache/replay semantics remain stable, and rerun both
frozen public Repository lanes. The frozen probes, recall thresholds, model identity and
1,800-second/4-GB ceilings must not be relaxed to obtain a pass.

## Proof state

- The focused qualification tests pass, including semantic fallback through the real application
  fusion path and exact snapshot provenance enforcement.
- Targeted Ruff and strict mypy pass for the new harness.
- The public quality/resource gate is non-green because Alpen exceeded its time ceiling.
- No conclusion is available yet for recall, rank quality, Go scale, database growth or replay time.
- Production activation, deployed composition, governed model distribution, rebuild/purge and
  customer-corpus qualification remain outside this result.

## CX-12 follow-up: length grouping and batch-size diagnosis

CX-12 tested the sole optimization proposed by CX-11. It deterministically grouped uncached inputs
by UTF-8 length inside the unchanged eight-item batch maximum, passed focused cache/replay tests,
and reran the exact Alpen qualification under an OS-enforced 1,800-second timeout. The process was
still executing local ONNX embedding when the timeout interrupted it. It had published no
generation and produced no quality receipt. Observed RSS near timeout was approximately 1.38 GB.
The candidate change was removed after failing the gate; no unqualified runtime optimization
remains in the Repository.

A same-snapshot local throughput assay then measured the pinned 161-million-parameter Jina code
model over deterministic length-stratified public Alpen chunks. Results within each sample were:

| Sample | Batch | Chunks/second | Peak process RSS |
| ---: | ---: | ---: | ---: |
| 256 | 8 | 2.023 | 0.82 GB |
| 256 | 16 | 1.811 | 1.12 GB |
| 256 | 32 | 1.764 | 1.97 GB |
| 64 | 1 | 2.494 | 0.48 GB |
| 64 | 2 | 2.094 | 0.54 GB |
| 64 | 4 | 1.949 | 0.61 GB |
| 64 | 8 | 2.015 | 0.80 GB |

The best sampled CPU setting, batch one, projects about 2,227 seconds for 5,555 chunks before graph
publication replay and retrieval probes. No measured batch-size candidate therefore projects to
meet the frozen 1,800-second whole-run gate on this four-core Intel i5-10300H host. Batch 16 and 32
are both slower and consume more memory, so increasing the current batch size is rejected rather
than shipped.

The blocker is now an explicit deployment/product choice: qualify a faster model or execution
provider, establish a different initial-indexing SLO on named reference hardware, or require
accelerated BYOC capacity. That decision must precede another whole-Repository run. The frozen
quality questions and recall thresholds remain valid and unexecuted.
