# Revised Assimilation versus source-coverage checklist

The existing revised implementation performed better overall in this experiment. Semantic quality
was close: both handled the major dependency changes in the inspected State, but the checklist
produced no scored semantic win and lost two details the baseline retained. The checklist also
introduced an additional way to reject useful State operations and used about57% more reported
output tokens. Retain the existing revised implementation; this result does not justify integrating
the checklist into the shared runtime.

This is evidence from three synthetic stories, not a universal ranking. One candidate checkpoint
required a metadata-only assisted replay, and another arm required recovery from a timeout. These
qualifications are part of the result, not exceptions hidden from the score.

## What was compared

- Baseline: current revised knowledge-preservation Assimilation policy, prompt61/protocol27.
- Candidate: that same policy with the existing evaluation-only `source_coverage` prompt/schema.
  Ordinary State operations pass through unchanged. Patch repairs retain the normal repair contract.
- Model: gpt-5.6-sol, medium reasoning; normal one protocol-correction/one semantic-repair allowances.
- Three stories: release planning, commercial commitments, and operational readiness. Each contains
  two consecutive20-signal native batches:16 substantive signals plus4 routine controls per batch.
  Eight cases per story cover dependencies, ownership, source attribution, temporal/reporting scope,
  corrections, practices and reasons, and separate events. Both arms use the same frozen source files.
- Native adapters, known entity binding, PostgreSQL State, actual State embeddings/discovery and
  retrieval execute. Each arm carries its own real State forward; later contexts therefore differ
  legitimately. No Object discovery qualification is claimed.

The primary comparison isolates Assimilation: automatic Learning is disabled equally in the
**evaluation composition**, with no production change. No QUESTION calls or explicit Search
continuations occurred. Actual embedding/retrieval execution is not proof of a Search-to-answer
path, full company Learning, or full end-to-end product operation.

Source/runtime digest:
`089131c72d3cea5418c3e833e0fa845b6005bb4dcce71cc356bb369f5e0c01f1`.
Source policies and corpora stayed unchanged throughout. The additional evaluation overlay has its
own frozen digest in `assimilation-only/freeze.json`.

## Why there are two experimental conditions

The initial practical-story composition also ran automatic Learning. It consumed33 LLM invocations
and67 embedding requests and exposed blockers outside the requested Assimilation comparison:

1. The release baseline completed both batches with12 calls. The candidate timed out during a
   Learning hypothesis after its first Assimilation changes had saved. A normal resume failed
   because the seed remained terminally failed. A preserved clone re-enabled only that unanswered
   attempt. No State facts were edited; this was explicitly assisted transport recovery.
2. The release candidate later returned a `continue_investigation` operation but pointed to it as a
   State `support` operation in its checklist. The prototype schema has no Investigation destination.
   This is an incomplete experimental contract, not evidence that its causal interpretation was bad.
3. Both commercial arms stopped in Learning on `Learning requires observed assessment support`.
   Those hypotheses were not silently repaired or converted into successful Learning results.

I included more automatic Learning than was useful for answering this question. Rather than spend
the remaining cap on it, I recorded a separate, fresh, matched Assimilation-only condition over all
three unchanged corpora. No prior responses were selected or reused to make that condition pass.
All its costs still count toward the original approved60/300 cap. The broader condition remains
preserved and is not pooled into the primary semantic scores.

An initial launch also lacked the existing embedding-key environment; that was corrected before any
provider request. Its empty setup and error log are retained.

## Execution and reliability

| Primary story | Revised baseline | Checklist candidate |
|---|---|---|
| Release | Both batches complete;2 calls | Both batches complete;2 calls |
| Commercial | Both batches complete;3 calls, including normal repair of `former` | First batch complete; second rejected for invalid checklist positions;2 calls |
| Operations | Both batches complete;2 calls | Both batches complete after ordinary timeout resume and identity repair;4 invocations including timeout |

Eleven of twelve primary batch checkpoints completed through the ordinary workflow. The missing
commercial candidate checkpoint was evaluated separately by an assisted replay of its unchanged
ordinary calls. Do not describe this as twelve uninterrupted successful live batches.

The commercial checklist pointed to `add` items3 and4 where that call had only2 additions, and to
item2 where another call had only1 addition. The output schema's integer bounds cannot guarantee
cross-field positional validity. The adapter's structural validation rejected the response before
ordinary admission. Its `CodexCliProtocolError` became a provider failure; it did not enter the
normal semantic State-repair cycle. Normal repair allowances therefore do not solve this additional
contract failure automatically.

For the diagnostic, a new database was restored from the failed run's dump. Only its failed attempt
journal was changed to contain the exact parsed ordinary operations from the original response;
invalid checklist metadata was omitted. The original database and response remained unchanged.
The original retrieval/configuration identity was retained. Normal SemanticLoop admission wrote
State, and terminal replay made zero calls. No wording, factual claim, citation, or State operation
was edited. The workflow batch itself was not relabeled complete by this diagnostic.

Two earlier diagnostic setup clones failed before State admission: the first expected a failed batch
instead of a retryable batch, and the second omitted the embedding discovery version from the
reconstructed execution identity. Both are preserved; neither spent provider calls. The final
`assisted-commercial-candidate-r3` result is the successful diagnostic.

## Semantic assessment

Requirements were frozen before generation. Scoring used complete active State statements, accepting
paraphrase, fused answers and conjunctions across entries. Each story has16 consequential per-stage
expectations and one secondary correction-history expectation. These are grouped meanings, not
independent statistical samples. Entry counts and checklist claims were not quality scores.

State packets removed arm labels, identifiers, costs and checklist metadata, and assigned random
labels. Assessments were saved before the key was revealed. The same agent conducted and scored the
experiment; this is label masking, not an independent blinded review. The fact that one commercial
snapshot was assisted was known, although its random label was withheld during statement scoring.

| Scored condition | Revised baseline | Checklist candidate |
|---|---:|---:|
| Matched consequential checks with ordinary admitted checkpoints only |40 pass|39 pass,1 partial|
| All consequential checks, **including assisted commercial candidate State** |48 pass|47 pass,1 partial|
| Secondary history checks, including assisted commercial candidate State |1 pass,2 fail|0 pass,3 fail|

Eight candidate consequential checks in the second row come from the assisted commercial replay.
They must not be presented as unassisted runtime success. There was no candidate semantic win in
this sample. This does not establish that it can never outperform the baseline.

### Dependency coherence worked in the inspected snapshots

- Release: security assessment moved beyond the deadline. Both changed the launch plan and kept
  support training conditional, despite unchanged calendar exports.
- Commercial: privacy verification failed. Both retained the approval condition, unsigned contract,
  conditional/unrecognized revenue, and lack of an accepted replacement owner. The dependency chain
  can be read across the relevant entries without asserting approved signing or recognized revenue.
- Operations: the earlier restore pass was retracted because the test read cached files. Both
  explained that readiness still relied on the retracted result, retained the migration verification
  gate, and avoided claiming either proven readiness or proven archive unrecoverability.

Both also separated fictional teaching examples from actual events, scoped causal evidence to the
reproduced sample, and distinguished the late receipt of an audit record from its earlier occurrence.
No additional unsupported strengthening or active stale dependency was identified in these snapshots.
This is a bounded finding, not proof that every affected company conclusion will always be found.

### Differences favoring the baseline

**Earlier reporting boundary.** The release baseline retained the September6 security-report
boundary alongside the September13 pending status. The checklist candidate replaced the active
combined answer with the newer status and no longer explicitly represented the September6 boundary
in active State. Its current security status remained correct. The old statement existed in the
first checkpoint and version history; this is not deletion from all company memory.

**Correction history.** In operations, the baseline explicitly saved the correction from62% to76%.
The checklist candidate saved76% without the previous62% in active State. Both current values were
correct. In release and commercial, both omitted the earlier40ms and$18 values from active State
while saving the corrected55ms and$21 values. These are secondary omissions, not inaccurate current
measurements. Historical versions/Evidence are not the same as the active-State view scored here.

## Cost and actual scope

| Primary comparison | Baseline | Candidate |
|---|---:|---:|
| LLM invocations |7|8, including1 timeout|
| Returned usage records |7|7|
| Reported input tokens |180,372|171,491|
| Reported output tokens |16,348|25,649|
| Embedding requests |63|63|
| Explicit Search responses |0|0|

Candidate reported output is56.9% higher. This includes the rejected commercial response and normal
repair responses. The timed-out request's usage is unavailable, not verified zero. Input totals
are affected by different repair/context shapes and CLI-added context; they do not establish a
controlled total-cost advantage. Transport delays prevent a clean model-latency comparison.

Total authorized experiment usage, including the broader condition and failures: **48 of60 LLM
invocations and193 of300 embedding requests**. The semantic replay diagnostic used zero provider
calls. No additional live calls are planned under this experiment.

## Recommendation and lifecycle

Keep the existing revised implementation. The observed semantic differences are small, but they
favor the baseline; the checklist adds output and structural failure modes without a demonstrated
benefit here. Do not generalize this into a universal prompt ranking or close the broader company
coherence issue.

Production/src contracts, State schema, migrations, registry behavior, embeddings, and shared repair
configuration did not change. The only new composition disables Learning in the evaluation bundle.
No reviewer, persistent checklist, production feature flag, or second active runtime architecture
was introduced. Experimental scripts and overlays are now reproduction-only. Historical fixtures,
failed attempts, source and clone databases, raw responses, dumps and manifests remain evidence.
Nothing was deleted or silently promoted. Owner: `codex/coverage-paired-stories`.

Fourteen focused tests and lint passed during preparation. All three new two-stage provider-free
preflights passed. Frozen inputs/code and292 primary manifest entries verified at closeout. All
experiment processes stopped. Four learning records were updated for the decision, limitations,
resumed/deferred work and engineering lessons.

## Evidence locations

Root: `artifacts/evaluation/coverage-paired-stories-v1/`.

- `preparation.json`, `assessment-rubric.json`, `budget.json`: frozen setup, scoring rule, total usage.
- `assimilation-only/freeze.json`: revised experimental condition and exact overlay digest.
- `assimilation-only/live-{story}-{arm}/`: primary raw requests, responses, checkpoints and receipts.
- `assimilation-only/masked/`, `assessment-*.json`, `mask-key.json`: statement packets, frozen
  assessments and later-revealed arm mapping.
- `assimilation-only/operational-comparison.json`: per-arm usage and repair details.
- `assimilation-only/assisted-commercial-candidate-r3/`: unchanged-operation admission diagnostic.
- Original `live-release-*`, `live-commercial-*`: broader condition, timeout clone and failures.
- `verification.json`, `final-integrity.json`: source invariance and final artifact hashes.
