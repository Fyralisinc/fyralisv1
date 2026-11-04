# Rebased Semantic Workspace: first live comparison

Status: opt-in implementation candidate; not promoted to Alpen or production. The operator-paused
Alpen v108 bulk worker was not restarted.

## Frozen comparison

Both arms used one isolated, empty PostgreSQL test database with the same synthetic source:
Project Lantern is a continuing cancellation-safe recovery project, and its delivery milestone is
August 7. Both used GPT-5.6-sol at medium reasoning, the current company semantic contract, the
same initial Evidence/identity state and trusted admission. The native arm used one CLI/MCP session;
the rebased arm used a fresh CLI process after each host action. Full call artifacts are in
`artifacts/semantic-workspace-native-control-20260922/` and
`artifacts/semantic-workspace-rebased-canary-20260922-v2/`. These are separate test databases and
versioned receipts, not an in-place treatment of the paused Alpen database.

| Arm | Physical calls | Reported input | Cached input | Uncached input | Output | Provider elapsed |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Native control | 1 | 95,140 | 73,088 | 22,052 | 1,130 | 46.747 s |
| Rebased v2 | 4 | 49,939 | 13,568 | 36,371 | 1,621 | 71.979 s |
| Rebased v3 | 4 | 50,288 | 6,784 | 43,504 | 1,672 | 71.053 s |
| Rebased v4 (batched-read envelope) | 6 | 75,601 | 6,784 | 68,817 | 2,102 | 95.333 s |
| Rebased v5 (fresh identity coverage) | 7 | 95,309 | 13,568 | 81,741 | 3,436 | 136.038 s |
| Rebased v6 (settled draft guidance) | 4 | 50,728 | 6,784 | 43,944 | 2,408 | 96.167 s |

Both published and replayed with zero extra model calls. Native staging and rebased staging each
submitted the same two State answers for the same trigger: the continuing recovery-project purpose
and the August 7 delivery milestone. Rebased actions were identity lookup, identity application,
State staging and finalization. Native's single process used its internal staging tool.

The rebased arm used 47.5% fewer reported input tokens, but 65% more uncached input, 43% more output
and 54% more provider time. The extra process/model round trips dominate this easy case. A dollar
comparison requires a frozen cached-input/output price schedule; raw input reduction alone does not
prove normalized cost reduction. This case **fails** the plan's latency gate, so it cannot justify
promotion or a larger Alpen run. It is a single easy case, not a broad-corpus verdict.

The v3 canary kept the same semantic result after guidance asked the model to skip unnecessary
lookup. The v4 canary introduced an action array so independent reads can share a model turn;
focused recovery tests passed, and the live model again published the same two State answers.
The model chose two name lookups and a Goal lookup, each in its own response, so this case did not
exercise a live batched-read choice and grew to six calls. The v4 result is a failed optimization
gate, not evidence of a latency benefit. Its separate call artifacts and receipt are preserved in
`artifacts/semantic-workspace-rebased-canary-20260922-v4/`.

The v4 prompt exposed an old identity card still marked incomplete after a completed name-scoped
lookup. The v5 repair labels initial coverage separately and includes completed lookup names in
the current card. It removed redundant name lookup in that run, but the model then called
`read_state_draft` twice after a settled draft, receiving `no pending State proposal` and restaging.
The v6 guidance explicitly directs a settled draft to `finish` using its digest. V6 completed in
four calls with a State receipt, yet still took 96.167 seconds and used 43,944 uncached input tokens.
The v5 and v6 receipts and calls are preserved separately. These are observed prompt-path defects
and narrow repairs, not proof that rebasing is cheaper or faster on the target corpus.

## Failed first attempt and repair

The first isolated rebased attempt, preserved in
`artifacts/semantic-workspace-rebased-canary-20260922/`, was deliberately interrupted after the
model repeatedly emitted malformed identity lookup envelopes. The action description said only
"IdentityBatchLookup JSON" and did not disambiguate direct arguments from former MCP wrappers.
The repair added concrete direct argument examples and told the model to advance after a complete
lookup. A new isolated v2 run then completed in four calls. The failed response/request artifacts
remain intact; no failed batch was relabeled a success.

## Provider-free gates

Focused PostgreSQL tests exercise identity lookup/acceptance, two State dispositions, Search
receipt reconstruction after interruption, model-response and post-action crashes, exact replay,
batched read-only Search plus identity lookup, and preservation of the native path. A synthetic
30-turn test verifies that old transcript bodies
stay outside the next prompt. Separate preflight coverage checks a 40-call rebased ceiling and
historical native preflight compatibility. These prove mechanics, not live quality on hard cases.

## Open gate

The current candidate needs matched difficult cases with ambiguous identity, Search, Goal
continuation, Investigation reuse and corrections, plus sequential State/Goal transfer. Compare
actual cached and uncached token prices, latency and semantic correctness under the same frozen
retrieval version. Keep native as the active lane until the plan's no-regression, 40% normalized
cost and 30% median publication-latency gates pass. If they do not pass, do not switch Alpen.
