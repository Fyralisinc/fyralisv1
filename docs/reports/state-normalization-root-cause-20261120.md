# Why Alpen still loses facts after normalization — 2026-11-20

The demonstrated system defect is an incomplete knowledge-to-answer contract. Normalization
reorganizes maintained knowledge; ordinary Ask still independently decides what matters and can
rewrite away qualifications. The current compiler validates references and preserves authored
qualifications, but cannot require qualifications that the author never wrote. v37 explicitly
reopens the State-rewriting path that v36 blocked. Returning to v36 alone would protect selected
answers while leaving omission of an entire relevant answer unresolved.

This is a read-only investigation of the current branch and saved live evidence. No runtime,
prompt, schema, allowance, database, paused run or historical receipt changes; zero model calls.

## Exact causal trace

1. State normalization takes effect: five broad Alpen containers close, nine replacement answers
   publish, immutable predecessors remain. The reconstructed current reader receives all 14
   active answers, including every replacement. This excludes missing delivery for this contact.
2. The exact Ask input is still a mixed knowledge/source packet: 16,482 serialized characters
   of State plus 39,266 characters of ten raw originals, including long meeting histories.
   Ordinary `_build_question` starts from the shared payload and retains these originals; its
   positive projection is for explicit-original mode. Normalized State does not replace raw
   history in the ordinary read interface. These figures measure JSON characters, not tokens.
3. The two omissions differ. The 41-word pinning answer (`frozen-13-v1`) is delivered but not
   selected. The recovery answer (`frozen-6-v1`) is delivered **and cited**, but its bulk-reset
   prerequisite and about-six-task alternative are absent from the authored prose. Adding more
   citations or retrieving that same answer again cannot remedy either observed draft.
4. v37 permits a generated `claim/conditions/uncertainty` finding with State in `basis`.
   `conditions=[]` is valid even when that State contains a material condition. The compiler
   concatenates only the authored fields and expands supporting citations. It does not inherit
   the selected State's complete meaning. `_answer_support_repairs` only asks for missing
   citations for declared State IDs; it neither checks omitted State nor compares prose meaning.
5. The five raw authored paragraphs exactly equal the final emitted paragraphs. Save and cold
   reading preserve them. The loss precedes compilation, publication and durable delivery.

[Exact source pins, packet measurements and delivered witnesses](artifacts/state-normalization-root-cause-20261120/findings.json).

The source-heavy input is a plausible contributor to relevance/attention competition, not a
proved exclusive cognitive explanation. The model cites State, so the evidence does not show
it consciously preferred raw originals. A matched State-first input ablation has not run.
Likewise, prompt length alone does not prove context overload. The proved defect is what the
contracts permit, together with the exact live first-draft omissions they admitted.

## What the earlier fixes actually covered

- Reconciliation/normalization repaired active knowledge membership and grouping. They did not
  make every answer a short publishable position: current entries still range from 38 to 248
  words, and several retain substantial historical narration.
- v36's `state_answer` selector preserved every word of **selected** knowledge. It did not
  require selection of every materially relevant answer. Long selected answers produced verbose
  output; shortening them remained an upstream knowledge-authoring task.
- To regain concision, v37 restored generated State-backed prose. That removed v36's
  selected-meaning protection. Required qualification arrays protect authored qualifications;
  empty arrays and omitted relevant answers remain legal. We changed presentation by reopening
  a previously demonstrated fidelity gap.
- Focused tests proved typed correction, preservation of explicitly scripted qualifications,
  source authority, save and replay. Their fixtures supplied the desired semantic choices.
  They did not prove autonomous selection from this mixed 14-answer/ten-original packet.

The recurring mistake was treating better representation, valid citations or correctly preserved
chosen text as proof of complete answer meaning. Each helps a different boundary; none alone
establishes the user's actual outcome.

## Rerunnable component counterexamples

Run from the worktree with `PYTHONPATH=src:. .venv/bin/python
docs/reports/artifacts/state-normalization-root-cause-20261120/investigate.py`.

The zero-model, zero-database diagnostic verifies the saved draft/final equality, then uses the
actual current decoder/compiler and citation-repair helper:

- v37 accepts a recovery claim with empty conditions despite a supplied qualified recovery
  answer; full citation closure requests no repair.
- Frozen v36 rejects that same generated rewrite, and a corrected complete selector preserves
  the full recovery answer.
- That valid complete selection can omit a second supplied pinning answer without a repair.

These are component probes, not a new native publication trial or semantic model qualification.
The preceding bounded live trial supplies the actual product/save/cold evidence. Old closed
ledgers are retained; no unused ceiling is treated as further spending authority.

## Smallest coherent fix to test

Use the existing State-answer selection/compiler as the factual boundary, with compact complete
knowledge and explicit question coverage. Keep the same Ask contact; add no reviewer or new store.

1. **Maintain publishable answers.** Reuse existing revise/add/close to make an answer a concise
   supported position with its consequential conditions, alternatives and uncertainty. Separate
   independently useful runbook/history questions; keep original support and immutable versions.
   Do not add a second mutable summary of the same State or an entry for every clause.
2. **Make ordinary Ask read knowledge first.** Supply relevant complete State and source leads;
   acquire raw originals for an exact-source request, a missing fact or uncovered fresh update.
   Preserve the existing explicit-original and no-State paths. Align the typed prepared turn,
   source visibility, output-schema references and native Search; merely hiding raw JSON while
   still declaring it visible would create a new false authority boundary.
3. **Select and account, then compile.** In that same model response, explicitly account for
   supplied candidate questions as included, covered by another included answer, or irrelevant
   to the user's requested parts. Emit existing `state_answer` references for learned factual
   content. Trusted code publishes the complete compact qualified answers. Validate reference
   coverage/links mechanically, with bounded actionable correction. This does not mean putting
   every retrieved answer in the user's prose, and a reason field is not proof of relevance.

This closes the demonstrated selected-condition rewrite escape while making skipped questions
explicit. Choosing relevance still requires model judgment and live semantic qualification;
no deterministic coverage checklist can certify all important meaning. Avoid building a new
semantic graph, mandatory review stage or business-specific keywords to disguise that limit.
The cheapest first isolated experiment is the unchanged v37 reader with a coherent State-first
packet; it can establish whether the mixed source packet warrants changing this read path before
implementing a larger answer-wire revision. Keep these experimental effects separate.

A faithful short recovery finding can say: “Recovery was reported complete. Bulk reset required
the concurrency fix; small batches were the alternative.” A short decision finding can say:
“Tag-pinned dependencies were reported; the broader release policy remained unsettled.” Both
retain useful meaning without copying a chronology or every command.

## Acceptance and scope boundary

Keep the requirement concise **and** complete. Reproduce both failure families; exercise actual
HTTP Ask, authorized State/original reads, reference feedback/correction, compilation, save and
cold reading. Preserve explicit-source, fresh-unassimilated-Evidence, no-State, quoted-source,
frozen-wire and permission boundaries. Any changed producer/consumer needs a source-bound gate.
Then use a fresh authorized bounded fixed-model comparison on saved Alpen and genuinely new
cases. Hold question, State, raw originals and limits fixed when isolating an input change.

Also correct the interpretation of the old rubric: a broad release overview needs the recovery
dependency and alternative, not every dry-run command or task-key detail. Do not turn every
retrieved fact into a mandatory output field. This does not erase the saved failure: the narrow
pinning decision and bulk-reset dependency/alternative were omitted even under that proportionate
standard. Preserve both old failed assessments rather than relabeling them as passes.

The proposed remedy is **not implemented or live-qualified by this investigation**. There is no
proved single cognitive cause or guarantee that another prompt will fix selection. Current v37
remains unqualified; the exact native contract gap and actual omission location are established.
