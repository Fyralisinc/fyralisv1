# Native output contract: measured compression and consumer audit

2026-09-27. User proposes optimizing the final response contract after the
simplified draft took446.55seconds, including251.07seconds for its final message.
No runtime edit, new model call or full-run continuation in this audit.

## Finding

The response is already minified JSON:38863characters before and after ordinary
minification. Whitespace removal is not an optimization left to implement.
It contains25Stateeffects/two unaffected reviews, eight Goals,19identity proposals
and two Investigation openings. The contract makes the model repeatedly emit
null fields, empty arrays, false defaults and complete shapes for inapplicable
operation fields. Useful source/answer text remains a substantial part of output.

The measured smallest safe optimization is action-specific shapes expanded by
the host into existing contracts. Leave semantic choices explicit. Retain complete
answers with uncertainty/conditions and do not shorten retrieval-relevant meaning
to satisfy arbitrary word caps. Changing the model-facing presentation does not
require changing canonical storage or adding another reasoning stage.

## Executed offline size proof

Diagnostic:`artifacts/output-contract-probe-20260927/probe.py`.
Receipts:`size-proof.json`, three compact examples,`explanation-size-probe.json`.

| Captured response | Original chars | Defaults elided | Reduction | Also removing State admission explanation fields |
|---|---:|---:|---:|---:|
| Simplified retry | 38863 | 34516 | 11.19% | 30281 /22.08% |
| Earlier hybrid | 29785 | 26215 | 11.99% | 22781 /23.52% |
| Earlier control | 27241 | 24169 | 11.28% | 19914 /26.90% |

The first compression restores every original JSON value exactly, including all
answers, questions, supporting references, flags, reasons, anchors, local IDs and
uncertainty. It is a serializer feasibility probe, not an active CLI schema or
proof for all action variants. Initial text-inventory comparison incorrectly
depended on dictionary key order; JSON equality already passed. The probe now
compares sorted inventories and all three cases pass. No paid/model failure.

The second column of candidate reductions deliberately drops State explanation
metadata; it does not roundtrip the original full audit JSON. No canonical effect
parity or semantic quality claim is made for that change yet. These are character
counts, not measured generated-token or latency reductions.

## Which fields carry choices?

| Category | Keep explicit | Remove or expand mechanically |
|---|---|---|
| New State | owner, stable question, complete answer, Evidence | null predecessor, fixed current decision, false inheritance |
| Existing State | entry ID, changed answer/support, support inheritance, closure disposition where needed | unchanged stable question derives from issued entry; short required keep acknowledgment |
| Goals | add/revise/close/reopen choice, owner or existing Goal, desired outcome where changed, standing, grounding, Evidence, closure reason where applicable | null Goal on add, null owner on existing, null closure reason on non-close, operation-fixed inheritance |
| Identity | action, mention anchor, selected candidates or new name/kind/local ID, extra support when needed, genuine ambiguity | action-inapplicable null creation fields, empty targets/support where fixed, terminal finish flag |
| Investigations | question, materiality, resolution need, focus, evidence and reuse/novelty choices when applicable | inapplicable nullable/empty shape fields |

Do not silently default semantic support inheritance for a revision or omit
required State reviews. Do not assume missing identity means unresolved binding
has been established. A dictionary of shortened issued-handle aliases or positional
array rows is not needed for this first core and would add a separate namespace.

## Explanation consumers and change boundary

Latest response includes2942characters of State`consequence`text,1008characters
of Goal`reason`text and2024characters of identity`reason`text, excluding their
JSON field names/quotes. Generic boilerplate is a target, but the three fields
do not share the same authority/audit path.

- `codex_cli._belief_reconciliation_output_schema` requires eight fields on every
  belief. `_belief_reconciliation_from_payload` explicitly requires non-null
  admission path/consequence for new or changed answers.
- `ReconciledBelief` requires that classification and consequence be present
  together. `compile_reconciliation` never reads either attribute. Canonical
  additions/revisions use question/statement/support/inheritance; no State
  admission explanation is carried into those calls. An AST scan corroborates
  zero reads of either attribute in that compiler. Source-meaning selection is
  still a model task; explanation removal must retain its generation guidance.
- `question_review` independently exposes/constructs these fields. Removing
  them only from the final schema would leave a competing producer and parser.
- Goal reasons are validated by `goal_wire`, flow through `GoalUpdateCall` into
  `GoalOperation`, and participate in captured operation/audit records. Identity
  reasons flow through typed identity proposals, anchoring/admission and receipts.
  They must not be replaced with invented host prose as a shortcut.
- `joint_identity_schema.strict` makes all identity properties required after
  dropping Pydantic defaults. Goal wire already has action variants but each
  includes many operation-inapplicable nulls. A prompt asking for omitted fields
  while keeping these schemas would cause rejection. Compact branches must be
  valid at the actual model boundary and expanded before ordinary validation.

Affected future consumer inventory: native structured rendering, prompt field
contract, final/joint parsing, MCP staging and amendments, localized repair and
recovery, question review, schema snapshots/tests, diagnostic/evaluation scripts
and frozen historical readers. The first candidate changes current native output
only; ordinary/Learning contracts require explicit retained boundaries rather than
unintended removal. No production path has changed in this audit.

## Recommended sequence and proof limits

1. Qualify operation-specific compact shapes and deterministic host expansion
   against old parsing/authority and canonical effects, including negative cases.
2. Remove the discarded State admission explanation pair coherently from the
   current native producer/parser/question-review boundary. Preserve history.
3. Test live source quality, company Goal retrieval and final-generation time
   with semantic policy/data/model unchanged. Keep actual usage/repair accounting.

This offers a measured22%character-reduction candidate on the latest output
without deleting facts, Goals or identity decisions, but only11%is currently
proved lossless as complete JSON. It does not promise a matching percentage of
time savings or solve all token cost, iteration or semantic coverage issues.

## Lifecycle

Added diagnostic artifacts/report/plan. Current/journey record updates reflect
the audit and limited proof. Runtime/schema/migration/provider/validator changes:
none. Superseded/retired/deleted: none now. All historical receipts and frozen
runtimes remain evidence; full run/heartbeat stay paused atnine/164. No new
subsystem deferral or adopted architectural decision, so existing TODO/decisions
need no new unrelated entries. Implementation cleanup gates are in the plan.
