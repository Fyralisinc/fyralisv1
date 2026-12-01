# Alpen State repair and identity timing gate — 2026-09-24

The isolated native replay completed the exact first four frozen batches: 84/84
Evidence routes published, four semantic successes, zero abstentions, partials,
failed or retryable batches, 42 State effects and four Goal versions. It used
four physical `gpt-5.6-sol` calls at medium reasoning. This is a bounded repair
and timing gate, not a release qualification or a continuation of the
operator-paused v114 production run.

The preserved preflight is
`~/fyralis-company-trial-alpen/qualification-20260924-grounding-repair-v127/preflight-prefix84-v127.json`
(SHA-256 `74f6ba18683f4078de6049db95b8dca237293a16c987d33b3d03c004a32aa73a`).
The runtime snapshot, `first-four-v127.json`, four `.calls` bundles,
`first-four-v127.screen.log`, and `timing-analysis.json` are in that same
private directory. The database is `fyralis_alpen_repair_v127_20260924_01`.
The `v127` directory names this isolated experiment; its frozen preflight
retains the current `semantic-object-state-only-v125-material-deltas` prompt
tag. The saved runtime bytes, request files and preflight hash identify what
actually ran. A production prompt-version promotion has not been made.
Each of the first four preflight Evidence and route memberships matches the
saved v126 plan; the database has exactly those 84 distinct batch members and
all 84 joined outbox routes are published. The final receipt reports four
completed and four semantically successful batches.

| Batch | CLI call | Identity window | Identity MCP callbacks | No MCP active in identity window | First State stage | State submissions |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| 1 | 319.6s | 171.2s | 20.0s | 151.2s | 313.4s | one accepted stage |
| 2 | 801.8s | 56.1s | 11.0s | 45.1s | 795.2s | one accepted stage |
| 3 | 255.8s | 168.4s | 14.0s | 154.3s | 250.5s | one accepted stage |
| 4 | 256.3s | 103.2s | 15.0s | 88.2s | 205.4s | one rejected stage; three amendments, the last two settled |

The identity window ends at the final identity MCP completion. Its callback
total includes any nested context refresh, so it is not pure database matching
time. Time outside callbacks includes model generation, provider waiting,
streaming and CLI overhead; the receipts cannot isolate those components.
Across four calls, identity occupied 498.9s, of which 60.1s was measured inside
identity callbacks and 438.8s had no MCP callback active. Median identity
window was 135.8s. Moving name lookup and occurrence anchoring into the host
did not remove the model's task of reading up to 22 Evidence sources, choosing
which continuing entities matter, and emitting/repairing the batch decision.
The rendered initial prompts were 125k–143k characters. The four sessions
reported 2,267,712 input tokens (1,958,784 cached), 42,359 output tokens and
14,006 reasoning output tokens; these are cumulative session usage, including
repeated context across tool rounds, not four prompt token counts.

The 801.8s second call is an external-provider anomaly, not an 802s identity
operation. Identity settled at 56.1s, then 739.1s passed before first State
staging. The saved CLI stream reports two websocket idle-timeout disconnects
and retries during that interval. The run succeeded, but this outlier defeats
any claim of a twofold overall throughput gain. Median whole-call time for
the four batches was 288.0s; the sample is small and uncontrolled.

The identity trace exposed four failed protocol submissions. Batch one
needed a novelty lookup before creation. Batch three initially rejected
`Morpho` occurrence one because `source_spans` counted the substring in
`Morphos` first; an unfinished-prefix tool error and a pending-decision
omission followed before the fourth submission was accepted. The
checkout now counts whole-token spans *before* interpreting an occurrence and
the identity prompt says so. A PostgreSQL regression reproduces the exact
`Morphos`/`Morpho` case. This fix was made after the frozen runtime snapshot;
the four-call receipt does not measure its latency benefit.

Batch four's first State stage rejected `ambiguous_object[bridge]`. The model
used the existing path-repair protocol: it ultimately retained the reported
withdrawal-assignment data split under Alpen Labs as `bridge (identity
unresolved)`, instead of inventing a Bridge Object binding. It also revised
the cited Jira issue wording. Its first three-edit amendment failed because
removing Object row five shifted a later edit addressed to Object row ten;
the second and third amendments settled, with no second complete stage. The
checkout now applies independent path edits against original row indices;
replaying the exact captured first amendment through the new editor produces
the intended 11-to-10 row transformation, company fact insertion and later
revision. The live rejection also exposed that direct State revisions did not
receive the new exact `state_issues` path. The checkout now maps a uniquely
identified revision to its saved belief path and cited Evidence. Both
post-snapshot fixes have focused tests, but were not used by this live call.

The saved v126 batch-four call took 536.8s and made 13 amendment attempts,
12 unsuccessful. This v127 batch-four call took 256.3s and made three
amendments, one unsuccessful. Its first three predecessor batches and prompt
contract were not held identical to the saved v126 State/Goal context, so the
2.1x observed time difference is not an isolated causal estimate. The
first-four replay also does not prove complete fact-level source coverage:
the representative unresolved bridge fact survived, while the receipt lists
23 of 84 trigger Evidence IDs with no State/Goal citation. Uncited is not the
same as unimportant, and cited is not the same as fully understood. Other
omitted or paraphrased source details need adjudication before bulk promotion.

The changes modify the existing parser, rejection feedback, State admission,
identity occurrence conversion and unpublished path editor. They add focused
tests and this versioned report. They supersede redundant same-question
rejection, opaque addition/revision diagnostics, substring-counted identity
occurrences, and order-dependent path edits. Historical receipts, failed
databases, canonical source/identity admission, model settings, and paused
production remain preserved. There is no schema, migration, provider
transport, configuration flag, or dual-write change. A new frozen live gate
with the *post-snapshot* fixes and source-level semantic review is still
required before production continuation; no bulk run was started.

Verification after the post-snapshot fixes: the focused provider, State
admission, shared identity and joint identity/State PostgreSQL suites pass;
Ruff check, formatting check and `git diff --check` pass for touched files.
The broader repository suite was not run in this shared, dirty checkout.
