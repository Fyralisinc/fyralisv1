# Direct State/Goal output live screen — 2026-09-23 local

**Result: semantic gate failed.** The direct-output candidate finished a frozen
22-Evidence Alpen batch 18.6% faster than the source-review control, but missed
two explicitly ongoing UI projects and their State, plus source-supported
security-review State and a continuing Goal. Do not promote this candidate or
resume the paused Alpen v114 run from this screen. This is one matched pair,
not a latency distribution or monetary-cost result.

## Frozen comparison

Receipts, CLI events, review records, requests, runtime hashes, preflights and
the result summary are preserved in
`~/fyralis-company-trial-alpen/qualification-20260924-direct-decisions-gpt6/`.
Both isolated PostgreSQL databases were cloned from the same retained
`fyralis_alpen_native121_20260923_01` checkpoint: three completed batches,
62 published routes, and the same pending 22-route batch four. The model was
`gpt-6-sol` at medium reasoning through the app-bundled Codex CLI, with one
physical call, a 1,200-second provider timeout, authorized data egress and the
same preflight Evidence order and membership. Both runtime snapshots disabled
identity selector mode and used the legacy identity decision parser, holding
that earlier unqualified sparse-identity experiment out of this comparison.
Only the nine direct-output implementation files differ between runtime
snapshots; scripts and migrations are byte-identical. The control preflight
SHA-256 is `7ef939030ea0aeea1bec59641febbe04f09cf40660628024633df80d445d1105`;
the direct preflight changes only the prompt version to v123 and has SHA-256
`5a6ee512270aadcb9972d171db56e46e77918b7ec498039d8d318d79bf0971f7`.

| Measure | Source-review control | Direct output |
| --- | ---: | ---: |
| Command wall time | 349.45s | 284.60s |
| Initial rendered prompt | 138,797 characters | 138,817 characters |
| Reported input / cached / output tokens | 961,103 / 882,176 / 9,600 | 753,755 / 669,824 / 7,305 |
| State stages / rejected stages | 5 / 3 | 4 / 2 |
| Newly created Objects | 17 | 12 |
| New State entry versions | 18 | 16 |
| Receipt State effects | 15 | 9 |
| New Goal versions | 3 | 2 |
| Final target routes / batch | 22 published / complete | 22 published / complete |

Both receipts report one semantic success, zero abstentions, zero partials and
zero failed batches. The direct arm used 21.6% fewer reported input tokens and
23.9% fewer output tokens, but the initial prompt was effectively the same size.
The saving came from the *conversation trajectory* in this pair, not a smaller
initial envelope. Cached tokens are shown separately; the account-based CLI
receipt does not establish API-billed dollars.

## Source-grounded semantic failure

In `ev_b1a67676c61cebd238dcffa484cdc786`, Light says Wake Up Labs is
working on two ongoing projects: the Admin Multisig UI was near a release
candidate and the Bridge UI had recently started. The direct arm looked up
both names, then made neither binding and wrote no State for either project.
The control bound both and wrote separate, appropriately attributed State.
The direct arm's accepted identity result reported zero unresolved mentions,
which shows that current validation covers submitted proposals, not material
lookups silently omitted from the proposal.

In `ev_5cbc0ad8d778158bd6c90bfcb2a4af14`, Aaron says robot-assisted PR
review is underway, that he wants to continue and expand it, and that the team
plans automated audits of core and unaudited repositories. The control wrote
attributed State and a declared continuing Goal for this work. The direct arm
wrote neither. The arms also made other different Object and State choices;
the control is not a complete gold answer. These two omissions are sufficient
to fail the predeclared no-material-regression gate.

The earlier task's separate sparse-identity GPT-6 screen showed 274.23s versus
356.03s for its legacy control, but sparse identity likewise looked up and
omitted the two UI projects; a prompt-only revision still missed them. Its
speed result was not qualified. This direct-output pair repeats the warning
under **the same legacy identity runtime in both arms**. One stochastic pair
cannot prove the output format alone deterministically causes omission, but it
does prove the present candidate cannot be promoted on latency or route counts.

## Boundary and lifecycle

Keep the v114 production database, monitor and receipts paused and untouched.
Preserve both new clone databases and all frozen artifacts. Stop after this
failed semantic screen; no larger batch or production continuation is justified.
The direct schema/prompt remains an unqualified candidate in this working
checkout, not a production-approved replacement. Historical source-review
readers and receipts remain. No migration, new provider or data rewrite was
introduced by this qualification. A later attempt must address the observed
identity/State/Goal coverage loss without restoring mandatory per-source prose,
then rerun a frozen live quality and latency comparison. Provider-free checks
for the direct wire remain valid only as contract and persistence proof.
