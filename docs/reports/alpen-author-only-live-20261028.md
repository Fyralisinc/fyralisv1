# Real-model batch1240: publication and45-second qualification failed

**Investigation correction:** the raw trace includes a tenth tool, an original read after the
accepted amendment. It was included in total timing but omitted from the narrative below. That
read alone adds Evidence48→49, changing the context-bound draft digest despite an identical
proposal and64 selected State entries. See the later
[exact reconstruction and latency causes](alpen-digest-latency-investigation-20261028.md).
The original failed-run account is preserved below as historical evidence.

One finite current-code trial used gpt-6-sol/high in a new independent Alpen database. The source
was the stopped diagnostic copy with1239 completed batches and recovered Notion sections. Thirty
fresh reassessment routes referenced exactly the original batch1240 sources; no old draft or
allowance was resumed. The new713-file runtime snapshot was checked before execution. Runtime
implementation, production policy and existing frozen candidates were not edited.

## Verdict

| Requirement | Actual result |
|---|---|
| Publish batch1240 | Failed before publication: `stale or unknown State draft digest`. All30 routes remain pending; the new batch is retryable with no terminal outcome. |
| Cold replay of this publication | Not run: there is no completed published result. An incomplete command must not be resumed and called a successful replay. |
| Total non-LLM host work below45s | Failed:264.361s, including startup and host accounting. |
| Protect original/stopped data, budgets, pauses and frozen code | Passed independent before/after comparisons. Company APIs and embeddings remained disabled. |

Elapsed time was498.131s (8m18s). One author process consumed one of the fresh two-contact limit;
no independent reviewer or second author was invoked. The fresh allowance is closed with zero
in-flight/unknown-usage calls. No automatic retry, extra correction dispatch, allowance increase
or continuation was performed.

## What happened

1. Startup took59.457s before the model process began. This alone failed the45s target.
2. The author used three Object lookups, two Searches, an original read and a scoped Goal lookup.
3. The first native stage took61.059s and rejected one State belief's unissued Evidence reference.
   It contained seven Object rows and no Goal updates. The specific proposal concerned the
   suggested V12 disposition of three strata-common security findings.
4. The author made one targeted amendment inside the SAME contact. It retained the supported
   proposal, removed the unavailable reference and narrowed the statement to what its retained
   source established. Amendment staging took62.119s and returned `settled:true` with a digest.
5. The model's final `reviewed_draft` EXACTLY matches that issued digest, including every character.
   `StateReviewSession.finalize` then copies the core draft, refreshes it against the current
   request, and rejects that digest at `candidate.finish`. No further native tool call occurred
   between the accepted amendment and final acknowledgement.

This is not evidence that the model mistyped the final digest. The issued and returned digest
are both `7ddeefcd31a9e47373e5d6c7202697428ffc2728dd5e35ad61fffdba357e2d38`.
The failure establishes a host finalization/refresh inconsistency. The exact changed request or
draft field was not captured; identifying that field requires a separate provider-free
reconstruction. No root-cause fix is claimed by this qualification.

No State effects, State entry versions/support edges, Goals or capabilities were published.
All prior immutable/history rows and review holds in the test copy were preserved. The unsettled/
accepted draft, original model output, tool responses, lookups/Search receipts and source/identity
custody were archived before removing the owned copy.

## Whole-operation timing

| Observed phase | Seconds |
|---|---:|
| Outside the model process, including startup/accounting |60.150|
| Object lookups (31.244 +6.122 +1.957) |39.324|
| Two Searches |32.069|
| Original read |3.737|
| Goal lookup |2.219|
| First rejected stage |61.059|
| Accepted amendment |62.119|
| Native tools total |204.065|
| Union of tools and observed host accounting inside the process |204.210|
| **Total measured non-LLM host work** |**264.361**|
| Model/transport/idle remainder |233.771|
| **Complete measured attempt** |**498.131**|

Observer-only spans cover the complete child/CLI/batch interval, actual native tool handling,
model process boundaries and host receipt/budget accounting. Overlapping spans are unioned.
Model-process time outside known host spans includes transport/idle and is not pure inference.
Offline database copy/runtime preparation and post-run readback are excluded from assimilation
timing; this failure is not caused by charging copy time against45s. Observer startup and measured
accounting overhead are included. The result exceeds the target by a large margin.

No successful-publication writer timing is claimed because finalization failed before that phase.
The earlier read-only21.0→8.2s context extension and synthetic15s flow did not qualify this real
operation. This run shows the remaining actual startup, lookup/Search and staging costs directly.

## Custody and preservation

Private qualification bundle:
`/Users/rachinkalakheti/.local/share/fyralis/qualifications/alpen-author-only-live-20261028-01`.
Portable summary and exact receipt references:
`artifacts/alpen-author-only-live-20261028-01/summary.json`.

The source database is `fyralis_subject_alpen_a3d31c9501424720`/OID590918131. The owned target was
`fyralis_subject_alpen_dac45526e1124b4e`/OID592923087. Existing frozen/qualification2628 files,
the original10071 run files and14 accounting files match. Original22 canonical scopes plus review
holds, both human-paused25-scope databases and the stopped25-scope source compare unchanged.
All14 company-execution tables remain empty. The new command explicitly disables shell/apps/web
access and ignores user configuration; only its private Fyralis MCP tools are enabled.

Compact canonical/session/source/model/tool/timing/failure custody and the closed fresh allowance
precede ordinary exact-OID/zero-client retirement. The database-closeout receipt records final
absence and free space; no source or paused database was dropped, reset or force-disconnected.
Existing runtime files and budgets remain unchanged. The new candidate and all failure receipts
are retained as evidence.

Current/Journey record the failed live qualification. No implementation, schema, migration,
dependency, frontend or runtime policy change was made. No new deferral agreement or architectural
decision was made, so TODO/Decisions remain unchanged. Next investigation must retain both concrete
failures: acknowledged-draft finalization and whole-operation host latency; neither is qualified
by passing component test counts.
