# B1 host interruption and acknowledged-result recovery

B1’s physical native model invocation completed on 2026-10-12 at 07:50:32 UTC with
return code 0. Its terminal usage and 1,026.071 s native duration were saved. The original
host process subsequently disappeared without saving a whole-pass result, failure receipt,
or final dump. At the later inspection, its native pass was still `inflight`, although
all three selected seed, attempt and semantic-run outcomes were already `completed`.
No database connection remained. The termination cause is unknown.

This does not establish a model or Learning failure. It is an interrupted host finalization
with an observed durable recovery opportunity. The original whole-pass latency is unknown.
Neither the approximately ten-hour observation gap nor the later recovery time is an original
Learning pass latency. No original `result.json` was created or fabricated.

The requirement is to return already acknowledged results without repeating provider reasoning,
amending settled work or duplicating publication. The exact frozen v46 implementation handles
an existing non-paused pass through `run_pass_with_tools` → `_finish_native_pass`. It loads each
saved conversation, claims each already completed seed, validates the frozen seed context and
completed Goal access, returns its saved seed outcome, then stores the native pass outcome.
An already completed pass subsequently returns its saved outcome through current completed
Goal access. This path does not increment the provider session counter or dispatch a model.

Before the authorized recovery, the read-only audit preserved all 118 table roots and the scoped
batch, pass, seed, conversation, semantic-run, attempt and pending-work journals. The audit used
actual frozen loaders and validators to verify discovery/context/request/response digests, current
pass Goal authority and completed-seed Goal access. All three publication outcomes were settled;
none was `publication_pending`. The audit process forced database transactions read-only.

The actual native boundary then completed with providers forbidden in 30.968 s. It replayed all
three seed outcomes and retained one provider session. Only `semantic_runs.learning_passes`
changed among the 118 roots; only this pass’s `status` and `terminal_outcome` fields changed.
A read-only reconstruction of the old full pass-table root proved its five unrelated historical
pass rows unchanged. Every other table root, and every preserved scoped sibling journal, stayed
identical. A second fresh process returned the identical recovered outcome with zero provider
attempts and all 118 roots unchanged.

- [Read-only audit](B1-recovery-readonly-audit.json)
- [Actual boundary recovery](B1-recovery-proof.json)
- [Independent completed-pass replay](B1-recovered-replay-proof.json)
- [Unrelated native-pass row preservation](B1-recovery-other-pass-preservation.json)
- [Original receipt and journal hashes](B1-recovery-provenance.json)
- [Recovered native outcome](B1-recovered-native-outcome.json)
- [Original host-interruption observation](B1-host-interruption-observation.json)
- [Reproducible capture/recovery/replay helper](recover_interrupted_condition.py)

The original-source and canonical-source invariance helper is prepared separately. Its expensive
full-database scans are deferred to a between-call window to avoid contaminating model timing.
These recovery receipts prove this actual durable completed-seed path and idempotent replay.
They do not explain why the host vanished, establish general failure incidence, recover original
whole-pass latency, prove the live findings’ semantic value or establish cost/latency savings.
