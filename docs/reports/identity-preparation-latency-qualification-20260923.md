# Native identity selector latency qualification — 2026-09-23

## Result

The selector implementation **did not save end-to-end latency** in this isolated
matched 22-Evidence Alpen batch. It saved about 1.75 seconds in warm initial identity
preparation per batch and reached accepted identity about 39 seconds earlier, but the
complete selector run took **421.28 seconds**, versus **347.45 seconds** for the
current-runtime legacy-identity control: 73.83 seconds (21.2%) slower. It also used
more reported tokens and produced different identity, State and Goal outcomes.

This fails the predeclared screening requirement that the selector arm finish in at
most 90% of control wall time without a material semantic regression. Do not use this
result to resume or re-plan the paused Alpen v114 run. The planned batch-seven/eight
extension was not run after this failure. The existing selector code remains in the
active checkout as an unqualified implementation candidate; this qualification made
no runtime or database-schema change.

## Frozen comparison

Two fresh local PostgreSQL databases were cloned from the retained three-complete-
batch, 62-published-route `fyralis_alpen_native121_20260923_01` checkpoint. Both
started with the same 22 pending batch-four routes. One immutable v122 preflight
retained the prior exact prefix-84 membership and changed only its prompt version
from v121 to the active `semantic-object-state-only-v122-targeted-repair`. The
planner cannot refreeze the whole imported corpus from a database with 62 already
published routes, so this is a versioned derivation of frozen membership rather
than a new import-time planner receipt. Both copies passed read-only status checks
before execution.

The selector arm used a snapshot of the active dirty checkout. The control used
the same snapshot with `supports_identity_selectors=False` and the MCP batch parser
restored to `IdentityBatchDecisions`; that switches only the identity preparation,
guidance, wire and repair behavior back to the legacy route. Both used the same
`gpt-5.6-sol` model, medium effort, 1,200-second timeout, State/Goal contract,
database lineage and preflight. The arms ran serially. The private manifest records
source hashes and the exact two-file control ablation.

| Measure | Legacy control | Selectors | Interpretation |
| --- | ---: | ---: | --- |
| Complete command wall time | 347.45 s | 421.28 s | Selector 21.2% slower |
| Batch database time | 345.29 s | 418.96 s | Same direction |
| CLI process time | 331.57 s | 407.23 s | Selector 75.65 s slower |
| Initial prompt characters | 142,942 | 161,169 | Selector added 18,227 |
| Reported input / cached / output tokens | 764,067 / 687,872 / 13,122 | 1,180,127 / 1,080,960 / 18,713 | Selector input up 54.5%; output up 42.6% |
| Initial identity lookups | 3 | 1 | Selector needed fewer tool calls |
| Identity apply tool duration | 54.08 s | 13.04 s | Selector returned earlier |
| Identity accepted by CLI elapsed | 126.22 s | 87.16 s | Selector about 39.06 s earlier |
| First State stage at CLI elapsed | 324.58 s | 248.43 s | Selector reached stage earlier, then amended and restaged |
| Published routes | 22 | 22 | Both complete, one physical model call each |
| New State effects / Goal versions | 11 / 2 | 10 / 1 | Outputs materially differ; counts alone do not establish correctness |
| Batch identity decisions | 53 resolved | 47 resolved, 5 unresolved | Control created four named people that selectors left unresolved |

The selector request contained 112 candidate selectors and 124 prepared occurrence
rows, where control delivered no initial candidate cards. The new initial packet
therefore offset some preparation savings with larger model context. Control needed
one accepted identity submission and one State stage. Selectors also needed one
accepted identity submission, but then had a State stage, amendment, draft read and
second stage. The event stream does not separate model inference, queueing and CLI
overhead within the tool-free intervals, so the 73.83-second total difference cannot
be assigned to one component. One pair is not a latency distribution.

The five selector-unresolved mentions were Barak Shani, Light, Bibek Pandey, Aaron
Feickert and Kirk Hutchison. Its recorded reasons say an issued person candidate
was unavailable for four of them. A later read-only investigation corrected the
initial interpretation of this result: **none of those four person Objects existed
in the shared starting checkpoint**. The control created them in this batch; the
selector model treated the lack of an existing candidate as grounds to leave them
unresolved, despite having a permitted create path. Kirk Hutchison had no control
binding. This is a concrete model decision and candidate-presentation divergence,
not proof that every control creation was semantically correct. The two arms also
chose different Goals; no source-grounded Goal adjudication was performed after the
latency gate failed. These differences preclude a semantic-parity claim.

## Read-only slowdown investigation — 2026-09-23

The two runs diverged *after* selectors had already gained time. Measured from CLI
start, control reached its first State stage at 324.58 seconds and finished at
331.57 seconds. Selectors reached their first State stage at 248.43 seconds but
finished at 407.23 seconds. Thus selectors saved 76.15 seconds before the first
State stage, then spent 151.81 seconds more than control from that stage to CLI
completion, for a net CLI regression of 75.65 seconds. These are timeline
differences, not a direct measure of model compute versus provider queueing.

The first selector State stage was rejected with four canonical errors: three
`ambiguous_object[bridge]` references and one inquiry novelty error. The source
reviews used the generic word “bridge” in multiple State answers; the starting
registry contains multiple Objects with that name. The control used more specific
Bridge UI/team wording and its single State stage passed. The selector model then
amended five State candidates, but the proposed inquiry still omitted one matching
same-scope prior inquiry from its novelty review. A further lookup returned that
third inquiry. The model read the rejected draft feedback and submitted a complete
second State stage, which passed. The extra MCP tool execution relative to control
from first State stage onward was about eight seconds; most of the 151.81-second
post-stage difference sits in
tool-free CLI intervals around model continuation and repair. The receipts do not
separate inference from queueing within those intervals.

The selector prompt's `identity_sources` JSON grew from 26,138 to 44,904
characters, while its surrounding guidance shrank by 539 characters: net initial
prompt growth was 18,227 characters. Its 112 initial choices comprised 111
documents and one person, alongside 124 prepared mention rows. In the first three
meeting sources, repeated “Fortnightly Sync” document matches occupied the
candidate cards. The prepared mentions included Barak Shani and Aaron Feickert,
but no existing person card was possible because those Objects did not yet exist.
The model made only one lookup and explicitly chose unresolved for Light, Barak,
Aaron and Bibek rather than creating them; the control looked up names three
times and created all four. The larger packet and different decisions coincided
with 54.5% more reported input tokens and 42.6% more output tokens. Token totals
are conversation totals and cannot isolate prompt growth from the extra repair
rounds.

This evidence supports a proximate cause for the observed latency: the selector
run's rejected State proposal and subsequent repair erased its earlier identity
saving. The identity presentation also accompanied a meaningful output divergence in
this pair, but one nondeterministic paired run cannot prove that selectors caused
the State wording, inquiry omission or every token/time difference. Both the
identity policy presentation and State repair behavior need a fresh matched gate
after any change. The source checkpoint and historical receipts remain unchanged.

## Read-only preparation timing

On those same 22 sources and the same cutoff, three alternating-order, read-only
rounds timed `IdentityService.preview_compact` plus the selector arm's exact hinted
candidate reads. Legacy broad preparation took 2.2537/2.2372/2.3348 seconds per
batch; selector preparation took 0.4870/0.4664/0.6127 seconds. Mean batch saving:
**1.7532 seconds** (77.0% of this component). Mean candidate count per source fell
from 64 to 5.09. Cache state and local database conditions limit extrapolation to
other batches; these measurements do not include model judgment or later repair.

## Artifacts and boundary

The private directory `~/fyralis-company-trial-alpen/qualification-20260923-identity-latency/`
contains both runtime snapshots, their hashes and control ablation, the derived
preflight (SHA-256 `d5b6e50d5f3039b8ca3a3a2f6f9805369dce41cf41a8b35b4a0385d6bb1e87d3`),
read-only preparation samples, exact CLI requests/events/reviews/responses, command
receipts and logs. The source checkpoint and operator-paused v114 database were
not written. Both new clones are retained with their successful and divergent
results. No model downgrade, provider switch, migration, receipt rewrite or bulk
continuation occurred.

The measured preparation benefit is real and narrow. The current selector packet
has an end-to-end latency regression on this frozen batch and a regression in
new-person decisions. Rework the initial choice volume and the create-versus-unresolved
guidance, then repeat a fresh matched gate before making a speed or quality claim.
