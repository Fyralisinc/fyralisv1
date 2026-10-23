# Alpen artifact-ledger latency qualification — 2026-09-23

## Result

The proposed compact semantic ledger did **not** pass the latency gate. On the same frozen
22-Evidence batch four, the v114 native control completed in 497.5 database seconds; the
v116 ledger took 885.8 seconds, v117 took 599.3 seconds, and v118 timed out at 400 seconds
without staging State. Neither completed variant approached the strict 249-second matched-batch
target. This is an isolated live qualification, not a bulk-run result. The experimental ledger
path was removed from active code after the failed gates. The v115 native prompt and canonical
State staging remain; the operator-paused v114 production database was not resumed or modified.

| Arm | Outcome | Database s | CLI s | MCP calls | Reported output tokens | Initial rendered characters |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| v114 native control | 22 routes published; 7 State, 0 Goal | 497.5 | 485.9 | 13 | 12,383 | 197,815 |
| v116 ledger | 22 routes published; 8 State, 1 Goal; no abstention/partial | 885.8 | 874 | 15 | 24,983 | 144,186 |
| v117 ledger | 22 routes published; 8 State, 0 Goal; no abstention/partial | 599.3 | 587.4 | 18 | 15,684 | 144,665 |
| v118 issued-owner ledger | `CodexCliTimeout`; no batch-four publication | >400 | 400 timeout | 6 before timeout | unavailable | 144,844 |

All live calls used `gpt-5.6-sol` with medium reasoning through Codex CLI. The v118 timeout
was a deliberately bounded qualification deadline, not evidence that the model would never
finish. The changed State/Goal counts in the successful arms warrant semantic review; route
completion alone does not establish parity.

## What failed

The initial rendered prompt was about 53,000 characters shorter, but nearly all of that change
came from the separately implemented on-demand identity candidate delivery. A line-level
comparison shows `identity_sources` shrinking from 82,718 to 26,949 characters (55,769 saved),
while the ledger staging instructions grew from 625 to 2,757 characters (2,132 added).
The ledger itself did not materially shrink the initial request. The model
still had to read the Evidence, resolve identities, Search and inspect current context before
writing a grounded State/Goal proposal. In v116 its first ledger omitted two required no-change
reasons. The host rejected subsequent compact candidate and Investigation edits, generating
more full-context continuations and roughly twice the control's output tokens. v117 added
targeted repair shapes, but six full draft reads and repeated proposals with an ambiguous
`bridge` mention kept tool rounds high. The admission error concerns grounding of language;
the proposed owner field was already an issued handle, so restricting owners alone could not
resolve it. Its first State staging attempt did not arrive until 366.6 seconds. v118 restricted
writable owner choices to issued handles; its call performed two Object lookups (one invalid),
identity, Search and two Investigation lookups (one rejected), then hit the 400-second deadline before State
staging. The trace cannot partition the no-tool interval into model inference, provider queueing,
streaming or CLI handling. It does show that initial prompt size alone is a poor proxy for total
conversation time and that repair behavior must be measured end to end.
The [turn-level root-cause audit](alpen-artifact-ledger-root-cause-20260923.md) separates the
on-demand identity change from the ledger, quantifies the first-stage timing budget and
shows why repair-only savings cannot reach the proposed twofold target.

The native control's initial prompt was 197,815 characters; ledger variants were about 144–145K.
Yet v116 reported 1,403,336 input and 24,983 output tokens across the entire conversation,
versus 1,469,683 input and 12,383 output tokens for the control. v117 reported 1,355,304
input and 15,684 output tokens. These cumulative CLI counters include repeated continuations;
they should not be interpreted as the size or cost of the first request alone.

## Preservation and cleanup

The isolated databases `fyralis_alpen_ledger_20260923_01`, `_02` and `_03` remain intact.
The first two contain four completed batches and 84 published routes; the third contains three
completed batches, one retryable batch-four checkpoint and 62 published routes. Their versioned
preflights have SHA-256 digests `a1fb031423c18cba07087404104ace52c795a5b0ca79bb0d382cce5aeab483ad`,
`855e4b2b839be99972281d81b7ef4e84b7d8f4aba3012c2207d3dc621edc67b2`, and
`2e53d54181df6263329753d2f773714795284851c51f68c621940d060c1098ea`. Successful
receipts are `~/fyralis-company-trial-alpen/qualification-20260923/think-v116-ledger-batch4.json`
(SHA-256 `440e74d848d70213225b6a9ff15358a1f7d58957ff7649f1e3597c1290d6b6`) and
`think-v117-ledger-batch4.json` (SHA-256
`88f77a12b4cd857c8c3a6462ea75597590710e35aeef7ad72485829cd9eabe71`). The
`think-v118-ledger-batch4.failure.json` failure receipt has SHA-256
`6b49ab39ab5f992ec14ea46c4ced18e17a4a5ce9b2699693dd4e1a0b6401dd58`. Keep
their `.calls` directories, including the v118 zero-byte timed-out response, as failure evidence.

Removed now: the experimental ledger compiler, grouped presentation, repair schema, prompt
contract and focused ledger tests. Preserved: canonical State/Goal validators, identity and
Search tools, native v115 runtime, existing historical migrations and every qualification
artifact. No new schema, migration, provider or compatibility flag remains. A consumer search
found no active `semantic_ledger`, `artifact_groups`, `ledger_reason` or `investigation_group`
references under `src` or `tests`. Focused native State/recovery/prompt tests and Ruff passed
after rollback (41 tests); `git diff --check` passed. A broader 97-test provider selection had
one failure in `test_codex_cli_provider_runs_scientific_learning_stages`: it expects the phrase
`never raw Evidence` in the current Learning hypothesis prompt, which is absent from that
separately modified Learning path. The assertion does not exercise the retired ledger; it
remains an outstanding branch failure and is not counted as a passing gate. The paused production database
`fyralis_alpen_full_20260923_v2` remains at eight complete batches, one interrupted running
checkpoint and 150 published routes. The monitor remains paused. No claim of a twofold speedup
or readiness for bulk continuation follows from this experiment.
