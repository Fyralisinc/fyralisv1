# Alpen performance and reliability implementation

Status: latency-critical and prompt-envelope implementation complete and provider-free qualified,
2026-09-20.

2026-09-22 optimization follow-up: the current native runtime has an isolated, versioned
same-record batch-packing comparison and narrow identity/State repair changes. A larger first
batch saved measured provider time and tokens but changed State coverage and retained a false
one-off Goal, so it is not promoted for bulk execution. The user-paused v108 run is untouched.
See [implementation and qualification](../reports/alpen-assimilation-optimization-implementation-20260922.md).

2026-09-22 correction: the eight-term lexical limit described below was not present in the current
automatic bootstrap builder. The current full-corpus batch-36 query used 756 terms and took about
54 seconds. A separate bounded automatic-bootstrap repair now selects at most 24 spread terms;
five paused-database read-only probes took 3.49–4.73 seconds. Explicit Search is unchanged.
Optional candidate parity, the original p95-under-two-seconds gate and live semantic quality remain
unqualified. See [repair report](../reports/alpen-lexical-bootstrap-repair-20260922.md). Historical
implementation claims below are retained as the original plan, not as current proof.

## Objective

Remove the measured latency, retry and accounting defects exposed by the Alpen company-source run
without weakening Evidence authority, access checks, snapshot consistency, semantic admission or
replay. Historical databases, preflight receipts, failed attempts and live receipts remain immutable.

## Measured baseline

- 76 batch attempts averaged 52.26 seconds before the first model call and 61.93 seconds in model
  calls. Steady batch wall time averaged 114.66 seconds.
- One real pending batch spent 41.63 seconds in Evidence lexical retrieval. Bypassing only that
  query reduced bootstrap to 0.70 seconds and retained the same 11 selected Evidence records.
- Five trigger records produced 630 OR terms. The existing Evidence GIN index had zero scans while
  the database recorded 8.51 million sequential Evidence-row reads and 2.73 GB of temporary I/O.
- Nine of twelve semantic rejections required Investigation novelty lookup. The active
  `BudgetedModelAdapter` did not preserve the wrapped provider's lookup capabilities.
- Live semantic runs record the frozen scripted provider/model rather than the actual Codex model.
  Call receipts estimate tokens from prompt characters and omit the response schema and available
  provider-reported cache usage.

## Lifecycle inventory

Add:

- bounded lexical query terms and an index-first document-aware query;
- wrapped Investigation and Goal lookup capability forwarding;
- versioned full-envelope/model provenance in company-source preflight and receipts;
- owner-checked retry release and focused fault proof;
- exact latency and provider-usage observations where the transport exposes them.

Modify:

- Retrieval lexical construction/execution;
- company-source preflight and live-Think composition;
- model budget accounting and native tool forwarding;
- timeout/retry lease handling;
- focused tests, Alpen report and current-position records.

Supersede:

- unbounded full-trigger OR queries for new execution;
- new company-source preflights using the non-native State-only protocol;
- live preflights that claim `scripted/scripted-v1` while selecting another provider at execution;
- prompt-only accounting when a strict response schema is also supplied.

Retire only after proof:

- lease-expiry-only recovery for a provider process that is known to be terminated;
- inactive Goal/Gap delivery production when no watch exists. This later migration is independent
  of the latency-critical core and must retain a race-free first-watch assessment.

Preserve:

- all historical receipt versions, databases and failed-run bundles;
- canonical Evidence/Object/State data and access/snapshot checks;
- current admission, correction, replay and citation rules;
- the frozen Alpen v3 membership receipt as historical evidence.

Defer until the core gate proves necessity:

- embeddings, distributed caching, model downgrade and same-tenant concurrent semantic commits;
- connection/query fan-out work after index-first lexical retrieval is measured;
- prompt and batch-plan redesign until exact usage and latency accounting is trustworthy.

## Implementation order and gates

1. Bound lexical terms, make the actual document-aware query index-first, and prove exact access and
   retrieval behavior on focused PostgreSQL tests plus the preserved Alpen batch.
2. Preserve optional lookup capabilities through `BudgetedModelAdapter`, pass Investigation lookup
   through the native Codex tool session, and use the existing native State-only protocol for newly
   generated company-source preflights.
3. Freeze actual provider/model/reasoning and full-envelope size in a new receipt/preflight version;
   persist reported input/cache/output/reasoning usage when available while retaining estimates.
4. Release a definitively failed attempt's owned routes without waiting for lease expiry, retaining
   expiry recovery for indeterminate crashes.
5. Run focused retrieval/provider/workflow tests, then a disposable-clone Alpen replay. Do not resume
   the paused live run or make another live provider call until the provider-free gates pass.
6. Only after those gates, compact prompt/schema/output and create a coherent full-envelope batch
   planner as separately versioned contracts.

The latency-critical gate is bootstrap p50 below one second and p95 below two seconds on the local
Alpen clone, unchanged mandatory Evidence/citation closure, no access regression, lookup without a
repair call, exact retry ownership, and complete execution provenance.

## Implemented result

- Lexical retrieval now emits at most eight distinctive terms, rejects source-envelope and opaque
  identifier noise, and applies the existing GIN index before document navigation and ranking.
- The model budget wrapper preserves inline Search, Investigation lookup and Goal lookup. Newly
  generated company preflights select the matched native State prompt/protocol while old v55 plans
  remain readable.
- New preflights freeze `codex-cli-v1`, model and reasoning in the existing semantic configuration;
  live execution rejects a mismatch. Call limits reflect native Search occurring inside one physical
  provider attempt.
- Pre-call limits cover prompt plus strict response schema. Receipts retain both sizes and use
  provider-reported input, cached-input, output and reasoning tokens when available, with an explicit
  estimate flag otherwise.
- Retryable settlement releases only routes still owned by the settling worker and stops the current
  drain loop. Crash/indeterminate recovery continues to rely on lease expiry.
- Eight consecutive frozen batches on a disposable clone of the untouched Alpen corpus completed
  provider-free with bootstrap samples of 1.093, 1.003, 0.686, 0.725, 0.813, 1.797, 0.959 and
  0.663 seconds: p50 0.886 seconds and observed maximum 1.797 seconds. The full run took 9.715
  seconds. The historical live database and receipts were not modified.

Prompt/schema/output redesign remains outside this repair because the measured retrieval and retry
defects now pass their named gate. A later change requires provider-reported live distributions and
a separate semantic-quality comparison; it must not be bundled into resuming Alpen.

## Prompt-envelope compaction follow-up, 2026-09-20

The user separately authorized the prompt-material change after the latency-critical repair. The
smallest active design keeps the same model, reasoning effort, response schema, retrieval behavior,
batch membership, admission and persistence boundaries while reducing repeated input.

Lifecycle accounting:

- Added: State-only prompt v80, native State-only prompt v81, general prompt v75, phase-shaped
  reference guidance, compact optional-field projection tests and a content-free benchmark receipt.
- Modified: trusted State policy wording, the Codex semantic envelope, prompt-version defaults,
  company preflight historical-read handling, focused tests and public contract defaults.
- Superseded for new execution: State-only v79, native State-only v80 and general v74.
- Retired: the active long-form State-only prompt, duplicated wrapper policy and projection of
  empty/default fields that carry no semantic distinction.
- Deleted: the dead long-form fusion definition left after the compact prompt became active.
- Preserved: Evidence text, source descriptors, nonempty record metadata, State meaning, Search and
  tool authority, response schemas, model/reasoning, retrieval, batch controls, migrations,
  canonical databases and all historical receipts. Historical v79 preflights remain readable but
  cannot execute under the v80 runtime; a new preflight is required, so there is no dual execution
  path or cleanup flag.

On exact batch `a05a2c3f7a015d928b30f75c334089e0` from the frozen Alpen preflight, a disposable
clone and provider-free no-change model produced these paired projections:

- rendered prompt: 73,501 to 55,288 characters, down 18,213 or 24.78%;
- estimated input: 18,376 to 13,822 tokens at the existing four-character estimate, down 4,554;
- semantic request: 87,588 to 73,368 characters, down 16.24%;
- instructions: 30,012 to 15,998 characters, down 46.69%;
- wrapper: 4,075 to 1,663 characters, down 59.19%;
- record catalog: 24,497 to 24,224 characters, down only 1.11%.

The small catalog reduction is deliberate: empty references, aliases and binding lists were omitted,
while company content remained present. Focused deterministic tests retain identity, ambiguity,
plural-perspective, temporal, support, revision, fallback and repair rules. The benchmark made zero
external provider calls and no State changes. It proves envelope size and deterministic contracts,
not live-model quality parity or latency. Those require a newly frozen preflight and a bounded live
canary before any Alpen resume. See
[`receipt.json`](../../artifacts/alpen-prompt-envelope-compaction-20260920/receipt.json).

The first compact draft omitted the partial-ambiguity rule; focused fallback tests caught the
regression before qualification, and the rule was restored in compact form. Historical v79
preflights stay readable but cannot execute with v80 prompt bytes, preventing silent provenance
drift. One broader pre-existing source-trial assertion still expects an oversized batch to be
rejected although the current adaptive preflight splits it; this unrelated assertion was not
changed as part of prompt compaction. The two disposable benchmark database clones were removed
after their content-free hashes and measurements were recorded; the paused Alpen database and raw
external benchmark bundle remain unchanged.
