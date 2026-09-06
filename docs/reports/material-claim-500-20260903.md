# Material-claim admission: newer-version-only 500-signal run

Date: 2026-09-03 UTC (2026-09-02 local). Branch: `codex/recorded-run-demo`.
Runtime/runner commit: `2873bffadd92b4511967c8b3553a27465ce56574`.

## Verdict

The run completed all 500 signals in 25 true width-20 batches, using 25 physical model calls.
No provider failures, semantic repairs, Search calls, Learning, Investigations or Proposition
writes occurred. Wall time including setup, ingestion and export was **913.614 seconds (15m 14s)**.

Semantic result: all eight projects retain the reported approval outcome, exact approval duration
and historically scoped rollback-owner condition at entry. A later descriptive dependency record
produced three attributed answers without an invented assignment act. None of the 483 routine/noise
records contributed State, including the original pollution boundary at ordinals 461–474.

This is good selectivity and retention on the retained history, not complete semantic coverage.
The explicitly stated shared vendor review-operation relationship was omitted. This single-version
run does not establish improvement over the old version, a speedup or generalization to unseen data.

## Scope and input identity

The user requested 500 directly, only the newer version, prioritizing speed. Learning was disabled.
No preliminary live assay, heavy suite, old-version run, question probe or automatic rerun occurred.

The existing `scripts/run_assimilation_only_pilot_200.py` was extended with `--signals 200|500`;
200 remains its default. The helper checks a contiguous non-revision prefix and rejects short,
gapped or revision-containing requested input. Five focused checks, touched-module Ruff and
`git diff --check` passed. No semantic runtime, prompt, schema, migration or demo source changed.

Input: the original retained `fyralis-state42-scale-1000-artifacts/727efaf9/runs/
live-20260901T232310Z/input` files. The full 1,001-record source was copied unchanged, but only
ordinals 1–500 were processed; the persisted cursor is 501. All four source and copied-file hashes
were checked before/after through the receipt and independent review. Signals gzip SHA-256:
`91bdabb8ca1651e115bc216e3b1b20008b930746caa66f4aaf7d0eec6db37477`.

The processed prefix covers 48 native source types. Sixteen engineered records establish eight
review-entry/outcome pairs; ordinal 242 describes a coordination boundary and vendor dependency.
The other 483 are the retained boilerplate status/unspecified-metric family. No wording, source
wrappers, expected outcomes or production prompts were edited to improve results. These inputs
are known regression data, not a blind holdout; no general precision/recall percentage is claimed.
The `operational_noise` fixture attribute was absent from all 25 provider-visible prompts. Routine
source-item identifiers occur on both meaningful and routine inputs, rather than labeling classes.

Configuration: gpt-5.6-sol / medium; existing 480-second call timeout and 100,000-character prompt
guard; 50 total physical-call cap including repairs/Search. Both Learning models were absent.
The existing executor recomposed from its persisted cursor every 100 signals. All 25 database
runs identify State-only prompt v48 / protocol v33 and mode `assimilate`.

## Execution and State trajectory

| Signals | State changes | Result |
| --- | --- | --- |
| 1–20 | 16 ADD | Eight review-status and eight historical owner-at-entry answers |
| 21–40 | 8 ADD, 8 REVISE | Durations added; status updated to approved/awaiting deployment |
| 41–240 | None | Routine updates leave the specific answers intact |
| 241–260 | 3 ADD | Attributed coordination role, primary dependency and vendor ownership |
| 261–500 | None | All retained answers survive later routine reports |

Final: **27 active entries across 10 Objects**, 35 total entry versions (27 ADD, 8 REVISE),
248 KEEP decisions, zero CLOSE and zero SUPPORT edges. There are exactly 500 Evidence rows and
25 completed workflow batches with 20 members each. The 483 no-State inputs remain Evidence;
they were not deleted. All State-version bases map to the sixteen cohort records or ordinal 242.

Batch 24 (461–480) contains the unchanged historical pollution records: it produced twelve KEEP
decisions and no ADD/REVISE/CLOSE/SUPPORT. Batch 25 also preserved the existing answers. Thus
the earlier pollution inputs were tested with naturally accumulated State, not only cold starts.

## Semantic review

Reviewed the initial and revised statements, all final active answers and their direct source
contents, the dependency additions, and the final two batches' KEEP reasons. A separate local
`mechanical-review-v1.json` records mappings, counts, per-call metrics and retained statements.
Its lexical checks corroborate this review; they are not a substitute for semantic judgment or
a pre-frozen blinded gold score.

Every project below still says approved and awaiting deployment, not already deployed:

| Project | Ownership at review entry | Approval duration retained |
| --- | --- | --- |
| 1056EE | Without an assigned owner | Four days |
| 51C4F4 | Without an assigned owner | Three days |
| 05E1F0 | Without an assigned owner | Five days |
| DB260B | With an assigned owner | Immediately |
| 207249 | With an assigned owner | Same day |
| E6D1BF | With an assigned owner | Immediately |
| B58C12 | Without an assigned owner | Immediately |
| 1A984E | With an assigned owner | Four days |

The persisted owner answers use “entered release-readiness review with/without ...”, without
the earlier unnecessary “active review” adjective. Their meaning is historical, not a continuing
owner assignment. Source-qualified reports remain attributed; native governing observations use
the existing ceiling. Generic later “blocked,” “complete,” “queued” or “in review” labels do not
overwrite the more specific readiness question or its material historical measurements.

Ordinal 242 is preserved as three attributed statements: the Notion page describes Project
BC87A6 as the coordination boundary, identifies Vendor 3B4E36 as its primary external dependency,
and describes the vendor as owning one external dependency. No “appointed,” “assigned,” “approved”
or independently confirmed relationship is invented. The wording is faithful, although the
coordination-boundary role is underspecified; downstream usefulness is not separately demonstrated.

### Remaining coverage gap

The sixteen cohort records explicitly say **Vendor BF83C1 operates the standard review used by
the projects**. That relationship is absent from final State. Both the vendor Object and the
relevant Evidence were visible in the first two model calls, so this is not explained by the
vendor being unavailable to the model. No State answer elsewhere retains the relationship.
This is a semantic selection/coverage omission, not a timeout, failed write or source-origin veto.
The run alone does not establish why the model omitted it. No fix or prompt retuning was attempted.

## Performance

| Measurement | Result |
| --- | ---: |
| Total wall time, including setup/export | 913.614 s |
| Sum of recorded provider-call latency | 619.805 s |
| Remaining wall time outside those measurements | 293.809 s |
| Median provider-call latency | 21.784 s |
| Minimum / maximum provider-call latency | 11.786 / 51.534 s |
| First-five / last-five mean provider latency | 30.698 / 22.861 s |
| Rendered prompt minimum / maximum | 57,454 / 68,855 characters |

There was no runaway prompt growth or escalating call count. The first two calls performed most
of the writing; the later window is not an equivalent workload, so its lower latency is not a
speedup experiment. Non-model time includes ingestion, catalog/resume work, persistence and export;
the aggregate is not a diagnosis of one bottleneck. Token and cost values from this adapter are
estimates; zero recorded monetary cost must not be interpreted as free usage.

## Proof boundaries and preservation

- Proved for this execution: synthetic native normalization, CompanyYear workflow/persistence,
  exact width/cursor, current contract, live assimilation, source invariance and the reviewed State.
- Not proved: old/new improvement, unseen-domain generalization, repeated statistical reliability,
  many independently changing long-lived questions, live independent SUPPORT, corrections/closures,
  full Retrieval/Search behavior, Learning, production operation or browser activation.
- Most meaningful transitions occur in the first 40 records; later inputs mainly test persistence
  against noise, with one meaningful description at 242. “500 signals” is not 500 rich transitions.
- No source runtime or prompt changes followed observation of outputs. No new abstraction,
  compatibility layer, migration, flag or cleanup path was introduced. Nothing was deleted.
- The existing browser remains at 80 signals/six calls, idle and not failed. The original checkout's
  tracked diff still hashes to `492ae43f878d043dd9f489d95a84a909adce841147e8d63b48eae8b55a2a47e7`.
- Journey and TODO qualification status updated. No new architectural decision or reusable runtime
  repair occurred, so decisions/learnings need no artificial entry. The omission is recorded here.

## Retained evidence

Run directory: `.demo-runs/material-claim-500/live-20260903T001918Z`.
Database: `fyralis_assimilation_500_87076d01efea` (retained).
Receipt self-digest verified: `8f53bfdeee4b940447814bab68b494d885082b87a7f5f8f76007e4069ac2be63`.
Receipt file SHA-256: `f13a13976e1cc86c39cddd79c6adcaaa7e33bb0fb68082df3845bbbb1ea7b2c2`.
Tenant export SHA-256: `9992603a875752738a4adb4d9936b41dc2d91dd2c42b925111eae9f7f1e9b991`.
Database dump SHA-256: `d0107a2f72f7ea47c1549568bd92050bec2b0423d6c5a6eb754f4aed46696c15`.
Both export/dump digests independently match the receipt. Raw requests/responses, per-call usage,
provider progress, workflow events, copied input and the post-run review remain alongside them.
