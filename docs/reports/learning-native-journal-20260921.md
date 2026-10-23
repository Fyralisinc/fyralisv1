# Native Learning recording and longitudinal baseline preparation

2026-09-21. No live model calls or company database changes.

## Result

The default native provider runner now sends its initial prompt and completed externally emitted
assistant-message/MCP-call events to the existing opt-in content sink. Reasoning events remain
excluded; normal bounded diagnostics remain content-free. The native Learning MCP server records
arguments before execution and associates results by session and tool ordinal. This includes the
submitted explanation before checkpoint execution. Existing checkpoint/database storage is unchanged.

This improves future diagnosis; it does not fix or explain selective synthesis. Reconstruction
remains rejected, and explicit purpose remains an unproven reliability intervention.

## Validation and limits

54 focused transport, MCP and native Learning tests passed. After extending external recording to
completed MCP events, all 20 transport tests passed again. Ruff checks passed. Receipts are under
`artifacts/learning-native-journal-20260921/`.

The first run exposed three journal-consumer assertions that counted arguments as additional
results; they now explicitly count result events and assert checkpoint arguments are retained.
A fourth failure was an existing privacy assertion matching `caf` inside a random call UUID; it
now excludes call IDs when checking message leakage. No semantic runtime repair resulted.

The recording test covers 140 messages beyond the bounded progress-log limit, rejected MCP output,
reasoning exclusion and content-free diagnostics. Actual MCP tests verify argument/result linkage;
native workflow tests retain checkpoint/publication/replay behavior.

Consumer scan: company_trial's recorder and qualification script event sinks serialize arbitrary
events; no replacement contract. Injected custom runners, including run_current's runner, own their
process logging and do not automatically inherit the default runner extension. The upcoming harness
must explicitly use the instrumented runner or deliver equivalent records and pass preflight.
Do not claim all existing private runners are repaired. No historical missing transcript recovered.
Sink delivery is best-effort as before: baseline preflight/closeout must check completeness.
Observed stream timestamps may lag server events; tool ordinals establish tool ordering, not a
reconstruction of unavailable internal state. Persistence must still be read back by the harness.

## Lifecycle and next action

Added recording/test coverage and a separate bounded protocol; modified no Learning prompts,
contracts, schemas, migrations, default budgets or publication decisions. No runtime path retired,
no temporary dual architecture introduced. Historical receipts preserved. Current and journey are
updated; no architectural decision or reusable semantic lesson was established, so decisions and
learnings need no new entry. No agreed implementation deferral requires a TODO entry.

The [proposed protocol](../plans/fyralis-v1-learning-longitudinal-baseline.md) limits the new baseline
to seven physical provider calls across shutdown plus two untouched cases. It requires freezing
fixtures, purposes, rubrics and runtime before execution and scoring revision/downstream use
separately. Live execution awaits the explicit protocol approval requested in the supplied review.
