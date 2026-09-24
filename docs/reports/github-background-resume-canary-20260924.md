# GitHub background resume canary — 2026-09-24

## Result

The CX-14/CX-15 local lifecycle passed one process-level synthetic canary with the exact pinned
Jina code model and a disposable PostgreSQL 16/pgvector 0.8.6 database. The run used no provider,
customer or production data, made no external model call and did not activate Think.

This result proves that the actual detached company-trial command can be cancelled after durable
embedding checkpoints and then resume those checkpoints on retry. It does not qualify throughput,
resource isolation, crash recovery across hosts, a deployed scheduler or production operation.

## Frozen inputs

- Source: a private-permission local Git repository containing 96 generated Python modules with no
  provider or company content.
- Repository authority: synthetic Repository ID `501`, installation generation `7`, exact commit
  `81dc2b9c6719f0fc72c41ea398c4e2b1891e2e93`.
- Model: the existing digest-pinned, networkless Jina code ONNX artifact.
- Database: disposable PostgreSQL 16 with pgvector 0.8.6 from the already-pinned local image.
- Command: the real `run_github_company_trial.py compose-background` process path with the existing
  batch size and a 1,800-second local deadline.

## Observations

The first attempt was cancelled while active. Its last durable progress contract reported 88 of
96 chunks complete and zero reused chunks. After cancellation, direct database inspection found:

| Relation | Rows |
| --- | ---: |
| derived embedding cache | 88 |
| code generations | 0 |
| searchable code chunks | 0 |
| graph-linked chunk embeddings | 0 |
| Repository heads | 0 |

The retry kept the same job identity, advanced to attempt two, reused all 88 checkpoints and
embedded only the remaining eight chunks. It reached `succeeded` in about nine seconds after the
worker started. Final database inspection found exactly one generation and head, with 96 chunks
and 96 graph-linked embeddings. The composition receipt reports:

- 96 total, selected and parsed files;
- 96 chunks and 288 optional enriched symbols;
- 88 reused chunk embeddings and eight newly embedded chunks;
- complete Tree-sitter and embedding coverage;
- exact generation `gix_v1_942637b40798eb0ffa4b1b138f76d3714dfa6c9a4637c0e697f2c5dac4378ce2`;
- exact composition-receipt SHA-256
  `76c9f039e8316b8c86c2087258bfe5741f85460d4847d90d6541784db1585ad3`.

The job directories and files had modes `0700` and `0600`, respectively. A recursive scan of the
qualification, job and composition artifacts found neither the synthetic database password nor a
PostgreSQL URL. The evidence remains outside the repository at
`/home/sarthak/fyralis-github-cx16-canary`.

## Gate interpretation

CX-16 is green only for local process cancellation, fail-closed partial state and same-host retry
reuse on sanitized synthetic data. It adds no runtime implementation and does not change the mixed,
non-green representative Rust/Go resource gate: Alpen remains the only completed public semantic
lane, while Gnark still has no completed embedding/retrieval qualification on this host.

Before production activation, Fyralis still needs a deployed durable job owner, hard resource
isolation, restart reconciliation, cache retention and purge, access-revocation behavior, operated
metrics and a complete representative-scale gate on qualified hardware or a faster qualified model.
