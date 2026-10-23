# Joint creation and State/Goal staging: isolated live gate

2026-09-25. This report closes the bounded native-path experiment proposed in
the [plan](../plans/fyralis-v1-joint-creation-stage-20260925.md). It tested the
user's simplified sequence: prepare cheap Object candidates, omit a separate
identity-model phase, let one model submission propose any missing Object with
its State and Goals, then let the trusted stage apply identity and validate
State/Goals.

## Contract and prompt changes tested

The candidate allowed a new Object's State and Goal to cite `S1/N1` in the same
stage envelope as its identity creation. Trusted code checked the source-local
identity decision, applied accepted identity, resolved the local reference to
an issued handle, and used the existing canonical State and Goal validators.
Existing Object context still had to be read before a change when it was not
preissued. The rendered selector, State and Goal guidance was revised to ask
for separate material owners in mixed-party material, keep tentative pursuits
as inferred Goals, and submit new identity with initial State/Goals. The
candidate native contract was `v7-joint-creation`; rebased v5 was untouched.

Focused provider-free checks covered new Object plus State/Goal staging,
invalid references, mentions and citations, partial-prefix correction,
interruption and replay. They passed, along with the adjacent identity and
Goal checks (about 96 focused tests). This establishes mechanical validity,
not source completeness or live-model reliability.

## Frozen first-batch screens

The source payload was the same first 19 Alpen Evidence records, preflight
digest `3f42f9d5c1cf3bba0ccc0b60049cc0101910a4bc9c27f450103648b21a25024a`.
Each screen used an isolated zero-batch clone, `gpt-6-sol` at medium effort,
one physical model call and the same reconciliation request. The exploratory
call overlapped active checkout edits and is not an exact frozen-runtime
comparison. The next two copied full candidate runtimes before execution.

| Screen | Runtime and prompt | CLI wall | Objects | Goals | State readback |
| --- | --- | ---: | --- | ---: | ---: |
| Exploratory | mixed active checkout, request prompt SHA `44b73b64` | 306.6s | Turnkey only | 0 | 13 versions |
| Revised frozen | runtime SHA `e567bcd1`, prompt SHA `e2cd3fcb` | 180.8s | Turnkey, Morpho Midnight | 1 | 20 versions |
| Final prompt frozen | runtime SHA `3dcbb06e`, prompt SHA `a6334c65` | 258.9s | Turnkey, Morpho Midnight | 0 | 14 versions |

The revised run admitted the Turnkey native Earn Goal and retained the separate
S4 Turnkey API State. It treated the tentative recipe/cookbook pursuit as State
only. Its first Goal proposal used uppercase `ADD`, although the wire accepted
lowercase `add`; a repair corrected it. The final prompt explicitly clarified
the enum and tentative pursuit rule, yet the first stage contained no Goals
and final readback still had none. It used 16 State-repair tool events. This
variation is evidence of an omission problem, not a successful prompt fix.

The live receipt's `semantic_successful_batches=1` records mechanical batch
completion. All 19 routes published in each screen; those counters do not
establish correct Object, State or Goal coverage. The frozen revised and final
receipts report 400,796 and 1,389,830 input tokens respectively, mostly
cached in the latter run, and 5,968 and 8,170 output tokens. The wide
variation and repair work prevent a latency or cost benefit claim. No second
22-Evidence batch, later correction, Retrieval check or production run was
executed because the first-batch semantic gate failed.

The revised frozen runtime digest is
`e567bcd14adff675ef01ecbfc562c7470a691192f27f2452952349c6a3274623`;
its saved prompt digest is
`e2cd3fcb68d9424e3afcbb851f80e517ac7ba978c49d2b7294b4f3d7a00164c7`.
The final frozen runtime digest is
`3dcbb06ed2097c9d5a8fb09f73c61b1d2e32b575eb8c2425bb177f6d2d2a4588`;
its saved prompt digest is
`a6334c655d878ea60bb10b857d4b8718851c05d12b344ba9cf8af18ead9258ba`.
Runtime digests hash sorted relative paths and file SHA-256 digests with a NUL
separator; prompt digests hash the UTF-8 saved request prompt.

## Decision and lifecycle

Reject this v7 candidate for active promotion. Its trusted stage can remove
one separate handle-acquisition turn, but the tested prompt did not reliably
make the model include the supported Goals. Preserved: both frozen runtimes,
candidate tests, model requests/events/reviews/responses, receipts and the
three isolated databases (`fyralis_joint_creation_20260925_01`, `_02`, `_03`).
The bundle is at
[qualification-20260925-joint-creation](/Users/rachinkalakheti/fyralis-company-trial-alpen/qualification-20260925-joint-creation/).
Removed from the active checkout: the v7 stage adapter, prompt changes,
contract bump and new candidate tests. Deliberately preserved in the active
runtime: native v6 exact context, rebased v5, current identity/State/Goal
admission, namesake and novelty checks, and all preexisting user changes.
There was no new schema, migration, configuration, background job or feature
flag. Historical receipts and paused Alpen v114 remain unchanged.
