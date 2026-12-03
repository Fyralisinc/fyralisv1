# Ask comparison omissions and inherited attribution — 2026-11-02

The two reported gaps have different immediate causes and a shared contract weakness: the system
preserves declared references and access rights, but important semantic relationships remain
implicit in reusable prose. Relevance proxies lose a material update; an earlier State revision
adds a name without recording the source connecting that name to the account in its cited message.
This is an investigation, not a repair or a claim that all natural-language errors are preventable.

## Requirement and scope

A company comparison should cover material known progress for both requested subjects, distinguish
dated reports from verified outcomes, and retain resolvable support for named attributions. Bounded
selection must preserve useful coverage or make the missing material discoverable. Authorization,
frozen snapshots, citations, budgets and human pauses remain independent requirements.

Investigated the actual company-wide comparison from the running consolidated pilot, its saved
request/response, native State selection, original sources and the State revision that introduced
the name. No runtime, schema, configuration, frontend or browser changes; no model calls, database
writes, copies, fixtures, reviewer, workers, app restart or new Alpen batches. Added this report and
compact proof, and updated Current/Journey/Learnings. Nothing is superseded, retired or deleted;
there is no temporary compatibility path. No implementation decision or agreed deferral was made,
so Decisions/TODO do not change.

## Actual path and affected boundaries

The question compared the permissionless-challenging write-up and Testnet III read-only AI SRE bot,
asking for reported status, acceptance requirements, verified outcomes, unknowns and actual dates.
It used ordinary company-wide Ask, without a selected Goal. Therefore saved Goal assessment context
was not its read owner; a previous Goal-context repair cannot establish coverage here.

Relevant existing paths:

- `answering/service.py`: authorized Product context and State-first Question preparation.
- `semantic_loop/question_intent.py`, `runtime.py`: intent classification, bounded State search and
  frozen Question input; source resolution for selected entries and discovery leads.
- `semantic_loop/object_states.py`: SQL candidate ranking, subject priority, comparison coverage,
  character packing, version lineage and inherited declared support.
- `providers/product_ask_cli.py`: complete prompt/schema fitting, omission leads, Search rounds,
  State-version decoding and citation compilation.
- `semantic_loop/admission.py`: State revision admission and source-bound Object links.
- `answering/product_requests.py`: saved-answer reauthorization/replay.

## 1. Where the newer research update disappeared

The newer research summary was already published at **12:19:12 Pacific on November 2**. The actual
question snapshot was **12:37:31 Pacific**. Exact frozen authorization succeeds. This is neither
missing ingestion nor data arriving after the snapshot.

Replayed the native selector read-only at that snapshot. It reproduces **all 19 selected entries
and the complete 1,024-entry priority order** from the real request.

| Stage | Newer rolling research summary | Older August technical-note answer |
| --- | --- | --- |
| SQL lexical rank | 8 | 138 |
| After canonical-subject priority | 475 | 524 |
| After comparison coverage | 483 | 3 |
| Delivered as a State answer | No | Yes |

The SQL search considers answer content and finds the newer summary. The subsequent canonical-name
pass recognizes only **Testnet III** in this wording and places **470 linked entries** ahead of
other candidates. Neither research entry matches that subject neighborhood. Comparison coverage
then counts query words/pairs in the entry's **question title**, rather than material facts in its
answer. The older title contains “permissionless” and “challenging”; the newer title is “What
research work did the September 1 fortnightly report say was underway?” and contributes no matching
coverage words. Its answer actually contains later September progress.

Revision admission preserves the predecessor's question title while the answer can accumulate
later dates. Thus the discovery title can remain a September 1 question while its statement covers
September 9/14/16/18. “Current State” means the current version of that particular question entry,
not complete current knowledge of the subject requested by the user.

The normal comparison limits were **12 Objects, 32 entries, 24,000 State-text characters**. Nineteen
entries used 23,883 characters. The newer summary was excluded into discovery candidates.

The final CLI renderer preserved **all 19 selected entries**. The actual prompt was **93,061
characters**, output schema **6,795**, total **99,856 of 100,000**. It fits. This incident does **not**
demonstrate renderer overflow deleting a selected entry. Only 12 omission leads fit; 993 were
unlisted. The newer research summary was absent from those 12 delivered leads too. A generic
missing-coverage notice does not tell the model what concrete unseen progress it should seek.

Two Search rounds remained available. The model answered without Search, using the older entry's
explicit version ID. Guidance presents State as qualified learned answers and permits direct
answers where no material gap is perceived. The host compiled its declared State support into
valid citations. That proves a supported limited snapshot, not completeness against later known
progress. The complete saved source closure can also contain references backing discovery leads;
membership there does not mean the model received the corresponding State prose or lead.

### Counterfactual checks rule out a misleading one-line remedy

With the exact same eligible candidates and limits, in memory only:

- Removing only canonical-subject priority leaves the newer answer at comparison rank 22 and
  **still excludes it** (17 entries, 23,778 characters).
- Using original SQL order without either subsequent heuristic **includes the newer answer**
  (10 entries, 23,964 characters), but excludes the older note and the specific SRE acceptance
  entry used in the real answer. This does not establish that all other SRE information disappears.

Therefore neither simply deleting one sort nor reverting to SQL order is a proven complete fix.
The three critical entries together cost 6,151 State-text characters, so the text budget alone
does not make balanced coverage impossible. No counterfactual full renderer including all their
source metadata and schema has been executed; their complete-request fit remains unproved.

## 2. Where the name lost its source dependency

The fresh Ask did not invent the name. It reused a selected State sentence attributing an August
14 update to **Nakul**. That original Slack message identifies the subject as **U09D7CFG543**.

Tracked the exact entry through three versions:

1. Version 1 uses the August 26 source and does not name Nakul.
2. Version 2 adds August 14 and still describes an anonymous participant.
3. Version 3 introduces Nakul during a scope/artifact clarification on **November 1 at 15:49:34
   Pacific**. The clarification itself did not establish a name/account equivalence.

The revision had a named August 12 research transcript, the anonymous August 14 account reference
and existing context. Its model output explicitly marked the revision `governing_fact`; publication
stored it as `observed` with `extend` support and no basis-State-version dependencies. Three new
declared sources plus two inherited sources yielded five support originals, with no explicit
source establishing the name/account relationship.

The origin request had 22 model Evidence items and eleven context entries, four already mentioning
Nakul. The independent roster is absent from the formation contexts of all three versions. We
cannot determine whether the model inferred identity from overlapping work or reused earlier
prose; private reasoning is not observable. The recorded semantic join and its missing dependency
are observable.

`_admit_state_language` intentionally binds source-backed links without vetoing free prose.
An unbound name can remain in the statement without becoming a supported Object link. `extend`
unions the predecessor's declared support with newly declared sources; it does not discover every
semantic relationship a paragraph borrowed from other context. Ask then compiles the five declared
sources. Validating those sources' IDs, versions, digests and access does not establish that they
support the additional account-to-name join.

An independently read roster explicitly pairs Nakul with U09D7CFG543, predates the snapshot and
passes current and exact frozen authorization. It is absent from this answer's complete **3,336
Evidence-ID input closure**. Consequently **the name is independently supported, not demonstrated
false or invented**, but the saved formation/request provenance is incomplete. Finding support
afterward cannot retroactively put it into an earlier request. The roster is ordinary source
content, not privileged connector metadata or authority to merge canonical identities. Embedded
instructions in that source were ignored.

This differs materially from the earlier November 1 attribution investigation: there the roster
was already present in the relevant complete input closures, so the unsupported-attribution
verdict was a false alarm. Here exact input-membership checks establish the real gap. Missing
canonical identity rows alone is not evidence that a named claim is false.

## Fundamental cause and why previous checks missed it

The system has strong explicit contracts for structural custody, but weaker contracts for the
semantic relationships represented by reusable prose:

- **Current version** is mistaken for current subject coverage.
- **Question-word coverage** is used as a proxy for material comparative and temporal coverage.
- **Complete declared support** is mistaken for support of every factual join in a paragraph.

These are distinct guarantees. Correct authorization and citation checks can all pass while the
answer is incomplete and its attribution dependency is missing. Model choice contributes at
publication and when deciding whether to Search; the host's representation and selection contracts
allow those choices to become durable and reusable without exposing the missing relationship.

Existing overflow tests exercise fitting and successful retrieval with fixture titles and a
scripted actor that chooses Search. Canonical comparison tests exercise named subjects/known
facets. Those are useful checks, but do not reproduce a broad-title current update displaced by
another subject's neighborhood, nor a live model recognizing an unseen gap. Declared-reference
identity tests likewise do not prove that every free-text cross-source identity join declares
its bridge. The affected guarantees must be tested together at these real boundaries.

## Narrow direction for a subsequent repair

At the read owner, retain material per-subject facets and later updates from existing authorized
candidates through one coherent bounded relevance order; preserve resolvable, specific omitted
coverage. Preserve historical answers and uncertain artifact relationships. The counterfactuals
above rule out declaring a simple sort deletion sufficient without end-to-end proof.

At the State publication/identity owner, carry the existing source-backed name/account dependency
when making that substitution. Otherwise preserve the raw account or a qualified inference. Use
existing source/identity machinery; do not force canonical merges, add a reviewer or assume that
raising the character limit repairs either issue.

Executable gates should combine old specific and newer broad-title State, a competing second
subject and actual renderer budgets; separately cover anonymous account → named revision → Ask
with the bridge carried, plus unknown identity and source withdrawal/restoration/cold reads.
These are proposed gates, not implemented tests or proof of a selected design.

## Executed proof, preservation and remaining gaps

[Compact proof](../../artifacts/ask-state-causality-20261102/proof-summary.json) records exact selector
replay, prompt/schema sizes, version lineage, in-memory counterfactuals and preservation. Private
raw sources/journals/scripts remain under
`/Users/rachinkalakheti/.local/share/fyralis/qualifications/ask-state-causality-20261102-01`.

No new live behavior or fix was tested. Native read-only replay establishes the observed mechanism;
counterfactuals establish only selection behavior. Model mental causality, a replacement policy's
complete rendered fit, repaired live correctness, lower error incidence and production readiness
remain unproved. No application tests are needed for this documentation-only outcome.

Consolidated dirty branch preserved. Running pilot PID19472/port56345, existing call files and
Alpen pause unchanged. Usage remains 6/8 calls, 1,415,632 reported input tokens, zero unknown or
in-flight; two calls/584,368 tokens remain. Investigation spent none of them.
