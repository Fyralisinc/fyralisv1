# Semantic reconciliation benchmark v6

This frozen benchmark preserves all eighteen v5 scenarios and changes no model-facing behavior.
V6 versions one scorer correction exposed by the immutable v5 live repair gate: noun `release` and
verb `released` carry the same completion meaning.

The model-facing contract is:

- every issued current belief appears exactly once as `current`, `unaffected` or `remove`;
- `current` plus a null answer means unchanged, while a non-null answer means changed;
- `unaffected` uses an exact empty/null shape and creates no typed State effect;
- a new belief uses `current`, a new stable question and a non-null answer;
- trusted parsing rejects missing, duplicate and wrong-owner decisions before deterministic
  compilation;
- lifecycle remains absent from the model contract.

The currentness-before-admission contract remains unchanged: decide whether every issued stable
question remains useful before deciding whether Evidence can establish new governing State.

The preserved paired cases prove both sides of the boundary:

- a completed release closes its pre-release assessment without adding release status;
- a forecast does not close that assessment;
- a completed prerequisite closes its dependency while a separate commitment remains;
- a cleared blocker does not erase a broader execution status; and
- a missed deadline revises an unfulfilled commitment instead of closing it.

V5's immutable repair receipt recorded correct SR14 behavior 3/3 but raw semantic failure because
the scorer reduced `released` to `releas` while leaving `release` unchanged. V6 canonicalizes only
those two scorer tokens. V1 through v5, all raw live receipts and every adjudication remain
immutable.
