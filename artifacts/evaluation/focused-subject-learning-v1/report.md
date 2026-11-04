# Focused subjects in Learning — September 9, 2026

Implemented in the existing Learning worktree on codex/evidence-first-learning. Active prompt v24
adds one optional focused subject question within the existing four-question discovery call.
No separate employee/customer/project loop, new model call or scheduling change was introduced.

## Behavior

At each existing worker checkpoint, discovery receives fresh visible State IDs separately from
carryover and a registry-backed list of people/projects/organizations linked to those fresh rows.
Project-owned State can therefore nominate a linked employee or customer. Names/kinds come from
the tenant registry; no new Object is discovered or created. Organization kind alone is explicitly
insufficient to classify a customer; the observed State must establish that relationship.

The model may choose at most one consequential focused subject question after required challenges
and justified inquiry resumptions. It must explain the new observation, a connection beyond status
or role lists, and what would confirm or weaken it. Remaining capacity stays available for general
company discovery. Decisions, handoffs, dependencies and recurring problems are questions to examine,
not additional Object types or subsystems. Mention count and visibility do not rank candidates.

This is semantic guidance, not a new mandatory quota or semantic rejector. A change in State does
not automatically require investigation. No-new-State work and replay remain call-free; carried-over
rows do not independently nominate subjects. If a new version merely repeats an old fact, deciding
that it is unimportant remains model judgment, not a mechanically proven property of this change.

## Implementation and consumer inventory

- scientific_learning.py: two additive optional LearningDiscoveryRequest fields,
  new_entry_version_ids and subject_candidates (reuses existing LearningOwnerCandidate shape).
  Trusted validation checks only fresh-ID membership and unique grounded subject identities.
- Frontier assembly queries the existing registry for person/project/organization identities
  linked to chosen_new visible State. No frequency ranking or global catalog scan.
- One shared discovery renderer, v24. v22 is preserved as a baseline artifact, v23 remains the
  rejected historical lens candidate. Seed/output/execution contract remains v18.
- CodexCliProvider and all current story/assay script consumers import the shared renderer.
  Worker and Learning persistence carry the additive input fields in existing JSON receipts.
  Complete search inventory is consumer-inventory.txt.
- Public API snapshot changes only LearningDiscoveryRequest orientation fields and its reused
  nested schema. Previously dirty snapshot changes remain intact; the isolated diff is saved.
- Existing Search, history loading, owner selection, grounding/admission, writer, replay and
  five-batch independent worker cadence are unchanged.

Old saved requests load with empty orientation fields, preserving their issued context; focused
selection is not invented retrospectively. There is no feature flag or alternate active renderer.

## Verification

72 focused regression cases passed:7 new subject/request/projection tests plus65 existing
Scientific Learning, failed-resumption, worker, coherent-loop and meaning-admission checks.
The database test verifies project-owned links expose a person and organization, unlinked Objects
and system Objects are excluded, replay and no-new-State add no calls, and old-only candidate links
do not become fresh candidates after subsequent State. The linked-person/organization rows are
controlled selector fixtures, not a new full assimilation qualification.

Scoped Ruff, mypy, contract snapshot verification and git diff --check pass. Saved physical prompts
match frozen live inputs. No extra runtime test suite was claimed.

Four live gpt-5.6-sol/medium discovery controls, no retries or timeouts:

| Control | Result |
| --- | --- |
| Person: Luis | One Luis-focused handback question plus2 general questions; one slot left unused. |
| Project: Cedar | One Cedar submission/limitations question plus3 general questions. Does not equate submission with integration or acceptance. |
| Customer: Juniper Fleet | One customer scope/acknowledgment question plus3 general questions; unresolved deletion and excluded launch claims preserved. |
| Unchanged repeated-review history | No questions; no resumption of the unsupported cross-review comparison. |

These control packets restrict eligible candidates per category to isolate behavior. Production
multi-candidate selection is database-tested structurally, but its semantic quality across competing
subjects is not live-qualified. Questions were not tested into beliefs here. Some general questions
still risk analogies between diagnosis work and delivery authority; the unchanged downstream testing
path must check them. Category controls do not prove deep understanding, causal inference or reliable
long-run attention allocation.

## Lifecycle and boundaries

Added: request orientation, registry projection, focused prompt guidance,7 regression cases and
immutable evaluation artifacts. Replaced: active generic-only v22 guidance with v24's optional
focused slot. Removed: no unrelated code; no dual renderer or temporary feature flag remains.
Preserved: all prior dirty work, failed receipts, baseline v22 bytes, migrations and original Rook
run databases. No storage schema, migration, config or background subsystem change.

Journey, decisions and learnings updated. TODO needs no new entry: no compatibility cleanup was
postponed and existing live persistence/QA proof boundaries remain open. No live assimilation,
automatic identity run, learned write, merge to main, remote push or deployed-worker restart occurred.
