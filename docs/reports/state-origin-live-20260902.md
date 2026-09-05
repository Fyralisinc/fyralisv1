# State-origin live checks and Learning timeout investigation

## Verdict

The contrastive 20-signal assay passed in one live call. The fresh 200-signal pilot completed only
its first width-20 State batch, then stopped because its first Learning hypothesis request reached
the 480-second provider deadline. It did not complete 200 signals. No retry or larger run followed.

The delay is localized to the external Codex CLI request. The available evidence does not establish
whether its internal cause was generation, service queueing, transport stalls or internal retries.
The adapter loses the diagnostic stream at timeout, preventing that distinction on this run.

## Frozen execution

- Implementation commit: `665a4712`.
- Assay/qualification commit: `1ad8f6e50409d67d79da4bf68a2faf8ff25ca43e`.
- Clean isolated checkout: `/private/tmp/fyralis-state-origin-live-p6yFPK/checkout`.
- State prompt/protocol v44/v31; general Semantic v41/v18; catalog v3.
- Model: `gpt-5.6-sol`, medium reasoning; no model substitution.
- Small assay cap: three CLI model invocations; actual one. Pilot cap: 50 Semantic and 70
  Learning invocations; actual one Semantic and two Learning (including the timeout).
- Full suite and larger run remained out of scope. No provider-free preflight was executed.
- Original source SHA-256 was checked after failure and still matches
  `cba33f4a46b217cc7758ef3a0a4768e18880d4946672c09a7129bd662d7546f8`.

These counters count application-level CLI invocations, not independently observed backend HTTP
attempts. Internal provider retries, if any, are not measured by these counters.

## Small assay

Artifact directory:
`/Users/rachinkalakheti/Documents/ChatGPT/fyralis-state-origin-live-artifacts/1ad8f6e5/contrastive/live-20260902T033955Z`.

Receipt self-digest verified:
`d559ff7565b5c75882428122e3c4b0fd9f3b30486b91e7043a7c9498fe31ad79`.
Database retained: `fyralis_state_only_live_b26b20c13649`.

One scripted historical Evidence record established two existing entries without a provider call.
The actual live request contained 20 new signals. Its single call took 21.704 seconds, had 42,901
rendered characters, used no repair or Search, and passed zero-call exact replay. Raw output review
confirmed:

- Atlas deployment approval was revised to granted; rollback approval was unchanged.
- Nova gained the supported native fact that it is approved to ship.
- Orion gained an attributed delivery commitment, not a claim that delivery happened.
- Vega's routine status text and Lyra's opinion created no State.

This is narrow semantic behavior with exact binding, not production ingestion/Retrieval or live
repair coverage. No repair was needed; repair preservation remains backed by the earlier scripted
database test rather than this live call.

## Pilot timeline and request size

Artifact directory:
`/Users/rachinkalakheti/Documents/ChatGPT/fyralis-state-origin-live-artifacts/1ad8f6e5/pilot-200/live-20260902T034044Z`.

| Stage | Actual duration | Result |
| --- | ---: | --- |
| First State batch, 20 signals | 33.844 seconds | Four ADDs, no repair, complete |
| Learning discovery | 10.085 seconds | One hypothesis proposed |
| Learning hypothesis batch | 480.035 seconds | Timeout; no response |

The whole Learning checkpoint took 490.374 seconds. Its hypothesis request had only 10,443 prompt
characters: one seed, four one-entry trajectories, two distinct Project episodes, and no prior
Search rounds. Its generated schema file was 15,800 bytes while the child was alive. In comparison,
the successful State request had 54,269 rendered characters. The stall is therefore not evidence
of a growing State prompt, a many-hypothesis batch, or excess sequential application calls.

The waiting process was positively identified by PID, parent PID, working directory and schema
filename as `learning-hypotheses`. The Python parent was waiting with zero sampled CPU usage; the
CLI child had low sampled CPU and open HTTPS sockets. No response file existed while inspected.
These observations locate the wait outside the database/State pipeline, but do not show what the
remote service was doing or prove that network retries occurred.

## Why the whole pilot waited

`src/fyralis/app/companyyear.py:1211` invokes automatic Learning synchronously after the durable
State batch. The next batch does not begin until Learning finishes. This behavior existed before
the origin change. Consequently one stalled hypothesis request holds up all subsequent ingestion.
The hypothesis timeout bubbled out and ended the pilot before signals 21-200, restart, revision,
question and final quality gates.

The new origin rule also changed this engineered fixture's Learning population: only two of eight
release records in the first batch had eligible native projections (monitoring). The other six
were survey/runbook/CI/roadmap/knowledge-base projections and remained Evidence. The four retained
State trajectories describe two Projects, both with assigned rollback owners and both still
awaiting approval. That offers no contrasting outcome yet; discovery nevertheless proposed a
rollback-owner hypothesis. An Investigation/no-candidate or targeted Search may be reasonable,
but the provider returned nothing, so its intended decision is unknown. This is not proof that
the small population caused the timeout. Historical eight-trajectory quality expectations were
not relaxed or re-scored.

## Diagnostic gap and uncertainty

In `src/fyralis/providers/codex_cli.py:1656`, stdout is discarded and stderr is piped into
`communicate`. At timeout the process group is terminated; the final drain is discarded.
`_run_structured_stage` at line 292 converts the exception to a bare `CodexCliTimeout`, dropping
the captured stderr. The live Learning recorder therefore preserves prompt/start/end/error but
not first-token timing, HTTP status, stream events or reconnect/retry details. The ephemeral CLI
request did not leave a matching thread or process log in the inspected local SQLite stores.

[Official OpenAI configuration documentation](https://learn.chatgpt.com/docs/config-file/config-reference)
describes separate HTTP retry, stream retry and stream-idle-timeout controls. This establishes why
one CLI invocation cannot be equated with one uninterrupted generation, but does not establish
that retries happened here. OpenAI Docs was used to check this distinction; no configuration was
changed and no request was rerun.

The smallest recommended next change is to preserve bounded, sanitized timeout diagnostics and
record request-start/progress events. Then, with new authorization, run one bounded diagnostic
attempt of the frozen failed hypothesis. Increasing the timeout, changing models, rebuilding
retrieval or introducing asynchronous Learning is not justified as the first repair by this
evidence. None of those changes was implemented during this investigation.

## Preserved terminal state

- 20 Evidence records, one completed assimilation batch, four State ADDs, zero Search calls.
- Discovery completed; one seed remains `testing`, its Semantic run `model_inflight` and no
  terminal hypothesis response exists. All actual provider processes have exited.
- Saved cursor is 21. This is not a resume-qualified result; no stopped database was resumed.
- Database retained: `fyralis_full_e2e_100_79e24f369216`.
- `failed-receipt.json` whole-file SHA-256:
  `5b109a333bff249acd83af820e9c66aaeae8c9f3bf1a7c433c6c70e8bb809687`.
- Preserved custom dump SHA-256:
  `d03d362ad3674cbb8521e7007801dceae0b73fed8445dc348b689cf35017421c`.
  `pg_restore --file /dev/null` successfully decoded it without restoring a database.
- Added a separate read-only diagnostic export, `diagnostic-tenant-state.jsonl.gz`, SHA-256
  `c99a17d5992b420c271d141c4338b2495adac0dbd89e252f3647404db0c74b57`.
  The original failed receipt and dump were not rewritten.

No data, historical artifacts or worktrees were deleted. The isolated checkout and both databases
remain available for investigation. No further live run, runtime repair, production claim or
full-suite qualification is implied.

## Subsequent authorized diagnostic repair — 2026-09-02

The user subsequently approved the narrow observability repair above, not a live rerun. The shared
CLI runner now uses [documented JSON progress events](https://learn.chatgpt.com/docs/non-interactive-mode)
while retaining strict final-response-file admission. OpenAI Docs guided reuse of the existing CLI
event stream; no separate monitoring service or model call was added.

The pilot and directly used State runners save `provider-progress.jsonl` with per-invocation IDs,
observed timestamps, stage, start/idle/terminal records and sanitized event types. Existing timeout
failure records retain safe stderr categories/markers, byte counts and the last 32 events, including
available output drained during shutdown. At most 128 individual event rows are written per call;
15-second heartbeats remain separate from terminal model-call accounting. Raw prompts, answers,
reasoning and arbitrary stderr do not enter these new diagnostics. The existing model-call logs
retain their previous prompt/response behavior.

The deadline, model, budgets, State rules and synchronous Learning checkpoint are unchanged.
Timeout still terminates the process group, and a progress-log failure terminates an active child.
This repairs missing observability, not the unknown provider delay. CLI events may remain silent
during inference or queueing; they do not guarantee first-token visibility or expose every backend
retry. Unknown text is omitted and raw transport streams are still buffered in process memory.

Focused validation: 62 provider-free checks passed in 7.97 seconds; provider mypy, changed-file
Ruff and public-contract snapshot checks pass. A neighboring dynamic-count quality-review test
failed on both this worktree and untouched `1ad8f6e5`, so it remains an explicit qualification
issue; no evaluator change was folded into this repair. The final focused selection excludes that
failure and the current-runtime preflight gate. No live request, heavy suite, retry, timeout increase
or resumed database run occurred. Changes remain uncommitted in the implementation checkout.

## Authorized exact-request live replay — 2026-09-02

The diagnostic changes above were committed as
`19e9e0c4e06352b0fcf53b37994f465cdbd6378e`. The subsequent user-authorized replay made exactly
one application-level CLI invocation, with `gpt-5.6-sol`, medium reasoning and the original
480-second deadline. It completed in **32.992 seconds**, passing response and request-relative
validation with a **Search** decision. This is a successful diagnostic response, not a completed
Learning checkpoint or pilot.

The exact input was reconstructed from the historical failed call log. Rendering the typed
request reproduced the prompt byte-for-byte, and the schema matched the pinned historical
checkout. Input digests:

- Prompt SHA-256: `214db38ea8765ebb862cd519d79f7b0a36d62b5c6f16ae6f7ba06b9bac873835`.
- Schema SHA-256: `da4a40bf7a677b9d3861dee21c6f9359e46b2476e9358cdee88798d1fb5f4d84`.
- Typed request digest: `990eea55e17d97099f55695e74b54bc14009d88b31cee0246b0628f177e90df8`.

The model recognized that both independent Project episodes had rollback owners and were still
awaiting approval. It requested evidence about projects without owners, subsequent review
outcomes and counterexamples. This is consistent with the observed missing comparison/outcome
evidence. No Search was executed, no second model call occurred and no database was accessed or
modified by the replay harness.

Progress showed thread/turn startup near two seconds, idle heartbeats at 15 and 30 seconds, then
an agent message and turn completion near 33 seconds with process exit zero. A startup
`item.completed`/`error` event was non-terminal; the sanitized log does not retain its arbitrary
message. Stderr was 830 bytes, unclassified, without recognized retry/network markers. These
observations do not prove no internal retry happened and do not explain the original timeout.
The unchanged input completing once makes a consistently reproducible input-triggered hang less
likely; transient service conditions or generation variability remain possibilities, not findings.

New immutable artifact directory:
`/Users/rachinkalakheti/Documents/ChatGPT/fyralis-state-origin-live-artifacts/hypothesis-replay-5wwuaV`.
It preserves the harness, frozen input, raw/validated response, call/progress logs and receipts.
All ten receipt-listed artifact digests verify. Final receipt whole-file SHA-256:
`deeb47f6125897fcb77e500d2f28604e858efb9a7b082c2b6f913b36a8f7dcc4`.
Original failed-receipt and database-dump hashes still match the values above. No process remains
from this replay and no historical artifact, database or worktree was deleted.

### Adjacent quality-review test resolution

The preserved failed unit-test review has exactly one false check: `hypothesis_calls_are_batched`.
Its mock receipt omitted `automatic_learning_hypotheses_batched`, which the real runner already
produces and the evaluator correctly requires. The fixture now covers true, false and missing
values; only true passes. Those three cases plus the existing batching-adapter check pass in
0.33 seconds, and touched-file Ruff/diff checks pass. No evaluator threshold or runtime code was
changed. No full suite, preflight or 200-signal pilot was run. The next Learning/Search or fresh
pilot execution still requires its own explicitly bounded authority.
