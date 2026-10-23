# Alpen assimilation optimization implementation — 2026-09-22

## Boundary

The operator-paused production run in `fyralis_alpen_full_20260922_v1` was not resumed or
rewritten. All trials below use migrated, isolated PostgreSQL clones of the imported Alpen
snapshot. Failed and successful calls, preflights, and receipts are preserved under
`~/fyralis-company-trial-alpen/optimization-20260922/`. The prior v108 preflight and its
1,746-batch/13,158-Evidence target remain historical evidence; new plans have different batch
membership and require a separate promotion decision.

## Observed bottlenecks and changes

The existing candidate reader hydrated each Object with a new connection and multiple queries.
It now loads candidate rows, definition support, and visible aliases in bounded pages on the
same connection, retaining visibility, cutoff, ranking, namesake paging, and exact-support
checks. A read-only 13-source sample under the new code took 1.362 seconds and opened 45 total
connections; this is not a paired timing against the historical 6.35-second sample. Focused
namesake, access, prepared-identity, and paging tests pass.

Identity rejection feedback now offers a short exact source quote for each ambiguous mention
location and returns the preserved pending proposals when a correction omits them. The model
still chooses the occurrence and identity decision; the host does not infer either. State
review guidance asks for direct correction within the conversation and selected draft reads
only when exact stored rows are needed. Goal guidance spells out the existing mechanical
grounding rule. These are repair-turn hypotheses, not measured reductions yet.

New preflights can split one exact Evidence prefix and distinguish the mandatory-context
**packing limit** from the larger live Retrieval bootstrap budget. This distinction is necessary:
a 40,000-character preflight packed 19 triggers at 39,879 estimated mandatory characters, but
the first isolated live attempt stopped with `mandatory_context_budget_exceeded` after identity
added required references and Object context. Its failure receipt and call artifacts are
preserved. A fresh 40,000-character packing / 60,000-character live-budget plan retains the
same 19-record first batch and reserves room for the post-identity refresh.

With the new current prompt, the exact 13,158-record prefix packs into 1,182 batches at 30,000,
1,007 at 35,000, and 873 at 40,000 mandatory characters, versus 1,746 in frozen v108. These are
planned conversation counts only. Sampled complete initial requests from the 40,000 plan were
124,380–188,555 characters under the 300,000-character guard; the later search/State envelope
is still checked at execution. The plan is not a claim that every future batch is safe or faster.

## Live gate and remaining qualification

The first 19-record 40,000-packing/60,000-runtime canary completed one semantic batch in one
physical model call, publishing all 19 routes, three State effects, and three Goals, with zero
abstentions or partials. The provider process took 647.7 seconds and reported 1,519,507 input
tokens, 1,409,792 cached input tokens, 17,113 output tokens, and 5,843 reasoning-output tokens.
It required repeated identity submissions, two explicit Searches, one Investigation lookup,
one rejected State stage, a draft read, and a successful restage. One Goal appears to promote a
one-off request to use an external fullnode for testing into a continuing pursuit; semantic
quality is therefore not yet qualified.

The same 19 Evidence records, in the same order, completed as 12+7 in two 30,000-packing /
50,000-runtime calls. Both batches were semantic successes with 19 published routes, 16 State
effects, 20 State versions and four Goals. The provider processes took 762.0+412.8 seconds and
reported 2,419,486 input tokens, 2,237,184 cached input, 31,659 output and 8,673 reasoning
output. Relative to this control, the 19-record packing took 44.9% less provider time, 37.2%
less reported input and 45.9% less output. Both arms still proposed the one-off fullnode Goal.
Their State sets differ materially: the smaller batches recorded partner-integration and audit
details missing from the larger batch, but also created granular entries about external articles,
repository usage hints and one-off infrastructure activity. Count difference alone is not a
quality verdict; neither packing size is promoted.

Both arms exposed a tool-schema mismatch: the frozen batch allows up to 100 sources, while one
`apply_identity_decisions` call allowed only eight. The model submitted nine and twelve sources;
both were rejected before identity validation. The tool now accepts up to the same 100-source
batch maximum, retaining host checks for issued unique sources and source-ordered commit. The
smaller control exposed another repeated repair: after a rejected first State stage returned a
`repair_digest`, the model copied it into the `digest` field of an amendment. There was no frozen
draft, so both amendments were rejected. The host now accepts that exact still-pending repair
digest in either field only while no draft exists. A wrong/stale digest does not gain authority.
The rejection response now states the available repair path explicitly. Goal guidance also says
that a one-off machine use or testing request is a task, even when phrased as "I want to." These
changes are prompt-versioned as native v112 and State-only v111; prior v111/v110 preflights remain
readable but cannot execute under the new current contract. A fresh native v112 canary on the
same first 19 records completed in an isolated clone. Its receipt is
`think-v112-pack40000-runtime60000-first19.json` (SHA-256
`11eb7d9780b2d55c458c0269878a34f620cfab810962338d80eb5ec33fd5c341`). All 19 routes
were published in one semantic-success batch, with 13 State effects, 18 State versions, two
Goals, one Search, no abstention or partial, and one physical model call. The process took
573.7 seconds and reported 1,278,865 input tokens, 1,169,152 cached input, 15,034 output
tokens and 4,164 reasoning-output tokens. Relative to the previous v111 19-record canary, this
was 11.4% less provider time and 15.8% less reported input; uncached input was essentially
unchanged (109,713 versus 109,715), so the input reduction was cached material. One run per
version does not isolate which change caused the difference.

The widened identity tool eliminated the two previously observed schema rejections, and the
State proposal settled in one stage without a draft read or amendment. Identity still needed
six submissions: three rejected for a missing mention quote, incomplete novelty lookup, and
ambiguous location, then three accepted. Thus the tool repair removed a failure mode but did
not establish fewer identity turns. All but the one-off fullnode request received direct State
basis, and that request no longer became a Goal. Both Goals concerned Turnkey's prospective
recipe/product work and cited meeting Evidence. The State set also includes low-value
document-operation instructions and external article summaries on their document Objects.
That granularity and the difference from the smaller-batch control prevent a broad semantic
quality or bulk batch-size promotion. Exact first-batch membership matched the v111 canary;
the remaining 1,312 new-plan batches were not run.

No change to model, reasoning effort, same-tenant concurrency, Evidence authority, explicit
Search, admission, or publication is promoted from these trials. Retrieval's existing 24-term
automatic query remains provider-free/read-only qualified only; optional candidates changed in
the prior saved replay. Promotion requires a same-record comparison covering latency, cached and
uncached input, output, source/Goal/State semantics, citations, route membership, interruption
recovery, and replay. A faster but semantically weaker packing size must fail that gate.

Focused identity, State/Goal review, company-source preflight/CLI, retrieval and prompt tests
passed, as did Ruff lint/format and `git diff --check`. No live replay or interruption was
performed for the new plan; those remain separate gates.

## Lifecycle inventory

- Added: optional exact-prefix and packing-limit preflight controls, focused tests, and versioned
  private test preflights/receipts.
- Modified: identity candidate hydration and rejection feedback; identity submission limit;
  State repair handling and Goal guidance; prompt version and company-source preflight CLI.
- Superseded: per-candidate Object hydration for current reads and the assumption that initial
  mandatory cost equals post-identity mandatory cost.
- Retired/deleted: no schema, migration, Evidence, State, Goal, Search, or publication contract.
- Preserved: production v108 database and receipts, old readable preflights, failed isolated
  attempts, current native execution, and all authority checks.
- Deferred: bulk continuation and any batch-size/model promotion until the live semantic and
  cost/latency gates pass. No temporary dual-write or background compatibility worker was added.
