# Native validator audit and repair — 2026-09-25

2026-09-26 follow-up: the earlier source-time/quality removal claim was incomplete
at the transactional writer, and the remaining State-support trigger requirement
below is now retired. The deeper audit fixed those copies, both Investigation
trigger gates and six other rejection classes. Preserve the original record below
as the earlier audit's position; current proof and limits are in the
[cross-layer audit](validator-cross-layer-audit-20260926.md).

## Observed failure

The frozen v8 Alpen review rejected a State sentence citing `h_774a590e9094da043ab37732` with `state_uncertainty_not_supported_by_basis[infrastructure]`. The source transcript itself said the product “involves wallet infrastructure.” The word matched two unrelated registered source containers, a Notion document `Infrastructure` and Slack channel `infrastructure`. Neither was proposed as a State owner or explicitly linked by the model. The amendment removed supported wording. The earlier description of this as a source support correction was wrong.

## Active path audited

Native review builds a direct State/Goal envelope, stages it through `StateReviewSession`, compiles it to typed calls, previews canonical `TrustedAdmission` and `admit_goal_group`, then commits through journal and stores. The audit followed all layers rather than treating staging feedback as the only validator.

| Check | Failure mode | Resolution |
| --- | --- | --- |
| State prose matched against every issued Object alias | Ordinary nouns, quotations, homonyms, ambiguous names, pronouns and unrelated registered containers could reject an otherwise supported answer; repairs encouraged deleting detail. | Removed prose-based rejection. Optional link enrichment scans only source-bound issued candidates and retains a link only for a unique match. Ambiguous/unbound words make no link and do not veto the answer. |
| State source type ceiling, source count and native signal catalog | A meeting, issue, or unknown signal type could reject a valid qualified answer or a model synthesis, regardless of actual source content. | Removed type-based admission vetoes and compiler-added qualification. Explicit model wording and optional typed epistemic form are preserved. |
| State source timestamp and `stale_replica` flags | Publication/edit time could incorrectly rank a later historical correction below an earlier source; missing or ambiguous time could reject a useful qualified answer. | Removed those semantic vetoes. Exact Evidence visibility and State predecessor version checks remain. |
| Stage phrase detector for “actively pursuing” | A literal phrase forced a Goal update even where no grounded ongoing Goal was justified; it could also miss equivalent pursuit wording. | Removed the phrase veto. Goal guidance still asks the model to propose supported continuing pursuits. |
| Stage “newer Goal context” timestamp rule | It inferred contradiction from a newer State citation on a related Object, even when that information was irrelevant to the Goal. | Removed the timestamp veto; the model reviews the source set. |
| Duplicate prefreeze Goal grounding review | A second parser of Goal handles could reject before canonical Goal admission and produce a separate repair reason. | Removed it. Canonical Goal admission remains authoritative. |
| Identity creation names | Two distinct source spans with the same label were rejected solely because their normalized names matched, although names are not unique keys. | Removed the name-only batch veto. Exact source span, support quote, unique local ID, issued target and source-reference checks remain. |
| Investigation question prose | A named person in a question about missing knowledge could be rejected because seed Evidence did not already bind that person. | Removed lexical question scanning. Issued focus handles, visible trigger seeds and registry fence remain. |
| Goal trigger-citation requirement | A Goal discovered from issued Search Evidence could be rejected unless it also cited an unrelated current trigger. | Goal basis may now use any issued visible Evidence; source-bound owner/participants, complete catalog and Goal lifecycle checks remain. |
| Exact Goal owner/basis binding | May reject a semantically correct Goal if identity binding was omitted; the same binding is required by Goal readback visibility. | Retained as an authority and visibility invariant. Identity must issue/bind the intended owner before Goal admission. |
| Issued handles, Evidence access, target write scope, active version and snapshot fences | Prevents cross-tenant/inaccessible support, writes to unseen targets, stale publication and invalid lifecycle operations. | Retained. |
| Per-trigger accounting and exact active State dimension | Protect route accounting and a coherent writable State entry set. | Retained; no observed false rejection in the audited live traces. |
| Batch-wide 16-owner State action cap | The v11 model split a distinct platform into a 17th owner and was forced to merge it back to settle. | Removed in v12. Per-owner wire bounds and issued writable targets still bound mutations; Goal and legacy Memory budgets remain. |
| Accepted source identity amendments | A v11 model correctly revised its own pronoun assignment, but the host reused an immutable accepted command and rejected it three times. | New native binding corrections append immutable identity receipts, preserve creation mappings and refresh the unpublished draft; ordered recovery replays committed corrections. |
| Nullable identity_batch omission and amendment root | A v9 State-only stage omitted an equivalent null sibling and could not amend that root, causing a repair dead end. | Omission normalizes to null; scoped root amendment is supported. |
| Fresh task prompt included repair instructions | v9/v10 asked for a nonexistent draft; v10 failed before staging. | Repair guidance is now conditional on actual correction codes. |
| Imported native actor keys differed from generic author keys | v12 correctly rejected an author fallback because a known native Person had no canonical author reference. | Generic and Jira imports now attach that exact reference to the same Person; an explicit registry-API repair handles older imports before a new snapshot. Authenticated-author checks stay. |

## Remaining rejection surface

Native State admission still checks that every proposed basis is issued and accessible, its target is in the frozen write scope, predecessor handles and versions are current, an active dimension is not duplicated, and the resulting mutation satisfies the State store's shape. Goal admission still checks issued support and Objects, Goal catalog/lifecycle, access scope and bounded request sizes. Identity creation still checks source-local selectors and exact quoted spans. These are identity, access, storage or replay contracts rather than a second judgment of prose truth.

Some retained checks can still cause a repair on semantically useful output. In particular, an accurate Goal can fail when the cited Evidence has no accepted binding to its proposed owner; Goal readback currently depends on that binding. Two distinct State claims under the same normalized dimension cannot both remain active because the State store enforces that invariant. A separate corroborating `support` operation requires a current trigger and an independent source item; Search Evidence can instead be cited in a State add or revision. Goal size budgets can reject a very large valid batch. Changing any of these requires changing the corresponding readback, storage, or operation contract and proving that the replacement still behaves coherently. No such change is inferred from the observed `infrastructure` failure.

## Result and proof boundary

The original collision now keeps “wallet infrastructure” in the proposed State and adds no link to either unrelated container. A unique source-bound match can still enrich the State relationship without claiming that a text match established identity. The retained negative controls cover unissued basis handles and canonical access/version checks. Provider-free regressions and PostgreSQL integration establish behavior of the validator. Focused shared identity, State and Goal tests pass. The broader dirty workspace currently has retrieval, Learning, projection, schema-fixture and architecture-contract failures outside the focused validator gates. Their baseline attribution has not been established, so they are not counted as proof for this change. They do not prove that a future model will choose accurate State or complete Goals, nor that the paused production run is safe to resume. Compare a frozen live run for State fidelity, Goal coverage, repairs, latency and readback before claiming quality improvement.

The change uses no migration, configuration switch or dual write. Native v12
adds an optional correction-command list to existing recovery JSON; historical
sessions default to an empty list. Saved failed receipts and migrations remain
untouched. Older repair projection helpers remain only to read or replay pinned
historical repair scopes; remove them when that replay contract is retired,
after checking no pinned consumer uses them. The
[live repair audit](mechanical-validator-live-gpt6-20260925.md) records each
subsequent repair, source adjudication and proof boundary. Future repair events
must be inspected for host or prompt defects before treating them as model
quality failures; fix an evidenced system cause and preserve its trace.
