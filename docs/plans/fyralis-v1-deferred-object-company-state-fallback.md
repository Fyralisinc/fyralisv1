# Retain State while Object identity is deferred — 2026-09-24

The first identity pass may omit a continuing Object to stay fast. That must not
discard a distinct, useful, source-supported State answer. The current State
engine already accepts an issued organization as the company fallback and keeps
the original Evidence on each entry. This change makes that path the explicit
choice when no specific owner is established; it does not invent or bind an
Object, or turn the company into the subject of the claim.

Lifecycle: add a required company owner ID to new `run_company_sources.py`
preflights and validate that it is an organization in the imported tenant.
Modify sparse identity and full/compact State instructions, version both State
prompts, and add a no-binding persistence test. Supersede the old instruction
that could leave useful unresolved State as no-change simply because its
Object was deferred. Preserve canonical Evidence, identity bindings, State
admission, citation and replay, schemas, migrations, historical preflights,
paused databases, failed receipts, and non-company runtime configuration.
There is no temporary dual-write or feature flag; the preflight owner ID is
frozen with the run. No background cleanup or automatic identity reassessment
is introduced.

The runtime cannot mechanically discover every material fact that the model
omits. Provider-free proof covers the available fallback and provenance, not
live-model completeness. Before an Alpen continuation, register or select an
Alpen organization Object, freeze a fresh preflight with that ID, and run an
isolated semantic gate checking that deferred-project facts land in company
State with the correct uncertainty. Do not alter the paused v114 preflight or
assume its earlier omissions have been repaired.

Later cleanup is a distinct source-grounded reassessment: when a specific
owner is established, close the resolved company uncertainty, write the
substantive answer on the justified Object, and retain historical Evidence and
State versions. It needs its own replay and quality gate; it is not part of
this first retention change.
