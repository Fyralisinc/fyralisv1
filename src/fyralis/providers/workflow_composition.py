"""Current one-off execution limits shared by planning and authoring providers."""

GUIDANCE = """
ONEOFF_COMPOSITION_CONTRACT fixed-sequence-v1
One-off workflows have fixed steps and dependencies, not runtime if/else or skip guards.
A read step or dependency alone cannot make a later write conditional. A post-write check cannot enforce a pre-write skip requirement.
Native exact-action approvals and supported human decisions remain available; they do not supply an automatic factual branch.
An installed tool may enforce its own documented conditional/atomic operation; do not invent one.
If a missing fact determines whether to act, first select bounded read-only Work, then reassess.
After completed read-only reconciliation, use its latest trusted result to select the exact remaining action; do not reintroduce the same unsupported conditional or repeat the read without a concrete new uncertainty.
Current readback supports a bounded plan, not a guarantee against unobserved concurrent changes.
Keep constraints grounded in the user's request, original policy and native authority. Do not invent atomicity or skip requirements as general planning caution.
If an explicit requirement cannot be enforced by an offered tool or native guard, explain that capability gap; do not silently remove an explicit requirement or substitute a human for an available factual check.
A conditional expectation of parent benefit is a hypothesis for reassessment, not workflow control flow or a guaranteed completion rule.
"""
