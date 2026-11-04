# KEEP assessment admission recovery — 2026-09-08

The revised fresh trajectory completed B7 and failed atomically at B8, physical045/046,
with object_state_keep_assessment_requires_trigger then semantic_repair_exhausted.
The proposed deployment updates correctly reflected accepted February14 completion. Unchanged
January/February review entries cited their historical support in KEEP; admission required a
trigger for every nonempty assessment, although an empty ordinary KEEP was accepted.

The approved trajectory contract requires trigger reconsideration specifically when a rejected
REVISE/CLOSE is reversed into KEEP. That check now belongs to repair disposition validation,
which receives the actual issued turn trigger. Ordinary KEEP still validates all supplied
Evidence handles and access. It neither adds support nor changes State. Historical evidence alone
cannot discharge a repair change obligation. Protocol27/43 identifies this changed admission
contract; semantic policy wording is unchanged for both policies.

Added: regression coverage uses historical support for an independent ordinary KEEP while another
entry is repaired. Modified: admission and repair recombination plus protocol identities.
Retired: global trigger requirement for every nonempty KEEP assessment. Preserved: current-trigger
repair requirement, unissued/access checks, journals, immutable failed run, atomicity and replay.
No database schema, migration, configuration, reviewer, background work or new State operation.
22 focused repair tests pass, including both uninterrupted and restart paths. Live checkpoint7
continuation and final trajectory qualification are pending. Temporary isolated checkout owner is
this task; integrate its commit after frozen baseline runs settle, retaining all run receipts.
