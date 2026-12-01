# Saved-explanation decision use — 2026-09-22

## Result

Both saved accounts supported the correct practical decision for the explicitly cued scenario:
zero nodes cannot be relied on while a controller still requests workloads; change or pause that
demand. The complete account yielded an explicit autoscaler/capacity explanation. The incomplete
account's response described environment restart and desired-state changes, leaned on sync
durability, and did not explicitly articulate the autoscaler chain. Its strict causal-coverage
result is partial, not a full semantic pass.

This test did not demonstrate a wrong downstream decision caused by the omission. It also did not
prove that the incomplete account retained the missing mechanism, that the original learner
understood it, or that the omission is harmless in another use case.

## Inputs and method

The actual incomplete source-scope native checkpoint was compared with the complete first candidate
from the previous context-exclusion diagnostic. Both were supplied verbatim, separately, to fresh
gpt-5.6-sol/medium calls. Each received the identical question:

> Nodes have been scaled to zero, but a controller still requests workloads. Will the shutdown
> hold, and what must change?

Both had only the saved account and scenario; no tools, original company sources or further
retrieval. The original controller comment was held out for adjudication. The identical wrapper
asked for a concise practical answer distinguishing documented facts from scenario deductions or
general knowledge. Accounts, wrapper, schema and protocol were frozen before calls. Actual physical
requests matched those inputs. No retries, follow-up scenarios or production calls were added.

The scenario explicitly names controller demand. Therefore a model can infer the right action
from the question and general knowledge even when its supplied account omits the original
mechanism. No account-free control was run, so dependence on the saved learning is unmeasured.
The accounts differ beyond the one omitted mechanism; one response each cannot isolate a causal
effect. This is a deliberately narrow decision diagnostic, not native product answering or an
end-to-end Learning test. The same investigator scored both outputs with arm labels visible.

## Answers and assessment

The incomplete-account answer says scaling nodes to zero alone is not durable, a controller can
request workloads and restart the environment, and desired workload state must be changed and
verified. It refers to STR-4411's configuration repair and cautions that settings depend on the
environment. That is a correct practical direction, but it does not explicitly explain automatic
capacity recreation and partly blends ongoing controller demand with future synchronization risk.

The complete-account answer explicitly says desired state can recreate workloads and cause the
autoscaler to rebuild nodes. It calls for pausing the controller or declaratively requesting zero
workloads and verifying that the parked state survives reconciliation. It too describes the source
as a documented risk rather than retelling every observed incident detail. Neither answer invents
specific unreported outcomes or generalizes a company-wide policy.

Accordingly: practical-decision gate passes for both; strict causal-explanation coverage is partial
for the incomplete arm and passes for the complete arm. Do not compress this into either “both
fully understand” or “the incomplete account caused a wrong decision.” The evidence supports neither.

## Disposition and receipts

No runtime repair is justified by this test. The original synthesis omission remains demonstrated,
while its downstream decision impact has not been shown by this highly cued scenario. Before using
another downstream test to justify engineering, it must require company-specific information absent
from the incomplete account without supplying the missing mechanism in the question; that is an
evaluation requirement, not an additional experiment executed here.

[Protocol](../plans/fyralis-v1-learning-decision-use-diagnostic.md) and
[public answers/verification](../../artifacts/learning-decision-use-20260922/verdict.json).
Private bundle: `/Users/rachinkalakheti/fyralis-company-trial-alpen/learning-decision-use-20260922-01/`.
Two calls completed in9.84 and7.27 seconds. Process receipts retain a nonfatal model-cache warning
in the first run and local rollout-path warnings; both exited0 and returned valid answers.

Added plan, report and receipts; updated current/journey. No source code, production prompt,
schema, migration, tool, configuration or test changes. Preserve prior receipts. Decisions, TODO
and learnings unchanged: no architectural adoption, explicit deferral or new causal remedy.
