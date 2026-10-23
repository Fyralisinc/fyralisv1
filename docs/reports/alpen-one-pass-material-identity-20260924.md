# Alpen one-pass material-identity gate

2026-09-24. This is an isolated live qualification of the native selector path,
not a continuation of the operator-paused Alpen v114 production run. The compared
calls use the same first frozen 19-Evidence batch (`41f850cb3e80f72d3449fad64abb13a9`),
preflight SHA-256 `74f6ba18683f4078de6049db95b8dca237293a16c987d33b3d03c004a32aa73a`,
corpus digest `53db0d5563029917a9eea6292b33d35f8276b288e5990e1d0eaa2001822b6976`,
model `gpt-5.6-sol`, and medium reasoning. Each candidate started from an isolated
zero-batch clone of `fyralis_alpen_fallback_preflight_20260924_01`. Local provider
and database conditions can vary, and one batch cannot establish throughput.

| Run | Batch wall | CLI call | Input / output tokens | Identity lookup / apply | State stage / amend | State effects | Goals | Distinct State-cited sources |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Prior v127 | 329.1s | 319.6s | 769,080 / 14,831 | 3 / 3 | 1 / 0 | 11 | 2 | 15/19 |
| First v128 | 113.0s | 105.0s | 280,495 / 4,726 | 1 / 1 | 1 / 0 | 9 | 0 | 11/19 |
| Reading-guidance v129 | 229.5s | 220.6s | 699,832 / 9,856 | 3 / 3 | 1 / 2 | 12 | 0 | 13/19 |
| Full-source lookup and Goal-guidance v130 | 203.6s | 194.8s | 548,070 / 8,901 | 2 / 3 | 1 / 1 | 10 | 2 | 15/19 |

The first v128 call is **not** a valid 2x win. Its sparse identity submission
bound the meeting document title but missed Turnkey, Morpho Midnight, the Alpen
company facts and the two continuing pursuits v127 recorded as inferred Goals.
The receipt reported semantic success, which only means the submitted work
passed admission. The v129 prompt explicitly instructed the model to inspect
source bodies, not merely titles; it recovered Turnkey and Morpho Midnight
State, but no Goals. Its two amendments repaired a person-identity grounding
error. The remaining Goal gap blocks promotion despite the shorter wall time.

V130 recovered Turnkey's meeting facts and the inferred Morpho Midnight recipe
Goal. It recorded Turnkey's planned native Earn product only as State, while
its second Goal was a Strata refactor that v127 held as State. That may be a
valid additional pursuit, but it is not parity for the missing Earn Goal.
Object ownership also differed for operational State: v127 stored the
bitcoin-fullnode restart under bitcoin-fullnode, while v130 put it under
mainnet0-deployment. This needs source-level adjudication rather than a count
comparison. The 204-second batch is about 1.6x faster than v127, not 2x.

The v128 live setup failure is separately preserved as `first-v128.failure.json`
and its screen log. That first clone lacked the required company fallback Object;
it made zero model calls and is excluded from the comparison. The corrected v128
clone and v129 clone preserve their own databases, receipts and calls directories.

The exact prelookup also exposed a deterministic bug: its 64-name cap returned
early, so repeated speaker labels at the start of a long transcript exhausted
the budget before later proper names. V130 exercised a full-source proper-name
ranking, but its second batch exposed a stronger case: `turnkey` appeared in
lowercase while the Object already existed, and no Turnkey selector was issued
up front. The latest code therefore loads visible registry names/aliases once
per batch, matches whole names case-insensitively across each full source, and
prioritizes organization/project/system candidates for State orientation. A
focused PostgreSQL test covers a lowercase late mention and private visibility;
this last revision has no live-model parity result yet. V130's remaining Goal
and ownership differences block promotion. No live result here licenses
resuming the production run.

An isolated second v130 batch then ran 491s and ended retryable with a
`CodexCliProtocolError`; its failed database, `second-v130.failure.json`, call
events/review trace and screen log are preserved. Initial exact cards included
four previously created people per meeting source but omitted the existing
organization Turnkey because the source wrote `turnkey` in lowercase. The first
State stage also used the older `basis` key for every belief, while the parser
expected `basis_evidence_handles`, yielding one vague whole-envelope error and
a long amendment loop. A later finalization was correctly refused while the
rejected draft remained pending. The latest code fixes the exact-name lookup
and accepts the unambiguous basis spelling, while rejecting duplicate basis
fields; focused tests pass.

The failed v130 database was cloned to `fyralis_alpen_onepass_v131_20260924_01`
for a durable-checkpoint recovery under the registry-name and basis-alias fixes.
The isolated retry completed and published all 22 second-batch routes: one
physical call, 55.4s CLI time, eight State effects, zero Goals, zero partials or
abstentions. This proves the interrupted batch can be recovered without skipping
routes. It does **not** make the batch a 55-second success: the preserved failed
attempt spent 491s first. Nor does it pass the semantic gate. The prior v127
second batch cited 16 of 22 source records across 12 State effects; recovered
v131 cited only 9 of 22 across eight effects. It omitted four credit-market
article records, the EVM implementation record, and a garbling-tooling record
that v127 retained. It also placed David Seroy's Turnkey integration proposal
under Alpen Labs, whereas v127 placed it under Turnkey; another Turnkey meeting
fact did retain Turnkey ownership. These are source-level differences, not just
different counts. The recovery receipt, call trace, screen log and clone are
preserved separately from the v130 failure. The latest code has recovery proof
but no fresh matched live parity or 2x end-to-end latency proof. Production
remains paused.

## V132 joint State repair and fresh two-batch gate

The v130 failure exposed a second host defect beyond the legacy `basis` spelling:
the live model received no exact staging schema, a malformed first draft was
frozen as a same-session repair draft, and applying identity left that draft in
the old identity phase. The v132 provider included the exact staging
schema in the initial prompt, reported missing/unexpected belief fields, allowed
a corrected complete submission when the *first* envelope is structurally
invalid, and revalidates an unpublished draft after identity is accepted. A
semantic rejection still requires a scoped amendment; accepted identity and
State remain subject to canonical checks. Provider-level tests reproduce the
rejected-draft to identity-acceptance to fresh-digest path. No schema, migration,
model setting or production database changed.

An isolated `fyralis_alpen_onepass_v132_20260924_01` clone started from the
same zero-batch database and ran the first two frozen batches with `gpt-5.6-sol`
at medium reasoning. The versioned
`qualification-20260924-onepass-v132/two-v132.json`, calls directory, screen log,
runtime snapshot and database are preserved. Both batches completed, publishing
all 41 routes, with two physical calls, zero Search, zero partials or abstentions,
11 State effects and **zero Goals**. The calls took 117.8s and 55.9s; batch wall
times were 130.0s and 67.4s. Batch one staged once and settled; batch two first
made an invalid amendment and a malformed stage request, then staged a valid
draft. These were protocol mistakes, although they did not cause the v130
locked-draft loop. The rendered prompts were 142,700 and 152,147 characters;
the complete schema added substantial input compared with v130. The frozen
runtime's `codex_cli.py` SHA-256 is
`085ecff9c00242aac221b6014c4493f690c756566b34decbc2e5c98403e1a459`;
its `state_review_session.py` SHA-256 is
`3b91a3fa8ad1e8e4fccc396616386acc9cd3ff3f59675c17b92a74862f9e26d0`.
The working guidance subsequently clarified the new rebase and resubmit
responses; that wording was not in the frozen live prompt.

This fresh run **fails the semantic gate**. Batch one omitted the continuing
Goals that the earlier control had recognized. Batch two published only two
State entries, both about the Turnkey partner discussion and both under Alpen
Labs. The frozen v127 control retained material credit-market, EVM execution,
garbling, retrospective, Jira, and Turnkey facts from those same 22 sources.
The v127 second call suffered an 801.8-second provider disconnect/retry, so
its wall time is not a normal latency baseline. The faster v132 calls cannot
be credited as a system win when they did much less semantic work. The exact
missing-fact coverage remains a model judgment problem that this mechanical
repair does not solve. The one-pass candidate is not promoted and the
operator-paused v114 run remains paused.

## V133 compact field-contract ablation

The full v132 schema added prompt bulk and still missed meaning, so v133 kept
the parser and phase repairs but issued only the schema-derived required
response, Object, belief and Goal-add field names plus concise wire guidance.
The frozen runtime hashes are
`80bf0fd9dc498a8a676d15b653d05bb64af7fcd2f975e020c16ebab5f7872bd9`
for `codex_cli.py` and
`8f464f387a6f31881b012728cdb5ced357062a28fc65fbfea74823c737abe25b`
for `state_review_session.py`. An independent zero-batch clone,
`fyralis_alpen_onepass_v133_20260924_01`, ran the same first two frozen batches
with the same model, reasoning and limits. Its receipt, call trace, screen log
and runtime are preserved in `qualification-20260924-onepass-v133`.

V133 completed both batches and published 41/41 routes with two physical
calls, 22 State effects, zero Goals, zero Search, zero abstentions or partials,
and no failed batch. The calls took 158.1s and 141.6s; batch wall times were
166.1s and 150.1s. Rendered prompts fell to 134,738 and 143,055 characters.
Total reported input/output tokens were 857,181/14,233, versus
484,324/7,944 for v132: the shorter initial prompt did not reduce total
conversation tokens because the model did more work across identity turns.
The first batch required identity corrections after an invalid whole-token
occurrence, then settled State once; the second accepted identity and settled
State once. V133 recovered material EVM, credit-market, garbling, retrospective
and Jira facts lost by v132, but it still omitted the continuing Goals and
stored several Turnkey collaboration facts under the meeting-document Object
instead of Turnkey. The improvement in State coverage over v132 does not pass
the semantic gate, and its increased model time shows that the shorter prompt
alone does not guarantee lower end-to-end latency. The compact field contract
remains the local mechanical repair; one-pass material identity remains
unpromoted. Alpen v114 production remains paused.
