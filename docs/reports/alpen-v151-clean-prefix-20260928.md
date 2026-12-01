# Alpen v151 clean-prefix recovery

The user authorized resuming the full 26,351-record run. The v150 trial stopped
before a model call with `AssimilationEventConflict`: its database clone still
had v149's retryable batch 17 bound to prompt v141, while the new preflight
used v142. The durable batch store compares membership, Principal and config
digest across attempts. This is a correct safety check, not an overly strict
semantic validator. Updating the row's digest in place would erase its frozen
configuration history.

The general recovery rule is to start a changed-config continuation from the
last proven completed prefix. V151 cloned v149 into a new database and used
`recover_clean_prefix.py` to prove that batch 17 had no final proposal, State
draft, accepted identity decision, State/Goal version or published route. It
had two Search rounds and three identity lookups within the interrupted call;
those lived only in the partial shared session. The script verified all 14
original route/Evidence pairs, inspected every batch/run-keyed table, and
removed only that unpublished batch, attempt, membership and partial session
from the NEW clone. It rechecked v149 unchanged. The v149 and v150 databases,
failed bundles and actual call accounting remain preserved.

V151 freezes 536 runtime files; exactly eight differ from v149. It retains
GPT-6 Sol/high, a 600-second deadline, wire v56 and all original budgets. Its
preflight changes only the prompt version to v142; membership digest, route
order and all 1,313 batch memberships remain exact. Readback before retry:
26,351 Evidence, 284 published routes, 16 complete batches, 329 State and 54
Goal versions. `clean-prefix-proof.json` and `freeze-proof.json` are in the v151
bundle. A single worker is scoped to batch 17. Original-source semantic review,
zero-call replay and repair/tool-feedback audit gate release of the full driver.

Lifecycle: no product runtime, migration or schema changed for this recovery.
Added the versioned v151 bundle and clean-prefix proof; superseded v150 as the
active continuation; preserved v149/v150 failure evidence. A future attempt
with partial accepted identity or semantic effects must fail this clean-prefix
script and use a source-first reconstruction, not deletion by assumption.
