# Diagnostic replay scope — 2026-09-15

Authorized: retain review arguments and repeat the same frozen case once; no speculative semantic fix.

Add: arguments in existing opt-in State review diagnostic result receipts, focused real-MCP tests,
new frozen isolated-clone replay artifacts and report. Modify: private MCP receipt production and
diagnostic harness only. Supersede: insufficient result-only recording for new diagnostic State
review receipts. Retire/delete: no runtime paths or historical artifacts. Preserve: prior failed
receipts, dirty work, review behavior, prompts, tool schemas/responses, validation, source databases.

No public contract/schema/migration/configuration change, new feature flag, background work or
persistence subsystem. Existing result sink remains optional; normal metadata logs stay content-free.
Existing source consumers are provider forwarding and diagnostic/test callbacks; additions do not
remove event or result fields. Old result-only receipts remain valid historical evidence. No dual
runtime or future cleanup gate is introduced. Review rationale is a submitted explanation, not hidden
reasoning or proof of cognition.

Proof: exact receipt arguments and error behavior via real MCP; unchanged rendered input/schema;
source/runtime hashes; one physical model invocation on a fresh clone with the old run ID, clock and
frozen request; preserve original databases, compare stored State, test call-free replay. Latest local
main is 77c95458, native prompt v78; this deliberately scoped reproduction retains the prior candidate
v80 perspective prompt and runtime. No new prompt change. No extra paid repair calls, merge or push.

## Evidence-led scope refinement after the one live replay

The recorded first draft included a mistyped owner in an unchanged response row. Staging accepted
it and locked the envelope; the model's corrected restaging was rejected, and final parsing rejected
the original typo after semantic review completed. Exact offline replay reproduced all eight tool
results; an evaluator-only substitution of the model's already-submitted correction passes parsing.

Modify question_review.normalize to enforce its existing issued-Object rule for retained response
rows before the draft is created. This is an earlier identity check, not a new semantic requirement
or fuzzy repair. Add a real-MCP retry test and offline captured replay showing rejected invalid input
does not lock a draft, corrected input can stage, and existing correction/amendments still parse.
No tool schema, prompt, database schema, migration or compatibility switch changes. Final parser
checks remain authoritative. No second paid model run; live receipt predates this narrow repair.
