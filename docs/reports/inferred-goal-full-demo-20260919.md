# Inferred Goal source-to-product demo — 2026-09-19

## Verdict

One small fresh-database live slice passes on current code. A normalized source entered with no
Objects or Goals, automatic identity created Rook Systems and Project Atlas, and the same terminal
assimilation result published five observed State entries plus one Goal. No human Goal declaration
source or Goal API write existed. The Goal is stored with `standing=declared` because the original
CEO record explicitly declares company intent; “inferred” here describes automatic extraction from
the signal rather than the semantic standing of the intent.

The authenticated product path then queued and completed Gap, read Goal Focus, resolved Next and
read the company projection. Gap and Next each used one real Search. Gap discovered and cited a
separately staged, not-yet-assimilated Procurement source describing the cobalt certificate blocker.
Next correctly reused that blocker inquiry as a typed Question. An injected crash after Goal/State
commit recovered with zero model calls; source and Next replay also used zero calls.

The passing receipt is `artifacts/inferred-goal-full-demo-20260919-04/`; its exact preserved
database name is recorded in `configuration.json`. A custom-format database dump restored into a
temporary database with 2 Objects, 1 Goal, 1 Gap assessment and 1 Next run, then the temporary
database was removed. `proof-manifest.json` seals 43 files; the dump digest is
`e07b1f9dcf5b277c5e8393fde90583ba82cfbbfb5a2b55a00cccb9bf5276fdf4`.

## Product and browser continuation

The product boundary now derives `creation_method` from the first Goal version's original source:
`human_goal_declaration` means `externally_declared`; every other admitted source path means
`automatically_extracted`. This display provenance does not replace or reinterpret canonical Goal
standing. Goal Focus also reauthorizes and returns the newest completed Next whose Goal version and
Gap assessment exactly match the displayed current inputs. No new Next store or inference path was
added.

The React inspector renders that current typed Next and exposes Find/Refresh through the existing
authenticated `/goals/{goal_id}/next/resolve` command with exact version pins. A clean browser pass
against the preserved live database displayed the automatically extracted Atlas Goal, current cited
Gap, and current Question recommendation. It added zero model calls. Browser console review found a
duplicate citation-key warning because one Evidence item can support several answer segments; keys
now include occurrence position. A fresh tab then produced zero errors and zero warnings.

The continuation receipt is `artifacts/inferred-goal-product-browser-20260919-01/`. It preserves the
authenticated company and Focus responses, a validation summary, and their digests.

## Successful live result

| Gate | Result |
| --- | --- |
| Fresh normalized source | 2 total Evidence rows after adding the Search-only blocker |
| Automatic identity | 1 completed identity run; Rook Systems and Project Atlas only |
| Automatic State and Goal together | 5 State entries and 1 Goal in the same terminal outcome |
| Explicit external declaration | 0 `human_goal_declaration` source descriptors |
| Goal meaning | Rook Systems launches Project Atlas by September 30, 2026 |
| Goal standing | `declared`, grounded in the CEO-approved source |
| Gap | current; 1 Search; cited both original decision and pending blocker |
| Next | `question`; 1 Search; reused the exact certificate inquiry ID |
| Product API | one automatically extracted Goal; current Goal Focus, Gap and Next visible |
| Recovery/replay | crash recovery 0 calls; source and Next replay 0 calls |
| State epistemics | preserves “no launch observation” versus “launch did not occur” |

Five physical model calls reported 150,562 input tokens, including 65,024 cached tokens, and 7,394
output tokens. Thus 85,538 input tokens were uncached. The successful run stayed below its eight-call
and 320,000-reported-input limits.

## Failures retained and repairs

All failures remain immutable under `artifacts/inferred-goal-full-demo-20260919-01/` through `-03/`.

1. `-01` proved source-to-Goal/State, then the harness granted an unused graph-write scope without
   an attributed Person. `GoalHostPolicy` correctly rejected it. The unused grant was removed.
2. `-02` completed the semantic and product path, then the final proof query referenced the wrong
   table name, `evidence.sources`. It now checks `evidence.source_descriptors`.
3. `-02` also exposed a live semantic defect: Next described reusing an inquiry but typed it as
   Action. Goal Next v8 now says reuse of a supplied open inquiry must be Question with
   `reuse_investigation_id`. The evaluation gate requires that exact behavior.
4. `-03` passed the mechanical gate, but manual State review found “had not launched” derived from
   the ambiguous fixture phrase “No actual launch or exception is approved.” The source now states
   the intended facts separately: no launch observation is recorded, and no exception is approved.
   The gate rejects unsupported nonoccurrence claims.

Across all four attempts, 16 calls reported 544,868 input tokens, of which 261,888 were cached;
282,980 were uncached. They reported 23,744 output tokens. This is the honest campaign cost of
finding and closing the harness and semantic defects; the clean repeatable shape is five calls.

## Batch boundary

The composed ordinary assimilation worker is configured at the existing batch size of 20. Fresh
unresolved identity uses the existing `shared-identity-batch-v1` intake, whose contract accepts one
to eight sources and persists this one-source demo with target size 1. Therefore this is not proof
of a true 20-member batch. It proves the requested small inferred-Goal path. Existing prior
width-20 qualifications remain separate; a new 20-signal Goal-bearing run would be needed to claim
the entire broad full-system boundary again.

For the continuation, the existing real PostgreSQL width-20 atomic assimilation regression and the
integrated Goal→Gap→Next story both passed. This verifies the normal width-20 mechanism and the Goal
path on current code, but they remain independent gates. It does not convert the one-source shared
identity result into a true 20-member automatic-identity run.

## Lifecycle and proof boundary

Added: one evaluation harness, one report, immutable live receipts and one product-browser receipt.
Modified: Goal Next prompt profile v7 to v8, the synthetic source wording, Goal product projection,
React Goal Focus, focused tests and current records.
Superseded: v7 for new Next requests only. Retired/deleted: nothing. Preserved: v7 saved requests,
all failed attempts and databases, historical migrations, existing Goal/State contracts, batch-20
ordinary assimilation, and unrelated Goal-informed Learning work. No schema, migration, authority
model, product command route, worker, feature flag or compatibility path changed. The product read
contract gained creation provenance and optional latest Next; its only consumer was updated in the
same change.

This establishes a representative live source → identity → State plus Goal → Search-backed Gap →
Search-backed Next → authenticated product projection slice. It does not qualify broad-corpus
repeatability, a true 20-member Goal batch, Learning, source revision/reconciliation, access
revocation, Outcome, deployment, load, or continuous production operation.
