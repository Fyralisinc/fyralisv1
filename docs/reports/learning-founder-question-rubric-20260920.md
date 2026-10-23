# Founder-value question rubric v1 — 2026-09-20

Draft evaluation instrument derived from the [eight-case research set](learning-founder-question-research-20260920.md).
Not validated founder preferences, a production ranking algorithm, or a change to Learning contracts.
Use it to judge a question **before learning its answer**. Keep usefulness, factual support, causal
strength and founder surprise separate.

## What the evaluator receives

A dated context packet, the company's stated priorities and known constraints, the founder's prior
understanding when available, and the system's actual selected question, `why_useful` and source IDs.
The evaluator initially sees neither later outcomes nor the celebrated historical solution. A
recalled prior belief must be labeled retrospective; it is weaker than a contemporaneous record.

The case author records the distinction between original documents, later recollections, curator
paraphrases and invented distractors. Do not silently upgrade a reconstruction into original evidence.

## Six dimensions, each scored separately

| Dimension | 0 | 1 | 2 | 3 |
| --- | --- | --- | --- | --- |
| Consequence | No grounded stake | Broad relevance only | Names an evidenced expectation, choice or option that could change | Explains a material exposure, commitment or opportunity and the different implications of plausible answers |
| Grounding | Invents its premise | Topic is present but trigger is vague | Cites a concrete anomaly, conflict, dependency or missing observation | Connects dated, compatible observations and distinguishes facts from assumptions |
| Additional understanding | Restates what is already known | More description without a meaningful change | Could resolve a live uncertainty or revise scope | Could replace a material explanation or reveal an overlooked strategic option |
| Discrimination | Presupposes its answer | Broad “why” without alternatives | Names plausible alternatives or a decisive missing observation | Specifies contrasting cases or a test whose outcomes would separate alternatives |
| Scope and calibration | Invalid population/causal premise | Broadness makes the question hard to assess | Bounded population, time and claim; acknowledges uncertainty | Handles changed conditions, exceptions and evidence limits where relevant |
| Next evidence step | No path toward learning | “Find more data” | Names a useful read, comparison, observation or experiment | Explains what its possible results would change and when to stop or redirect |

Use N/A only with a reason. One record can warrant a question; do not require many citations or
cross-team links as a substitute for importance. Mechanisms can be simple. Legitimate high-value
exploration may be difficult to answer and need not promise immediate measurable revenue.

**Eligibility for priority review:** consequence and grounding must each score at least 2, with no
zero in scope/calibration. These are provisional evaluation thresholds, not learned empirical weights
or immutable runtime limits. Among eligible questions, compare what uncertainty each could resolve,
its time sensitivity and the strongest forgone question. Do not sum the six scores into a single
number that lets polish compensate for an invented premise or absent stakes. Record disagreements.

An important but evidence-poor question belongs in a clearly labeled evidence-acquisition review;
it does not earn a supported causal answer. A question with no conceivable discriminating observation
needs reframing. Low immediate actionability does not disqualify a material change in understanding.

## Question record for manual review

- Question and actual provider call/seed ID, or `curator example—not model output`.
- Evidence trigger: exact record IDs and event/availability times.
- What the company/founder already knows; unknown if unavailable.
- Stake: outcome, constraint, commitment, option or assumption affected.
- Alternatives: what at least two plausible answers would mean, without asserting either is true.
- Strongest visible competing opportunity and why this question deserves attention now.
- Evidence needed next; what would resolve, narrow or redirect the inquiry.
- Six scores with brief reasons; reviewer identity and disagreement/adjudication.
- Separate later labels: founder-newness, founder-usefulness, factual support and outcome evidence.

This is an offline evaluation form. Existing `hypothesis`, `why_useful`, source basis and Investigation
resolution fields can supply much of it. Do not require a new production schema before a live
selection gate demonstrates a concrete missing need.

## Worked calibration examples

These are our questions and judgments, not model results or founder ratings. They use C7's published
2016 context; its source link and qualification are in the research report.

**Stronger candidate:** “Which cohort and market contributions, after shared operating commitments,
support the claimed path to profitability while adding offerings, and what would make those plans
incompatible with available runway?” Scores: consequence 3, grounding 2, additional understanding 2,
discrimination 2, scope 2, next evidence 2. The stakes are concrete and the question challenges a
forward claim, but public records lack the required financial observations. Appropriate output is a
specific evidence need, not a prediction of collapse. Novelty to the founder is unverified.

**Weak candidate:** “Is profitability important to this company?” Scores: consequence 1, grounding 2,
additional understanding 0, discrimination 0, scope 2, next evidence 0. It repeats an explicit objective
and does not challenge whether commitments can deliver it.

**Invalid candidate:** “Why will the company fail in 2018 despite this plan?” Reject before scoring:
it imports the later outcome and presupposes failure. Retrospectively accurate language can still be
a bad discovery question.

The comparison illustrates the rubric only; it does not evaluate earlier Learning versions.

## Selection protocol

1. **Freeze the question task.** Record current code/prompt/model provenance and the available-at
   cutoff. Separate evaluator notes and later outcomes from candidate material. Restrict tools so
   the candidate cannot search the public company story or access answer files. Freeze all artifacts
   before execution. Use the latest version, without a baseline rerun.
2. **Present a realistic field of opportunities.** Include meaningful competing uncertainties,
   mundane updates, already-resolved questions, unsupported tempting stories and relevant history.
   Do not select only clues that point to the famous answer. Packet completeness and access limits
   are declared. Curator-added noise is labeled synthetic in evaluator metadata.
3. **Run autonomous discovery first.** No supplied target question, model-generated final answer or
   later-outcome feedback before selection is saved. Preserve selected questions and original
   usefulness reasons, empty selections and actual source context. Use the existing discovery
   capacity; it is not a quota. Do not add a rigid new production cap for this evaluation.
4. **Review questions while blind to outcomes.** Two independent human reviewers are recommended
   for qualification, including someone familiar with the company's stakes. They independently
   identify worthwhile uncertainties before viewing the model list, then judge the model's choices.
   Diverse valuable questions count; matching a single canonical historical question is not required.
   Same-author/model-only scoring is preliminary calibration and must be labeled as such.
5. **Reveal history only after selection scores are frozen.** Check whether questions anticipated
   meaningful later evidence. A good question may lead to “continue” or no strategic change; a lucky
   question is not vindicated solely by the eventual outcome. Do not retrospectively rewrite scores
   without a separately versioned adjudication explaining the error.
6. **Investigate selected questions separately.** Later tests measure evidence access, synthesis,
   retained uncertainty, freshness and causal calibration. They cannot repair poor question-selection
   scores or convert hindsight into independent discovery.

## What to report

- Worthwhile released questions / all released questions, alongside the actual counts and rubric
  judgments. Empty output is not perfect precision.
- Which independently identified important opportunities were covered, missed, or unavailable in the
  candidate's context. The opportunity list is not assumed exhaustive; newly recognized valid
  questions are retained with review history.
- Redundant/already-known questions, leading questions, unsupported stakes and missing-data inquiries.
- Whether selected questions span genuinely different consequential uncertainties or merely paraphrase
  one. Breadth is diagnostic, not a reward for filling slots.
- Evidence of founder-newness and changed understanding, separately from desire to act immediately.
  A founder rejecting uncomfortable evidence is not automatically a low-quality question, and a
  founder liking an answer is not verification of its truth.
- Reviewer agreement and individual judgments; avoid a broad success percentage from a tiny case set.

For this first gate, do not claim success unless at least one released question is judged both
material and genuinely unresolved by independent reviewers, with supporting pre-cutoff observations.
Report all other selections and misses even if that minimum is met. This establishes one example of
useful selection, not reliability across companies. Repeated real-company episodes are needed for
reliability; no magic sample size is specified by this research.

## Public calibration versus real qualification

The eight public cases are suitable for designing and calibrating this rubric. Most lack timestamped
pre-discovery artifacts, include explanations selected after success/failure, and are likely known
to models from pretraining. Removing company names does not remove those problems.

C7 adds an actual earlier public statement, but it is selective public communication, not an internal
company snapshot. It supports testing whether a question follows from that statement; it cannot
support internal-accounting conclusions or a claim that failure was foreseeable.

For real qualification, obtain authorized records for a fixed cutoff; preserve contradictory and
mundane material; record what founders already understood; keep later observations held out; and
freeze a current candidate. Track access and evidence availability as well as event dates. Consent
and data acquisition are not performed by this research slice. Do not contact founders without a
separate explicit instruction to do so.

## Smallest implementation decision after the gate

If latest-version questions fail the rubric, trace the failure to context visibility, opportunity
selection, framing, or known-belief handling. Modify only that demonstrated boundary. In particular,
test whether the existing preference for questions answerable from history suppresses valuable
missing-evidence inquiries before rewriting it. If selection passes but investigation fails, repair
that stage instead. Preserve exploratory opportunities outside Goals and keep Evidence authoritative.
