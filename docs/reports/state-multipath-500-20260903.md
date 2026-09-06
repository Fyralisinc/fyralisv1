# State multi-path selection: 500 signals completed, not a clean qualification

## Verdict

All 500 signals were assimilated in 25 complete, true width-20 batches. The earlier 261–280
stopping point completed. There were 30 physical LLM calls: 25 successful normal batch calls,
four successful semantic-repair calls, and one initial call that timed out after 480 seconds.
The first batch recovered through its existing second attempt. No manual restart or policy
change occurred. Learning and Search calls were zero.

The immutable runner receipt correctly remains `passed: false`: its
`all_provider_calls_succeeded` check fails. Every other runner check passes. Completed assimilation
is not a clean transport qualification, and this is not a semantic-quality pass.

The semantic sanity review found five new generic status entries from routine/noise records.
The eight material project trajectories and eight vendor-operation relationships survived,
but preventing an invalid revision did not prevent the same vague report becoming a new dimension.

Most importantly for retrieval: **the new selector omitted zero candidates on normal calls in
this run**. Each authorized candidate pool fit within the budget and every candidate remained
eligible. The run therefore demonstrates neither a reduction in reading from the new selector
nor improved retrieval precision. The narrower repair views are a separate existing mechanism.

## Identity and scope

- Runtime commit: `97adf9d40f5b53d38e428377abfbfc23e2bd3712`, branch `codex/recorded-run-demo`.
- Runtime digest: `34b68b885c68bbfaff0905c5dbda9cb45f39885dacd53ff02ce09d6f01cd9065`.
- Run: `.demo-runs/state-multipath-500/live-20260903T030840Z`.
- Retained database: `fyralis_assimilation_500_320e268c85a7`.
- Start/end: 2026-09-03 03:08:40 / 03:35:26 UTC; wall time 1,606.673 seconds (26m47s).
- Same retained input as the preceding run; only ordinals 1–500 processed. Source and copied
  file hashes match. Fresh database; no old database was resumed or modified.
- Existing runner settings: gpt-5.6-sol/medium, 480-second deadline, 50-call cap, 200,000-character
  full-prompt guard, Learning absent, composition restart every 100 records. No preliminary live
  assay or heavy suite. The preceding 86 focused checks were reused, not rerun.

## Calls, latency and context

| Measurement | Result |
| --- | ---: |
| Completed signals / width-20 batches | 500 / 25 |
| Calls / successful calls / timeouts | 30 / 29 / 1 |
| Successful semantic-repair calls | 4 |
| Learning / Search calls | 0 / 0 |
| Total model-call latency | 1,321.083 s |
| Successful model-call latency | 841.022 s |
| Median successful call latency | 25.286 s |
| Time outside recorded call latency | 285.590 s |
| Normal prompt range | 58,864–70,101 characters |
| All-call prompt range, including repair | 27,823–70,101 characters |
| Total rendered characters across calls | 1,851,273 |
| Largest authorized State candidate pool | 16 entries |
| Largest normal selected State text | 3,668 characters |
| Normal calls with any selector omission | 0 of 26, including timeout and retry |

The first call had no existing State and a 58,864-character prompt. Provider diagnostics show
`turn.started`, followed by waiting until the eight-minute deadline, without a model response.
The recorded failure is `CodexCliTimeout` / `provider_call_failed`, not the State read cap,
prompt guard or a database lock. This locates the observed wait at the provider-call boundary;
it does not identify whether remote queuing, inference or transport caused the silence.
The same cache/feature startup warnings appeared in the previous successful 80-second first call,
so those warnings alone are not an established cause. Retry succeeded in 67.099 seconds.

The working-set ceilings of 24 entries and 12,000 text characters were never pressured. Comparing
each journaled full snapshot to its normal model payload shows equal entry counts in every case.
All entries were detailed and no catalog was produced. The 261–280 batch had ten candidates in
this execution, not the previous run's 25 related entries; passing that batch alone is not a live
above-sixteen loading stress proof. That exact boundary still has its separate provider-free proof.

The prior completed baseline took 913.614 seconds and the previous incomplete attempt had a
35.491-second median call. Those are different realized State/output workloads. The new run's
smaller State arose largely from packing each project's status, duration and historical owner
condition into one answer instead of three entries. Do not attribute that compression, the
context size or latency changes causally to retrieval precision.

## Semantic sanity review

Final State contains 23 active entries across eleven Objects, from 23 ADD and eight REVISE
operations. No CLOSE or SUPPORT was persisted. Model proposals, including rejected operations,
are separately retained; they must not be counted as committed changes.

The useful content survives: all eight approved/awaiting-deployment outcomes, exact approval wait
durations and owner-at-entry conditions, plus all eight Vendor BF83C1 review-operation relationships.
The LaunchDarkly-based approval claim remains explicitly attributed. The Notion dependency record
at 242 retains the vendor's primary external-dependency relationship. Its vague coordination-
boundary entry also remains, without a demonstrated operational use.

Five generic source-local status reports entered durable State:

| Signal | Object | Newly stored report |
| --- | --- | --- |
| 259 | Project DB260B | Blocked, from a Lattice performance-review answer |
| 465 | Project 207249 | In review, from an ADP pay-statement memo |
| 467 | Project E6D1BF | Queued, from a partial Notion page |
| 473 | Project 1056EE | Complete, from a Gainsight comment |
| 474 | Project 51C4F4 | Blocked, from an Intercom article |

These are grounded, attributed reports, not invented approvals or silent replacements of the
readiness facts. Nevertheless, their unspecified overall-status scope and lack of a concrete
consequence make their durable value doubtful. They are also the corpus's routine/noise records;
the private `operational_noise` label was not present in any model prompt. This is a selectivity
regression against the preceding saved outcomes, not evidence that the model saw evaluation labels.

The call trace explains the admission route. In batches 241–260 and 461–480 the model first
proposed replacing specific release-readiness answers with generic status commentary. The
dimension-addressing guard rejected those revisions. Repair then preserved the readiness answers
but ADDed the generic claims under `reported_blockage_status` or `reported_project_status`.
Thus dimension protection worked while durable-materiality selection remained weak. In batch
181–200, a similar invalid revision was dropped without a new entry. The first batch's separate
repair removed unresolved pronoun references (`its`) without changing admission rules.

There is no evidence here that omitted State caused the five additions: the existing targets were
visible and the selector omitted no normal-call candidates. One stochastic run with changed
generic prompt guidance does not isolate why the model chose these different outputs. No prompts,
source ceilings, dimensions, fixtures or validators were tuned after observing this result.

## Evidence checks and review correction

Receipt self-digest, export/dump digests and source/copy digests were independently verified.
Read-only SQL confirms all 500 unique members in exactly 25 completed width-20 batches.
The first review artifact mistakenly compared the order of each membership list with corpus
ordinal order. Three batches contain adjacent within-batch swaps (51/52, 342/343 and 388/389),
without missing, duplicated or cross-batch members. Its failed order-sensitive check is preserved
in `review-data-v1.json`; `review-adjudication-v2.json` separately corrects membership adjudication.
Neither the original run receipt nor the first review was rewritten. No claim about strict
within-batch corpus ordering is made.

- Failed receipt SHA-256: `11035860845847df443573db3b6f5d1d0db1691444b60a8c12500b7786536d37`.
- Review v1 SHA-256: `d52a5d27e131defa560473df7042cd989a01ebba165f090a936a4377b55f8dc8`.
- Adjudication v2 SHA-256: `0d160d009972cfd606784e52dbf979a36ef6bf71820f6ade9c6d2e6e2f0186f0`.
- Previous failed receipt remains `df5043005c1998d9f8a80a9cb6544dedea0f3eb8a61622894d54bf6aa6862354`.
- Previous completed receipt remains `f13a13976e1cc86c39cddd79c6adcaaa7e33bb0fb68082df3845bbbb1ea7b2c2`.

## Closeout and remaining boundary

This one authorized run is complete. All model requests/responses, timeout diagnostics, immutable
receipts, copied input, database dump/export and the live database are retained. No further call,
rerun, source fix or UI activation is authorized by this report. No global State discovery,
independent precision/recall, unseen-generalization, Learning or production claim is made.

Tracked runtime, test and snapshot bytes remained unchanged after the launch checkpoint. An
unrelated untracked `tests/semantic_loop/test_state_entry_routing 2.py` appeared during execution
and was left untouched and uncommitted. No files/databases were deleted. Only this scope/report
and meaningful journey/TODO/learning closeout records were added or updated. No new architecture
was chosen, so decisions.md needs no artificial entry. Any follow-up must separate two questions:
whether retrieval actually excludes irrelevant candidates, and whether new-dimension admission
distinguishes a useful durable question from generic attributed status chatter.
