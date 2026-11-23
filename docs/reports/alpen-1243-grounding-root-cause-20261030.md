# Alpen 1243: where an unstated minting step became canonical State — 2026-10-30

The deepest demonstrated cause is a missing independent semantic acceptance step for fresh
answers: **the authoring model can supply a question, answer, source selection and self-check;
legal references then permit that interpretation to become canonical State without establishing
that every material claim follows from the source.** The new known-error recovery guard preserves
an already identified failure. It does not discover an unsupported inference in a new answer.

This investigation identifies the exact source-to-answer transformation and why publication
accepted it. It cannot establish the model's private internal reason for choosing that reading.
The available record supports an unsupported added step, not a definitive external claim that
Alpen never mints funds. No new model experiment, runtime repair or batch was run.

## Requirement and evidence

A maintained answer must preserve the source's actors, action, scope, polarity, conditions and
modality. A plausible completion of an incomplete explanation must not silently become something
the source explicitly reported. A newly created question must not assume that added event.

Inspected evidence: exact live request, all 99 recorded native events, durable candidate and
compiled output, published State/source custody, completed source QA, configuration/usage,
frozen/current owners and the previous attribution investigation/correction tests. The actual
717-file runtime remains preserved. Eight relevant current owners are byte-identical to their
frozen live versions. All 771 operation/pause files pinned for this investigation remain exact.
There were zero database connections, paid/provider/external calls, copies or data/control writes.

## Exact path of the error

1. The complete original was in initial Evidence **R78**, with explicit Slack author **R4**.
   Its body is byte-identical to captured original `ev_8ce18b874469cbdbcab075c8e3bcec74`.
   It says minting is on OL, "but not on Alpen," and that Alpen waits for the terminal OL block
   to be buried. No reader page, missing continuation or author-resolution failure is needed
   to explain access to this sentence.
2. The first staged proposal, native event **81**, introduces both the question
   **"When does Alpen mint funds relative to the OL deposit block?"** and the answer's added
   **"before minting on Alpen."** This is a newly added question, with no predecessor or
   inherited State basis. That clause is absent from the initial request and all pre-stage
   context events. It first appears in model-submitted semantic content, not a host formatter.
3. The answer changes the explicit contrast into a sequence: OL minting **first**, burial,
   then an implied Alpen mint. It attributes that combined sequence to the source author as
   something the author "said." The source establishes the minting location and waiting
   condition; it does not establish the additional eventual minting transition. The question
   and answer share the same extra assumption. Their joint submission does not prove which
   was generated first internally or that the question caused the answer.
4. This proposal cites exactly the correct original. It labels admission `direct_durable` and
   supplies the generic consequence "Preserves a company-specific operating condition or
   observed outcome." Neither a correct citation nor that consequence text verifies the
   added clause. The sentence qualifies missing burial depth while leaving the more basic
   eventual-minting inference unqualified.
5. Staging rejects a different field: `/response/objects/3/object` is not an issued Object or
   valid joint creation. The minting answer is under `/response/objects/1/beliefs/1`.
   Event **86** amends only an identity creation's `local_id` to `N1`. No semantic answer is
   changed. The resulting packet reports `settled:true`.
6. The first staged minting answer, saved candidate, compiled output and published statement
   are **exactly identical**. Published entry `olste_d0b5df710a1488b67ea6ad33fe0d9b28` version1
   has the single original as support and ordinary `formation_mode="observed"`. The host did
   not add the minting step during normalization, reference resolution, compile or recovery.
7. The actual candidate has **no `source_review` obligation**. Current final admission therefore
   has no external semantic finding to enforce. One physical contact completes publication;
   independent full-source QA then rejects the meaning. Completed replay correctly reproduces
   the published data. The qualification stops and 1244 remains held, but this QA occurs after
   the wrong answer has already been committed.

The source is a short Slack reply. Its parent thread message is absent from the captured custody.
An elliptical "not yet, until burial" interpretation may be plausible. That does not establish
that the eventual action is minting on Alpen, or justify attributing that specific action to this
source as a reported fact. This record cannot decide external protocol behavior or unseen thread
meaning. The warranted conclusion is narrower: the captured support does not establish the
additional step as written.

## Why the existing safeguards accepted it

| Affected boundary | Inspected owner | What it establishes; what remains semantic |
| --- | --- | --- |
| Source and policy issuance | `providers/native_joint_policy.py:36–55,81–92` | Full task explicitly assigns meaning to the model, prohibits invented rules and requests polarity preservation plus a final source comparison. Instructions were present. |
| Model submission | `providers/native_joint_wire.py:100–108` | A new question, complete free-prose answer and an Evidence set; no independently verified claim-to-source assertion accompanies each added event. |
| Normalization | `semantic_loop/question_review.py:309–335` | Checks basis references are issued, required decisions exist and returns a copy; it does not establish entailment of answer clauses. |
| Native precheck | `providers/state_review_session.py:28–155,863–910` | Decodes/compiles the proposal and produces actionable reference/admission errors; it explicitly avoids judging prose by word matching. |
| Compile | `semantic_loop/belief_reconciliation.py:930–954` | Converts the chosen topic/statement/support into State additions; it preserves the model's statement. Technical observed/State categories do not attest that interpretation is accurate. |
| Known-review guard | `semantic_loop/state_change_review.py:32–47`; `providers/state_review_session.py:542–563` | A trusted existing finding requires exact candidate/context approval. With no finding, the guard returns no rejection. It is not a semantic detector. |
| Final publication | `app/shared_identity_batch.py:2096–2106,2164–2201` | Preserves the known-review requirement if present and rechecks current context, identity, normalization and canonical admission. No new source finding was supplied here. |
| Durable replay / QA | Existing completed-batch runner and independent source review | Replay proves retained data/recovery; source QA evaluates meaning and caught the failure after publication. Neither retroactively prevents the first write. |

This is a distinction between **source provenance** and **claim support**. A host can resolve the
right Evidence, enforce current permission to use it and preserve its identity while the sentence
attached to it still adds an unwarranted action. The source reference points to the right message;
it is the interpretation of that message that exceeds its captured meaning.

It is also a verification placement problem: the independent review that can identify this class
of failure is outside the publication decision in this operation. The author receives precise
mechanical feedback and can repair it, but nothing independently challenges the new minting claim
before commit. We observed a narrow identity-only edit; we cannot infer that the model stopped
thinking semantically because of that feedback.

## Why the previous repair and audits did not eliminate this class

The known-correction plan explicitly scopes its requirement to retaining **known** failures until
trusted approval; it expressly excludes automatic discovery of new mistakes. Actual tests supply
an identified same-author finding, request correction and approve the exact corrected payload.
They cover native correction, context invalidation, sibling preservation, rollback and cold
recovery. One explicit no-review test requires ordinary drafts to avoid review hashing.

`require_source_review`/`approve_source_review` are host-only entry points. No automatic fresh-
answer semantic detector invokes them in the inspected runtime. Restoring an existing review
obligation works; the actual 1243 draft has none to restore. No old approval was incorrectly
applied to this new answer, and the previously corrected three answers remain intact.

| Incident | How wrong meaning entered | Shared unverified boundary |
| --- | --- | --- |
| 1242 attribution | A saved draft and inherited prose distinguish same-author messages as different speakers. | Legal support/identity and mechanical correction do not establish the reporting relationship stated in prose. |
| 1243 minting | A fresh question/answer supplies an unestablished action after a source-stated waiting condition. | Legal support and a correct source pointer do not establish the additional action stated in prose. |

Thus stale-draft recovery was a real earlier cause, but is insufficient as the general diagnosis.
Fresh generation reproduces the broader semantic acceptance weakness without a wrong predecessor.
The new guard did not regress; its proven responsibility is narrower than general correctness.
Audit/repair counts, successful publication and exact cold replay cannot close that missing
semantic requirement. A scripted actor that is given an error is not evidence that an unassisted
author will identify a different error.

## Separate VK finding: trace the context instead of calling everything hallucination

The June VK answer's last sentence compares an August checkpoint-gated activation proposal.
That proposal was actually visible in initial current State **R2**, so the comparison was not
invented from an empty context. However, the new observed answer cites only its two June18
originals, with no prior-State version basis. Those originals do not establish the August
comparison. This remains a captured-support completeness gap, not a second proven false
historical fact. It illustrates why source availability, contextual relevance and complete
support of the resulting answer must be checked separately.

## Explanations ruled out, plausible contributors and limits

Ruled out by this trace: wrong branch/missing deployed fix; missing initial minting original;
wrong cited source; a host-added clause; an inherited wrong minting answer; a lost existing
source-review hold; or timeout interrupting this correction. Current/frozen owners match, exact
source/text comparisons hold, the actual correction settles and the command exits0 within its
600-second allowance.

Plausible but unproved contributors: completing an elliptical explanation, generalizing it into
a reusable mechanism question, overconfidence from familiar terminology, attention competition
and narrow mechanical feedback. The initial prompt is 184,455 characters; an identity passage
preview ends before the explicit negation, while the complete Evidence body is present. Neither
observation proves what the model attended to. Reported 1,051,895 input tokens are aggregate
usage over the contact; they do not prove a million-token simultaneous context or an attention
cause. No controlled prompt/model counterfactual was authorized or executed. Latency's root
cause is not established by this correctness investigation.

The smallest faithful meaning would preserve OL minting and Alpen's terminal-burial wait without
inventing the next Alpen action. This is an illustrative semantic boundary, not a data repair or
proof that a new model contact would choose the right wording. More generic instructions, a
literal negation matcher or an additional model pass would not by themselves prove the full
requirement. Any later repair should demonstrate discovery, actionable feedback, correction,
authorized publication and cold recovery on this exact fresh case as separate gates.

## Executed proof and lifecycle

Requirement → source issuance, first draft, native feedback, saved/compiled/canonical content,
known-review guard and post-publication QA → `prove_trace.py` verifies the exact initial original,
first bad event81, unrelated-only amendment86, identical four-stage answer bytes, exact sole
support, absent review requirement and held controls. It executes the exact frozen optional
guard function with the actual bad candidate: absent a review, no rejection/context/approval
evaluation occurs. This is a structural causal trace, **not an automatic entailment oracle** or
a hypothetical new model result.

Eight current/frozen owner hashes match; all 771 pinned operation/pause files remain exact.
Later batches remain held. No database, runtime, migration, schema, configuration, contract,
allowance, provider, execution-authority or old evidence change. No new copy, retirement,
temporary compatibility path or scheduler. The existing head remains for the paused handoff;
this investigation needs only saved files. General semantic reliability, external protocol truth,
the unseen parent and effectiveness of a future prevention strategy remain unproved.

Added: versioned private trace/proof and compact repository receipts, plan/report and meaningful
Current/Journey/Learnings entries. Decisions and TODO are unchanged: no design was implemented,
new work explicitly deferred or retention consumer changed. No application suite was rerun;
the investigation uses saved-data assertions and exact guard evaluation only. Documentation
gets scoped whitespace/link review.

Private evidence: `/Users/rachinkalakheti/.local/share/fyralis/qualifications/alpen-1243-root-cause-20261030-01`.
Compact proof: [artifacts](../../artifacts/alpen-1243-grounding-investigation-20261030/).
Related executed operation: [1243 qualification](alpen-live-1243-consolidated-20261030.md).
Earlier boundary: [1242 attribution investigation](assimilation-attribution-root-cause-20261030.md).
