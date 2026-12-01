# Background company Goals — implementation and bounded qualification

Date: 2026-09-26. Checkout: `codex/semantic-workspace-rebased-assimilation`,
HEAD `78e1045459685251a01344c5b675e7c66ec3793c` plus preserved dirty work.

## Behavioral decision

A Goal's owner is the pursuing entity. Company outcomes can be background Goals
without an individual assignment, deadline, active project or repeated activity.
Finite projects qualify when their intended outcome materially matters. Source
support is still required: having a configured company does not establish intent.
Inferred intent stays inferred and does not acquire declared execution authority.
No nullable owner, assignee field, migration, worker or feature flag was added.

## Replacement and consumers

- State/native prompts v121/v132 replace current v120/v131 guidance. Historical
  receipts and versioned qualification artifacts remain intact.
- Goal admission accepts the already authorized configured company as owner
  without an exact company-name occurrence binding. Other owners and additional
  participants still require their existing source/author/prior grounding.
- Initial preview, execution, expanded scope and ordinary/shared Goal lookup now
  consistently include the issued State company. Unknown lookup handles remain
  invalid. Existing owner Goals are visible with the issued participant subset;
  their complete canonical desired meaning, support and grounding are preserved.
- Goal storage no longer rederives a canonical organization's ownership from a
  name span in its support. Publication, catalog/history and replay share the fix.
  Accessible support, tenant/registry visibility, personal author checks,
  participant grounding and version/snapshot fences remain.
- Native joint staging stops demanding review of newly exposed unrelated entries
  on an already issued owner. Newly matched owners with unseen State and proposed
  changes to newly exposed entry handles still require review. Scope/handle/access
  validation remains. Removed the whole-owner unread-State veto, not the review
  requirement for genuinely unissued write context.
- Producers/consumers checked: prompt constants, both provider compositions,
  admission, preview/run/scope expansion, shared and ordinary lookups, orientation,
  canonical store apply/history/replay, tests and qualification drivers. Active
  src/tests/scripts have no old v120/v131 prompt constants. Historical documents
  and receipts intentionally retain the versions they executed.

No schema, migrations, configuration shape or public API snapshot change. No
parallel compatibility architecture or postponed removal was introduced.

## Live evidence

Bundle: `/Users/rachinkalakheti/fyralis-company-trial-alpen/qualification-20260926-background-goals-v132/`.
Isolated database: `fyralis_background_goals_20260926_01`, cloned from the completed
varied-v131 target. Original HR and telemetry source records were reassessed;
no question, named missing Goal or hand-authored State was supplied. The rendered
request contains the new background/ownership/finite-outcome guidance. Preserved
source digests, before-publication-fix provenance and actual live provenance.

GPT-6 Sol/high, one Codex invocation, 132.7 seconds including publication/replay:

| Output | Result |
| --- | --- |
| Company Goals | Three inferred, source-supported outcomes |
| HR migration | Move Hi Bob vacation tracking to Vacation Tracker; import remains an intended attempt |
| HR organization | Use Trinet for org chart/company information; document-location role remains tentative |
| Telemetry | Unified operator comparison capability across AWS and DigitalOcean; implementation unconfirmed |
| State | Five entry versions: two resolved company entries, two retained answers on new specific systems, one reported administrative rationale |
| Objects | Three systems: Trinet, Vacation Tracker, Hi Bob; hibob matched to Hi Bob |
| Exact replay | No additional invocation |
| Search | Zero; this is two-source reassessment, not full source-to-Search qualification |

Original text supports each outcome. No completion, guaranteed import or named
individual responsibility was invented. The existing stipend answer and personal
FAQ Goal were retained. This run resolves the two previously observed omissions
in this sample; it does not establish full-corpus recall or isolate which prompt
or runtime change caused recovery. They were already present in the first draft.

Reported aggregate usage: 252,616 input tokens, including 192,768 cached
(59,848 uncached); 3,558 output, including 1,598 reasoning. Provider latency was
121.697 seconds. Counts aggregate internal Codex/tool turns within the invocation;
130,000 initial prompt characters are not a single-turn input-token count.
The receipt reports zero cost, so no actual price claim is made.

## Every detour audited

The runtime receipt says zero repair calls, but the tool transcript contains two
staging submissions. The first was rejected with `existing_state_not_reviewed`.
Identity refresh exposed nineteen company entries, including unrelated duty-free
bits, bridge and partnership information. The relevant HR entries were already in
the initial rendered request. There were no new Goal upserts. Whole-owner review
was therefore an unnecessary host gate; it did not cause the missed Goals in
this run because all three were already proposed.

After removing this veto, exact replay of the original first envelope exposed a
separate real wire error: two removals were encoded as `beliefs[].decision=remove`,
although the schema allows only current/unaffected there and uses the separate
remove list. The live second submission had already corrected that representation
without changing the Goals. Preserve this failed provider-free first replay; do
not claim every detour or the original malformed submission now passes.

On a second fresh clone (`fyralis_background_goals_replay_20260926_02`), replayed
the captured valid second State/Goal response with the original identity decisions.
It settles in one stage, publishes and exact-replays with zero model calls.
All three Goal desired states, owners, complete participant IDs and Evidence IDs
match the live publication. This is host-correction proof with captured model
content, not a second autonomous semantic-quality result. The earlier failed
replay target is `fyralis_background_goals_replay_20260926_01`; preserved intact.

## Proof and remaining boundary

176 focused Goal/provider/native/topology checks passed before the final staging
narrowing. An additional 82 native/mechanical/identity regression checks passed after
the staging change; the expanded seventeen-case mechanical boundary suite also
passed, including genuinely unissued-owner negative controls. Scoped Ruff on
eleven changed files, mypy on five provider/runtime files and diff checks pass;
results are saved in the bundle engineering receipt. The company publication
test exercises real admission, a paginated thirty-five-Goal catalog, storage,
readback and zero-call recovery without a person or company-name binding;
negative controls retain unrelated-owner/extra-participant rejection.

Production Alpen v114 remains paused and untouched. Wider mixed-source Goal
coverage, recruiting classification, later correction and full Alpen qualification
remain existing gates. This bounded reassessment provides evidence to proceed to
the next mixed-source screen; it does not qualify full Alpen or measure post-fix
live token savings. No additional subsystem was deferred.
