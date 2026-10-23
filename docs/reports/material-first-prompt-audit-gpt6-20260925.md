# Material-first prompt audit and fast `gpt-6-sol` retest

2026-09-25. **Result: the prompt-only revision recovered the central identity
and Goal case in two independent first-batch runs. It is not promoted.** The
first run also completed the next 22 Evidence. The active native v6 runtime,
rebased v5, prior failed bundles and operator-paused Alpen v114 were untouched.
The preserved [experiment manifest](/Users/rachinkalakheti/fyralis-company-trial-alpen/qualification-20260925-prompt-audit/manifest.json)
links the frozen runtime, prompt patch, three call bundles, receipts and two
isolated databases.

## Prompt audit

The failed candidate's **rendered** first request contained these instructions
at different points in one conversation:

| Earlier/general instruction | Later/material-first instruction | Why it matters |
| --- | --- | --- |
| Resolve material participants and enduring entities, including introductions without a State change. | Submit only material **owner** decisions after `prepare_material`; resolve only material owners. | Once the model labeled every meeting intent Alpen-owned, the later narrowing gave it no reason to create Turnkey or Morpho Midnight. This is an interpretation of the conflict, not access to its private reasoning. |
| Create a genuinely new enduring Object when supported and retain the right owner for State/Goals. | Do not spend identity calls solely to give a State fact an Object owner. | The latter can suppress the creation needed to preserve a source-established external subject. |
| Review every source and record material State changes and Goal candidates. | No instruction said that a mixed-party section should yield separate intents for each party or that several intents may share a source. | The failed run selected one Alpen item from each Turnkey section, leaving Turnkey's own plans outside the ledger. |
| A supported continuing pursuit can become a Goal, including inferred standing. | An interesting possibility alone is not a Goal; the material-first block only said “Goal candidates.” | The prompt did not explicitly distinguish a speaker's stated ongoing product plan with a non-promise from a hypothetical partnership. The failed run omitted both meeting Goals. |

This is a plausible prompt cause, not a controlled attribution to one sentence.
The model had the full S1–S4 meeting text, searched for Turnkey and Morpho
Midnight, and still created neither in the earlier failed run. The new test
changed the prompt package together, so it cannot assign effect size to an
individual line.

## Smallest change tested

Only the frozen candidate's `src/fyralis/providers/codex_cli.py` changed.
The revision consistently describes the identity task as preserving enduring
subjects of **all material State and Goal facts**, including a counterparty's
own plans. It tells the model to inspect each speaker in mixed-party material,
allow several intents per source, and distinguish a tentative continuing plan
from a mere suggestion. It removes the conflicting “do not spend identity
calls” line in the material-first path. No schema, validator, tool, migration,
provider setting or production wiring changed.

The first failed-candidate and revised first requests have byte-identical
61,145-character reconciliation payloads (SHA-256
`abddfdd5a16ee51c626b22c458fceecd4414ea7c3166aa76595d30e734cdba7e`),
the same response schema and the same 1,200-second timeout. The revised
rendered request was inspected: all three conflicting phrases above were
absent and the new instructions present. Both use the frozen
`3f42f9d5c1cf3bba0ccc0b60049cc0101910a4bc9c27f450103648b21a25024a`
preflight, `gpt-6-sol`/medium, first 19 then next 22 Evidence and the same
zero-batch source checkpoint on independent database clones. The repeat first
batch used another independent zero-batch clone and received a byte-identical
rendered first prompt (SHA-256
`a3fbc768a9e531d98c72ab6023a0c391bd0cfb5ea5160bf536a3a4d6595a2598`).

## Live results

| Readback | Native v6 prior control | Failed material-first candidate | Revised material-first first pair | Revised first-batch repeat |
| --- | ---: | ---: | ---: | ---: |
| Batches / routes | 2 / 41 | 2 / 41 | 2 / 41 | 1 / 19 |
| Turnkey and Morpho Midnight created | Both | Neither | Both | Both |
| State effects in these receipts | 25 | 18 | 20 (8 + 12) | 9 |
| Goal versions | 1 | 0 | 2 | 2 |
| Physical CLI calls | 2 | 2 | 2 | 1 |
| CLI process seconds | 447.6 | 413.1 | 342.6 (180.1 + 162.5) | 227.1 |
| Reported input tokens | 1,680,428 | 1,508,611 | 1,167,690 | 854,127 |

In both revised first batches, the initial agenda separately named Turnkey,
recorded the prospective Morpho Midnight deployment and selected **two Goal
candidates**. The accepted identity result created Turnkey as an organization
and Morpho Midnight as an enduring Object; neither existed at the checkpoint.
The persisted Goals are owned by Turnkey: an **inferred** recipe/cookbook
pursuit with tentative scope, and a **declared** native Earn plan starting with
AAVE and Morpho on selected EVM chains. Both retain that later Alpen inclusion
was only possible and not promised. The second-batch run kept those identities,
published all 41 routes, and added attributed State across the retrospective,
EVM notes, external credit-market article, tooling and Jira material.

The second batch proposed an Alpen distribution Goal but withdrew it after the
admission path could not ground the Goal owner from the cited Evidence; the
same pursuit was retained as attributed Alpen State. This is an observed
Goal-grounding boundary, not proof that the pursuit is unimportant.

The repeated first batch made different State selections. It did not retain
S4's separate Turnkey developer-API description, though it kept other Turnkey
State and both Goals. The first revised pair did retain that API description.
Thus the prompt change recovered the **central two identities and two Goals in
both tested trials**, but it did not make source-level coverage complete.

## Repair cost and remaining judgment

Both revised first batches initially used `Alpen` for some agenda owner labels
while the coverage validator expected the catalog's `Alpen Labs`. That led to
State-stage feedback and material-label repair. The repeat took 227.1 CLI
seconds and 854,127 reported input tokens, versus 180.1 seconds and 539,251
tokens in the first revision. This is a concrete prompt/validator boundary to
clean up before a speed claim. The 342.6-second two-batch CLI sum is a narrow
measurement, not full application wall time or a latency guarantee.

The most economical next step is to keep this prompt version isolated, fix the
owner-label contract only after choosing whether canonical labels or resolved
aliases are authoritative, and test one **unseen mixed-party source plus a
later correction/retrieval case**. Include the repeated S4 omission in the
rubric. If the model still skips independently important material, an
independent source review may be justified; this experiment does not justify
building that machinery or promoting the old optional ledger now.

Proof boundary: this was a live-model, two-batch isolated screen plus one
first-batch repeat. It did not prove broad extraction reliability, downstream
retrieval or correction, full-source assimilation, or production operation.
