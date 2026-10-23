# Learning prompt audit — 2026-09-21

**The prompt is not clear of problems.** It includes the intended deep-reasoning instructions, but also has competing priorities, ambiguous inquiry-continuation wording, and an actual stale substitution in the tool-based wrapper. These findings support targeted revision; they do not prove that changing wording alone will fix discovery.

## Scope and verification

Audited the exact autonomous discovery prompt and all eight hypothesis prompts from the two directed Koshi tests, their schemas and responses, shared Goal/meaning/hypothesis instructions, inquiry review rules, and current stateless/native wrappers. The current renderer reproduces all nine saved physical prompts exactly. This establishes the inspected instructions actually reached those tests; a stale uninspected prompt is not the explanation.

The [audit script](../../artifacts/learning-prompt-audit-20260921/audit.py), [results](../../artifacts/learning-prompt-audit-20260921/audit.json), [discovery instructions](../../artifacts/learning-prompt-audit-20260921/discovery-instructions.txt), [hypothesis instructions](../../artifacts/learning-prompt-audit-20260921/hypothesis-instructions.txt) and input hashes are preserved. No live model calls or runtime changes. The audit covers Learning, not every Assimilation, identity, Goal or retrieval prompt in the application. Native-wrapper findings are static, not live qualification.

## Findings

### 1. High priority: the prompt leads with adjudication before making an explanation explicit

After Goal orientation and inquiry bookkeeping, meaning guidance begins “Assess the claim” and asks for a comparison unit, grounding cases and falsification. The later instruction says “Test the issued hypothesis,” although discovery explicitly uses `hypothesis` for a provisional **question**. The model must silently invent the proposition it is testing.

In both directed tests it effectively chooses “the complete journey works/is blocked,” then searches for runtime proof. The intended provisional explanation—whether changed prerequisites undermine an older plan—is never made explicit. A question is a legitimate input, but this handoff needs an explicit question-to-explanation step.

Counterevidence matters: the prompt already says to connect earlier/later conditions, consider alternatives and preserve partial understanding. It does not forbid hypotheses or require a proven causal conclusion. The problem is process and precedence, not absence of those words. Publication requirements should remain in force when publishing a belief; they should not become the test of whether a tentative explanation is worth investigating.

Suggested correction: before choosing Search or a terminal result, identify the strongest warranted working explanation, its factual links, unresolved assumptions and a plausible alternative when one exists. Preserve uncertainty about whether any link holds. Select a Search because its possible results would distinguish those accounts. A general lack of outcome proof should not substitute for this work.

Sources: `scientific_learning.py:4733`, `scientific_learning.py:4851`; `learning_assessment.py:163–183`. Direct behavioral evidence: the first response of each directed run.

### 2. High priority: preserving the question and preserving its old evidence request are insufficiently distinguished

One instruction says to leave an inquiry unresolved “unless its actual resolution need is answered” and not silently replace it. Later instructions allow revision of evidence needs as unexpected evidence changes the explanation. These can be read consistently—keep the underlying question, revise how to answer it—but the distinction is not made explicit at the point where the old requirement is introduced.

The retest supplies the prior inquiry's detailed request for a full runtime trace in `open_inquiry_candidates`. The model repeatedly calls it the exact same-scope question and pursues that resolution request. Discovery has stronger language making `resolution_need` initial orientation, but the pinned test bypassed discovery and hypothesis-stage lookup candidates do not carry the inquiry's full evolving working state.

Suggested correction: explicitly distinguish stable question identity from revisable working explanations and evidence requests. An old resolution test is a proposal for resolving uncertainty, not the definition of truth or the only permitted next step. Keep the question open when needed while reporting a narrower useful explanation.

This is a precedence ambiguity and plausible anchoring contributor, not a literal prohibition on revision or proof that the old inquiry caused the first miss. The earlier directed run made the same runtime-proof shift before that exact inquiry existed. Fixing prompt wording also cannot make duplicate-opening reuse persist progress: the separate runtime resumption distinction in the core postmortem remains.

Sources: `scientific_learning.py:4860–4896`, `scientific_learning.py:4767–4782`; saved credit-link first hypothesis context.

### 3. High priority: discovery's duplicate wording is broader than its semantic intent

“Existing open Investigation questions suppress broader, narrower, or reworded duplicates” can discourage a valuable specific mechanism question under an already-open broad question. Elsewhere the prompt says lookup matches are not semantic duplicates and distinct resolution needs can remain distinct. The runtime validates review coverage and reuse authority; it leaves semantic equivalence to the model.

A narrower phrasing can be a duplicate. A distinct causal mechanism or decisive condition is not necessarily one. The prompt needs that distinction and permission to develop alternatives inside an existing inquiry without reopening or duplicating it.

Suggested correction: suppress equivalent uncertainty with an equivalent resolution need, not a question merely because it is broader/narrower or shares a subject. Prefer developing the existing inquiry when it truly contains the new explanation; otherwise articulate the distinct unresolved need.

This finding affects autonomous selection, which the last two tests bypassed. It therefore cannot directly explain their initial question selection. Do not claim every specific subquestion must become a new persisted investigation.

Sources: `scientific_learning.py:4804–4808`; `inquiry_lookup.py:72–129`.

### 4. Medium priority: the mandatory Search rule can entrench a prematurely chosen proof requirement

The source-check repair correctly prevents treating absent initial State as absent company evidence. But its concrete wording centers on the “missing observation,” specifically including implementation, validation and outcomes named by the existing resolution test. It requires a Search before a missing-evidence deferral, without first checking whether the missing observation is actually needed to develop the best explanation of the user's question.

The observed behavior matches that risk: both first responses invoke missing execution evidence; the credit-link response explicitly says source Search is required before reusing the inquiry. Following rounds gather more implementation details. The prompt does also tell the model to follow new leads and avoid mechanically exhausting searches, so this is directional pressure rather than a mandate to repeat a query.

Suggested correction: retain the source check, but first state what uncertainty the Search will discriminate. Evidence that a prerequisite was replaced, a requirement superseded, or an interface validated may be a better next observation than a complete outcome trace. These should remain generic reasoning categories, not company-specific answer hints.

Source: `scientific_learning.py:4873–4894`; both directed Search sequences.

### 5. Medium priority: important investigation reasoning is compressed into a general-purpose field

The prompt asks `reason` to preserve partial understanding, competing explanations, uncertainty and source locators, and to explain the terminal decision. The wire and runtime limit it to 1,000 characters. Richer assessment fields exist, but no explicit mapping ensures the explanation carried there becomes ongoing inquiry working state. `proposal.text` is reserved for the question; it cannot double as the working explanation.

The eight observed reasons range from 520 to 889 characters, so there is **no evidence of clipping at the limit**. This is an allocation/design concern, not a demonstrated cause or a reason to indiscriminately raise limits. The stateless Search continuation also carries queries/results rather than an explicit previous working explanation.

Suggested correction: make the destination of provisional explanation clear using the existing fields and actual persistence path. First verify meaningful explanation survives the next turn and inquiry resumption; change capacity only if a measured failure requires it.

Sources: `scientific_learning.py:338–349`, `scientific_learning.py:4894–4901`, `scientific_learning.py:4320–4348`; `learning_wire.py:113`.

### 6. Medium priority, definite static defect: stale native-wrapper substitution

`test_learning_hypothesis_with_tools` tries to replace:

> If a decisive comparison is missing, request one to three concrete State-history Search questions.

The shared prompt now says “concrete Search questions,” without “State-history.” The replacement therefore matches nothing. Its intended rewrite to `call search_state_history` does not happen. The final-assessment replacement still matches, and the appended wrapper lists the tool and says to continue after Search, so the failed substitution does not establish a broken native run. It does leave the composed wording inconsistent with the wrapper's intended transformation.

Suggested correction: update the exact composition and verify the rendered native prompt, rather than only shared prompt substrings. Check the other native/batch consumers at the same time. The failed Koshi tests used the stateless provider, so this defect did not cause those outcomes.

Source: `codex_cli.py:1383–1392`; deterministic AST/exact-string check in this audit.

## Other checks and findings not promoted to causes

- Shared instructions are 1,263 words for discovery and 2,001 for hypotheses. They combine discovery, maintenance, ownership, capability ratings, citation rules, duplicate review and stopping. Removing irrelevant repetition may improve clarity, but these counts do not establish overload or causality. The priority is coherent reasoning, not token savings.
- The initial credit-link physical prompt is 60,861 characters, growing to 321,445 after Search. Input volume alone does not explain why the first response already adopted runtime verification. This is character count, not token count.
- Scope wording also alternates between retaining an inquiry's original population and considering newer/contrary populations. Clarify that new comparison evidence can test applicability without silently redefining the original question.
- Source-only material is correctly marked untrusted and cannot masquerade as admitted State. However, “missing admission” must not become “missing business evidence.” Preserve that distinction in reason and in future workflow design; prompt wording cannot itself create an admission handoff.
- Existing guidance correctly allows questions requiring future evidence, bounded noncausal understanding, and partial inquiry progress. It correctly says Goal/Gap/Next orient stakes but are not factual support. Keep these protections.
- The test commands are ephemeral and explicitly ignore user config/rules; repository guidance was not an additional instruction layer in these model calls. This is not an audit of the provider's inaccessible base instructions.
- No observed response demonstrates source-instruction obedience. This audit does not certify immunity to prompt injection or exhaustively test every possible company record.

## Proposed reasoning order, for review only

The smallest coherent revision should make this sequence explicit in existing prose/contracts:

1. Preserve the consequential question. Identify what kind of answer would help now: explanation, potential constraint, or verified outcome.
2. Assemble relevant links across conditions and time. Distinguish record date, business effective date and ingestion order; retrieve missing dates when material.
3. Develop a qualified working explanation and credible alternative where evidence warrants one. Separate observed premises, inferred links and unresolved assumptions.
4. Search for evidence that changes which explanation is plausible. Reconsider the explanation when evidence disagrees; do not merely collect more records about the same topic.
5. State the useful understanding gained and remaining uncertainty. Apply the existing publication rules to any proposed learned belief; otherwise preserve the qualified explanation through the actual inquiry-continuation path.
6. Stop because the bounded investigation has reached an honest evidence limit, not merely because the broadest possible outcome lacks proof.

This is a proposed ordering, not a runtime patch or a proven improvement. Do not insert Koshi, Fluid, smart debt or the target answer into production instructions. Do not add forced alternatives, invented links or weaken empirical grounding. Do not repair model behavior by prompting it to violate the response schema or to update an inquiry using reuse-only authority.

A focused acceptance test must inspect the actual rendered prompt and output: does the model form and investigate a defensible explanation from the frozen facts, preserve uncertainty, revise on contrary material, and retain the explanation on true resumption? A correct generic end-to-end verification request alone is insufficient. The old synthetic successes remain preserved evidence, not substitutes for this gate.

## Lifecycle

Added only this report and reproducible audit artifacts; updated current/journey. No runtime, prompt, response schema, migration, configuration, test fixture, database or production change. No additional live calls, deleted files or modified historical receipts. No architecture decision or agreed implementation deferral; decisions/TODO need no update. The previous postmortem already records the reusable distinction between discovery and proof, so no duplicate learning entry was added.
