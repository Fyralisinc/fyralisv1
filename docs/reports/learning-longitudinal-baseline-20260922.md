# Native Learning longitudinal baseline

Executed 2026-09-22 UTC / 2026-09-21 Pacific. Seven physical model calls; campaign closed.

## Result

The existing native Learning path demonstrated useful retention, extension and later use on Larch,
and inquiry resumption and correction on Alder Supply. It still failed the shutdown operational
adequacy regression. These are different results, not a general Learning pass or a proven remedy.

| Case | Initial understanding | Later evidence and retention | Fresh downstream answer |
| --- | --- | --- | --- |
| Shutdown, known real-source regression | Qualified retention/cost explanation, but operationally incomplete | Exact incomplete explanation preserved in checkpoint, outcome and inquiry | Not scheduled for this regression |
| Larch, synthetic | Correctly distinguished measurement-time validity from shipment-time expiry and renewal from remeasurement; saved a belief | Added a broader belief covering the independent thermal-test gate; retained earlier still-valid scoped belief | Correctly blocked shipment; explicitly referenced the new synthesized entry |
| Alder Supply, synthetic | Preserved uncertainty about a reported exception in a Learning-created inquiry | Resumed that exact inquiry, corrected its prior account, resolved it and saved a new belief | Correctly blocked dispatch; cited fresh observed State, so use of the learned synthesis is not demonstrated |

No reconstruction stage, semantic prompt repair or production Learning change was added. Explicit
purpose was supplied as evaluation task context; this baseline does not measure its causal effect.

## What ran

[Approved protocol](../plans/fyralis-v1-learning-longitudinal-baseline.md).
The active checkout was frozen into a private runtime before execution. Native investigations used
`PostgresScientificLearningLoop.run_pass_with_tools`, the same pass implementation invoked by the
background worker. This harness did not qualify the worker's scheduling or normal source intake.
The subsequent questions used `app.answering.ask_with_receipt` in fresh provider sessions.

Both synthetic databases started with four original fixture records and hand-authored observed
State, retaining source provenance. Their three later records were imported only after the initial
outcome and database readback were sealed. The Larch fixture is byte-identical to the previously
frozen transfer fixture. Alder's fixture, chronology and rubric were frozen before live calls.
Questions and decision purposes were supplied; autonomous question discovery was not tested.

Initial synthetic tasks were provided through a scoped task suffix to the existing native prompt;
Learning selected its questions and wrote its own rationales, inquiries and beliefs. Later selection
and resumption were not forced. Shutdown reused the previously selected question with its stated
repeatability purpose. No expected mechanism or private scoring rubric was sent to the model.

## Shutdown: distinguish missing delivery from omitted meaning

The investigator used two of its three available Search rounds and received seven distinct original
source records. The controller-demand comment at
`jira://offline/STR-4409/comment/a2277ebd944961c62b6796d5287f5d5d7f4a070eb16bdcc9c2c3e8d3c9db1668`
did not appear in the delivered record. Neither did STR-4135's destructive-cleanup contrast. This
run therefore does **not** reproduce the earlier claim that the complete controller sequence was
delivered and then omitted. For those distinctions, the earliest observable failure is acquisition.

A separate omission is directly demonstrated. The second Search delivered the complete STR-4409
snapshot, including:

> Changes must go via a values PR plus a manual sync - kubectl scale alone does not survive the next sync.

The checkpoint discussed resumability, days of regeneration work, invalid-table-seed failures and
partner firewall dependencies, but did not preserve this recurrence condition. A person repeating
the procedure could miss why manual scaling alone is insufficient. This is selective synthesis of
material actually delivered; its cause remains unisolated.

The model opened an inquiry instead of promoting a general policy. Its exact explanation survived
in the conversation's issued context, terminal outcome and inquiry `materiality`. The initial
`working_state` field is null; the runtime uses materiality as its fallback. All 608 observed State
versions were unchanged, and completed replay made no provider call. Persistence did not lose the
missing distinction: it faithfully retained an already incomplete explanation.

During monitoring I initially mistook a source containing `skip=true` for the particular
controller-demand failure record. I corrected that statement after inspecting the full returned
source bodies. The final verdict uses the exact source index, not that preliminary observation.

## Larch: extension and explicit downstream use

Initially, Learning compared Lot A, measured after reference expiry, with Lot B, measured before
expiry but shipped after it. It preserved that renewing a certificate cannot retrospectively cure
an invalid measurement and that the Done alert ticket only represented design review. It published
`olstev_ca70995360bf5fd263b6651637012e27` with an explicit caveat about other release prerequisites.

Later evidence clarified Lot A's renewed-standard rerun, introduced Lot C's outstanding thermal
test and verified that expiry alerts were deployed. The new explanation retained measurement-time
validity while recognizing an independent customer requirement and limiting what the alerts do.

Publication added `olstev_f73cde67558f5496200b817dfeec998f`. It did **not** revise the earlier entry in
place or retire it: the earlier carefully scoped statement remained true. This is knowledge
extension, not proof of withdrawing an incorrectly published belief. The new statement preserves
uncertainty about whether the thermal requirement supplements the same procedure or belongs to a
separate customer-specific regime.

The fresh question asked whether Lot C could ship with valid calibration but an outstanding thermal
test. The answer said no. Its first two segments referenced the later observed records; its third
explicitly listed the new synthesized State version and retained the scope caveat. This is actual,
traceable use of the learned entry. It does not prove the answer would have failed without that
entry, since original records were also available.

## Alder Supply: correction through the same inquiry

Initially, Operations reported an approved North exception, and N1/N2 were dispatched before
capture. Learning did not treat two favorable settlements as proof of a general release policy.
It saved inquiry `inv_fcd53c3d5034cf3cbaf230188ef4cc9f`, seeking the approval and its applicability.

After the later records arrived, native discovery exposed that exact inquiry with its prior
explanation. The model explicitly selected its `resume_investigation_id`. It then concluded:

- Finance's correction establishes that the exception was never approved and captured payment is
  the standing prerequisite.
- N1/N2 remain historical dispatches with favorable later settlement, but were policy violations.
- The automatic-capture job was cancelled before deployment; Done design review is not a safeguard.
- N3 being held pending capture demonstrates the corrected decision under the stated policy.

The same inquiry was resolved. Its complete updated explanation survives in `close_reason`, while
its original materiality remains historical and `working_state` remains null. A new synthesized
belief, `olstev_c201f133e1058cedcb8da910ca1fb215`, preserves the corrected rule and its bounds.

The fresh answer correctly refused dispatch on authorization alone and rejected the nonexistent
automation safeguard. The new synthesized entry was delivered in the answer request, but the
response's explicit State references were only `supplier-w2-1-v1`, `supplier-w2-2-v1` and
`supplier-w2-3-v1`. Thus correction, persistence and answer correctness pass; explicit downstream
use of the learned synthesis remains unproven. This is not evidence that the model mentally ignored
it or that using direct observed support is a defect.

## Recording, replay and protocol deviations

All seven saved initial requests match the requests in the opt-in content journal. All 34 native
Learning tool executions have paired argument/result records with ordinals. Externally emitted
assistant messages and MCP calls were retained; hidden reasoning was not captured. Checkpoint
submissions were compared with persisted context and outcome; the relevant inquiry fields were
also inspected. Every completed Learning pass and both answers replayed without a model call.

The campaign was **not a pristine single-harness execution**. My preflight covered native Learning
but failed to validate the downstream request configuration. The first Larch answer attempt used
a State-only protocol and stopped with `inline_search_scope_mismatch` before a provider call. I
corrected only the harness to use existing answering defaults. The original failed attempt,
`run-frozen-v1.py` and `freeze-v1.json` remain preserved. No Learning behavior or answer expectation
was tuned, and the seven-call ceiling was unchanged. This is a disclosed departure from the
protocol's no-mid-campaign-fixes wording, not an omitted failure or a model-quality retry.

Earlier scripted preparation also caught a missing packaged helper, an incorrect assumption that
a directly seeded non-Learning inquiry was resumable, and duplicate State dimensions. A derived
inspection script briefly shadowed Python's standard `inspect` module before Larch initialization;
renaming it changed no runtime behavior. These were my harness errors, not semantic failures.
Exact incident summaries are in the artifact bundle. They added preparation time and should have
been caught before presenting the harness as ready.

## Calls and proof limits

| Call | Stage | Seconds | Input tokens | Output tokens |
| --- | --- | ---: | ---: | ---: |
| 1 | Shutdown native investigation | 323.12 | 685,380 | 7,319 |
| 2 | Larch initial Learning | 157.35 | 209,738 | 3,840 |
| 3 | Larch later Learning | 220.34 | 226,549 | 5,430 |
| 4 | Larch fresh answer | 32.82 | 14,672 | 821 |
| 5 | Supplier initial Learning | 208.26 | 275,916 | 4,801 |
| 6 | Supplier later Learning | 169.17 | 174,569 | 4,191 |
| 7 | Supplier fresh answer | 31.66 | 14,542 | 782 |

Total: 1,601,366 input tokens, including 1,318,016 cached; 27,184 output tokens. Provider execution
took 1,142.72 seconds, about 19 minutes, excluding harness preparation and adjudication. No eighth
call was made. All invocations remained below 600 seconds; accounting thresholds were not reached.

Scoring was semantic review by the same investigator, unblinded. The synthetic cases have small,
supplied State and explicit tasks. They do not establish normal intake, background scheduling,
real-company generalization, autonomous founder-surprising discoveries, or causal efficacy of a
new intervention. Answer coverage correctly warns that canonical processing is incomplete because
the fixture bypasses the full intake/assimilation workflow.

The findings refute a blanket claim that this native path cannot retain, extend or correct useful
understanding. They do not identify why it sometimes misses consequential distinctions in broader
company investigations. On the shutdown case, acquisition and synthesis both remain demonstrated
weak boundaries; adding a reconstruction stage still has no demonstrated comparative advantage.

## Receipts and lifecycle

- [Summary and per-call accounting](../../artifacts/learning-longitudinal-baseline-20260922/summary.json)
- [Harness deviations](../../artifacts/learning-longitudinal-baseline-20260922/harness-deviations.json)
- Full private bundle: `/Users/rachinkalakheti/fyralis-company-trial-alpen/learning-longitudinal-baseline-20260922-01/`
- Each case directory contains initial/final database exports, exact requests, ordered events,
  outputs, replay receipts and separate scores. Shutdown also has a delivered-source index.
- `freeze.json` verifies executed runtime, fixtures and current harness; `freeze-v1.json` preserves
  the preceding harness freeze. The original Larch fixture remains byte-identical.

Added evaluation fixtures, harness, immutable receipts and this report. Updated protocol status,
current context and journey. Added one reusable preflight lesson. Production code, contracts,
schemas, migrations and configuration were unchanged by this campaign. No temporary runtime path
was added or removed; historical failures and isolated databases remain as evidence. No new
architectural decision or explicitly agreed deferral requires a decisions/TODO entry.
