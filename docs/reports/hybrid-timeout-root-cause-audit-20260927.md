# Hybrid test timeouts: execution and workload investigation

2026-09-27. Read-only investigation of the failed matched hybrid/simplification
pair. No further model invocation, retry, runtime edit or full-run continuation.

## Finding

The immediate cause is the host's fixed 600-second subprocess deadline, reached
before the CLI completed a structured proposal. The strongest observed latency
contributor is extended model reasoning inside a multi-round agent invocation.
No State/Goal validation or repair was reached; all issued tools returned.

The workflow-level weakness is that one application call still permits a long
sequence of backend generations and leaves a large structured final result until
the end. Counting one invocation does not bound that work. Instruction shortening
keeps the same 22-source semantic task, context, schema and identity bookkeeping.
This is a concrete design diagnosis, not proof that one particular instruction
or semantic uncertainty caused every second of the two failures.

**The entire backend root cause is not established.** Completed reasoning-item
spans explain 326/447 seconds, but the final unobserved intervals are 225/84
seconds. They could contain unfinished reasoning, final generation or a service/
transport wait. Neither application's stderr nor its emitted CLI events identifies
a transport error. Absence of that diagnostic does not rule one out. Do not call
the entire remaining time either pure reasoning or a confirmed network stall.

## Stronger evidence recovered after the original failure report

Native identity mode intentionally removes `--ephemeral` to support confirmed
same-session repair (`codex_cli.py` search runner). Therefore the two CLI rollouts
survived the failure. They retain item start/completion timestamps and per-backend-
round usage absent from the application's stdout observations. The audit reads
these metadata fields only; no hidden reasoning content was extracted.

New immutable supplement:
`/Users/rachinkalakheti/fyralis-company-trial-alpen/hybrid-simplification-pair-20260927-01/timeout-telemetry-supplement.json`.
It hashes each matching rollout and application events file. Reproducer:
`artifacts/hybrid-prompt-audit-20260927/timeout_telemetry.py`.

| Measurement | Failed existing hybrid | Failed simplified draft | Previous successful hybrid |
|---|---:|---:|---:|
| Application CLI invocations | 1 | 1 | 1 |
| Wall seconds | 600.02 | 600.03 | 371.94 |
| Completed backend usage records | 6 | 7 | 4 |
| Completed reasoning-item wall spans, seconds | 325.54 | 447.06 | 139.10 |
| Completed final-message wall span, seconds | none | none | 190.92 |
| Application-observed direct tool seconds | 18.04 | 24.05 | 17.03 |
| Last retained item completion, elapsed seconds | 375.07 | 515.92 | 371.27 |
| Unobserved tail to exit, seconds | 224.95 | 84.11 | 0.67 |
| Rejections / repairs | 0 / 0 | 0 / 0 | 0 / 0 |

Reasoning spans are the union of recorded item intervals: wall time, including
delivery overhead, rather than a GPU-only computation counter. Each streamed
Reasoning item is not a separate model call. Completed usage records identify
backend completions; the failed calls also have an unfinished request. Tool
durations from the application and retained rollouts have slightly different
observation boundaries and must not be summed across the two sources.

## What happened, step by step

1. Both arms were released on independent diagnostic databases with the same
   prefix, context and schema. Sol/high, CLI version `0.155.0-alpha.16`, deadline
   and frozen host were unchanged. The failed control's task prompt exactly
   matches the previous successful hybrid's prompt.
2. Search and Object lookup retrieved context; each completed. The draft also
   checked two Investigation candidates. Those extra checks account for seconds,
   not the minutes of additional latency. Neither arm submitted identity or State.
3. Backend requests repeated the growing conversation. Control completed six
   usage-bearing rounds, draft seven. Latest input per completed request was
   80,730/74,703 tokens, below the reported 258,400-token context window. Cumulative
   input is a sum across requests, not a single oversized context.
4. Both emitted many completed reasoning items. Control already reported 10,277
   reasoning output tokens before its unfinished request, versus 4,621 in the
   entire earlier successful hybrid. The draft's final prolonged request has no
   completed usage record, so its 3,373 reported reasoning tokens are incomplete.
5. Control last completed an Object lookup at about 358 seconds. Draft last
   completed a tool at about 166 seconds, then continued emitting reasoning and
   public commentary until about 516 seconds. Draft commentary records further
   attention to a person binding whose native Jira identity differed from the
   retrieved person's ID. This establishes unresolved identity work in the
   visible workflow, not its exclusive causal responsibility for the timeout.
6. At 600 seconds `_run_process` terminated each process group and raised
   `CodexCliTimeout`. Neither had a completed final message, staging result,
   validator rejection, repair or new publication. Canonical prefix parity is
   separately preserved in `timeout-canonical-parity.json`.

## Why shortening the prompt did not establish a speed improvement

Instructions/framing decreased 31.51%, but whole-task text decreased only 8.71%:
the 130,766-character source/context payload and 9,949-character schema remained.
First backend input decreased from 61,473 to 58,563 tokens, about 4.7%. That is a
smaller reduction in the model's actual initial input than in instruction text.

The model still had to identify material source meaning, reconcile old State,
distinguish intended outcomes and ownership, handle ambiguous identities, check
existing Investigations where applicable and construct one complete typed result.
The test changed wording, not these obligations or the size of final output.

The prior successful hybrid spent 139 seconds in completed reasoning intervals
and 191 seconds generating its final message. The fresh identical control spent
326 seconds in completed reasoning intervals before any final completion. This
proves substantial run-to-run variation. It does not establish whether prompt
ambiguity, different chosen lookups, service variation or their interaction caused
the additional reasoning. The draft had only about 84 seconds after its last
recorded reasoning item; a final message as long as the previous hybrid's would
not have fit, but no final-message start was retained for either failure.

## Accounting correction

The application's final `turn.completed` usage is still absent. Historical
`call-summary.json`, `comparison.json` and failure receipts are preserved unchanged.
Retained CLI metadata provides these **reported partial lower bounds**:

| Usage from completed backend requests only | Control | Draft |
|---|---:|---:|
| Input | 422,990 | 474,562 |
| Cached input, included above | 341,376 | 409,344 |
| Output, including reasoning | 11,011 | 4,370 |
| Reasoning output, included above | 10,277 | 3,373 |

Together: at least 897,552 reported input tokens, including 750,720 cached,
and 15,381 output, including 13,650 reasoning. These exclude unfinished requests
and are not complete billed totals. Cached input measures reused conversation
prefixes across backend rounds; there were no repairs in this pair.

## Diagnostic limits and next engineering target

The scoped desktop SQLite logs contain no rows for either child CLI thread;
the time-window logs belong to the parent desktop session. They cannot be used
as the failed children's network receipts. No provider stream/request-level
trace is available to classify the final silent intervals further.

The next useful target is the amount of work before finalization and the output
contract's generation burden, together with per-backend-request observability.
Review which identity/output details the trusted host can deterministically
assemble and which genuinely require semantic judgment. Keep consequential
source ambiguity explicit. A completion boundary must not force premature loss
of facts, unsupported bindings or fabricated Goals. Existing instructions already
tell settled drafts to finish; merely adding another “finish quickly” instruction
would repeat an unproven remedy. Raising the deadline or repeating this pair
would not demonstrate a simpler workflow.

This audit does not implement or qualify that redesign. No claim that another
prompt rewrite, direct provider, smaller batch or output compaction will preserve
quality and remove timeouts is established by these receipts.

## Lifecycle and preserved boundaries

Added: read-only metadata analyzer, supplemental hashed timing/partial-usage
receipt and this investigation. Updated: current position, journey, reusable
telemetry lesson and existing unqualified test gate. Modified runtime paths,
schemas, migrations, model/configuration, validators and transport: none.
Superseded: the blanket statement that no timeout token usage can be recovered;
complete usage remains unknown. Retired/deleted: none. Diagnostic consumers:
the analyzer reads retained rollouts and original event/call summaries; no active
runtime consumer is added. Historical failure/accounting receipts are not edited.
No material architectural decision was adopted, so `decisions.md` is unchanged.
Full run/heartbeat remain paused at nine batches/164 records, 220 State versions
and 43 Goal versions. All remaining semantic and full-data gates stay open.
