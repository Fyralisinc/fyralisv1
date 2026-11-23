# Why current Alpen answers still lose recovery and pinning — 2026-11-20

The current demonstrated failure is **loss of independently answered questions inside a merged
finding**. Both target State entries are supplied **and cited** in all four latest Alpen outputs.
Ask turns several narrow answers into a paragraph about the release's general status; the direct
answers disappear while broader uncertainty survives. This corrects the earlier explanation that
pinning was simply not selected. That was true of an earlier draft, not these current drafts.

This investigation reads current code and saved outputs on `codex/multimodal-ingestion-20261111`.
No production source, company State, schema, allowance or pause changes; zero model/DB calls.

## Trace the actual loss

The input contains 14 active answers. The 41-word pinning answer says Jose reported using tags
on both main and releases/0.3.0, while distinguishing that report from adopted general policy.
The 156-word recovery answer gives bulk reset after PR #2273, the about-six-task alternative,
the warning against bulk reset without the fix, reported completion and the unknown actual route.
Originals independently establish those distinctions. They are not missing from Assimilation.

In the first current-product output:

- The release-process finding cites `frozen-9-v1`, `frozen-12-v1` and `frozen-13-v1`. It describes
  backports, proposed versioned branches and open general policy, but drops the reported use of
  tags on main and the release branch. The pinning answer is cited without its direct answer.
- The September finding cites `frozen-6-v1`, `frozen-8-v1`, `frozen-10-v1` and `frozen-11-v1`.
  It retains completion, an unknown reset route, unrelated changes on the release branch and
  unconfirmed merge/rollout. The recovery answer is cited without explaining either known option.

The production-order repeat and both sorted-order controls also cite both target entries. The
production repeat retains broad recovery methods but loses pinning; the sorted outputs retain
pinning but omit the actual recovery choices. All four raw drafts exactly match emitted text.
Earlier current-product proof establishes canonical save and fresh-process reading of those texts.

Thus the concrete semantic operations are:

- Known conditional choices plus unknown execution become a completion/unknown-route summary.
- A narrower reported practice plus an open general policy become a general-policy summary.

Those are different propositions. Uncertainty about the latter does not erase knowledge of the
former. The present answer contract accepts either summary because its references are valid.

## Why the previous repairs do not close this

Reconciliation and normalization repair which knowledge is maintained and delivered. These
entries already contain the needed knowledge. State-only input did not close the live failure.
The finding compiler preserves **authored** conditions and uncertainty; it never inherits every
meaning from a cited State entry. Its support repair checks citation closure. Correctly citing
three or four entries does not establish that their independently useful answers survived.

The latest prompt says what meaning to preserve, but leaves the unit of composition broad:
"Claim states the supported answer" and use a complete selector when it "already fits the
question." It does not clearly say to preserve answers to relevant **parts** of a broad question
as independent findings. The actual writer organizes by broad episode/topic, filling a claim
with multiple conclusions and qualifications from several different questions. Another generic
reminder about options leaves that composition pattern available. This is an actionable prompt
gap, not proof of a single hidden cognitive cause.

The sorted-schema replay discrepancy is real, but both sorted actual-Ask trials still fail.
Production-order output also varies. Neither order nor one promising wording diagnostic is an
established repair. A hard output cutoff did not remove these facts: all outputs are complete
valid responses; several exceed the frozen acceptance word bounds while the same facts remain absent.

Merging is not inherently invalid: the earlier successful diagnostic retained recovery options
inside a finding that also covered release progress, and transfer findings have worked too.
The evidence does not prove that grouping alone forces omission, nor that splitting guarantees
completeness. The confirmed failure is the loss of independent meaning during that composition;
narrower findings are the smallest targeted workflow change to test, not a discovered model law.

The native regression fixtures scripted one qualified recovery answer. They demonstrate
correction, preservation and storage, but never ask the model to preserve multiple distinct
answers with related subjects and differently scoped unknowns. They therefore did not prove
the current semantic requirement.

## Smallest correction to test

Change the existing Ask composition instructions, retaining the same call, fields, selector,
renderer and compiler:

> Compose each finding around one independently useful answer to a relevant part of the user's
> question. Preserve its direct conclusion and consequential conditions or alternatives; scope
> uncertainty to the proposition it actually limits. Combine entries when they answer the same
> point, rather than merely sharing a project or release. A complete State answer can fit one
> relevant part of the question; it need not answer the whole question to use `state_answer`.

This replaces the ambiguous composition/selection wording; it is not another global completeness
checklist. It does not require one finding per input entry, one reference per finding, inclusion
of irrelevant State, a company-specific example or a new planning/review response. A finding can
still use several references supporting the same point. Concise rewrites remain permitted.

For illustration, two short independent findings can say that bulk reset required the fix, small
batches were an alternative and the route used is unknown; and that Jose reported tag pinning
while broader policy was unresolved. Neither needs to retell the full incident/release history.

The existing decoder/compiler accepts and preserves these separate qualified findings. It also
accepts a lossy merged finding citing both answers without requesting citation correction. The
read-only component probe makes that distinction executable. This proves existing machinery can
carry the intended result; it **does not prove** the proposed prompt will reliably produce it.
Before promotion, extend the existing native fixture with two related questions and differently
scoped unknowns, then compare the prompt through actual Ask on unchanged Alpen and transfer
inputs. Preserve length/materiality criteria and require fresh bounded model authority.

## Evidence and limits

Run `PYTHONPATH=src:. .venv/bin/python
docs/reports/artifacts/ask-finding-scope-20261120/investigate.py` from this worktree. It verifies
both target citations, draft/final equality in all four saved real outputs, and the actual
component acceptance/compilation behavior. No models or databases are contacted.
[Exact input/output/source hashes and findings](artifacts/ask-finding-scope-20261120/findings.json).

Confirmed: the loss occurs within generated findings despite citation of the relevant answers;
current formatting/reference checks cannot detect it. Proposed: narrower answer composition
using the existing prompt/contract. Unproved: reliable semantic efficacy, a unique latent model
cause and production readiness. No runtime fix or new paid study is claimed by this audit.
