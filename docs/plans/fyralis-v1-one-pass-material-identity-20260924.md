# One-pass material identity in shared Assimilation

2026-09-24. This change is limited to the active native, selector-capable shared
Assimilation path. The paused Alpen v114 production run and its frozen receipts are
preserved. A new frozen preflight and isolated live gate are required before any
production continuation.

## Executable core

The host obtains visible normalized Object names/aliases once per batch, matches
whole names against each full source, then performs a bounded exact lookup under
that source's access and evidence cutoff before asking the model. It issues compact source-local
candidate selectors and seeds their authorized current State in the initial semantic
context. The model then judges whether a material mention refers to one of those
Objects, a new Object, or remains unresolved while it proposes State and Goal changes.
The existing identity commit and semantic admission remain separate trusted writes;
the model may submit them together when the needed existing context was preissued.
On-demand lookup and identity application remain available for ambiguity, missed
names, later Search, and newly exposed State. Exact lexical equality is a candidate
signal, never automatic binding.

## Replacement and cleanup inventory

Added: bounded source-local exact candidate preparation and tests for preissued
State, namesakes, missed names, and joint submission. Modified: native shared batch
initial packet, Retrieval seed selection, joint terminal validation and guidance.
Superseded: the native sparse packet's empty initial candidate list and unconditional
identity-before-State staging requirement. Retired from the new native contract:
the rule that every existing plain-text candidate requires an identity tool call.
Deleted: no historical migration, receipt, or failed run. Preserved: Object registry,
source-backed bindings, exact occurrence selectors, authorization, frozen cutoffs,
commit fencing, ordered identity checkpoints, State/Goal validators, Search,
on-demand tools, and the experimental rebased path. There is no schema or migration
change, feature flag, dual write, or new background worker.

The previous selector-native contract and its durable sessions remain preserved
in their pinned runtime and databases; the new contract does not reinterpret or
resume them. New work uses a versioned contract. The shared batch runner owns
the new path. Cleanup gate: after historical sessions are terminal and a frozen
semantic/live comparison demonstrates quality and latency, retire the pinned
old runtime and obsolete prompt language in a separate reviewed change. The
rebased path remains an unpromoted experiment; retiring it requires a separate
measured decision.

## Qualification gate

Focused PostgreSQL and provider tests must prove exact matching cannot leak private
or future Objects, namesakes remain distinct, nonmatches still have on-demand lookup,
State/Goal citations and current-entry admission still apply, and interruption/replay
cannot skip a source. Then compare frozen identical Alpen batches with same model,
reasoning, source set, database checkpoint, and provider limits. Report whole-batch
wall time, physical calls, tool rounds, tokens, State/Goal quality, and all failures.
Do not infer a 2x gain from fewer model-visible candidate cards alone.

## Observed gate and disposition

The v130 second batch exposed a live staging contract defect: the exact schema
was absent from the model prompt, a malformed first submission became a locked
repair draft, and identity acceptance changed the draft's context. The provider
now issues a compact schema-derived field contract, permits a corrected first
parser-invalid belief envelope, and revalidates
pending State after identity acceptance. This removes the observed host trap,
while preserving canonical semantic repair and identity commit fencing.

The fresh isolated v132 two-batch run published all 41 routes in one physical
call per batch, but retained only 11 State effects and no Goals. Its second
batch contributed just two State entries despite material source facts present
in the v127 control. The compact-field v133 run restored 22 State effects
across the same two batches but still wrote no Goals and misowned several
Turnkey facts. Thus the executable core is mechanically sound but has
not met its semantic gate or demonstrated a useful 2x latency gain. Do not
continue the paused v114 production run or promote this candidate on v132.
Preserve all versioned live and failed artifacts; the next gate must compare
material facts and continuing Goals source by source on the same frozen input.
