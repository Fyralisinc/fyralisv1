# Investigation Frontier live review — 2026-08-13

## Reviewer verdict

Fyralis now has a real, durable, noncanonical middle state between discarding Evidence and creating
a Proposition. The live model opened an investigation, future Evidence repeatedly reactivated it,
the model used Search, and the question remained outside canonical Memory and answer authority.
That is the central system-mechanics claim the implementation needed to prove.

The run did **not** prove that the frontier improves semantic compression. One open question became
a recurring semantic attractor: it activated 29 times, remained unresolved, and was associated with
57 Memory actions and 27 multi-Evidence Propositions. The run eventually entered another
over-materialization regime. Fyralis stopped itself safely after 700 signals, before the authorized
1,000-signal cap, because two consecutive quality windows failed.

The correct conclusion is therefore narrow:

> The Investigation Frontier is real, bounded, replay-safe and authority-safe, but its current
> live-model policy is not selective enough to deliver the intended stable middle state.

No further live run should be forced through the quality gate. The retained v9 evidence should be
used to design and prove one small selectivity correction first.

## What changed before this run

The implementation deliberately reused the existing system:

- two noncanonical tables under `semantic_runs`;
- one `PostgresInvestigationStore` for activation and idempotent effects;
- one model operation for opening a question;
- opaque investigation handles in the existing Semantic Loop prompt;
- existing Evidence/Object bindings for activation;
- existing Search for historical research;
- existing trusted Memory admission for any canonical synthesis;
- existing semantic journal for replay and crash recovery;
- existing Evidence access compartments for investigation visibility.

It did not add a hypothesis graph, background worker, new Retrieval domain, fuzzy question merger,
candidate-fact store or automatic Proposition writer.

The stabilization prerequisite also shipped:

- local grammatical pronouns no longer become fake unknown Objects;
- action-local Person identity still fails closed;
- repair topology is measured from durable attempts;
- the provider receives a compact projection of the unchanged trusted request;
- exact rendered prompts stop before a physical call above 60,000 characters;
- trailing five-batch semantic-quality windows stop persistent over-materialization;
- every preflight rejection terminalizes both its Semantic journal and owning workflow.

## Proof sequence

### Provider-free gate

Current bytes passed:

- Ruff formatting and lint;
- strict mypy over 106 source files;
- architecture and public-contract checks;
- I0 through I10;
- all 507 repository tests.

This proves deterministic mechanics and authority boundaries, not live-model selectivity.

### v7 — missing workflow consumer

The first post-frontier attempt durably processed 280 signals and correctly returned
`completed_with_investigations`. The downstream assimilation status classifiers did not recognize
that new valid terminal disposition. The failed bundle and database were preserved. The smallest
fix added the disposition to both success classifiers and exact batch-accounting validation.

### v8 — prompt headroom and journal closeout

The next fresh attempt crossed the v7 boundary, then stopped after 440 signals when a Search
follow-up rendered 60,053 characters. No physical call began for that turn. Closeout inspection
found the workflow settled but its Semantic run still active because follow-up preflight occurred
outside the journal terminalization edge. Current bytes now terminalize the run before propagating
the typed preflight failure, and a focused PostgreSQL replay test proves it.

### v9 — live quality result

The final fresh attempt retained the 60,000 hard limit and used the existing configuration field to
reduce bootstrap context from 40,000 to 35,000 characters. Search remained capped at eight results
and 8,000 characters. No runtime or authority rule changed for this calibration.

v9 crossed both earlier failure boundaries and stopped normally at the semantic-quality gate after
700 signals.

## Frozen v9 identity

| Field | Value |
|---|---|
| Execution | `open-live-frontier-v9-gpt-5-6-sol-medium-cap1000-20260813` |
| Bundle | `artifacts/evaluation/companyyear-executions/open-live-frontier-v9-cap1000-20260813` |
| Model | `gpt-5.6-sol`, medium reasoning |
| Partition | open |
| Signal cap | 1,000 |
| Actual durable signals | 700 |
| Next ordinal | 701 |
| Run status | partial |
| Runtime digest | `13f232d2c87bfe461ad65a327e2e8d7a7a5f8af0557f6a2110f3e033b24c5372` |
| Configuration digest | `c08a6286b501ae93a3c512b9c0e81573e5bd9d48ca9660767b962dc55632f4f3` |
| Database | `fyralis_companyyear_0ec3b85937bf` |
| Runtime receipt | `receipts/runtime-000701-811e847a74b4.json` |
| Failure receipt | none |

`completed_at` is intentionally null because this is a valid partial corpus checkpoint, not the end
of the 52,047-signal partition.

## Ingestion and identity results

| Counter | Result |
|---|---:|
| Native records read | 700 |
| Evidence appends | 700 |
| New Evidence rows | 690 |
| Duplicate deliveries | 10 |
| Assimilation routes | 683 |
| Reconciliation routes | 4 |
| No-semantic routes | 13 |
| Object bindings | 2,744 |
| Source-native bindings | 686 |
| Name-based bindings | 2,058 |
| Ambiguous bindings | 0 |
| Unresolved bindings | 0 |
| Registered native author references | 675 |

The source-native identity work behaved ideally. Identity did not cause the semantic failures or
the quality stop.

## Semantic and provider results

The real-model adapter made 72 physical calls:

- 56 returned schema-valid responses;
- 16 failed as `CodexCliProtocolError`;
- 20 valid responses requested Search;
- 36 valid responses finalized a turn;
- no call exceeded the frozen physical-call limit;
- no oversized request began a physical call.

The 52 terminal Semantic runs were:

| Disposition | Runs |
|---|---:|
| Completed with writes | 14 |
| Completed with investigations | 11 |
| Completed no change | 8 |
| Failed retryable | 16 |
| Abstained no write | 2 |
| Answered | 1 |

Six assimilation batches ended failed and 29 completed. Four reconciliation scopes completed with
zero reconciliation failure. Provider protocol failures were isolated; they did not produce partial
Memory commits or active journals.

## Prompt behavior

The 35,000-character bootstrap setting created enough Search headroom without weakening the exact
60,000-character hard limit.

| Metric | Result |
|---|---:|
| Maximum rendered prompt | 58,313 characters |
| Total rendered input | 3,392,269 characters |
| Estimated input tokens | 848,096 |
| Estimated output tokens | 9,528 |
| Total model latency | 1,292,031 ms |

The retained prompt-component receipts show that visible Evidence and Object/source context remain
the dominant semantic inputs. The compact provider projection saved about 1.48 million characters
relative to the full journaled requests over the run.

## Investigation Frontier behavior

The model opened one question at Evidence sequence 126:

> Is Vendor 568342 actually blocking Project 285691, and has an accountable owner confirmed or
> rejected that dependency?

At closeout it remained open. Its last matching and evaluated Evidence sequence was 690, its lazy
expiry watermark was 5,690, and its final decision was `keep_open`.

| Frontier metric | Result |
|---|---:|
| Investigations opened | 1 |
| Activations | 29 |
| Object-overlap activations | 21 |
| Lexical activations | 29 |
| Keep-open effects | 18 |
| Resolved | 0 |
| Rejected | 0 |
| Expired | 0 |
| Evidence marked as investigation contribution | 260 |
| Searches from activated contexts | 12 |
| Memory actions from activated contexts | 57 |
| Multi-Evidence Propositions from activated contexts | 27 |
| Open backlog at closeout | 1 |

This proves the middle state exists. It also identifies the next weakness: activation and model
policy allowed one unresolved question to exert too much repeated pressure toward canonical Memory.
The telemetry establishes association, not automatic causal proof, but the concentration is strong
enough that another unchanged canary would not be justified.

## Memory shape

The live database contains:

- 68 total Propositions;
- 67 current Propositions and one superseded predecessor;
- 67 `remember` actions and one `replace` action;
- 14 atomic Memory commits;
- no retirements;
- 36 single-Evidence Propositions;
- 22 two-Evidence Propositions;
- 8 three-Evidence Propositions;
- 2 four-Evidence Propositions.

Multi-Evidence synthesis improved substantially compared with the prior record-copy regime, but it
did not by itself ensure selectivity. A multi-Evidence Proposition can still be low-value or too
local to deserve canonical Memory.

## Quality-window analysis

The run was initially sparse:

- the early windows retained zero routine Evidence;
- the first isolated Memory action appeared in the 121–140 batch;
- one six-action batch appeared at 241–260;
- routine retention stayed near zero through the middle of the run;
- a two-Proposition multi-Evidence batch at 401–420 did not trigger the gate.

The regime changed after ordinal 560:

| Batch | Actions | Multi-Evidence Propositions | Routine Evidence used as basis |
|---|---:|---:|---:|
| 561–580 | 4 | 3 | 10/20 |
| 581–600 | 7 | 5 | 14/19 |
| 601–620 | 11 | 4 | 16/19 |
| 621–640 | 6 | 2 | 8/19 |
| 641–660 | 1 | 0 | 3/20 |
| 661–680 | 15 | 3 | 18/18 |
| 681–700 | 6 | 5 | 13/20 |

The final 601–700 quality window measured:

- 96 routine Evidence items;
- 58 retained as Proposition basis;
- 60.42% routine retention, above the 40% hard threshold;
- 15 maximum actions in one batch, above the 12-action hard threshold;
- 58.82% single-Evidence basis ratio;
- 4.748:1 character compression.

Routine retention and action pressure failed for two consecutive windows, so the canary stopped at
the next durable boundary. Compression did not fail. That distinction means the model was no longer
simply copying text, but it was still promoting too much routine operational material.

## Early answerability

All three hidden checkpoints failed:

- ordinal 200 returned one cited answer, but matched none of the two required fragments and none of
  the one current oracle fact;
- ordinal 400 abstained with no citation;
- ordinal 600 abstained with no citation;
- no forbidden or stale oracle meaning appeared.

The first answer was safely qualified—it explicitly said the available Evidence did not establish
the migration source, destination or current status—but the desired durable fact was not
answerable. The later growth in Propositions did not improve the frozen checkpoint score.

## Custody and closeout verification

The partial checkpoint is fully queryable and portable:

| Artifact | Verification |
|---|---|
| Portable state | gzip valid; SHA-256 `fadcae54858e8050077fb953541fd8984ae0d20d9fbbe32300acb8e9dfb70e3a`; 2,190,508 bytes |
| Portable table state | 63 tables; 27,574 tenant rows |
| Database dump | `pg_restore --list` valid; 406 entries; SHA-256 `54e85d4d2433af734e59dc4e06224b86e34daa8e462af2c038d182254e30655c`; 2,237,203 bytes |
| Live/export equality | exact equality across all 63 tenant table counts |
| Semantic runs | 52 completed; zero active |
| Assimilation | 29 complete, 6 failed; zero running |
| Reconciliation | 4 complete; zero running |
| Evidence routes | 687 published; zero running |
| Process/screen | absent |
| Free disk | approximately 28 GiB |

The 14 pending Memory outbox rows are durable publication work, not active semantic workflows; the
canonical Memory rows and export are intact.

## Expected behavior versus observed behavior

| Expected ideal | Observed |
|---|---|
| Weak residual opens a noncanonical question | Yes, once |
| Future Evidence activates only relevant questions | Mechanically yes; selectivity insufficient |
| Open question cannot become canonical authority | Yes |
| Search can research an activated question | Yes, 12 times |
| Unresolved question can remain open | Yes |
| Enough support resolves question into selective Memory | No resolution occurred |
| Routine Evidence avoids premature canonicalization | Initially yes, later no |
| Frontier improves early answerability | Not demonstrated |
| Quality failure stops before contaminating a longer run | Yes, at 700 |

## Smallest next step

Do not add another data model or background pass. Do not raise the quality thresholds. Do not run
the sealed partition.

The next accepted change should stay in the existing model policy/evaluation boundary and prove one
principle:

> Keeping an investigation open is not itself a reason to create Memory. A Memory action from an
> activated investigation must materially resolve or advance that specific question; otherwise the
> result is `keep_open` plus no canonical write.

Before another live canary, replay the retained activated contexts provider-free and require:

1. the existing question still activates deterministically;
2. irrelevant routine batch members do not become investigation contributions;
3. `keep_open` can coexist with zero Memory actions;
4. genuine multi-Evidence resolution still writes through ordinary trusted admission;
5. the 561–700 retained fixtures remain below the existing retention and action gates;
6. all authority, access, identity, replay and lifecycle tests remain unchanged.

That is a model-selectivity repair, not a new canonical primitive or Retrieval architecture.

