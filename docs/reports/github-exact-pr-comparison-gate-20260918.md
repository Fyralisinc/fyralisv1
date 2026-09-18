# GitHub exact-PR comparison gate — 2026-09-18

## Result

GH-K20 adds the provider-free preparation and verification gate for a later paired exact-PR Think
comparison. It does not run either arm.

The plan is derived from a strict GitHub V3 Think preflight and exact
`github-pull-code-overlay-v1` artifact. It freezes tenant, corpus, preflight digest, Repository,
pull number, exact head commit/generation, model/reasoning and equal one-batch call budgets.

The verifier requires:

- control and candidate receipts for the same frozen plan and processed batch;
- one clean completed batch in each arm with no retry or failure;
- an empty control code journal;
- one or two candidate V4 calls bound to candidate semantic-run IDs;
- only the planned unmerged pull number in candidate needs; and
- only the planned Repository/head commit/head generation in returned excerpts.

Inputs are SHA-256 verified and outputs are immutable on replay. Unknown fields, malformed JSON,
duplicate journal members, changed artifacts, duplicate code-call identity and budget excess fail
closed.

## Claim boundary

The eligibility receipt reports physical calls and State-effect counts for later analysis but fixes
`quality_uplift_claimed=false` and `authorizes_model_calls=false`. More State entries are not assumed
to be better. A later semantic adjudication must compare correctness, attribution, uncertainty,
coverage and unsupported claims using the actual persisted outputs.

No GitHub request, model call, Think execution, State write, database schema, dependency or
production activation occurred. The next local prerequisite is an operator command that composes
sealed PR custody into an exact overlay graph and active registration. The actual pair additionally
requires explicit Repository/PR read authority and model-egress/call-ceiling approval.
