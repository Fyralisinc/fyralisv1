# GitHub progressive readiness canary — 2026-09-25

## Result

The real `compose-progressive-background` process passed one provider-free synthetic canary with the
exact pinned local Jina model and disposable PostgreSQL 16/pgvector 0.8.6. It contacted no provider,
used no customer data, made no external model call and did not run Think.

The foreground phase published a 96-chunk vector-free generation and sealed its composition receipt
before the hybrid worker was queued. Immediate database inspection showed that generation as the
sole current Repository head with zero linked embeddings. Lexical readiness therefore existed
independently of vector completion.

The detached hybrid phase reported durable progress at 32, 48, 72, 88 and 96 of 96 chunks. It
completed about 35 seconds after the worker started. Final inspection showed:

- the hybrid generation current with 96 linked embeddings;
- the lexical generation retired with zero embeddings;
- different generation identities for lexical and hybrid products at the same exact commit;
- `code_embedding_enabled=true` and `code_embedding_complete=true` only on the hybrid receipt.

The lexical composition receipt SHA-256 is
`995af270ea8495f393629d15067809a7c58a9780feba7cbf982b8816658f5c0a`. The hybrid composition receipt
SHA-256 is `104a4fe326594013ec7d601236759365a8bc1705638c466188f262a84e89390c`.
Directories and files were private at `0700` and `0600`. A recursive artifact scan found neither the
synthetic database password nor a PostgreSQL URL. Evidence is preserved outside the repository at
`/home/sarthak/fyralis-github-cx17-canary`.

## Gate interpretation

This proves the real local single-Repository operator sequence and, together with PostgreSQL
multi-Repository failure tests, qualifies CX-17 provider-free. It does not establish a production
SLO, make embedding faster, qualify a representative company corpus, add SCIP, provide deployed job
ownership or activate production retrieval.
