# Alpen inquiry investigation: source availability, understanding and contact value

Date: 2026-11-12. Branch: `codex/multimodal-ingestion-20261111`; inspected runtime
`19b220de`. Investigation only: saved real-model receipts, current code and PostgreSQL-enforced
read-only native retrieval. No new model contacts, runtime/prompt changes or company-source writes.

## Finding

The deepest confirmed design weakness is the gap between **finding evidence, revising the company
account and justifying a human interruption**. The same Learning author can omit a returned fact
and justify a question using that incomplete account. Admission checks issued support, recipient
authority and the presence of a value case; they do not establish the semantic adequacy of the
account or the actual marginal value of the question.

This case also contains a qualification mistake and a concrete retrieval capability gap. The
focused test restored old State instead of continuing the preceding improved inquiry. Complete
Slack threads were stored, but native exact-message reads did not read complete conversations.
Those facts prevent attributing the whole result to model reasoning in a correctly continued
production loop. The evidence does establish one source-to-account omission after actual delivery.

My earlier diagnosis was too broad. The episode-identification question is **not proven to be
already answered or intrinsically worthless**. Its claimed value was assessed with incomplete
context, while its account demonstrably failed to retain some useful reported progress.

## What happened, at the actual boundaries

| Boundary | Verified observation | Meaning |
| --- | --- | --- |
| Prior primary loop | Native intake of the four operations messages retained the September 15 front-port direction; the repeated decision question disappeared. | The existing intake/State/inquiry loop can incorporate that answer. This was a saved real-model result, not rerun here. |
| Focused setup | A new tenant/database restored nine historical State entries and three prior programs. It did not restore the primary run's updated State or inquiry. | This was a new review of a supplied candidate question, not continuation of the improved company account. |
| Focused database | 549 original Evidence rows, 549 pending routes, zero native Assimilation batches, nine observed State versions. | Expanded original availability was verified; fresh assimilation of those originals was not performed. Restoring State via native effect interfaces is not fresh model assimilation. |
| Search delivery | CLI-decoded MCP results contain 56 Evidence appearances across 34 distinct locators. Every delivered body matches a frozen original; multiple meeting excerpts can share a locator. | 549 stored originals did not mean 549 originals read. The important body comparisons use actual CLI results, beyond host-side logging. |
| Missing later context | The September 15 direction and the branch-ready thread's PR-2273/green-CI reply never appear in the focused review's returned Evidence. | These facts were available in the packet but were not read in this review. |
| Returned progress | The branch-ready report and the proof-submission flag discussion did reach the CLI. | Their subsequent omission cannot be explained by absent source storage alone. |
| Durable account | It retained the earlier implementer delay and said original incident messages did not establish branch progress or the PR's technical purpose. It omitted reported branch readiness and the available limiter lead. | There is a genuine, narrow failure to reconcile new source evidence with the account. Reported readiness could be retained without claiming verified deployment or exact episode identity. |
| Issuance/replay | The authored value case passed native publication/issuance; the inquiry persisted and replayed. | Mechanical success preserved the incomplete account; it did not independently establish question quality. |
| Later Ask | A separate contact stopped when reported usage crossed the allowance threshold. | This budget stop happened after the completed review and cannot explain that review's omission. |

The setup is explicit in private `focus.py:64–74` and `alpen_study.py:217–314,675–684`.
The production answer path differs: `HumanInquiryService.process_answer` invokes `ingest_report`
before reassessment and carries the original need, answer and open inquiry forward
(`src/fyralis/app/capability_inquiries.py:1198,1257`). Direct review remains a valid separate API;
using it does not itself establish that relevant intake or continuation happened.

## The reproducible conversation-reading gap

The read-only probe used the review's exact frozen snapshot and principal through
`PostgresRetrieval.read_source_page`, with provider process construction forbidden:

| Known Slack root | Available messages in its thread | Native exact-source total | Further page |
| --- | ---: | ---: | --- |
| Operations report | 4 | 1 | None |
| Branch-ready report | 4 | 1 | None |
| PR-2273 recovery options | 17 | 1 | None |

This is the existing **message** contract, not silent truncation of a declared thread read.
`tests/retrieval/test_thread_context.py:85–94` deliberately preserves that single-message scope.
The exact resolver starts with the matched record (`retrieval/postgres.py:3468`), expands registered
document sections or `/comment/` families, but has no corresponding explicit Slack-thread read.
Slack replies are separate locators, not `/comment/` descendants.

Search can attach a reply's parent root (`retrieval/postgres.py:4659`), while Assimilation bootstrap
can attach a root plus up to eight preceding messages (`:744,4561`). Neither makes a root read fetch
its later replies. Broad Search was also bounded to eight results/8,000 characters and reported
omissions. Later answers can lack the query's PR/hotfix keywords and remain undiscovered.

**Thread metadata was not generally lost.** Actual returned replies include
`parent_source_locator` and `parent_item_id`. The known September 15 reply is individually readable
with the correct parent. The prior claim about missing conversation fields came from inspecting
root rows and incomplete field checks. Empty Slack projection tables in this archived fixture do
not establish the cause: this retrieval implementation reads the preserved Evidence attributes.

The branch-ready thread's unread reply explicitly links PR 2273 and reports green CI. It strengthens
the connection between that named branch and PR. The saved September 7 report still lacks an exact
PR/commit identifier. Shared author, timing, incident context and concurrency purpose make a common
episode plausible; this investigation does not convert that inference into confirmed identity.

## Why the quality checks allowed the outcome

`HumanQuestionValue` explicitly describes itself as authored marginal value, not a trusted semantic
verdict (`semantic_loop/capability_inquiries.py:85`). Its fields require nonempty explanations.
`validate_human_question` checks exact issued routing support, recipient eligibility and that the
question addresses an unresolved condition (`:173–224`). Issuance calls `require_value` again
(`app/human_requests.py:61`). Those controls serve real authority/contract requirements. They do
not compare the saved account with every consequential fact already returned.

The missing instructions already exist. `learning_wire.py:531–533` permits raw Evidence to revise
the working account, requires checking relevant comments/later updates, and requires event-order
reconciliation. `HUMAN_INQUIRY_GUIDANCE` requires marginal value beyond current records and permits
no contact. A blanket prohibition on using raw Evidence is therefore not the root cause. Raw
Evidence's ineligibility as an admitted State observation did not prohibit retaining its qualified
meaning in the working account.

There is a plausible prompt tension: the leading precision guidance says to ask which episode when
a consequential link is missing (`semantic_loop/prompts.py:29–33`); the later inquiry guidance says
missing records alone do not justify a person’s interruption. The authored value rationale treats
historical episode linkage as sufficient. This is evidence of the outcome, not a controlled proof
that instruction ordering caused it. Exact identity may remain unknown while useful understanding
and a later direction are already available. Their remaining difference must earn its own contact.

The trace also has two unsuccessful reads of the unavailable GitHub PR and three repeated full
restore pages of about 82,020 JSON characters each, without advancing their continuation. Those
are measured avoidable work, not proof that context overload caused semantic omission. The model
declared bounded reading, which the existing contract permits. Removing that declaration or forcing
all company records into every call would not establish better understanding.

This repeats an earlier recorded failure family: source membership, authorization and replay can
all pass while material meaning or the persisted inquiry remains wrong. This investigation turns
the current case into a rerunnable source/account witness; it does not claim a generic automatic
semantic correctness test.

## Smallest justified next changes

1. **Correct the experiment before judging a runtime fix.** Continue the actual inquiry/current
   State, use native intake for newly selected relevant originals, and compare before/after
   understanding. Do not add a barrier requiring all company records to finish processing.
2. **Add an explicit bounded conversation read using existing metadata and source-page machinery.**
   Preserve exact-message reads. Offer selected Slack thread membership at the frozen cutoff, in
   event order, with current authorization, pagination and replay. Let Learning request that scope
   when a question depends on replies or later updates. No new ingestion store is evidenced here.
3. **Make the existing Learning call reconcile before choosing contact.** Retain the specific new
   source-grounded facts and update the account; then ask what different plausible answers to the
   remaining question would change beyond that account. If the difference only improves identifier
   completeness, retain it internally unless its consequence is grounded. Align the precision
   instruction with this choice. Reuse the current account/value fields rather than add a critic,
   truth graph, company-specific rule or mandatory extra model contact.
4. **Qualify the actual result.** A focused native gate should prove complete selected thread reads,
   continuation, correction, authority and replay; a separately authorized bounded model comparison
   must judge retained progress, useful remaining inquiry and changed company understanding. Include
   a genuinely ambiguous consequential episode so suppressing every question cannot count as success.

These are recommendations, not implemented or live-qualified fixes. Adding more prompt text alone
has not been shown to solve the omission; adding a reviewer has not been shown necessary.

## Executed proof and limits

Rerun privately with:

```sh
PYTHONPATH=.:src .venv/bin/python .fyralis-local/alpen-root-cause-20261112/audit.py
```

[Compact source-pinned receipt](artifacts/alpen-root-cause-20261112/receipt.json) and
[exact diagnostic source](artifacts/alpen-root-cause-20261112/audit.py.json).
The probe passes actual native exact reads and an individually readable later reply. It verifies
the CLI-delivery witnesses, historical-State reset and preserved original/ledger/runner files.
Eight named evidence, routing, State, inquiry, request, Learning, attempt and Assimilation tables
are byte-equivalent at the logical-row level before/after. PostgreSQL enforces read-only access;
database OID remains `657215504`. No provider was constructed or process launched. The retained
failed-proof database remains in custody; no new copy was created or retired.

Two diagnostic setup mistakes were corrected before this probe passed: a locator is not a unique
historical meeting excerpt, and strict typed snapshots must use their JSON decoder. Neither reached
a provider or changed company data. The final diagnostic checks all matching original bodies and
uses the actual declared decoder.

No application suite was run for this analysis/documentation change. Earlier live behavior is
rechecked from immutable receipts, not fresh inference. This does not identify an exclusive model
cognitive cause, prove that episode identity is resolved, establish real employee burden, complete
the budget-held cited answer or qualify production. Current/journey and the reusable diagnostic
lesson are updated. No runtime, schema, migration, configuration, architectural decision or TODO
status changes; existing failed-proof retention and all spending/pause boundaries remain intact.
