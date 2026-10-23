# Learning explanation checkpoint — 2026-09-21

Implemented explanation-first staging in the active native pass. The model must save its complete
source-grounded explanation before it receives publication instructions and schema. Existing
conversation JSON persists the checkpoint and its Search count. Further Search retains the text
but requires a refreshed checkpoint before publication. Acknowledged submissions remain immutable;
publication materializes the explanation and subsequent assessment together in the outcome/inquiry.

Prompt46; optional context fields and updated API snapshot; no table migration or extra provider
call. Explicit standalone/component APIs retain their prior lifecycle. Removed upfront publication
rules/schema from the native pass and its advertised submission schema; authority and admission
rules remain unchanged. Existing interrupted-session and acknowledged-recovery rules stay intact.

Predeclared live gate: same original fourth question and source cutoffs, fresh baseline clone,
gpt-5.6-sol/medium, one invocation,900-second deadline, no expected-answer hints. Evaluate actual
checkpoint use, source/chronology connections, regeneration and partner dependencies, durable
shutdown mechanism, uncertainties, and preservation through final inquiry/publication and replay.
Known-case regression, not an untouched autonomous-discovery benchmark. No automatic rerun.

## Lifecycle limits

Explanation text is provisional understanding, not newly admitted State or a relaxation of citation
requirements. Its exact checkpoint is durable even if the provider subsequently fails. Existing
unacknowledged sessions remain indeterminate; this change does not silently restart them. Old
acknowledged sessions without the optional checkpoint still recover through their existing path.
For multiple questions in one native session, later questions retain earlier conversation history,
including publication rules previously delivered. Each requires its own current checkpoint; this
provides staging, not a claim that the model can unsee prior instructions.

## Validation and live failure

The initial 74 focused PostgreSQL/native MCP/provider/application tests passed, as did focused
mypy, Ruff and the public contract snapshot. The single live session investigated the original
question, read both source families and followed the restart warning to STR-4411. However, it
could not save its explanation: the MCP server registered the new tool but the provider command
omitted it from `enabled_tools`. Submission was rejected and the session ended unacknowledged
after 363.7 seconds. No checkpoint, final inquiry or completed replay was demonstrated. Observed
State remained unchanged. This is a failed qualification, not a successful deep-learning result.

The initial MCP test directly invoked the server, bypassing the client's allowlist. The repair
adds the tool to the provider allowlist and approval configuration; the regression now checks the
actual command as well as server invocation. The frozen failed runtime and receipts remain intact.
No second live invocation was made; repaired live-model quality remains unqualified.

Private evidence: `/Users/rachinkalakheti/fyralis-company-trial-alpen/learning-explanation-checkpoint-live-20260921-01`,
including `failure.json`, `events.jsonl`, and `quality-verdict.json`.

## Cleanup and records

Removed upfront native publication instructions/schema; added checkpoint persistence in existing
conversation JSON and wired every maintained scripted native submitter. No SQL schema, migration,
feature flag, batch setting or additional model invocation was introduced. Standalone/component
entry points and historical acknowledged recovery remain deliberately supported; failed receipts
are preserved. Current context, journey, runbook, decision and reusable-lesson records are updated.
TODO has no new entry because no additional subsystem or cleanup was explicitly deferred.

After the allowlist repair, all 74 focused tests passed again. Ruff, diff whitespace checks and
the public contract snapshot passed. Test receipt: `artifacts/learning-explanation-checkpoint-20260921/tests.xml`.


Subsequent user-authorized repaired qualification completed; see
[separate live result](learning-explanation-checkpoint-live-20260921.md). The original failed
run above remains preserved. Workflow passes; the full semantic-depth gate remains unmet.
