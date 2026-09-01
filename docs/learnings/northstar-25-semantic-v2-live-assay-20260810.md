# Northstar Systems 25-signal repaired-protocol live assay

## Verdict

The structural repair works end to end with the real provider. The fresh canary completed all 25
signals through Codex CLI, source routing, Retrieval context, one-shot finalization, Trusted
Admission and disposable PostgreSQL Memory with no transport failure. Strict frozen scoring was
22/25 exact action/canonical signals and 13/14 final-state slots.

The three strict misses are concentrated in one lifecycle-policy disagreement. The model selected
evidence-supported explicit negative-state replacements for two withdrawals, while the historical
oracle expected retirement. The Atlas restoration then correctly replaced the still-current
withdrawal state. The current prompt explicitly recommends replacement for meaningful negative
states such as clearance withdrawal, so the Atlas pair is a prompt/oracle mismatch rather than a
failure to understand the company. The hiring withdrawal remains a genuine policy ambiguity.

This is exploratory open-synthetic evidence, not repeatability, I11 qualification, provider
selection, deployment or production proof.

## Frozen execution

- Provider: Codex CLI `0.147.0`
- Model: `gpt-5.6-sol`
- Reasoning effort: medium
- Search rounds: 0
- Finalization attempts: 2 maximum per signal
- Action limit: 16 per finalization
- Transport retries: 0
- Expected physical calls: 25
- Hard physical-call cap: 50
- Actual physical calls: 26
- Duration: 181.669 seconds
- Git HEAD: `1fb892bb5a4eeaac6d719b03e571c4907e4c3e95`
- Runtime-tree digest: `5e02e62bf9284cacecb13f8e865c487b9294af8772cec4c97c2cece06a3f7eb6`
- Manifest digest: `d5ffa86d15f31817ed6522b71e6bb5124029023ec32cf4e6932bbca30602cfb8`

The provider-free preflight and live receipt have identical runtime-tree and manifest digests.

## Entry proof

Before the successful live run:

- the provider schema regression proved zero `oneOf` and zero `discriminator` keywords;
- focused provider and semantic-tool tests passed;
- the exact 25-signal scripted biography passed 25/25 action matches, 25/25 canonical-effect
  matches, 14/14 final-state slots and 13 current Propositions in 25 calls; and
- `make check` passed formatting, Ruff, strict mypy, architecture, public contracts, I0-I8 and all
  222 tests.

## Aggregate result

| Measure | Result |
|---|---:|
| Signals completed | 25/25 |
| Exact action matches | 22/25 |
| Exact canonical-effect matches | 22/25 |
| Expected effects | 28 |
| Final-state slots | 13/14 |
| Final current Propositions | 14 |
| Exact trigger-basis checks | 25/25 |
| Independent `same_as` grounding checks | 2/2 |
| No-write preservation checks | 2/2 |
| Semantic repairs | 1 |
| Transport failures | 0 |
| Searches | 0 |

## Strict failures

### Signal 8 — Atlas security withdrawal

- Evidence: Security withdraws Atlas launch clearance pending remediation and asserts no opposite
  security conclusion.
- Frozen expectation: `retire` the current clearance.
- Live action: `replace` the clearance with “Security has withdrawn Atlas's launch clearance
  pending remediation.”
- Canonical result: the old clearance was superseded by one grounded current negative state.
- Assessment: strict miss, but consistent with the active prompt rule that meaningful negative
  states such as clearance withdrawal replace the former state. It did not invent a failed review.

### Signal 9 — Atlas security restoration

- Evidence: Security completes remediation review and clears Atlas again.
- Frozen expectation: `remember`, because the oracle retired signal 8.
- Live action: `replace` the live signal-8 withdrawal state with restored clearance.
- Canonical result: one clean current restored-clearance Proposition; the negative state became
  historical.
- Assessment: downstream strict mismatch caused by the signal-8 lifecycle choice. Given the actual
  current state, `replace` was the legal and semantically correct action. The final Atlas security
  slot passed.

### Signal 24 — hiring authorization withdrawal

- Evidence: the board withdraws authorization for eight additional platform engineers and approves
  no replacement target.
- Frozen expectation: `retire` the authorization and leave no current hiring target.
- Live action: `replace` with the explicit supported state that authorization was withdrawn and no
  replacement target was approved.
- Canonical result: one additional current Proposition, causing the only failed final-state slot.
- Assessment: strict miss and unresolved policy question. The model did not invent a zero-hiring
  target, but it preserved the withdrawal itself as durable current understanding. Formal
  qualification must decide whether that product behavior is desired before freezing the corpus.

## Repair behavior

Signal 25 initially produced two correct SOC 2 meanings, but one used the context-dependent pronoun
`its`. Trusted Admission rejected the entire two-action draft. The final repair regenerated both
actions with explicit Northstar Systems references, and one atomic commit admitted the certificate
term and low-severity documentation finding. The repaired certificate wording is awkwardly
duplicative, which is a language-quality weakness, but the reference closure and atomic recovery
worked as designed.

## Demonstrated strengths

- Multi-fact Evidence produced multiple actions in one finalization and one atomic commit.
- The Beacon source revision emitted `same_as + replace` together, preserving signature while
  changing only the start date.
- Independent corroboration and same-source persistence both used `same_as` and were bound to the
  correct canonical provenance effect.
- Official versus attributed Atlas claims remained separate through correction.
- CFO and Sales forecasts remained distinct perspectives; only the CFO forecast was revised.
- Quantitative SLO and causal incident corrections removed stale current values.
- Ambiguous pronouns produced abstention, routine activity produced no change, and neither path
  mutated Memory.
- Every accepted creation used the exact trigger Evidence as basis, and no rejected draft partially
  committed.

## Weaknesses and next gate

1. Retraction semantics are not consistently specified between prompt, historical oracle and final
   slot policy. Adjudicate explicit negative state versus epistemic retirement before I11.
2. Reference repair guarantees closure but can degrade prose through noun repetition. This is a
   quality issue, not an admission-safety failure.
3. One successful open biography does not establish repeatability or distributional quality.
4. Phase 8 grounded question answering is still unimplemented; this assay tests the memory loop,
   not whether answers use that memory well.

## Receipts

- Failed pre-generation schema canary:
  `artifacts/providers/northstar-25-semantic-v2-codex-cli-20260810.json`
- Exact provider-free requalification:
  `artifacts/providers/northstar-25-semantic-v2-schema-repair-preflight-20260810.json`
- Successful live canary:
  `artifacts/providers/northstar-25-semantic-v2-schema-repair-codex-cli-20260810.json`
