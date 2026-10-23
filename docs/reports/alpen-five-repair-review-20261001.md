# Alpen continuation: review after five repair stops

V52 completed batch 137 in one model call, zero repairs and exact 18/18 route
publication. It then stopped at batch 138 after one model call, zero repairs
and 0/19 publication. Its first Goal lookup batched six independent scopes.
The next submitted nine already-issued Goal histories, and the native eight
item cap rejected the entire call. V52, its database and all earlier receipts
are preserved.

The five repair stops since V48 are:

| Stop | Mechanism | Outcome |
| --- | --- | --- |
| V48 batch 132 | Duplicate Goal versions charged repeatedly against the text cap | Distinct-version charging and narrower model-facing scopes |
| V49 batch 137 | A third Search after a reported zero remaining rounds aborted the provider | Terminal no-context guidance inside the first call |
| V50 batch 137 | A Goal receipt tied to a rollback-only preview Object survived identity-plan replacement | Remove obsolete speculative reads |
| V51 batch 137 | Removing a middle receipt left later ordinals invalid | Keep only the valid receipt prefix |
| V52 batch 138 | Nine issued independent Goal histories crossed an arbitrary eight-query cap | Retire the native per-call item cap |

Incidents 3 and 4 are a patch-on-patch sequence: the first fix considered
Object existence but missed the contiguous receipt invariant. The revised
prefix test covers both. Incidents 1 and 5 are Goal budget/cardinality policy
friction, but arise at different guards. Incident 2 is Search terminal control
flow. These do not establish one shared data defect. The simplifying rule is
to keep limits tied to actual text, pages, authority and tool calls; do not
make independent read count alone force a new model call. We therefore remove
the native Goal per-call count in schema, wire and host instead of raising it
to another arbitrary number. This is a protocol correction, not a semantic
quality judgment.

Provider-free proof: 166 focused tests pass across wire parsing, provider
binding, real MCP tool responses, shared Goal preparation and recovery, plus
the existing over-text and invalid-scope regressions. Typing of the three
changed source modules, changed-file lint/format, architecture and contract
checks pass. The nine-query regression failed at both wire and host before
the change. No answer content was reviewed for semantic quality in this audit.

Live closeout: frozen runtime `099dea03` on isolated V53 completed batch 138
in one physical model call, zero repairs and exact 19/19 route publication;
batch 139 then began. The call took 639.037 seconds runner wall, including
622.444 seconds provider wall. It used four independent Goal queries, so this
live result verifies mechanical completion on the new runtime but does not
directly exercise the nine-query branch. That branch was proven by the
provider-free wire, provider, MCP and host tests. The five failed bundles and
databases remain unchanged. No answer content was reviewed for semantic quality.
