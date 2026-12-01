# Alpen v114 paused-run latency audit — 2026-09-23

## Scope and evidence

Read-only audit of the first eight completed batches in `fyralis_alpen_full_20260923_v2`,
the five continuation calls in `~/fyralis-company-trial-alpen/full-run-20260923-v2/`
and the first three qualification call receipts. The frozen target is 873 batches / 13,158
Evidence. The user paused the run after batch eight; batch nine was interrupted just after
starting and remains a durable `running` checkpoint. Eight batches and 150 routes are complete
and published. The detached screen and the monitor are paused. No runtime code, model setting,
database row or preserved receipt was changed for this audit.

The five continuation batches are the best matched timing series: same model
(`gpt-5.6-sol`, medium reasoning), CLI transport, runtime and database. A CLI `turn.completed`
usage report is cumulative over the *native conversation*, which contains multiple internal
model continuations and MCP tools. The provider event stream times MCP tool intervals, but does
not expose per-continuation model/queue/stream timing. Consequently, “provider less tool” below
is an upper bound for model and provider-side work, not a measurement of reasoning alone.

| Batch | Evidence | Database s | CLI s | MCP tool s | CLI less tools s | MCP rounds | Reported input tokens | Output tokens |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 4 | 22 | 497.5 | 485.9 | 52.2 | 433.7 | 13 | 1,469,683 | 12,383 |
| 5 | 19 | 680.7 | 667.3 | 73.2 | 594.1 | 21 | 2,068,089 | 17,271 |
| 6 | 13 | 566.0 | 552.6 | 40.1 | 512.6 | 8 | 777,045 | 15,378 |
| 7 | 16 | 676.8 | 661.9 | 56.1 | 605.8 | 10 | 1,034,757 | 18,042 |
| 8 | 18 | 938.6 | 923.8 | 72.1 | 851.6 | 30 | 2,566,807 | 24,754 |

These five took 3,359.5 database seconds. The CLI occupied 3,291.4 seconds (98.0%); measured
MCP intervals summed to 293.6 seconds (8.9% of CLI time). Only 68.1 seconds (2.0%) lay outside
the CLI. MCP calls appear sequential in these traces, so summing intervals is appropriate here.
The first three qualification calls took 483.5, 417.0 and 346.8 CLI seconds with 8, 5 and 5
MCP rounds; their database was then cloned into the continuation database. Do not conflate
those different database phases with the five-call series.

## Main causes, in order

1. **Long native conversations repeatedly carry a large context.** The five CLI calls reported
   7,916,381 input tokens, 7,352,576 cached input tokens (92.9%), 87,828 output tokens and
   25,916 reasoning-output tokens. The initial request alone is 161,286–197,815 rendered
   characters per continuation batch. In batch eight it is 185,930 characters: approximately
   32K before the main request, 72K of reconciliation request, 69K of identity-source/candidate
   material and the remaining guidance. The request includes 47K characters of Evidence and
   39.8K characters for 412 identity candidate cards. The 40K *packing* budget is therefore
   not a whole-prompt cap. As the native conversation proceeds, its prompt and tool transcript
   are carried forward. Input tokens strongly co-vary with MCP round count across these five
   calls (Pearson r=0.984); this is diagnostic association, not proof of independent token cost
   or model compute time. Cached tokens reduce billed input cost but do not make a 30-round
   provider conversation instantaneous.

2. **The model spends long uninstrumented intervals constructing proposals.** In each call, the
   gap after `lookup_investigations` completed and before the first `stage_state_changes` began
   was 196.4, 221.3, 201.3, 154.2 and 263.3 seconds respectively: 1,036.5 seconds in total,
   31.5% of all CLI time, with no MCP operation active. This is the clearest direct evidence
   that local retrieval is not the dominant delay. The trace cannot separate model inference,
   server queueing, streaming, CLI-side handling or composition within that gap. Output counts
   and broad evidence/State/Goal review make generation a plausible contributor, not a proven
   exclusive cause.

3. **Rejected identity and State proposals multiply model rounds.** The five calls had 11
   rejected identity submissions. Batch seven needed six identity submissions, five rejected
   for unissued targets, omitted pending mentions or ambiguous quotes. Batch eight had three
   rejected identity submissions, then ten State staging calls: eight rejected and two settled.
   Its failures included `goal_newer_context_unreviewed`, repeated `provider referenced an
   unissued opaque handle`, an invalid State dimension and malformed candidate arrays. The
   repeated unissued-handle feedback names no offending token in the saved review receipts;
   that limits precise root-cause attribution between prompt-visible stale references, model
   copying and a wire/issuance defect. The extra rounds, however, are directly observed and
   coincide with batch eight's 923.8-second CLI time and 2.57M reported input tokens. Some
   other batches also required State amendments or restaging; these are real correction work,
   not evidence that validators should be removed.

4. **MCP tool execution is measurable but secondary.** Of 293.6 total MCP seconds, accepted or
   rejected `apply_identity_decisions` calls used 163.3 seconds over 17 calls (maximum 32.0s);
   nine `search_memory` calls used 68.2 seconds (roughly 6–10s each), and 17 staging calls used
   30.1 seconds. Other tool execution accounted for the remainder. This series does not show the
   historical 44–54-second lexical bootstrap pathology. Eliminating *all* measured MCP time
   would cap direct savings at 8.9% of CLI time before any effect on model behavior; optimizing
   lexical SQL alone cannot fix this run's latency. The 68.1 seconds outside the CLI cover batch
   setup, persistence and publication, and are also too small to be the main cause.

## Interpretation and next gates

The main system-level issue is a high-round-count native model/tool loop over a large continuing
context, with proposal rejection turning one batch into repeated full-context deliberation.
The final State/Goal results may justify some of that work; this timing audit does not assess
semantic quality. It also cannot claim that moving to a rebased workspace would help: earlier
paired tests found that an extra physical turn can erase the context savings. Nor can it price
exact internal continuations from the cumulative CLI usage receipt.

The highest-value next diagnosis is a frozen, **read-only trace of batch eight's actual tool
arguments and issued handles**, if a retained CLI transcript exists, to distinguish the repeated
unissued-handle source. If not, add a minimal redacted failure diagnostic in a new versioned
run, never rewrite these receipts. Then test a targeted correction on one representative frozen
batch against the unchanged native path, holding model, reasoning, Evidence and admission fixed.
The gate should compare semantic State/Goal quality, physical and internal round counts, reported
cached/uncached input and output, tool time, total latency and zero-call replay. Any reduction in
initial candidate/context bytes should be measured separately because removing relevant
identity or State context can harm the result. Keep the production run paused until explicitly
resumed.
