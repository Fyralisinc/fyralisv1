# Sparse rebased identity live screen

2026-09-24. **Qualification failed; do not resume Alpen.** The integrated
identity-sparse/rebased path preserved the two source-established UI project
identities that the contemporaneous native control missed. It did not complete
the batch: after 19 physical model calls and at least 16 minutes, the isolated
attempt was stopped while its 22 routes remained processing. The native control
completed those routes in one physical call, about 175 seconds, with 10 State
effects and one Goal version. This is one matched live screen, not a latency
distribution or a monetary billing result.

## Frozen setup and artifacts

The private bundle is
`~/fyralis-company-trial-alpen/qualification-20260924-sparse-rebased-v125/`.
It contains the exact runtime snapshot and hashes, two versioned preflights,
scripts, model call requests/responses/events, logs, native receipt, and
`qualification-result-v125.json`. Two isolated PostgreSQL clones began at the
same 62-published-route checkpoint. Both used the same 22-record batch four,
membership digest
`73934c75fa6270bbd26d160d8c5ff5d535330c79cee1af12493001c4222fe25d`,
`gpt-6-sol` at medium reasoning, a 1,200-second provider timeout, and the
same current runtime snapshot. Each script had `--batch-limit 1`. The paused
production database and retained historical runs were not used as targets.

The rebased preflight SHA-256 is
`e200deac1c1d245c88051249d24f5fc79e3c9d3d195fb734e291e4dcd9960499`;
the native control preflight SHA-256 is
`ec311269bff12e957908743fcb5bf8a0454e5a0559b5a0c29a9bda84a669b58e`.
These differ in execution mode and its physical-call ceiling. Their batch-four
membership is identical. The two arms ran concurrently on the same host and
provider account, so the wall-time ratio is an observed screen result rather
than a controlled provider-latency estimate.

| Measure | Native control | Sparse rebased, stopped |
| --- | ---: | ---: |
| Physical model calls completed | 1 | 19 |
| Observed model window | 175 s | at least 981 s |
| Reported input tokens | 586,287 | 926,099 |
| Reported cached input tokens | 506,496 | 71,424 |
| Reported output tokens | 5,695 | 39,650 |
| Published batch-four routes | 22 | 0 |
| Batch-four State effects / Goal versions | 10 / 1 | 0 / 0 |

The token values come from the CLI `turn.completed` events. The rebased arm's
uncached input was about 854,675 tokens versus 79,791 for native. These
figures are useful resource measurements, but the ChatGPT-account CLI receipt
does not establish an API-billed monetary cost.

## What worked and what failed

The rebased arm bound `Admin Multisig UI` and `Bridge UI` as distinct project
Objects from the meeting source. The native control did not create either
project Object in this screen. This supports an identity-coverage gain, but
durable identity acceptance alone does not establish a completed semantic
batch.

The rebased sequence spent 11 model calls in identity: two lookups followed by
nine `apply_identity` calls. The first lookup exceeded the tool's 12-name
per-source limit (17 names in S1) and was rejected. Later identity application
had a novelty-candidate rejection and further pending-source corrections.
After identity, the first `stage_state` action sent a `submission` wrapper to
an action handler expecting the complete envelope directly; the host returned
`KeyError('response')`. The next correctly shaped State submission was rejected
because an existing-belief update lacked required admission and consequence
fields. A later `stage_state` repeated the wrong `submission` wrapper. The
model also revisited Search/investigation lookups during those repairs. The
run was stopped after call 19 because these repeated contract errors made the
latency gate decisively worse while no State draft had settled.

The isolated rebased database and full call directory remain intact for
diagnosis. Its batch was `running` and all 22 target routes were `processing`
at stop, with no batch-four State effect or Goal version. This is **not** a
successful assimilation receipt. The native control was semantically
successful by the runtime's batch accounting, but its missing UI projects mean
it is not a complete source-grounded gold answer either.

### Native identity omission traced

The current native S1 Evidence (`ev_b1a67676c61cebd238dcffa484cdc786`)
explicitly calls the Admin Multisig UI and Bridge UI ongoing projects, with
different users and delivery stages. Both names occur in the saved initial
native request; this was not a prompt truncation or missing-source problem.
The baseline database had no Object for either name.

The durable S1 `lookups_json` lists `oshi`, `Proto Fire`, `Rain`, `Latitude`,
`Wake Up Labs`, and `Metal Lab`. It does **not** list either UI. The S1
`identity_runs.output_json.model_response_json` submitted only four proposals:
create `oshi`, match `Rain`, match `Latitude`, and create `Wake Up Labs`. Its
reason for Wake Up Labs even describes it as a partner for continuing UI
projects. No UI mention was submitted as create, match, unresolved, ambiguous,
or not-entity. The accepted result reported zero unresolved and unanchored
mentions, because those counters validate submitted proposals; they do not
independently discover omitted material mentions. The native State draft later
represented the BTC transfer UI as a status on the `bridge` Object but wrote no
separate Bridge UI or Admin Multisig UI State.

Thus the immediate failure happened **before candidate retrieval**: the model
selected a subset of the named continuing entities for lookup and binding.
The underlying host then accepted an incomplete source-level identity decision
set. The exact reason the model classified these two UI projects as omittable is
not observable from CLI events. Sparse guidance asks for only material
identities and says a part/activity is neither automatically its parent nor a
separate Object; the model may have treated the UIs as product features. That is
an inference, not a recorded rationale. The source's explicit ongoing-project
wording and separate delivery states make omission material under this screen's
quality criterion.

An earlier sparse GPT-6 screen *did* look up both UI names and still omitted
their bindings, so merely forcing lookup would not close the general gap.
The deeper limitation is not that every possible entity must be bound in the
first pass. A fast first pass may legitimately defer Objects. The current
`finish:true` path does validate only proposed mentions, and a completed
source command is immutable: if later State reasoning needs a new Object from
an omitted mention in that same source, another lookup can find existing
candidates but cannot append a new binding to the accepted command. Search can
retrieve an existing Object for State, and a separately staged source
reassessment can revisit old Evidence, but automatic late creation/binding
inside this batch is not yet a complete path. The needed capability is
source-grounded, on-demand late resolution with refreshed State context and a
new durable command, not mandatory initial enumeration of every noun.

## Decision

Do not promote the sparse rebased path or restart the paused Alpen production
run on this evidence. The immediate repair target is the rebased action
contract: make the permitted identity lookup size explicit and reconcile the
State stage action's envelope shape with the model-facing example and native
tool convention, then verify the existing-belief repair path. A subsequent
fresh-clone live screen must complete and publish the same 22 routes, retain
the UI project identities and material State/Goal coverage, and meet a
predeclared latency/call gate. Preserve this failed database and receipts.
