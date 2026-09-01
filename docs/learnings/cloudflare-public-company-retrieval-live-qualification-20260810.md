# Cloudflare public-company Retrieval and live Semantic Loop qualification

Date: 2026-08-10  
Company: Cloudflare, Inc.  
Final result: **PASS within the declared qualification boundary**

## Executive verdict

The current system processed two realistic incomplete signals about one real public company through
the actual PostgreSQL Evidence, Object, Retrieval, Semantic Loop, Trusted Admission and Memory
paths. The target facts were deliberately absent from each initial context. A live
`gpt-5.6-sol`/medium model independently requested Search, used newly retrieved official Evidence
to replace obsolete financial guidance, then separately answered a product question with a
canonical Evidence citation and no Memory write.

The deterministic matrix exercised all ten implemented pathways: exact, lexical, vector, Object,
Source, actor, time, provenance, lifecycle and revision. A refreshed local scale assay also passed
over 100,000 Evidence rows plus 100,000 Proposition rows.

This is materially stronger than the earlier 25/10/20 signal runs because retrieval was necessary
for success. It is still not a production-real claim: source records were frozen, reviewed
paraphrases of official pages rather than connector-fetched live bytes, and vector generation used
a deterministic local evaluation transport rather than a live embedding model.

## Frozen company corpus

The fixture contains eight public records backed by official Cloudflare or SEC locators and two
clearly synthetic internal intake pointers:

| Record group | Count | Role |
|---|---:|---|
| Official financial outlook revisions | 2 | Prior and revised FY2026 management guidance |
| SEC disclosures | 2 | Chief Legal Officer transition and annual-meeting amendment |
| Official company releases | 4 | VoidZero/Vite, PACT, OpenAI pilot and Precursor |
| Synthetic internal pointers | 2 | Incomplete Finance and product intake signals that force Search |

Every record has a Source descriptor, source timestamp, author locator, source locator, immutable
fixture content and a digest in the run receipt. The Finance pointer says an official release
superseded prior guidance but omits every revised number. The product pointer contains case
`CF-2026-0713` but omits both the product name and detection method.

## End-to-end path under test

```text
frozen official company records + incomplete intake signal
  -> Evidence Ledger and revision lineage
  -> exact Object registration and Evidence bindings
  -> bounded initial ContextBundle without the target fact
  -> live model emits Search with natural-language information need
  -> deterministic compiler and retrieval programs
  -> PostgreSQL candidates + optional vector candidates
  -> stable fusion, access checks and canonical hydration
  -> newly issued Evidence/Proposition handles reach the model
  -> model emits cited replace or cited answer
  -> Trusted Admission validates authority and citations
  -> canonical Memory commit, or read-only answer release
```

## Step-by-step live execution

### Case 1: incomplete Finance signal corrects current Memory

1. The February 10 outlook entered the Evidence Ledger as revision `r1`.
2. A deterministic seed provider formed one current Proposition through the ordinary Semantic Loop
   and Trusted Admission path.
3. The May 7 outlook entered as `r2`, with `r1` as its predecessor. The synthetic Finance intake
   signal was appended separately.
4. The initial assimilation context was limited to the old outlook and the incomplete intake
   pointer. It did not contain the revised ranges.
5. Live call 1 requested Cloudflare's official May 7 revenue, non-GAAP operating-income and EPS
   ranges. Duration: 10.483 seconds.
6. Search executed over the pinned canonical snapshot and issued newly retrieved records.
7. Live call 2 proposed one `replace`: revenue changed from $2,785-$2,795 million to
   $2,805-$2,813 million; non-GAAP operating income changed from $378-$382 million to
   $418-$421 million; EPS changed from $1.11-$1.12 to $1.19-$1.20. Duration: 14.908 seconds.
8. Trusted Admission accepted the issued target and citations. The official May 7 Evidence is in
   the replacement basis. The old guidance is no longer current, and exactly one revised guidance
   Proposition remains current.
9. Outcome: `completed_with_writes`, one Search, two semantic calls, zero repairs.

### Case 2: incomplete product signal produces a cited read-only answer

1. A second context began with only the synthetic `CF-2026-0713` pointer. The canonical Precursor
   Evidence ID was explicitly absent.
2. Live call 3 asked which product Cloudflare announced on July 13 and how it detects bots.
   Duration: 4.341 seconds.
3. Search retrieved the official Precursor release and issued its Evidence handle.
4. Live call 4 answered that the product is Precursor and described continuous behavioral
   validation at the edge and inside browsers across whole sessions, without static CAPTCHAs.
   Duration: 7.269 seconds.
5. The answer cited the newly retrieved official Evidence. The Memory state before and after the
   question was byte-for-byte equivalent at the contract level.
6. Outcome: `answered`, one Search, two semantic calls, zero repairs, zero Memory writes.

## Retrieval qualification results

| Gate | Result |
|---|---|
| Required pathways | 10/10 observed |
| Information needs in deterministic matrix | 7 |
| Retrieval programs attempted | 88 |
| Vector candidates | 34 |
| First embedding generation | 10 Evidence + 1 Proposition |
| Second immutable generation | copied Evidence watermark + 1 new Proposition |
| Live Semantic Loop | 4 physical calls, 0 repairs, PASS |
| Scripted exact-byte preflight | 4 physical calls, 0 repairs, PASS |
| Focused regressions | 32 passed |
| Full repository gate | Ruff, strict mypy, architecture/contracts, I0-I9, 264 tests passed |
| Functional scale refresh | 100k Evidence + 100k Propositions, 2 visible results, PASS |

The one local scale measurement was 35.853 ms, used both full-text GIN indexes, attempted two
programs, hydrated 140 characters and excluded one inaccessible exact-match distractor. It is a
diagnostic measurement, not a latency objective or production benchmark.

## Preserved failed attempts

### Preflight v1: fixture wiring failure

- Failure: `ObjectMutationResult` was incorrectly treated as the registered Object.
- Stage: before the seed run and before any provider call.
- Physical model calls: 0.
- Classification: assay wiring defect, not Retrieval, model or admission failure.
- Correction: dereference the canonical Object carried by the mutation result. The failed receipt
  remains preserved.

### Preflight v2: revision pathway not compiled

- The two forced Semantic Loop cases both succeeded, but the overall assay failed because the
  matrix did not observe the revision pathway.
- Root cause: the deterministic hint grammar recognizes exact tokens such as `changed` and
  `revision`; the original natural wording used `change` and plural `revisions`, so it compiled only
  an ambiguous temporal hint.
- Correction for the qualification fixture: use an explicit supported phrase, `changed ...
  revision history`, without weakening the required-pathway assertion.
- Product weakness retained: the compiler remains brittle to ordinary inflections. This test did
  not change the runtime grammar.

## Weaknesses and unproven boundaries

1. **No live connector or source-freshness proof.** The company and facts are real, but the run
   ingested a reviewed frozen fixture. It did not poll investor relations, SEC or press feeds,
   detect changes or validate current remote bytes during execution.
2. **No live embedding-quality proof.** The 512-dimensional pgvector lane used deterministic local
   feature hashing. It proves generation pinning, watermarks, HNSW candidate flow and canonical
   rehydration, not semantic recall quality from a production embedding model.
3. **Filtered vector programs are incomplete.** Twenty-four vector program variants reported
   `pinned vector backend cannot enforce this program's filters`. Unfiltered vector programs still
   contributed 34 candidates, and deterministic structural/text programs preserved correctness,
   but hard-filter-aware ANN retrieval is not fully available.
4. **Compiler morphology is narrow.** `change`/`revisions` failed to activate the revision path
   where `changed`/`revision` succeeded. Natural-language robustness should be evaluated and repaired
   separately rather than hidden by fixture wording.
5. **Small, single-company quality sample.** The corpus has ten records and only two forced live
   loop cases. One passing sample establishes capability, not recall statistics, repeatability or
   broad company-understanding quality.
6. **No adversarial source conflict.** The financial revision has clear total order and the product
   case has one authoritative answer. The run does not qualify conflicting Sources with different
   authority, ambiguous identity, partially revoked claims or multi-document inference.
7. **No provider selection or production operation.** The Codex CLI adapter remains an evaluation
   lane. This run does not activate it in application composition, deploy the system, exercise
   background jobs or prove monitoring/recovery under production traffic.

## Evidence and reproduction

- Fixture: `tests/retrieval/fixtures/cloudflare_public_company_v1.json`
- Harness: `scripts/run_public_company_retrieval_assay.py`
- Qualification plan: `docs/plans/fyralis-v1-public-company-retrieval-qualification-plan.md`
- Final scripted receipt:
  `artifacts/retrieval/cloudflare-public-company-full-retrieval-preflight-20260810-v3.json`
- Final live receipt:
  `artifacts/retrieval/cloudflare-public-company-full-retrieval-codex-cli-20260810.json`
- Preserved failed receipts:
  `artifacts/retrieval/cloudflare-public-company-full-retrieval-preflight-20260810.json` and
  `artifacts/retrieval/cloudflare-public-company-full-retrieval-preflight-20260810-v2.json`

The scripted and live receipts share fixture digest
`5b5ab0898cbde1093061b06f9aa8ce7df6c8933416ccc1405ab037dbb0ab008e` and runtime-tree digest
`8a4b85d0489620e4127d4647103fe200a2b116b1f4b538e2e6db1203f2135de5`.
