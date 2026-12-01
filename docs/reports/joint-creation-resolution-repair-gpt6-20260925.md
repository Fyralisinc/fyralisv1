# Native joint creation: Alpen ownership and repair follow-through

2026-09-25. This is a follow-up to the [rejected v7 gate](joint-creation-stage-gpt6-20260925.md).
It changes the active native shared path for **new** batches to
`shared-identity-batch-v8-resolution-repair`. Historical v6/v7 receipts and the
operator-paused Alpen v114 run were not resumed or rewritten.

## Observed defects and changes

The high-reasoning v7 second batch saw David Seroy describe Alpen's effort to
build an ecosystem and pursue larger distribution partners. Its first State
submission described that pursuit but proposed no Goal. The cited transcript
had no Alpen Labs binding, so an organizational Goal would also have failed
owner grounding. The old stage adapter validated a match-only identity batch
before applying the matches, causing three avoidable person-attribution errors.
An earlier creation lookup had paged out without marking an exact proposed name
checked. Search after a settled draft also made the returned amendment digest
stale.

The v8 host now issues a source-local **affiliation candidate** when an email
domain stem exactly matches a visible organization name, such as
`alpenlabs.io` and `Alpen Labs`. This is a candidate, never a binding or proof
of company intent. The model must resolve the relevant organizational mention
or pronoun from the speaker's statement. Joint staging applies match-only and
creation decisions before State/Goal validation. Creation checks its exact
name at staging; a newly discovered collision returns to the model, while a
full broad candidate page cannot cause a repeated novelty rejection. The
latest settled draft digest can amend after Search; the host rebases and
validates the amendment before returning a fresh digest. None of these paths
weaken canonical source grounding.

The prompt names distribution and ecosystem outcomes as possible continuing
Goals, requires `owner:null` on a revision, and limits `grounded_objects` to
Objects whose future state or participation is actually part of the target.
A speaker is retained in Evidence attribution, not added to the Goal merely
for speaking. A narrow stage check asks for a targeted Goal review when new
State explicitly says an owner is “actively pursuing” something and no active
or proposed Goal for that owner is present. It does not demand a no-Goal
explanation for every source.

## Frozen live screen

Three fresh PostgreSQL clones from
`fyralis_alpen_fallback_preflight_20260924_01` ran the exact first 19 and next
22 Evidence. Each used `gpt-6-sol` at high reasoning, one physical call per
batch, the same source membership and corpus, and preflight SHA-256
`b60608b9bb5954a74f12cf0ba64a6df4f0fc61d4b6cdb5cac4411b55a6915a4d`.
The third run exercised the final promoted prompt.

| Run | Alpen pursuit | Other Goals | Review outcome |
| --- | --- | --- | --- |
| Initial v8 | First-batch Alpen distribution Goal, then revised for larger partners | Turnkey Earn | One revision `owner` wire repair in batch two |
| Owner rule | Alpen Goal revised after the later transcript | Turnkey Earn and Morpho cookbook | One newer-context repair caused by an extra speaker in `grounded_objects` |
| Final v8 | Second-batch Alpen Goal grounded in the exact David transcript | Turnkey Earn and Morpho cookbook | One false-positive first-batch State grounding repair; second batch settled first try |

In the final run, source `ev_3e0c8d36a4b0f3451c92d08d899db141` has a
resolved `we` binding to Alpen Labs. The Alpen Goal cites that same source and
sets the future outcome to building a focused ecosystem and securing larger
distribution partners for fixed-maturity Bitcoin-backed borrowing and dollar
Earn. Its `grounded_objects` contains Alpen Labs only. The final two batches
published all 41 routes, recorded 19 State effects and three Goal versions, and
used two physical calls and three Search queries. CLI process time was about
192.0 seconds for batch one and 146.7 seconds for batch two. One early MCP
stage invocation in batch one was rejected as `invalid_arguments` before the
review callback; its attempted arguments were not saved, so its exact cause is
unresolved. The first reviewed stage later rejected “wallet infrastructure.”
The cited transcript uses that exact descriptive phrase, but canonical
grounding matched its last word to two unrelated catalog Objects named
`Infrastructure` and `infrastructure`. The model removed the phrase through a
path amendment and the draft settled. This was a false-positive identity
collision, not an unsupported source claim. Batch two had one accepted stage
and no amendment.

Read-only inspection of the preserved v8 database found that these are
different imported source containers: `Infrastructure` is a Notion page
(`notion.page.id=299901ba-000f-803c-92a2-d3e86f3d345d`, kind `document`),
while `infrastructure` is a Slack channel
(`slack.channel.id=C098V0P55QR`, kind `other`). The importer registers
containers by stable source reference, and the Object table indexes names
without making them unique. Their separate identities are warranted; treating
either as the referent of this transcript's ordinary phrase is not.

The amendment retained the proposed white-label product but omitted the
source-supported wallet-infrastructure detail. The rejected stage was
`state_uncertainty_not_supported_by_basis[infrastructure]` on the Alpen Labs
fallback State row citing `h_774a590e9094da043ab37732`. Its feedback excerpt
itself contained “finished product that involves wallet infrastructure.”
The existing exact matcher is case-insensitive and returned both unrelated
Object IDs for that word. The repair was needed to satisfy that matcher and
was avoidable in principle with a source-grounded way to mark descriptive
language as literal. Simply disabling ambiguous-Object admission would risk
allowing genuinely unsupported Object references. The initial invalid MCP
call is a separate event; without its attempted arguments, avoidability cannot
be determined from the saved receipt.

The final preflight and receipt are preserved at
`/Users/rachinkalakheti/fyralis-company-trial-alpen/qualification-20260925-joint-creation/resolution-repair/preflight-v2-high.json`
and
`/Users/rachinkalakheti/fyralis-company-trial-alpen/qualification-20260925-joint-creation/resolution-repair/v2-two-high.json`
with its `.calls/` bundle. The final receipt SHA-256 is
`1120d14a8d897f9fc6c813eb3a4e2f7462913aa33a7fe03f6aceccaf3319219d`.
Both earlier v8 runs, their databases, requests, repairs and receipts are also
preserved in the same qualification directory.

## Proof and lifecycle

The candidate passed 51 joint identity/State tests and 22 existing State draft
and direct Goal tests before promotion. The active checkout has the promoted
native v8 behavior and supporting test fixtures; afterward, only its legacy
nonselector collision guard and an `ObjectKind` import path changed in runtime.
The native v8 path was not live-retested after those edits. The active checkout's
combined focused and adjacent shared-batch, Goal, and native-review regression
run passed. That pass retained
the legacy broad-name guard for short/full-name collisions and updated the
native-review expectations for identity-first staging and post-Search draft
rebase. This proves a bounded source ownership and Goal recovery on 41 of
26,351 frozen Evidence records, not
complete company understanding, downstream correction or Retrieval quality,
latency superiority, or production operation. The final run still has one
false-positive State repair and one invalid tool invocation; zero repair calls
is not established.

The active checkout also passed Ruff and `git diff --check` on the touched
files. The repository-wide contract snapshot check still reports ten existing
model-surface drifts outside this change. The architecture check reports eleven
existing private-import violations after removing the one introduced during
promotion. Neither global check is claimed as passing.

Added: affiliation candidate issuance, exact creation collision check,
positive pursuit review, and focused tests. Modified: native staging order,
Goal/identity guidance, draft amendment rebase and native contract. Superseded
for new batches: v6's separate handle-acquisition requirement for a new Object
and match-only State validation before identity acceptance. Retired from the
new path: the repeated broad novelty lookup. Preserved: source authorization,
cutoff, namesake review, canonical State/Goal admission, Search, rebased v5,
historical migrations and receipts, old pinned runtimes, and paused Alpen
v114. Deleted: no schema, migration, stored evidence, prior receipt or
production data. There is no feature flag, dual write or new background job.
Old v6 sessions need their pinned runtime for recovery; no v8 replay is used
to reinterpret them.

The remaining qualification gate is a later correction and cited Retrieval
test plus an independent source-coverage review on material sources outside
these 41. The 41-route result is evidence for this specific failure, not a
reason to resume the paused production run.
