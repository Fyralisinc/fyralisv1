# Why Dispatch lost a supported finding

## Which runs exposed the failure

The review searched retained evidence, summaries, and model response files in 84 Shaurya rehearsal directories. It grouped duplicate receipts from the same run and found two previous runs with this specific failure.

| Retained run | What it proved | What escaped |
| --- | --- | --- |
| `shaurya-six-workflow.gko0r7/real-01` | Dispatch saved an attributed State update. The W90 response contained a single `update_object_state` call. | This response never exercised a mixed State and inquiry proposal. |
| `shaurya-real-scenario-matrix.E3KIoe/ceo-six` | The model derived the W90 mismatch from its accepted exports. | Call 5 combined the supported finding with a new inquiry. Call 8 abstained because the repair turn could not look up the existing inquiry. The receipt recorded the missing State publication as a generic Assimilation failure. The exact response did not become a release regression. |
| `shaurya-e2e-qualification.zjgj88/ceo-live` | The CEO could read the right W90 figures from the original records. Other targeted observations were saved. | Call 3 repeated the mixed proposal. Call 4 abstained after the same unavailable lookup. The separate model-driven Puja handoff succeeded, while this Assimilation run wrote no W90 State. |
| `shaurya-assimilation-fix.031ypo` | Provider-free replay saved the W90 finding, recorded the rejected opening and preserved its original basis. One real call saved the finding and continued the existing inquiry under the same ID. | The live response used a permitted continuation. The forced unavailable-opening behavior is established by the provider-free replay. |

The first successful run established the basic write path. The two failures established that a successful CEO answer and a successful signed employee handoff gave no evidence that the separate observation was durable.

## Where the failure entered the system

The generic model transport's output schema offered `open_investigation` even when the transport had no investigation lookup callback. In both failed runs, the model returned a supported State update and an opening. The host found a comparable inquiry and correctly required novelty or reuse review. The scoped repair then asked the model to resolve that error through a lookup that the transport had never provided.

The existing repair contract makes an explicit abstention abandon the whole uncommitted response. It protects the transaction when the provider withdraws or cannot repair the proposal. The host had routed this independent optional opening into that transaction-wide decision. The later rejection path could retain siblings after some reference errors or repair exhaustion. A valid abstention for missing inquiry review finished earlier and never reached that path.

The older Rook repair reports identified the related risk of a correct raw-Evidence answer masking a lost State publication. The Rook example also involved a missing authorized Evidence binding. The Dispatch change keeps Evidence binding and canonical State validation in force. It addresses the independent inquiry prerequisite observed here. [Earlier repair analysis](rook-july17-continuation-20260908.md#interpretation-and-next-repair-boundary)

## Why verification missed it

- The six-workflow provider-free model scripted a clean `update_object_state` response. That verified routing, permissions and ordinary persistence. It never submitted the unavailable sibling action. [Rehearsal](../../tests/support/shaurya_ceo_workflow_qualification.py)
- The signed role and browser checks verified employee ownership, corrections, access revocation, and CEO readback from the source records. They could pass with no saved model-authored State for that record. [Overnight check](../../tests/support/test_shaurya_followup_morning_browser.py)
- An existing mixed-response regression rehearsed invalid reference or citation handling, with a scripted repair that dropped the rejected action. The missing-lookup response instead produced an explicit whole-response abstention. [Reference repair coverage](../../tests/semantic_loop/test_repair_routing.py)

## Changes and verification

- The model request and response schema now share the tools the transport can supply. The generic inline transport withholds a new inquiry opening from an ordinary State turn when it cannot supply the prerequisite lookup. A transport with the scoped lookup still offers it. [Transport check](../../tests/providers/test_codex_cli.py)
- The host independently admits the confirmed State evidence and records a separate rejected opening when that action is disabled or still needs inquiry review. State validation, original-source permissions and the atomic commit remain in force. A response with no supported finding never gains a State write through this path. [Publication and replay check](../../tests/semantic_loop/test_assimilation_inquiry_containment.py)
- The mixed-response and tool-contract tests now run as a required Shaurya pilot step and in the local inquiry-precision suite. The source-bound human-inquiry qualification also runs them, so its approval cannot come from an unrelated set of passing checks. [Pilot workflow](../../.github/workflows/shaurya-pilot.yml) · [Human-inquiry qualification](../../scripts/qualify_human_inquiries.py) · [Local target](../../Makefile)

The real rehearsal used signed simulated gate and receiving exports. It saved the record of 800 unloaded bags, 300 with signed acceptance and 500 pending acceptance. The existing inquiry stayed open under the same ID and received the finding. No prior run or allowance was reopened. The new GitHub check is configured in the workflow. The retained evidence covers local qualification on this candidate.
