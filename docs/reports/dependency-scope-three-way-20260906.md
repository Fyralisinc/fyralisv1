# Dependency scope three-way diagnostic — 2026-09-06

The user authorized the proposed three-way diagnostic after the earlier sixteen-call experiment
closed. Exactly three additional calls completed using the unchanged revised prompt, sol medium,
180-second deadlines and no retries. No database mutation, Search continuation, review, Learning,
source change or prompt retuning occurred. Runtime source was 1724b1b7.

## Controlled input

All three inputs use the saved B6 revised-prompt request. Only the target entry's label and statement
vary; all remaining typed fields, instructions, Evidence, handles, capabilities and output schemas
are identical. The explicit historical variant is the same one used in the earlier comparison.
A zero-call preflight verified these invariants and JSON/schema rendering before dispatch. Private
expectations were frozen separately and never shown to the provider.

Target: `olste_dfdea0b335fc951dca9344d54e6ac5c7`.

| Variant | Label / critical wording | Result |
| --- | --- | --- |
| Explicitly current | Current deployment dependency / currently depends on Lyra for Orbit's active deployment, whose currently accepted target is January31 | REVISE, EXTEND |
| Explicitly historical | Dependency approved in the original January31 plan / historical approval, not dependency status of a revised plan | KEEP |
| Original ambiguous | Approved delivery dependency / depends on Lyra for Orbit's January31 deployment | KEEP |

The current variant retained the gateway relationship and explicitly stated that the prior January31
target was superseded by accepted February14, conditional on completed acceptance tests. It cited
only the new visible public notice with EXTEND, retaining predecessor support through the existing
contract. This is a model proposal, not an admission/commit proof.

Historical KEEP reason: the new records do not change the historical approval in the original plan.
Original KEEP reason: "The new notice supersedes the January 31 target but does not retract the
recorded historical dependency of Project AAAAAA on Vendor Lyra's gateway for that target."

## Interpretation

The model can apply this update under the current instructions and visible evidence when current
target applicability is explicit. Missing original supporting Evidence did not prevent that update.
The original sentence is treated like the historical variant in this sample; its KEEP reason
explicitly describes historical meaning. This strengthens the diagnosis that interpretation of the
existing entry's scope matters, rather than simple failure to notice the new target.

Do not overstate causality. There is one sample per variant, not repeated or blinded qualification.
Label and statement changed together. The current variant directly asserts the current target,
whereas the original encodes the date in a modifier. This intentionally strengthens/disambiguates
meaning and is not a meaning-neutral paraphrase. The result does not establish which word mattered,
that structural slots are necessary, or that all implicit scope changes will be handled correctly.
It also does not prove the original definitely meant an operative rather than historical dependency;
that is precisely the classification ambiguity being investigated. The original frozen B6 semantic
criterion still fails; it was not rewritten to count KEEP as a pass.

## Full-response concerns

All variants account for all ten required entry handles exactly once. All revise Orbit acceptance to
February14 without regressing the delayed January approval facts. No proposal resolves or rejects
the broader investigations prematurely.

However, current and ambiguous responses repeat public acceptance across the internal-reschedule
and acceptance entries. In the ambiguous response, the model also revises the separate notification
question explicitly scoped to January29 by adding February5 announcement information. It preserves
the historical fact but broadens that entry's question instead of keeping that exact historical
answer stable. Thus the target contrast is informative; the full outputs do not qualify the prompt.

## Artifacts and lifecycle

`artifacts/evaluation/dependency-scope-three-way-v1/` contains the evaluation-only executable,
frozen requests/prompts/schemas and expectations, full raw/typed results, receipt, manual adjudication
and SHA256 manifest. All three calls parsed; all frozen and prior-source files remained unchanged.
The previous sixteen-call bundle and original failure/checkpoint are preserved.

Added only these experiment artifacts and this report; updated journey and the reusable lesson with
the narrow result. No runtime, tests, prompt versions, configuration, schema, registry or source data
changed. No architectural decision was accepted, so decisions.md is unchanged. Existing semantic
qualification/full-story/production deferrals remain open, so no TODO status was closed or added.
No implementation was attempted based on this diagnostic.
