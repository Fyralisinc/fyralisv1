# Controller-demand omission investigation — 2026-09-21

The mechanism was supplied intact, and the review cited that exact source comment for another
claim. An earlier same-model diagnostic explained the controller sequence correctly. The evidence
supports inconsistent selection and explanatory compression, not missing retrieval or demonstrated
inability to understand controllers. Internal model attention and causal attribution remain unknown.

## Verified trace

In learning-coverage-review-20260921-01, diagnostic-input.json delivered_source_records[9] contains
the full STR-4409 comment ending a2277ebd...db1668. The exact JSON-escaped content appears in the
saved call-001-request.json prompt. The decisive paragraph starts at character109202 of127115;
its placement may affect attention but is not evidence of truncation. The provider completed
normally (returncode0) with valid output; no output cutoff explains the omission.

The comment contains two different causal episodes:

1. Observed shutdown failure: zeroing nodes did not hold because the FDB operator still desired
   18 pods. Unschedulable demand caused the autoscaler to rebuild three nodes. Setting skip=true
   removed that demand and zero nodes then held.
2. Future durability risk: subsequent GitOps sync would restore workloads and recreate nodes
   because the paused/zero state was not encoded in configuration.

The review's second coverage finding cites this exact comment, explains episode2, and connects
it to Terragrunt drift in STR-4060. Its revised explanation says FDB was paused, but does not
explain why that intervention was necessary or connect it to the observed failure in episode1.
It therefore preserves the outcome and future risk while omitting the intervention mechanism.
That missing mechanism matters: controller demand must stop before zeroing capacity can succeed;
configuration durability is a separate requirement for keeping it stopped later.

## Why the review could still omit it

The diagnostic asked for consequential revisions to an existing explanation, retained the original
recurring-pattern question, and cautioned against merely adding a catalog of details. Its output
selected three revisions and treated the existing explanation as substantially correct. This is
consistent with compressing related operational facts into one durability qualification, rather
than checking each observed failure and intervention. There was no requested mechanism-by-mechanism
coverage account. This is an interpretation of observable output and task framing, not recovered
internal reasoning or proof that any one instruction caused the omission.

The prior learning-reasoning-diagnostic-20260921-01/outcome.json explicitly explains18 desired pods,
three recreated nodes, skip=true removing demand, and the prerequisite before compute removal.
That prior result is evidence the same model can articulate this mechanism from the source. It is
not a matched comparison: the earlier input had18 State entries and15 sources, versus48 and14 in
the review, and task/history differed. Model variability, salience and anchoring remain plausible.

## Conclusion and engineering implication

Calling this a confirmed comprehension failure would exceed the evidence. The system does not
reliably preserve the causal detail needed to distinguish an observed operational failure, its
successful intervention, and a later recurrence risk. A generic coverage-review instruction is
not a demonstrated solution. If a repair is implemented, it should account for materially distinct
failure/intervention/outcome chains and their effect on decisions, rather than require keywords,
exhaustive fact dumping or another generic request for depth. Such a repair is not implemented or
validated by this audit. No additional model call or runtime change was made.

Current context and journey updated. No architectural decision or explicit deferral was made;
decisions, TODO and reusable engineering lessons need no update for this read-only finding.
