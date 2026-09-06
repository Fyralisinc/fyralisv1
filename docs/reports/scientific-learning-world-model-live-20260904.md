# Scientific Learning direct World Model live gate

Date: 2026-09-04

## Outcome

The exact live gate partially succeeded and then failed closed after 62.237479 seconds and four
successful model calls. It wrote an initial learned belief, loaded the counterexamples and reached
the correct active target, but the second discovery response omitted the issued CompanyYear owner
from its targeted seed's focus list. Trusted validation rejected the response before another model
call. No retry ran.

## Frozen input

- Source commit: `2a72e74e36ab596a1eee2cb24d5f79011a5079a3`.
- Corpus SHA-256: `06f804200e8d8451fe6e2c432116c8010509a49ff00fe516a74a2cb426a0094f`.
- Assimilation jobs: zero by construction.
- Model: `gpt-5.6-sol`, medium reasoning.
- Per-call timeout: 90 seconds.
- Retries: zero.

The exact provider-free preflight passed in 1.136442 seconds with initial belief creation,
counterexample-driven same-lineage revision, call-free replay and database cleanup.

Preflight:
`artifacts/evaluation/scientific-learning-world-model-v1/provider-free-preflight-v2.json`

SHA-256: `5aae4d73760e84c0ce6b90ea469d519067eecc6c6430b8b8b32aadb1df061a37`

## Live calls

1. Discovery returned one hypothesis relating rollback-owner status to approval time.
2. Hypothesis testing requested two contrary State-history searches.
3. After Search, the model wrote a bounded belief: the observed unassigned-owner Projects took
   three to five days while the sole assigned-owner Project received same-day approval. It clearly
   limited the sample and rejected causal interpretation.
4. After the three later same-day/unassigned-owner counterexamples loaded, discovery returned a
   first-position challenge to the exact active belief plus one novel hypothesis.

The challenge referenced all three changed Project State versions and the exact active learned
entry. Its `focus_object_ids` contained the Projects but not the already-issued CompanyYear owner.
The validator raised:

```text
Learning belief challenge must route through its issued owner
```

No phase-two hypothesis, revision or retirement occurred. The disposable database was removed.

Live receipt:
`artifacts/evaluation/scientific-learning-world-model-v1/runs/20260904T215853058183Z/receipt.json`

SHA-256: `0badff13dd1e8fa11f0ee8285ece0dd42cc0c953f59aac03ccbdcdbb57915ff2`

## Interpretation

Live-qualified: direct State-only discovery, bounded Search, a narrow non-causal learned-belief
decision, trusted fallback persistence, active-belief retrieval from later grounded Project change,
challenge-first ordering, request/response capture and cleanup.

Not qualified: live counterexample adjudication, belief revision or retirement, replay after a
complete live lifecycle, deployment or production operation.

The failure is a conditional response-contract burden. Target identity already fixes the owner used
by trusted REVISE/CLOSE admission, so requiring the model to repeat that owner in focus may be
redundant. No runtime change or live retry is included in this closeout.
