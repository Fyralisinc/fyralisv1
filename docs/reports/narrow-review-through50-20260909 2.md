# Narrow-review experiment extended through50 records

Both arms completed the authorized extension from their own36-record result to50 records through
July10. Policy code and runtime fingerprints are unchanged. Original arm databases/receipts are
preserved; extension clones/artifacts have suffix `-through50` under
artifacts/evaluation/narrow-review-paired-v1. New assessment criteria were saved before model results.

This adds14 source records, one Assimilation call, one source-reconciliation call and three scheduled
QA calls per arm. Across both stages, each arm processed32 new records after the common18-record
seed and answered four new questions. Later contexts differ because each policy's earlier State
is retained. This is a longitudinal comparison, not independent repeated sampling from equal State.

| Metric | Baseline | Candidate |
| --- | ---: | ---: |
| Extension assimilation seconds |149.243|124.083|
| Extension reconciliation seconds |109.940|88.805|
| Extension total model seconds |315.238|267.443|
| Extension KEEP decisions |43|25|
| Cumulative model seconds |490.927|388.023|
| Cumulative KEEP decisions |63|25|
| Cumulative physical calls |7|7|

Candidate extension model time is15.2% lower, cumulative20.96% lower. Its first extension request
requires8 reviews versus baseline26; reconciliation still has mandatory reviews. Both extension
runs completed without semantic repairs, abstentions or timeouts, with19 embedding requests each,
unchanged runtime digests and call-free QA replay. QA Search remains zero. No independent Learning
pass was invoked in this bounded comparison. Timing is observed wall-clock provider latency, not
an isolated benchmark of policy efficiency or a guarantee across model sampling/provider load.

## Semantic assessment

Both correctly replace the41% claim with7% median, plus/minus6 percentage points over five balanced
seeds, without p99/customer-skew/recovery qualification. Both keep cache unproven, research alive,
Anchor handoff distinct from recovery acceptance, Relay rerun distinct from validation success, and
Quarry received rerun distinct from review approval. All three new QA main conclusions are correct.

Candidate gains: final measurement State and Q005 explicitly preserve that variation is descriptive,
not a confidence interval. Baseline measurement State and Q005 omit that explicit caveat, although
they do not incorrectly call it a confidence interval. Candidate retains Ben's hysteresis work and
Luis's fixed-scheduling default in State; baseline Q006 answers those points correctly from Evidence.
Candidate's Q005 omits the Farah approval gate present in its State; baseline Q005 includes the gate.

Candidate losses/risks: the prior S106 Ilya/Ben cross-project reuse omission persists. The candidate
new customer-communications entry incorrectly attaches the recommendation to emphasize live-result
workflow and recovery planning to Noah. Source S124 is Farah (U04); Noah's separate instruction was
to withhold numbers pending Farah's wording approval. The baseline does not make that attribution
error and additionally records Victor's slide removal, which candidate omits.

Shared omissions: neither arm adds S107's warning that rounding probabilities can remove the skew
generator's tail, nor S108's independent keyboard-navigation PR/review status. The baseline keeps the
older S106 reuse entry but does not extend it with S107. Thus blanket mandatory review also fails to
ensure important secondary source coverage. Candidate repeats some facts within compound entries;
not all observed differences can be attributed causally to reduced mandatory review from this run.

Decision: retain isolated candidate, do not adopt/merge into the full run. Speed improvement repeats,
but no-quality-degradation remains unproven and mixed coverage/attribution findings persist. The
existing11 focused tests cover the unchanged candidate; no application edits or redundant test rerun
were needed for this extension. No new contracts, schemas, migrations, configuration defaults or
compatibility paths. Added only versioned harness/assessment/receipt/export/report artifacts.
Historical first-stage assessment remains unchanged. No new deferred implementation was agreed,
so TODO did not need an update.
