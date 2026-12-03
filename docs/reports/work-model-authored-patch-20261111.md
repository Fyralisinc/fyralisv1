# Model-authored patch and actual runtime tests — 2026-11-11

**Passed one small synthetic code repair.** The actual model authored a new unified patch, native Work
applied it and executed the immutable eight-case suite on compiled WebAssembly, and the model wrote
the finished handover. The baseline passed1/8; the repaired program passed8/8. Company accounts stayed
disconnected. Execution took74.98s and two physical model contacts.

Review the [model-authored patch](artifacts/work-model-qualification-20261111/model-patch01/live/repair.patch),
[repaired program](artifacts/work-model-qualification-20261111/model-patch01/live/repaired-cart-total.wat),
[executed test results](artifacts/work-model-qualification-20261111/model-patch01/live/executed-tests.json)
and [model-written handover](artifacts/work-model-qualification-20261111/model-patch01/live/code-repair-handover.md).

This qualification uses a task-specific typed test binding over the existing Wasmtime sandbox. Normal
`repository.check` remains static-only. It does not install or qualify arbitrary Python/project tests.

## Requirement → affected paths → executed proof → remaining limits

| Requirement | Actual paths and executed proof | Limit |
|---|---|---|
| Work writes the repair itself | Buggy source and actual failing baseline → actual provider request → model WorkDecision → artifact.write_text → native patch original. The initial request contains neither a solution diff nor `i64.mul`. The captured model response matches the published patch bytes exactly. It changes subtotal addition to multiplication while preserving shipping addition. | A supplied formula defines the requirement; no solution patch is supplied. This is one small WAT function, not broad autonomous project repair. |
| Run actual behavioral tests | Native repository.apply → exact owned checkout → repository.test_wasm task binding → installed Wasmtime compiler/runtime → eight fresh fuel-bounded executions against immutable host expectations. All final actual values match expected values. Code/diff/test-suite hashes tie the result to the exact final bytes; tests and original source repository are unchanged. | The guest has no imports/WASI/host callbacks, zero guest memory/tables and100000 fuel per fresh instance. Tests cover the named nonnegative integer cases, not overflow, currency or full application integration. |
| Correct an expected failed attempt | Before paid contact, the native rehearsal applies an intentionally incorrect code patch, executes the failing suite, issues a new corrective patch revision, applies it, executes8/8 passing cases and completes. Seven current Wasmtime containment/correction controls pass. | This bounded correction is provider-free. The real model's first patch passes, so no actual-model correction is claimed for this case. |
| Finish accurately and preserve the result | Native completion requires actual passed=true and executed=8. The model's handover identifies defect/fix, every baseline/final result, source Evidence, commit/diff/code/test/patch identities and limits. Independent wire/source/runtime/output review passes. A fresh read-only process reopens identical Work and files with zero model/effect and unchanged native counters. | Planning/apply/test/completion are a fixed native sequence. The actual model authors patch and handover. Direct native admission; no Ask, method authoring or UI claim. |

[Source-bound native result](artifacts/work-model-qualification-20261111/model-patch01/native/receipt.json),
[actual-model result](artifacts/work-model-qualification-20261111/model-patch01/live/receipt.json),
[independent review](artifacts/work-model-qualification-20261111/model-patch01/live/semantic-review.json)
and [fresh-process proof](artifacts/work-model-qualification-20261111/model-patch01/live/readback.json).
The actual job has six native decisions/four Work tools, including two paid authoring decisions.
Its readback preserves one Work,29 Work events, four actions/16 action events and the exact artifacts.

## Scope, preparation and custody

The first zero-call rehearsal rejected the controller's `text/x-diff` argument: the native text writer
accepts `text/plain` for this patch. Corrected the artifact controller against the actual input schema,
added a two-decision no-progress stop and retained the failed bundle. Native correction then passes
through actual artifact/apply/test boundaries. No canonical application code or public contract changed.

The paid runner enforces current source, exact driver/native proof and frozen case/test inputs before
reservation and invocation. Expected test values stay outside the editable checkout. The normal model
transport and prior qualified native core remain unchanged. Added only this bounded case adapter,
verification/cleanup scripts, fixtures and receipts; no generic shell/test runner or second executor.

Two new contacts have known usage. Cumulative **75/80**, leaving **5 contacts**: Ask1, authoring/selection0,
Work A2/B1/C1. Remaining execution is **1633.112733s (27m13s rounded)**. All prior charges,
including the original exactly authorized unknown usage, remain counted; no lane transfer, reset or
reopened allowance. All allowances are closed and original authentication matches.

All three empty owned journal databases and execution checkouts are retired with native owner checks,
fresh exact database OID/zero-client checks and final absence checks. Complete model requests/responses,
source inputs, test records, code, diff, artifact originals, compact action receipts and failed preparation
remain. Tiny original synthetic source repositories remain as frozen proof inputs. Private model home/
gateway are closed/removed. Original35 database name/OID pairs, staged bytes, company data, existing hosts
and human pauses are preserved. No company account, message, migration of company data, merge, push or
deployment occurred. [Accounting and retirement](artifacts/work-model-qualification-20261111/model-patch01/result.json).

Current/journey and the reusable test-identity lesson are updated. A decision records the material WAT-only
qualification boundary. No agreed postponement or completed broader implementation warrants a TODO edit.
The real-company operating/setup gap and generic project-test execution remain unqualified.
