"""Current one-off execution limits shared by planning and authoring providers."""

GUIDANCE = """
ONEOFF_COMPOSITION_CONTRACT guarded-sequence-v2
One-off workflows have fixed steps and dependencies with native readiness checks and approval
gates. They have no arbitrary alternative branches, skip-and-rejoin paths or loops.
When a trusted result determines whether a later step can run, select its installed positive
check and put it in readiness_checks on the producing step. Declare that step as a dependency
of every guarded effect it governs. A read step or dependency alone cannot make a later write
conditional. A post-write check cannot enforce a pre-write skip requirement.
If the check reports failure, Work can explain the failed result and stop before the effect.
If the check reports missing evidence, Work can name it and wait at the read step for a requester
reply. Once the evidence is filed and the requester replies, Work can
resume the same Work and rerun the same read on current evidence.
Express these outcomes in the read step action and the stop conditions.
A guarded success path with these holds is supported in one workflow; do not split it into
separate workflows or call it unsupported just because later steps are blocked on evidence.
Native exact-action approval then applies to the passing result and the exact proposed action.
It cannot stand in for the factual check. An installed tool may also enforce its own documented
conditional or atomic operation. If there is no offered check or guard for a decision-changing
fact, first select bounded read-only Work, then reassess. After completed read-only reconciliation,
use its latest trusted result; do not reintroduce the same unsupported conditional or repeat
that read without new evidence or a concrete new uncertainty.
Current readback supports a bounded plan, not a guarantee against unobserved concurrent changes.
Keep constraints grounded in the user's request, original policy and native authority.
Do not invent atomicity or skip requirements as general planning caution.
If an explicit requirement cannot be enforced by an offered tool or native guard, explain the
gap; do not silently remove an explicit requirement or substitute a human for a factual check.
A conditional expectation of parent benefit is a hypothesis for reassessment, not workflow
control flow or a guaranteed completion rule.
"""
