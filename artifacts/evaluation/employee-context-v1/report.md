# Luis Ortega: employee context investigation, September 9, 2026

**Finding: more employee history helps reconstruction, but does not by itself cause autonomous
employee-centered discovery.** Current v22 could synthesize Luis's cross-project roles when explicitly
asked. Neither discovery arm chose his full trajectory. The outputs are qualified role summaries,
not evidence of deep expertise, impact, dependency or causal understanding.

## Audit of what the system actually saw

Use the final recorded Learning frontier, through sequence196/batch25 and its original snapshot:
August28, evidence cutoff233, Object cutoff1077. Original database accessed read-only; no later
information or restricted source was added. Full snapshot details are preserved in historical-job.json.

There were191 visible observed State versions by that cutoff.41 linked to Luis through his Object
identity, spanning12 stable State questions. Only3 versions were owned by Luis;38 were under other
Objects (32 under projects/experiment and6 under Alex Chen). The ordinary discovery frontier had44
entries,15 linked to Luis. The older Loom engine-integration and Anchor diagnosis history was absent.
These are versions, not41 independent activities or cases.

Actual discovery selects new State transitions plus bounded carryover, rather than assembling each
employee's history: scientific_learning.py around1196–1258. History selection after seed creation
already traverses owning and grounded Objects and enforces snapshot limits: around1836–1956.
It prioritizes current dimensions and then history within8 versions per owner: around3350–3373.
Thus it would be incorrect to say the system has no cross-project history retrieval. Its timing
matters: the question is selected before that expansion.

14 historical hypothesis prompt receipts were inspected (saved audit file). Some later calls
contained19 Luis mentions, but their selected questions concerned general disclosure, console
wording or acknowledgment-gated handbacks. Presence of a person in the context is not sustained
investigation of that person. These historical calls used the older system; they are diagnostic
provenance, not a clean comparison against the current v22 repair.

## Four-call experiment

Use identical current v22 instructions, gpt-5.6-sol/medium,300-second timeout. Freeze all packets and
rubric before outputs. One sample per arm; review is nonblinded. Four calls completed without timeout,
retry, repair or discovery validation failure, taking339.5 seconds in total (about5.7 minutes).

### Autonomous discovery

Ordinary arm: exact44-entry historical request under current v22.
History arm: preserve all44 entries and add20 earlier Luis-linked versions, capped at64. First/last
versions per stable question then chronological fill; statements and identity bindings unchanged.
Both retain the same inquiry and challenge context.35 of64 entries now link to Luis.

Ordinary question1 examines the August10–26 Harbor transition: ownership followed explicit handback
rather than Alex Chen's physical return. This is relevant to Luis but not his cross-project history.
Other questions concern customer acceptance, bounded milestones and Quarry trial completeness.

History question3 compares Priya's temporary Anchor–Loom diagnosis assignment with Luis's temporary
Harbor ownership. It uses the added history but still prefers a general assignment pattern over
Luis's trajectory. Its wording also risks a false analogy: Priya's diagnosis assignment did not
constitute delivery ownership. "Restoration of the standing delivery owner" and "temporary delivery
authority" should not be applied uniformly to both cases. This is a questionable discovery premise,
not an admitted false belief. Other history questions concern Harbor limitations, Relay validation
and separation of Loom research from pilot scope.

Neither arm autonomously connects Luis's Loom integration, Anchor callback work and Harbor ownership
as his own evolution. More employee salience changed topics but was not sufficient in this sample.

### Controlled employee question

Both arms receive the same evaluator-supplied question asking what bounded understanding of Luis's
contributions and changing responsibilities the history supports. Ordinary context uses its15
Luis-linked versions. Expanded context uses31 selected versions across6 owning Objects, respecting
the existing8-per-owner history shape. This sampling is an evaluation control, **not production
_load_trajectories**. We do not claim that production testing would be limited to the ordinary15.

Ordinary result connects temporary Harbor ownership through the August25 review, explicit August26
handback, continuing runtime contribution, and a narrow Loom analytical comment. It cannot recover
Loom integration duties or Anchor work that its supplied context lacks.

Expanded result:

> In the observed July–August work, Luis Ortega's responsibilities were project- and period-specific:
> he held Loom engine-integration and fixed-baseline duties, performed a time-bounded Anchor callback
> investigation without taking Anchor delivery or Loom research ownership, and temporarily assumed
> Harbor engineering ownership before handing it back and continuing as a runtime contributor.

Both returned learned_belief and passed unchanged pure meaning assessment with3 assessed grounding
cases and zero rejection reasons. They selected Luis as owner. These are proposed results, not
persisted State. The ordinary assessment uses two periods of the same Harbor transition plus Loom;
three counted cases must not be presented as three independent replications of a causal rule.

## Semantic judgment

| Dimension | Ordinary controlled question | Expanded controlled question |
| --- | --- | --- |
| Chronological integration |2: explicit Harbor dates and handback |2: earlier work and later handback connected, fewer exact dates in final text |
| Contributions versus authority |2: temporary owner versus continuing contributor |2: integration, bounded diagnosis and ownership distinguished |
| Cross-project biographical coverage |1: Harbor plus a narrow Loom comment |2: Loom, Anchor and Harbor with concrete duties |
| Scope and uncertainty |2: avoids expertise/performance claims |2: avoids permanent or company-wide authority |
| New explanatory insight beyond role synthesis |0: not demonstrated |0: not demonstrated |

Scores0/1/2 apply to these outputs only. The pure meaning assessor accepting "additional understanding"
is not an independent demonstration that a user received a valuable new insight. The expanded account
is more complete, but "responsibilities are project- and period-specific" is a modest conclusion.
Neither output explains why Luis received assignments, measures his impact, establishes expertise
rank, or identifies an evidenced dependency pattern. The assay did not prove those conclusions are
available in the corpus, and they must not be invented to make the profile seem deeper.

## What this changes in the diagnosis

1. Missing early context is real at discovery, and filling it improves explicitly requested coverage.
2. Missing context is not the entire problem: discovery still chooses general project/assignment
   relationships even when35 entries concern Luis.
3. The model can produce a grounded integrated employee account when given an explicit subject.
   That is capability evidence, not autonomous behavior.
4. Deep learning remains a separate gate: a role synthesis that passes assessment is not proof of
   additional explanatory value. A future employee-focused experiment should require a specific
   consequential question and an answer that adds more than consolidated duties.

Smallest next experiment would test one employee-centered investigation objective against generic
discovery over the same history, judging incremental understanding rather than just biography
coverage. That is a proposal, not an implemented scheduling, schema or employee-profile subsystem.
No change to admission or automatic employee scoring is justified by these results.

## Proof limits and lifecycle

The history arm has more input and higher employee salience; this does not separate those effects.
One employee and one sample per arm cannot establish reliable general quality. Luis was deliberately
chosen because this demo contains a visible role transition. The controlled question is evaluator
supplied and does not demonstrate autonomous selection. No production Search was invoked, no learned
proposal was written, no QA was exercised, and no assimilation or automatic identity run occurred.

Runtime source hash is unchanged. Physical prompts exactly match frozen inputs. Packet structure,
unchanged ordinary entries and paired instruction equality checks pass. No runtime test suite was
rerun for this evaluation-only work. No schema, migration, config, provider change, new flag or
compatibility path was added; nothing requires runtime cleanup. All original receipts remain.

Documentation: journey records result; learnings records the distinction between visibility,
selection and synthesis. Decisions and TODO need no change: no new runtime behavior was adopted,
and existing downstream proof boundaries remain. Scope and lifecycle were recorded before calls.
