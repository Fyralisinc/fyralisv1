# GitHub V1 required-code-context live Think — 2026-09-17

## Result

The project/change owner authorized one live Think batch over the four private
`Fyralisinc/fyralisv1` Evidence items at commit
`a20340c4d6bced681b869a20950f3a5fc494cd6f`, with required bounded code context and a
maximum of five physical model calls. The isolated live run completed one batch with one external
model call, one code-search call, no retry or failure, and one durable State effect.

This is an end-to-end operational pass for the authorized GitHub Evidence-to-code-context-to-State
path. It is not evidence that the current retrieval ranking improves model quality.

## Frozen scope and receipts

- Tenant: `fyralisinc-live-qualification`
- Repository ID: `1353755231`
- Exact commit: `a20340c4d6bced681b869a20950f3a5fc494cd6f`
- Evidence: four items from two open pull requests
- Live composition receipt SHA-256:
  `768a97ac1f207b2021c8c93f34a24daaee986adf14c6c53d261d4838b19bb2e3`
- Live preflight receipt SHA-256:
  `21aa1d91e665a1222fb9f0a9ef8864903effa98f7f935447b59887fc03adfca7`
- Code-context journal SHA-256:
  `0d17e05a9d64c8794ae1bbef578698edf37c180ae3eb322f99d99cf3c6b30aa4`
- Live Think receipt SHA-256:
  `b93836ca27b2f2c70e13f0a20dc2cc34cc4cee884698348c0c9e67ed3f22bcf3`
- Authorized ceiling: five physical model calls
- Actual use: one successful `gpt-5.6-sol` medium call, approximately 8,578 input tokens and 465
  output tokens according to the evaluation adapter
- Batch result: one attempted, one completed, zero retryable, zero failed, zero remaining
- State result: one State effect containing four entry operations

Protected receipts, the source-text-free code journal and the private command log remain outside
the repository under `/home/sarthak/fyralis-github-live/composed-20260917-live-v1/`, mode `0600`.

## Code-context result

The model called `search_code` once. The trusted coordinator searched only Repository
`1353755231` at the authorized commit and graph generation. It returned five cited excerpts and
30,000 characters, the configured total ceiling. Every excerpt carried Repository, commit,
generation, path, line range and content digest. The source-text-free use receipt joins that result
to the completed semantic run.

The selected paths were:

- three overlapping excerpts from `src/fyralis/semantic_loop/admission.py`;
- one excerpt from `src/fyralis/semantic_loop/object_states.py`; and
- one excerpt from `src/fyralis/semantic_loop/prompts.py`.

The required-code-context gate therefore passed mechanically, but the result also exposes a
quality limitation: these paths concern the semantic loop and do not directly cover both pull
requests' reported MCP-search and entity-resolution implementation areas. Repeated overlapping
chunks from one large file consumed 60% of the context budget. This run must not be described as
retrieval uplift or as proof of natural tool selection.

## State audit

The model produced four cautious entries on the Repository Object:

- two provider-backed facts recording that pull requests 1 and 2 were open at capture time; and
- two explicitly attributed summaries of what each pull-request author reported implementing.

Each entry cites one of the four authorized Evidence handles. The single enclosing State effect
records all four authorized Evidence IDs, and the database audit found no unsupported Evidence
reference. Code excerpts were interpretation context only and did not become canonical Evidence or
an operation basis. This is the intended safety behavior. The model did not convert the code
snippets into stronger verified implementation claims, so this batch demonstrates conservative
State formation rather than additional model-layer insight from code.

## Operational finding

The earlier provider-free scripted rehearsal had already published the original database's four
route events. Live Think correctly refused that database because its frozen batch was no longer
pending. A fresh disposable database was migrated and recomposed from the same qualification and
exact checkout before the live preflight and run. Two stopped attempts before that recomposition
made zero external model calls and wrote no live receipt or State batch: the first addressed the
old dynamic PostgreSQL port, and the second encountered the already-published route guard.

The runbook now requires provider-free rehearsal and live execution to use separate freshly
composed disposable databases. A scripted rehearsal is not a dry run over reusable routes; it is a
real zero-egress assimilation that publishes them.

## Claim boundary and next evidence

This result proves one bounded private-Repository live batch, required tool use, exact provenance,
Evidence-only State support and durable completion. It does not prove repeated quality uplift,
default optional tool use, PR-head visibility, non-overlapping retrieval diversity, large work
history, multi-Repository live behavior, complete Tree-sitter coverage, production operation or
precise Rust/Go cross-file/call semantics.

The next graph-quality work should start from this observed miss: diversify overlapping chunks and
measure whether queries derived from each Evidence item retrieve the implementation paths needed to
assess that item. It should not spend another live-model call until provider-free retrieval shows
materially better path relevance.
