# Offline Next continuation repair — 2026-11-16

The exact exception was **`AssertionError: Awake powered host required`** in the trial entry's
`spending()` callback. This was a trial-host lifetime defect; the captured Next Search was valid.
No model requests were made during investigation, repair or verification.

## Evidence and root cause

The replay used an isolated template copy of the synthetic failed database and the saved frozen
Next question/Search response. Real native answering, Search and provider preparation were used;
the process runner returned captured or explicitly scripted local JSON, with external model
execution blocked. Basic prompt/schema preparation succeeded, narrowing the failure to transport
admission. Replaying the exact original `spending()` body through the real qualified transport
captured its complete traceback before credentials, a gateway or another model process existed.

macOS power records establish the lifetime failure (Nov 16, Pacific time):

- At 15:28:39, the new helper PID47826 registered its assertion and immediately `ClientDied`.
- The paid run continued because its guard accepted any `caffeinate` assertion, including old
  PID88261. That older assertion timed out at 15:36:27–28, exactly when the next provider attempt failed.
- The machine remained on AC. The configured CLI binary and source proof were unchanged.

I launched the new helper from a short-lived setup command instead of the actual long-lived trial
process. A returned PID and intended expiry were treated as proof of continued ownership. The
generic native exception handler then persisted only `provider_call_failed`. The old cleanup
receipt already said the task-owned helper was absent; the earlier closeout's assertion that it
was stopped during cleanup was inaccurate. No binary replacement or model outage is claimed.

Evidence: `artifacts/goal-next-search-replay-20261116/replay-result.json` and
`captured-power-lifetime.log`; original closed trial receipts remain unchanged.

## Smallest fix and affected lifecycle

Added `scripts/goal_work_trial_host.py`: `AwakeTrialHost` owns `/usr/bin/caffeinate -ims -w <hostPID>`
inside the long-lived process context. It verifies its own child PID and registered assertion at
startup and before dispatch; unrelated assertions cannot satisfy the check. The helper survives
across provider/Search phases and closes with the host context. Startup registration has a bounded
local wait; helper loss, missing AC, failed host probes and closed-host reuse remain denials.

Known host failures now write a durable structured cause to the host receipt and raise the existing
`PursuitDispatchDenied`. Native receipts retain `pursuit_stopped`; cleanup preserves the first cause.
No exception schema, migration, generic logging system or business-planning change was needed.

The repaired entry is versioned at
`artifacts/goal-next-search-replay-20261116/fixed-entry/campaign.py`. Its paid process owns the host
through `main()`, and its contact callback checks that exact host. The original closed entry,
source pins, receipts and allowance remain immutable. The new version has no model authority.
The old transient-setup/global-substring approach is removed from the repaired entry; historical
copies are retained solely as closed-run evidence. Company hosts, Goal/Work business runtime,
public contracts, SQL schemas, configuration and frontend are unchanged.

## Focused executed proof

- Captured original exception and full traceback: old Search succeeds, following admission fails
  before any new model process/credentials; zero physical model requests.
- Corrected native Search → real provider decoder → valid typed Next answer succeeds. Stored
  replay returns the same result with `replayed=true` and no additional provider turn.
- Deliberately losing the owned helper after Search stops before the following inference and
  persists `pursuit_stopped` in the native journal plus `owned_awake_helper_stopped` in the host
  receipt. This diagnosis survives host cleanup and later reads.
- Eight focused host tests pass: unrelated expiry, threaded checks, helper loss, missing owned
  assertion, AC loss, startup failure, probe failure and closed-host protection. Repaired entry
  syntax and ownership wiring were reviewed. No broad regression suite was run.

`proof.json`, `fixed-replay-result.json`, `denial-replay-result.json`, `native-outcomes.json` and
`final-host-tests.xml` under the replay artifact root bind these claims to the executed code.
These are deterministic native mechanics, not new autonomous-model completion proof.

## Why earlier audits missed it and cleanup

Earlier checks verified a global awake indicator at setup, not ownership throughout execution.
Native scripted tests and the CLI loopback did not expire an unrelated assertion between Search
and its next turn. The new lifetime and durable-denial checks cover that exact boundary. A future
trial must own this resource in its actual executor, not infer readiness from successful launch.

The replay copy was retired after compact native outcomes and fresh OID/zero-client checks.
All45 original database identities and all340 closed-trial files remain unchanged. Original
pursuit/Work/Next/run/attempt/Evidence tables match the closed export; credentials are unchanged.
Both new helper processes are closed and absent; free disk12.60GiB. `cleanup.json` contains checks.
The original18/100 case remains held and its unused23-request allowance remains closed. No source
proof or paid allowance was refreshed/reopened. A later real-model rerun is still unverified;
company accounts remain disconnected and frontend testing deferred.
