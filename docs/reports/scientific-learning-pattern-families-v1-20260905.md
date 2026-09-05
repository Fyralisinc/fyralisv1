# Scientific Learning pattern-family qualification

Date: 2026-09-05

## Outcome

The direct World Model benchmark now tests three materially different pattern families without
running Assimilation. Comparative association and numeric threshold completed the full live belief
lifecycle. Temporal ordering produced a correct Investigation when the available State could not
support a scientifically responsible revision.

| Pattern family | Initial phase | Counterexample phase | Qualification |
| --- | --- | --- | --- |
| Comparative association | Learned after Search | Targeted and revised after Search | Full live lifecycle pass |
| Numeric threshold | Learned after Search | Targeted and revised directly | Full live lifecycle pass |
| Temporal ordering | Learned directly | Targeted, searched, then opened Investigation | Conservative live epistemic behavior; revision not qualified |

Each new corpus supplies six comparable initial Project histories and three later counterexamples.
The loader writes observed versions through the existing State store, creates only the minimum
hidden provenance anchors required by trusted admission and creates zero Assimilation jobs.
Learning sees observed State histories, not provenance content or an expected answer.

## Comparative association

The balanced v2 corpus tests whether assigned approval ownership is associated with same-day
approval. The live run learned the bounded association, discovered the active belief first after
three later counterexamples, searched once, revised the same State lineage, left one active
successor and replayed call-free.

- Runtime commit: `5a677cbc19bb5b8da6cfa69626e1449e2d663959`
- Calls: 8 successful physical calls; zero retries
- Receipt: `artifacts/evaluation/scientific-learning-world-model-v2/runs/20260904T223639465435Z/receipt.json`
- Receipt SHA-256: `5085baab1abd1d5aacfa3c6bdd8ad5323092990c949f9900af6685d6cfa6f1f4`
- Detailed report: `docs/reports/scientific-learning-world-model-v2-live-pass-20260904.md`

## Temporal ordering

The temporal corpus tests whether finalizing the interface contract before implementation is
associated with on-schedule integration without rework. The initial six cases separated cleanly:
three early/favorable and three late/unfavorable. The model learned a narrow non-causal belief.

Three later early-finalization histories then missed schedule and required rework. Discovery
targeted the active belief first. The hypothesis call identified all three as counterexamples and
used its single Search to request later late-finalization histories. None existed, so the model
opened an Investigation asking whether the original relationship persists in later integrations.

This was not a transport, contract or trusted-code failure. Revising immediately would have
confused two explanations: the timing relationship may have collapsed, or all later integrations
may have deteriorated. The run therefore qualifies counterexample recognition, targeted challenge,
Search and conservative uncertainty handling, but not temporal same-lineage revision.

- Runtime commit: `acc7a6c05613e1c1a6b85dc3b1995a9ae8c0b085`
- Calls: 5 successful physical calls in 79.445652 seconds; zero retries
- Result: one synthesized belief, one Investigation, no revision
- Replay: both phases call-free
- Cleanup: disposable database removed
- Receipt: `artifacts/evaluation/scientific-learning-pattern-families-v1/temporal/live-receipt-v1.json`
- Receipt SHA-256: `702d55c5aaf38c65f389e7821aa38093f1423056d41eb2bdc99ceaa3b176db9b`
- Exact post-fix preflight SHA-256: `edb7efbf2931f6398fd55751ab5f9bfa6fb571d434f060ae4b011310a46f671a`

## Numeric threshold

The threshold corpus tests whether entering final review with at least three unresolved critical
dependencies is associated with four-to-six-day approval, versus same-day approval for zero or one.
The initial live phase searched for boundary-reversing cases and then learned that narrow
association from three projects in each band.

The first counterexample phase found three later high-dependency/same-day reviews and returned a
semantically correct same-target revision. Admission rejected it because the response expanded the
dimension label to include review round. That receipt is preserved; it exposed a redundant model
echo, not a weak hypothesis.

Trusted normalization now inherits the active target's dimension for a targeted learned-belief
result. Target identity already fixes the lineage, owner and dimension. The model remains
responsible for the natural-language statement and reason; a different non-null target is still
invalid. This change adds no prompt, schema, migration, store, configuration or compatibility path.

The second live run passed. It learned the initial threshold belief after Search, targeted it first
after the three later counterexamples, revised the same lineage directly, left one active successor
and replayed both phases without calls.

- Runtime commit: `5955d566134b8e26f47df0f78b108f2fa7b93288`
- Calls: 5 successful physical calls in 72.568254 seconds; zero retries
- Result: 9 observed versions, 2 synthesized versions, one active successor, zero Investigations
- Cleanup: disposable database removed
- Failed receipt: `artifacts/evaluation/scientific-learning-pattern-families-v1/threshold/live-receipt-v1.json`
- Failed receipt SHA-256: `64b08b98206846727cda16f03082c41a0ae063be37706a944706ca2b562b78e5`
- Passing receipt: `artifacts/evaluation/scientific-learning-pattern-families-v1/threshold/live-receipt-v2.json`
- Passing receipt SHA-256: `0b1253e99d6908504c1f0a94231a3425b50ffda8c82181eb453c3f25a3021f3b`
- Exact post-fix preflight SHA-256: `08cfec91b011df8b5727e349102aadc4d81e036b44caac32ce995bb7d43b898b`

## Validation and proof boundary

- 22 focused provider/runtime/evaluation tests passed.
- Ruff passed for touched Python modules.
- Strict mypy passed for touched Python modules.
- Exact post-fix temporal and threshold PostgreSQL preflights passed with zero provider calls.
- Every pattern-family replay was call-free and every disposable database was removed.
- No additional live call followed the passing threshold run.

The earlier broad repository suite was not rerun. Its fail-fast attempt stopped at 32% after 41
unrelated or frozen-runtime failures; no failure was in the changed Learning boundary. These results
qualify bounded Learning behavior over direct observed State plus its trusted persistence/replay
contract. They do not qualify Evidence-to-State Assimilation, arbitrary pattern discovery, scale,
deployment or production operation.

## Lifecycle accounting

- Added: two direct-State pattern corpora, their immutable preflight/live receipts and this report.
- Modified: trusted targeted-result normalization, the provider-free reference model, one focused
  fixture and current implementation records.
- Superseded: exact model echo of an already-issued targeted belief dimension.
- Retired or deleted: nothing.
- Preserved: all prior corpora, failed receipts, raw responses, prompts, schemas, migrations,
  persistence, access, provenance, Search and Investigation behavior.
- Deferred: a balanced later temporal comparison cohort, additional pattern families, scale,
  deployment and production proof.
