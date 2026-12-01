# Hidden-pattern, prediction and causal-discrimination pilot — September 19, 2026

The latest Learning implementation found the planted relationships without receiving their
explanations, and its saved findings supported eight correct predictions on unseen cases. It also
correctly refused to separate two confounded causes. **The overall predeclared prediction gate did
not pass**, because probability reporting disagreed with the scoring contract.

| Test | Result | Evidence boundary |
|---|---|---|
| Discover hidden relationships | Passed this fixture | Independently found receiving-time lease validity, replay-age/retention interaction, and the internal-metric/customer-outcome gap. |
| Predict held-out events | 8/8 correct, 8/8 coverage | Forecasts used only saved findings and new conditions; no future results or original training records. |
| Abstain when effects are unidentifiable | 2/2 correct abstentions | Staffing and triage always changed together; neither independent effect was claimed. |
| Numerical probability gate | Failed: Brier .41; required <=.20 | Returned .9 even for four targets predicted not to occur. The model's later self-score of .01 used a different interpretation and is not accepted. |
| Distinguish causal evidence | Qualitative pass | Promoted only the randomized retention contrast; kept activation observational and support effects unresolved. |
| Surprise a founder | Not measured | This is a synthetic-company pilot, not a real founder evaluation. |

## What it discovered

Customer activation did not track sender completion or journey length alone. A recently issued
lease could survive a long handoff, while an already-old lease could fail after a short one.
Learning joined separate deployment and receiving records and selected the right conditional
relationship: lease validity at the receiving attempt. Seven assessed cases included each of the
predeclared discriminating contrasts.

A successful payment retry did not necessarily mean correct processing. Learning connected replay
age with the event-key retention window: within-window events retained one settlement; beyond-window
events recorded two. Eight cases included both equal replay ages with different retention settings
and equal retention settings with different replay ages.

Green support dashboards tracked faster internal closure while customer-confirmed resolution stayed
at 72 hours and reopening stayed at 6/20. Learning also retained the unresolved causal question:
priority mode and staffing changed together, so the records cannot tell which caused faster closure.

After forecasts were frozen, the readout received a synthetic matched-pair randomized experiment:
20 streams at 24-hour retention and 20 at 72-hour retention, all replayed at 36 hours. Only the former
produced additional settlements. It correctly restricted its causal conclusion to that intervention
and setting. It did not turn the successful lease predictions into proof of causation.

## The probability failure matters

The readout predicted no for four events but assigned probability .9 to each. Under the frozen
P(target occurs) interpretation, the Brier score is .41. The later model report claimed .01 by
interpreting .9 as confidence in its chosen answer. The schema's generic field name contributed
ambiguity; this is a readout/measurement contract failure, not a demonstrated failure of a production
probability feature. The original responses and failed score are preserved. No post-hoc inversion,
prompt tuning or retest was used to make this run pass. Calibration remains unestablished.

## Execution and limits

A fresh isolated database, `fyralis_hidden_68802de63776`, held 44 synthetic original documents and
44 verbatim observed-State entries across 22 work items, plus a broad company Goal. Evidence and
State were seeded deterministically to isolate Learning. No real company source was changed, and
identity/assimilation quality was not tested.

Current Learning v21 / prompt v29 ran ordinary discovery and four investigations, admitted four
findings, and replayed with zero model calls. Each finding is supported by observed State. No
Learning Search was requested. The separate forecast and reveal calls are evaluation readouts,
not new production APIs or proof of automatic State revision after new evidence.

Seven live calls on gpt-5.6-sol at medium reasoning completed in 309.9 seconds. Reported usage:
112,855 input and 13,904 output tokens. Source and fixture hashes were frozen; future scenario names
were absent from Learning prompts; the forecast hash was fixed before outcome reveal. Historical
runs were not repeated and no baseline comparison was made.

This is a clean, small, deterministic fixture authored and adjudicated in this task. The result is
promising evidence of relational reasoning and causal restraint, not a validated general benchmark,
unseen-domain transfer, real-world causal discovery or measured founder surprise. A fresh human
reviewer can use the staged review sheet below; no human scores are invented.

## Receipts

- [Frozen test plan](../../artifacts/learning-hidden-mechanisms-20260919-01/plan.md)
- [Mechanical scores](../../artifacts/learning-hidden-mechanisms-20260919-01/scores.json)
- [Semantic adjudication](../../artifacts/learning-hidden-mechanisms-20260919-01/semantic-review.md)
- [Saved findings](../../artifacts/learning-hidden-mechanisms-20260919-01/learned.json)
- [Frozen predictions](../../artifacts/learning-hidden-mechanisms-20260919-01/forecast.json)
- [Post-reveal reasoning](../../artifacts/learning-hidden-mechanisms-20260919-01/reveal.json)
- [Human review sheet](../../artifacts/learning-hidden-mechanisms-20260919-01/human-review.md)

Only evaluation artifacts and documentation were added. Runtime, prompts, schemas, migrations,
configuration and dependencies were preserved. Current position, journey and the reusable scoring
lesson were updated. No architectural decision or agreed TODO status changed.
