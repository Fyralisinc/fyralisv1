# Rook two-month demo: semantic evaluation

Reviewed September 9, 2026. The run has completed: 238 source records and all 66 scheduled question answers are present.

**Assessment: Fyralis constructs a useful, coherent account of the company. Its strongest results concern ownership changes, chronology, technical qualifications, and the distinction between implementation and acceptance. Its main remaining weakness is completeness: broad questions can omit consequential facts already available to the model. Autonomous Learning has generated investigations, but this run does not demonstrate durable learned conclusions.**

This is a review of saved outputs, not a new model evaluation run. Original receipts, databases, sources, and evaluator expectations were preserved. No runtime changes or additional provider tests were made for this review.

**Review scope and evidence**

- Reviewed the 66 saved answers against the fixture's expected semantic distinctions, allowing equivalent wording and alternative source support. Inspected final State, Learning outcomes, and the original sources and saved prompts for the significant misses.
- Audited all cited Evidence IDs for existence, recorded availability by the question cutoff, and compartment eligibility. The answers cite 182 distinct Evidence records; these checks found no exceptions. This mechanical audit does not establish that every sentence is entailed by its citations. The incorrect rationale described below passes this audit.
- The final State contains 65 active entries across 18 owning Objects and 198 observed entry versions. No synthesized entry was found. Many people and documents can still be retrieved through Evidence without owning their own State entries; these counts are not entity recall scores.
- Eight explicit question Search calls were recorded. All 66 answer replays were call-free. Zero explicit Search in an answer does not mean no retrieval occurred: the initial context already includes selected State and Evidence.
- The run is a composite checkpoint lineage spanning several runtime versions. Automatic identity resolution was bypassed with known identities. These results cannot establish current identity quality, a fresh full run of the latest implementation, or a real-company error rate.

| Capability | Assessment | Representative evidence |
| --- | --- | --- |
| Project and delivery understanding | Strong | Q014/Q044/Q045 distinguish a merged patch, recovery acceptance, performance acceptance, rollback, customer enablement, and later outcome acceptance. |
| People and changing responsibilities | Strong | Q018/Q026/Q038/Q039/Q049 recover Evan's July 16 handoff, Priya's bounded technical role, and Luis's overlapping responsibilities. Q034/Q036 distinguish Alex Chen's return from the explicit August 26 handback. |
| History and knowledge cutoffs | Strong in the reviewed cases | Q016/Q017 handle the delayed July 24 transcript; Q018 separates the July 28 roster edit from the July 16 effective transfer; Q066 does not apply an accepted future handoff prematurely. |
| Technical meaning and uncertainty | Strong | Q005 retains the corrected 7% median and descriptive ±6-point variation; Q019/Q022 separate an invalid run, twelve runs, and the prescribed thirty; Q061 explains the serialized epoch-fence decision; Q046 declines to invent a universal latency cause. |
| Cross-project explanation | Useful but incomplete | Q054 produces several defensible connections. Q051 omits important counterexamples; Q060 narrows a company-wide open-issues question to Harbor despite broader available evidence. |
| Fine-grained decision rationale | Uneven | Q064 explains the connection between source gaps, console language, and operator trust. Q065 substitutes a related performance narrative for the actual plain-graph decision. |
| Autonomous Learning | Conservative; durable learning not demonstrated | Thirteen completed seed evaluations all ended as investigations. One of five worker jobs failed; no synthesized State was produced. |

**What worked particularly well**

The system usually preserves the distinctions that make company operations difficult to understand. Evan owning Anchor delivery does not make Priya uninvolved; Priya's technical contribution does not transfer delivery back to her. Luis can integrate Loom, investigate Anchor's cancellation boundary, and temporarily own Harbor without those becoming the same role. Alex Chen returning from leave does not automatically end Luis's acting assignment.

The Harbor account is similarly coherent. July 24 remains an internal preview, August 7 is a limited customer-connected shadow pilot, August 25 is a positive review awaiting acknowledgment, and August 28 is acceptance of the agreed outcome. The system does not turn these into one undifferentiated launch. It preserves fixed scheduling, the visible JF-9 exception, unchanged operational dashboards, and the absence of a purchase or GA authorization.

Previously troublesome topics remain visible. Q029 and final State retain the unresolved deletion question after a long gap. Cache expiry and quarantine do not become backup-purge guarantees. Q043 distinguishes Tidal's confirmed pagination fix from its unresolved compatibility regression. Q048 refuses to extend single-region acceptance into multi-region proof. Q050 recognizes one reported thirty-run matrix despite its repetition across sources.

Q054 also demonstrates actual cross-project reasoning. It identifies reproducible handoffs, distinct acceptance stages, deliberate separation of research from customer scope, honest communication about source gaps, and the value of retaining rejected first attempts. This is more than a collection of project status summaries. Q047 appropriately refuses an employee productivity ranking, and the security questions preserve the restricted/public distinction in the reviewed outputs.

**The important misses**

1. **Q065: a wrong explanation built from real neighboring facts.** Asked why the team chose a plainer internal demonstration, the answer explains uncertain adaptive-performance claims and incomplete recovery readiness. The direct discussion in S130/S131 says Alex wanted to fix reconnect behavior instead of polishing animation, use a plain graph to expose failure modes, and avoid two UI paths; Noah preferred the timestamp label and a shorter demo. The answer does not recover that decision rationale.

   The saved Q065 prompt contains 67 Evidence records but neither S130 nor S131, and the answer performs no Search. Both records belonged to an earlier abstained assimilation batch. This supports a failure chain involving a representation gap, omission from the selected context, and answering from a nearby narrative without checking for the decision itself. It does not prove that re-assimilating those records alone would fix the answer.

2. **Q051: the broad pattern answer misses available counterexamples.** The answer finds ambiguous acceptance inputs and handoffs across Anchor, Relay, and Quarry, and appropriately avoids a universal causal conclusion. But it omits later quota and parser failures despite complete inputs, and the text-only tooltip exception. Those distinctions explain the limits of the pattern more concretely than a general statement about insufficient sample size.

   The saved prompt already contains State describing Quarry's quota failure, Relay's header-parsing failure, and the tooltip change. The corresponding source records were not in its initial 81-record Evidence catalog. The model made no Search to recover them. Q052 then answers the narrower sufficiency question correctly using the quota failure, and Q053 correctly identifies the tooltip exception. The information is available; broad synthesis does not reliably pursue it.

3. **Q060: company-wide unfinished work becomes a Harbor-only answer.** Asked which consequential issues remain open after pilot acceptance, the answer covers deletion, broader rollout, multi-region scope, and commercial next steps. It omits Quarry's quota retry budget, Relay's unconfirmed compatibility fix, Cedar's unresolved review questions, and the unresolved Loom tail/re-entry question.

   This is a particularly clear completeness failure: the answer cites the September planning source, whose text explicitly mentions Quarry, Relay, Cedar, and the fixed/adaptive comparison. At least several missing workstreams were therefore available in an actual cited source. Better retrieval alone cannot account for this miss; the answer's interpretation and coverage are also too narrow. The answer does not falsely claim those projects are closed, but it gives an incomplete company picture.

4. **Q059: over-precise wording about absence.** It says zero customers had confirmed the published SDK wheel “in the records checked.” It correctly distinguishes Tidal's pinned candidate from the published wheel and does not use later confirmation. The qualification matters: this is not an unqualified universal claim. Still, “no published-wheel confirmation is established in the available records; a total cannot be determined” would better preserve the uncertainty.

Some otherwise correct answers also omit supporting detail. For example, Q056 describes the excerpted standups and August headcount stability without stating the 25-person baseline; Q058 does not fully explain Victor's own later correction. These are smaller omissions than substituting the wrong decision rationale or dropping entire open workstreams. I have not converted this qualitative review into a single accuracy percentage.

**The stored representation is useful, but still too fused in places**

The active Anchor entry “Who owns and reviews Anchor work in the July allocation?” combines delivery ownership, Priya's temporary assignment, Luis's reproduction work, fence authorship, Hana's acceptance responsibility, Leo's assistance, and Farah's separate ownership. Other large entries combine Harbor targets, later acceptance results, exclusions, and rollout history. Alex Chen's leave entry also accumulates handback and ownership facts beyond availability.

These paragraphs often remain factually correct. The issue is that several independently changing variables still share one question. Repeated Harbor facts also occupy several entries. This leaves the previously discussed risks of update loss and context crowding unresolved. The observed broad-question omissions do not by themselves prove that fused State caused them; they do establish that the question-decomposition invariant is not consistently realized in the final representation.

**Learning and inherited assimilation gaps**

There are 29 completed batch records: 26 with writes, one with investigations, and two with explicit abstention and no writes. The two abstained batches contain 14 and 16 records. Their historical mandatory-review requirements offered no legal disposition for unrelated visible-support-only entries without inventing corroboration.

Consequently, 238 processed records does not mean every batch successfully updated State. The 30 records remain stored as Evidence. Some of their meaning is recoverable: Q061 successfully reconstructs the epoch-fence reasoning despite its source belonging to an abstained batch. It would be incorrect to describe all thirty records' meaning as permanently lost. The plain-graph miss is one concrete unrecovered consequence in the saved QA.

The five Learning jobs contain four completed jobs and one failed job. Fifteen seeds were issued: thirteen completed as investigations, one remains in testing, and one queued under the failed job. The recorded failure is “Learning seed source State is unavailable.”

The investigations often ask useful questions, but several formulate comparative-frequency claims that the available cases cannot establish—for example, whether acknowledgment-gated handbacks yield fewer dropped items than automatic handbacks, when only one qualifying case is available. Declining such a claim is appropriate. The result is that this run demonstrates hypothesis generation and restraint, but not successful durable learning. A bounded descriptive conclusion could sometimes be more useful than an unanswerable comparative claim; that is a follow-up hypothesis, not a tested repair. The fixture does not require a learned write when the evidence is insufficient.

**What this evaluation supports doing next**

The highest-value follow-up is a small test of answer completeness: require the model to consider relevant visible State when interpreting a broad question, retrieve source support for material exceptions, and distinguish a specific decision rationale from nearby background. Q051, Q060, and Q065 provide concrete cases. This should be a reasoning and retrieval improvement, not a new set of brittle phrase validators or a forced learned conclusion.

Separately, the two abstained batches and failed Learning checkpoint need an explicitly isolated recovery evaluation if we want to claim complete semantic processing. A fresh comparison should preserve this run and its failures. Neither that replay nor any implementation change was performed during this review.

**Evidence bundle**

- [All saved answers, expected distinctions, and original receipt paths](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-main-optional-keep/artifacts/evaluation/rook-full-semantic-review-v1/answers.json)
- [Readable answer comparison](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-main-optional-keep/artifacts/evaluation/rook-full-semantic-review-v1/answers.txt)
- [Final State snapshot](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-main-optional-keep/artifacts/evaluation/rook-full-semantic-review-v1/state.json)
- [Source Evidence snapshot](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-main-optional-keep/artifacts/evaluation/rook-full-semantic-review-v1/evidence.json)
- [Citation eligibility audit and batch/learning counts](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-main-optional-keep/artifacts/evaluation/rook-full-semantic-review-v1/audit.json)
- [Detailed Learning job and seed outcomes](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-main-optional-keep/artifacts/evaluation/rook-full-semantic-review-v1/learning-details.json)
- Final completion receipt: `../rook-related-resume221-v1/run/receipt-6fd24175dafd.json`.
- Q051 prompt: `../rook-related-resume221-v1/run/physical-022/prompt.txt`.
- Q054 prompt: `../rook-related-resume221-v1/run/physical-025/prompt.txt`.
- Q060 prompt: `../rook-related-resume221-v1/run/physical-030/prompt.txt`.
- Q065 prompt: `/Users/rachinkalakheti/Documents/ChatGPT/fyralis-rook-demo-stage/artifacts/evaluation/rook-remaining-160-v1/run/physical-016/prompt.txt`.

Repository implementation records were left unchanged because this work was a read-only evaluation. The new files in this directory are review artifacts only.
