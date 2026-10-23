# Ask single-pass implementation and qualification — 2026-10-21

Ask reuses existing authorized answers first. Generation now uses a persistent Responses client,
focused State context or prepared originals, native admission and authenticated final-answer events.
The final model is **gpt-6-luna/medium**. Low reasoning failed material-quality repeats; those failures
remain evidence. All final measurements below use runtime12, digest `845868ea6821e3f0cff2ca3725d50d5f63cf4637890533183667afc4a30c8449`.

## Requirement → affected paths

- **Fast existing answers:** retain exact/selected/conservative-equivalent State and typed Goal,
  assessment and inquiry readers. Warm prepared vectors before readiness; hold index locks only
  during catalog replacement. Reuse a bounded 2–8 PostgreSQL connection pool.
- **Fewer generation turns:** ordinary synthesis uses qualified State without raw-transcript noise.
  Source questions preload diversified originals and retain a compact facet map after Search.
  Preserve the existing 44k total source characters as 36k preparation plus one 8k exact Search and the 100k packet
  guard. Full issued support for declared State IDs is added mechanically without rewriting words;
  native citation, quote, scope, input and release authorization remain.
- **Small active transport:** `ask_responses.py` reuses existing projection/schema/decoder/selectors.
  Trusted policy and actor orientation use API instructions; records are input data. One persistent
  client makes each physical request once. No Product CLI fallback or automatic effort escalation.
- **Prompt delivery and recovery:** `product/ask.py` supplies authenticated `/ask/<id>/events`;
  `web/src/api/client.ts` replaces 750ms polling with final-answer events. Keep stable request IDs,
  protected saved GET, reload and cancellation; no unadmitted draft text is streamed.
- **Authority under concurrency:** preview and embedding receipts reserve atomically before contact;
  network runs outside ledger/index locks. Inflight token reservations fence overspend. Four active
  generation tasks bound the preview pool. No automatic provider retry or cancellation refund.

Runtime files changed: `providers/ask_responses.py`, `conversation_usage.py`,
`embedding_receipts.py`, `answering/question_index.py`, `semantic_loop/runtime.py`,
`product/ask.py`, `scripts/serve_company_preview.py`, `web/src/api/client.ts` and dependencies/lock.
No canonical schema, migration, public Python contract, company data, source worker or scheduler
changed. Additive authenticated HTTP events retain the existing protected GET contract.

## Executed proof

**Live quality: 12/12** final answers meet the frozen material expectations, six kinds twice.
The two-question batches also exercise actual concurrent generation. Each answer was reviewed for
attribution, proposal/adoption, time and authority—not merely HTTP success. All
**73 cited-original opens (36 unique)** return HTTP 200.
These are the authorized ingested originals, not fresh reads from external systems.

| Question | Prior Luna/xhigh seconds | Final A / B seconds | Physical calls A / B |
|---|---:|---:|---:|
| Insurance status | 36.71 | 14.92 / 20.13 | 1 / 1 |
| Engineering completion | 49.49 | 19.52 / 26.20 | 2 / 2 |
| First-person ownership | 19.61 | 14.56 / 54.27 | 2 / 2 |
| Exact quotation | 16.12 | 36.55 / 9.03 | 1 / 1 |
| Unsupported premise | 59.77 | 16.14 / 12.54 | 1 / 1 |
| Dated comparison | 102.94 | 27.67 / 36.71 | 2 / 2 |

Final mean delivery **24.02s**, versus 47.44s for the prior six; mean time outside API
**2.48s**, versus 5.61s outside CLI (the older baseline was 12.99s). The final 12 use
**18 physical calls: 9 per six questions, versus 11 before**. These are local observations
under two concurrent questions; model effort, transport, context and load all changed. They are not
an isolated causal A/B. API elapsed includes network, provider queue, inference and response transfer;
this interval also includes durable response-receipt persistence. No receipt separates hosted
queue from inference or measures first token.

Ten exact State reads (five distinct questions, three warm repeats and a concurrent pair) take
159–233ms with zero generation calls, full canonical
statements and successful original opens. The browser submits a real question, reloads while pending,
recovers its answer and opens a cited original on this same build. Browser receipt: `/Users/rachinkalakheti/.local/share/fyralis/previews/ask-single-pass-20261020-01/proof/browser-final-flow.json`.

Provider-free native checks cover State-only and original-source release, complete support,
invalid quotation → feedback → corrected release, oversized source read → smaller native read →
release, durable reread, source revocation, authenticated events and concurrent budget reservations.
The final affected behavior has 31 scoped native checks. After the last source-hint change, all 20 affected provider/source
checks pass; unchanged HTTP/recovery checks retain their earlier scoped proof.
Ruff, mypy for 7 changed modules and the production TypeScript/Vite build pass. This is separate from
live semantic qualification and production operation.

## Preservation and replacement lifecycle

All 22 canonical table roots, database OID 517453042, **54 prior ledgers** and the
historical paused proof tree match the starting hashes. Operational Question journals and new
provider receipts are intentionally added; no canonical backfill or old campaign continuation.
Every candidate ledger is preserved with its original ceiling. This task accounts for
**105 new physical API calls**, including failed/partial candidates;
the failed port-binding startup spent zero calls. All 13 fresh embedding ledgers show zero calls;
prepared vectors were reused. Final inference reservations settle before closure.

Removed from Product wiring: per-turn CLI subprocesses and the shared mutation prompt, completion
polling, request-time index loading, long-held network locks and redundant raw preload for normal
State answers. Active specialized CLI workflows and shared native coordinators remain in use;
moving or deleting them would break current consumers. No temporary flag, dual generation route,
second answer store or historical migration deletion is introduced.

All 225 owned blank fixture databases were retired using exact OID,
no-client checks and no FORCE; final catalog checks find every target absent. No full company copy
was created or retained. Final free space: 44.81GiB. Runtime/resources/static
match all 417 frozen files; dependency and frontend-source hashes are captured separately.

## Failures and remaining limits

Preserved candidates expose oversized multi-reference Search, an oversized repair packet, lost
actor context, citation-only repairs changing prose, and material omissions despite successful
release. A 400-character source hint cut a material qualification midway through its sentence;
visible facet hints now retain the full State statement. The real-company repair packet remains
within the unchanged 100k cap at 87,152 prompt characters. Native gates now cover exact-source correction, final facet retention, actor orientation,
State-only synthesis and mechanical citation completion. Lower reasoning was not accepted solely
because it was fast. The startup harness also now verifies the actual listening PID before marking
a build ready; an unrelated host's HTTP 200 response cannot qualify a new build.

This bounded sample does not establish universal semantic reliability, production load performance,
current external-source freshness, or the original 5s synthesis target. No independent human audit or
provider queue/inference breakdown was performed. Some model prose retains stray
citation placeholders; structured source links remain valid. Review covers the frozen material
expectations, not an exhaustive independent claim audit. Residual findings are recorded in
`final12-quality.json`; passing citation mechanics alone cannot close them.

Evidence directory: `/Users/rachinkalakheti/.local/share/fyralis/previews/ask-single-pass-20261020-01/proof`. Read `final12-metrics.json`, `final12-quality.json`,
`final12-direct-summary.json`, `browser-final-flow.json`, `preservation-final.json`,
`final12-identity-retirement-accounting.json`, native XML/retirement receipts and all `runs/` originals.
Current, journey, decisions, lessons and the implementation plan are updated. TODO has no meaningful
new agreed deferral or completion; existing unmet speed/operating targets remain open.
