# Alpen 1242–1243: stopped at the first failure

Batch **1242 failed**; **1243 was never dispatched**. No proposed State, Goal or Object changes
were published. Full measured host latency was **45.353 seconds**, exceeding the existing 45-second
gate by 0.353 seconds; total elapsed time was **193.074 seconds**. This failed attempt does not
prove the latency or correctness of a completed batch.

## Runtime and authorization

Used the existing `codex/fyralis-consolidated-20261030` branch at committed revision
`2a57424d419c621af18f6718ecc48e0a26f8a725`. All 716 frozen runtime files match that committed
revision and remain unchanged. The preservation gate passed against a separately materialized
committed tree. Concurrent unfinished Learning edits in the shared checkout were neither imported
nor changed. No new branch, runtime repair, schema, migration, provider policy or frontend change.

Reused the held continuation `fyralis_workspace_alpen_cb4a81135152`, OID 603662453, complete through
1241. No database copy was created. Each authorized batch retained the existing one-contact limit,
600-second contact timeout, 6-million input-token ceiling and gpt-6-sol/high configuration. Only
1242 consumed a contact: 1,176,313 input tokens (1,076,096 cached), 9,578 output tokens, including
4,900 reasoning tokens. Accounting has zero unknown or in-flight calls; the allowance is closed.
No second contact, Learning execution, company API or embedding call occurred.

## Failure and correctness

Final admission rejected the draft because a required existing Mosaic State review was missing:
`olste_bbdc8f6b3002d5e7fdc1cc43244ee203`, concerning the June/July bridge-operator setup and transfer
failure pattern. The response was `joint_response_invalid`, path `response`, with an empty targets
list. Three staging submissions had already returned `settled=True` despite this omission.

The saved lookup delta and a pure reproduction using the frozen native codec expose a host
reference mismatch: `required_state_review_entry_handles.replace` retains the raw `olste_…` ID,
while the corresponding belief body is projected to an issued `R#` reference. Copying the raw
required ID into a native decision raises `unissued_reference`. The codec resets the field to
`replace`, losing the parent reference field. Issuing the MCP payload a second time does not repair
it. The exact live R-number was not captured; the reconstruction's particular number is not a
claim about the model's original label. The raw-versus-issued mismatch is independent of the seed.
Therefore the missing decision is established, but describing it as a clearly actionable model-only
omission would be unsupported. Canonical required coverage is also checked too late: staging's
`_check_atomic_native` accepts the draft; final native admission rejects it after the contact ends.

The runtime then prepared another author contact before the one-contact allowance refused dispatch.
The durable batch error is consequently `ConversationAllowanceExceeded`; that is the secondary
stop mechanism, not the original admission failure. No correction or retry was attempted by this
operation after the failed command returned.

All 13 proposed State decisions (11 additions and two existing-entry revisions), the one proposed
Goal revision and cited source messages were reviewed as **unpublished drafts**. One concrete
semantic defect remains: the Testnet III rotation answer describes the July 17 checklist and later
coordination request as coming from different participants; both original messages have the same
Slack actor. Operating facts otherwise preserve the scoped distinctions between proposed and
performed changes, conditional versus completed rotations, reported restarts and unidentified
causes, and a requested ConfigMap check versus a completed check. This scoped review is not a claim
of general semantic reliability.

The Alchemy revision keeps its existing private RPC history and adds the supported documentation,
test-endpoint and gas request. Its Goal revision preserves the requested outcome and standing.
The original Strata bridge nag entry remains byte-for-byte unchanged and distinct from Alchemy;
no cross-company canonical change was published.

## Complete host timing

| Interval | Seconds |
| --- | ---: |
| Entry through CLI completion | 193.074 |
| Model process envelope, including native host work | 162.492 |
| Host work outside the model process | 30.582 |
| Observed host work inside the model process, union of spans | 14.771 |
| **Full host work** | **45.353** |
| Model/transport/idle remainder | 147.721 |
| Runner-only host counter, excludes wrapper/startup | 43.767 |

Use 45.353 seconds for the acceptance gate. The runner-only counter understates the requested
complete boundary. Timers include preparation, native operations, final admission and accounting;
nested spans are unioned rather than summed. Initial bootstrap took 1.956 seconds and context
preparation 8.027 seconds. Final admission took 1.265 seconds. Approximately 12.77 seconds followed
rejection before the unaffordable second-contact attempt stopped, including bootstrap 3.187 seconds
and context preparation 9.086 seconds. These are measurements of this failure path, not a completed
publication comparison. Model-process remainder includes transport and idle time, not pure inference.
Offline freezing, baselines, semantic review and post-run readback are outside assimilation timing.

## Requirement → affected paths → executed proof → gaps

| Requirement | Affected boundary and executed proof | Remaining gap |
| --- | --- | --- |
| Use consolidated behavior | Exact committed freeze, imported-module provenance and pinned consolidation gate | Concurrent Learning WIP deliberately unqualified |
| Stop on first failure | 1242 exit/admission/allowance receipts; no 1243 dispatch or allowance; fresh-process readback finds all 1243 routes pending and unclaimed | Neither batch completed in this operation |
| Review required existing State | Saved lookup/final draft, frozen codec reproduction, three accepted stages followed by canonical rejection | Reference projection and early coverage validation remain unfixed; no successful correction proof |
| Preserve authority and publication | Read-only comparison of 25 owned table scopes; canonical State/Goals/Objects unchanged; all 30 failed routes pending; no final publication receipt | Containment and durable failure readback do not prove workflow recovery |
| Preserve original evidence and pauses | Four original databases/97 scopes compared before/after; 716 frozen files unchanged; prior file hashes and saved control-file history | No production qualification |
| Measure full host latency | Entry/process/native/accounting interval receipts, including rejected next-contact preparation | 45-second gate fails; successful full publication latency unmeasured here |
| Source-grounded correctness | All final draft decisions and cited originals reviewed; specific same-author attribution defect recorded | Draft quality failed; general semantic quality unproved |

Only evidence routing and durable batch/attempt/member/shared-session bookkeeping changed in the
owned database. A fresh read-only process confirmed the same rejected draft and retryable batch,
no final publication receipt, unchanged inherited unfinished records and unclaimed 1243 routes.
All 14 company execution tables remain empty. The first original-preservation check timed out
at connection before producing a comparison; its failed log remains preserved. All four original
OIDs were then confirmed present, and an explicit read-only check matched all 97 scopes. This is durable **failure readback**, not completed
batch replay, scripted correction success or live recovery qualification.

## Lifecycle and records

Added versioned timing, usage, source-level quality, codec reproduction, failed-draft custody and
preservation receipts; modified only operation controls and meaningful documentation. No runtime
contracts were superseded or retired. Original failed-run bundles, receipts, paused records and old
allowances remain preserved. Of 3,059 prior protected files, 3,058 are unchanged; the sole mutation
is the continuation `progress.json`, intentionally recording the first-failure hold. Its exact
previous bytes are retained. Both operation and head controls prohibit automatic continuation.

Keep the single owned database for the current failed-draft investigation and human-held
continuation. No copy was retired because it still has those consumers. After they close and compact
receipts are preserved, recheck exact OID/clients, use ordinary DROP without forcing clients and
record final absence/free space. No unattended cleanup or resumed batch is authorized. The final
lifecycle receipt records current size, clients and free space.

Current, Journey and Learnings receive dated operation findings. Decisions does not need a new
architectural decision: no runtime behavior changed. TODO needs no status change: failures remain
open, not agreed postponements. The plan records the bounded operation. Documentation and compact
JSON receive scoped whitespace/parse checks; no unrelated test suite or additional model run.

Compact receipts: `artifacts/alpen-live-1242-1243-consolidated-20261030/`.
Complete source/model/draft custody stays private at:
`/Users/rachinkalakheti/.local/share/fyralis/qualifications/alpen-consolidated-continuation-20261030-01/main-continuation-20261030-01/live-1242-1243-consolidated-20261030-01`.
