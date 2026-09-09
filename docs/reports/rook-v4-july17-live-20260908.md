# Fresh Rook v4 live gate — first-call timeout

The authorized fresh run stopped before completing its first18-record assimilation batch.
The provider process hit its300-second deadline without returning a semantic response.
No new semantic-quality conclusion or live qualification of the July grounding repairs follows.

Run: artifacts/evaluation/rook-v4-july17-live-v1/live-bf3dc5c35bea.
Database: fyralis_rook_downstream_dd4cefbaff05. Receipt: receipt-29d71d22fb0a.json.
Preserved database dump: checkpoint-fde48aae7f7b.dump. Review: review.json.
Preflight: artifacts/evaluation/rook-v4-july17-live-v1/preflight.json.
Runtime digest: f00bbfa39419f892a6defec87f5096d5a1fc4010a401d4786eae09d1a5bdab81.

## Scope and observed result

- Frozen scope:78 records through July17,13 checkpoint questions, plus a focused QA Evidence
  Search check, sharing128 physical model and256 embedding attempt caps.
- Fresh database, supplied identity fixture v4, automatic identity resolution disabled.
-18 records stored, zero completed operations, zero State entries/versions, zero Investigations,
  zero Learning or QA completions. The additional Search check was prepared but not executed.
- Exactly one physical model attempt, zero embedding attempts. Runtime/source fingerprint unchanged.

Physical001 used gpt-5.6-sol, medium reasoning,300-second timeout. Progress ended in process_timeout
at300.021 seconds. The last waiting observation at285.607 seconds contained three CLI events and
432 stdout bytes; no semantic response was persisted. The semantic attempt is failed/provider_call_failed,
and the batch attempt is retryable/provider_call_failed. The driver then stopped with
“Assimilation still has incomplete batches; checkpoint not advanced.” This is the consequence of
the timeout, not a second grounding/admission error.

The input prompt is49,506 characters versus49,504 for the earlier v3 first-batch proposal. There is
no evidence here that prompt-size growth caused the new timeout. The receipts establish elapsed
provider-process timeout, not whether internal model reasoning, service delay, or another internal
provider condition consumed that time. No response was available to evaluate.

## Lifecycle and remaining gate

Before freezing, replaced the remaining hard-coded execution company_id v3 label with the active
fixture manifest version and regenerated preflight. No semantic rule changed in this turn. After
freeze, added only this new database/run, receipts, dump, prepared Search script and review records.
All earlier runs remain preserved and were not resumed. No runtime edits during execution, retry,
cleanup, schema/migration/flag changes, or source edits.

Journey, plan and existing TODO status updated. No new architectural decision or reusable lesson:
this is a recurrence of the already documented provider-timeout/recovery boundary. The previously
proved repairs remain provider-free qualified. Investigate provider latency/recovery from retained
receipts before another attempt; the known frozen-clock lease issue remains separately unresolved.
July17 longitudinal behavior and actual QA Evidence Search remain unqualified.
