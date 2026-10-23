# Rook Goal context optimization — 2026-09-19

## Result

The repeated live Rook Goal → Gap → Next test passed with **141,639 reported input tokens**, down
from 257,584 on the same four-call scenario. That saves 115,945 input tokens, a 45.01% reduction.
Prompt bytes fell from 594,995 to 295,525, a 50.33% reduction. Both runs reported zero cached input,
so the improvement comes from sending less material rather than assuming provider caching.

The root cause was question-State over-selection. Every original Goal call carried 37 Objects and
106 State entries even though the declared Goal explicitly grounded Rook Systems, Harbor and
Juniper Fleet and retained an Evidence Search round. The runtime now bounds only Goal Gap/Next
question context to 12 Objects, 32 entries and 16,000 semantic characters. Ordinary questions keep
their existing wider State selection. The optimized live packets carried 12 Objects and 21 entries
for Gap, then 12 Objects and 19 entries for Next. Search remained mandatory and disclosed truncated
coverage.

## Quality comparison

The optimized Gap retained or improved the important semantics. It distinguished declared intent
from completion; preserved the accepted single-region, fixed-scheduling pilot and visible JF-9
exception; refused to infer end-to-end deletion timing from quarantine or the 24-hour cache TTL;
and left policy verification, delivery and customer acknowledgment unknown after truncated Search.

The optimized Next returned an Action through the recorded HBR-65 route: Zoe Hart verifies the
governing retained-copy and backup policy, then Grace Liu sends the verified answer to Juniper. This
is more direct than the first run's new child Goal because an assigned work route already exists.
Manual review retained one minor wording issue: its rationale calls the work “in-progress,” while
HBR-65 is formally `To Do`; separate August Evidence says Zoe was checking the policy. The route,
owners, constraints and uncertainty remain grounded, so the result passes with that imprecision
recorded rather than hidden.

Every factual segment was cited. The four provider calls all succeeded and exact Goal/Next replay
again used zero calls. Objects remained 52 and State history remained 314 versions; the isolated
database ended with one declaration Evidence, Goal, Gap assessment and Next run beyond its source
clone. Aggregate provider-process time changed from 85.15 to 80.67 seconds, so this establishes a
token/payload improvement, not a material latency claim.

## Verification

- Focused Goal Gap/Next and question-coverage tests passed after the runtime change.
- Added assertions that both Goal Gap and Goal Next pass the bounded State limits while normal
  question coverage retains its existing behavior.
- Ruff, formatting, Python compilation and diff checks pass for the affected files.
- Targeted mypy passes for the changed runtime.
- The live rerun used an isolated fresh clone, `fyralis_rook_goal_small_opt_20260919`, of
  `fyralis_rook238_d6f74275d6`; both databases are preserved.
- Exact requests, responses, schemas, runtime source, patch, telemetry and semantic review are in
  `artifacts/rook-goal-small-live-20260919-02/`.

One final focused-test invocation initially failed only because the new assertion assumed every
Goal fixture supplies non-empty explicit State seed Objects. That fixture legitimately resolved no
seed names at bootstrap while still applying the Goal bounds and recovering its fact through
Search. The assertion now checks the issued seed field and the three limits without inventing a
non-empty requirement; the two focused tests then passed. No runtime or live receipt changed.

Repository-wide architecture/contracts checks were attempted but are presently red for unrelated
concurrent Goal-informed Learning edits: new `learning_goals.py`/`learning_handles.py` internal
imports violate the architecture checker and their public-contract changes have not updated the
snapshot. Those files were not changed or repaired by this work. The Goal optimization introduces
no import or public-contract change; its targeted tests, mypy, Ruff, formatting and diff checks pass.

## Lifecycle

Modified the shared semantic runtime only at Goal-scoped question State selection and added focused
regressions. Added the optimized receipt bundle and this report. No schema, migration, Goal/Gap/Next
contract, provider prompt, response parser, product route, configuration default or compatibility
path changed. No existing runtime path was superseded or retired. Ordinary QA, source ingestion,
identity, State publication, Learning and historical receipts are deliberately preserved.

Further reduction would require shrinking the Goal Next response schema or changing stateless
provider transport. Neither is justified by this single run because the bounded-context change
already removed the observed unrelated State while preserving semantic quality. Provider caching
still reports zero and is not counted as an optimization.
