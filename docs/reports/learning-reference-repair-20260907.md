# Automatic Scientific Learning reference repair — 2026-09-07

Implemented on `codex/semantic-meaning-repair`. The earlier live story required manual recovery
because a schema-valid Learning assessment referenced an issued State version with its final
character omitted. A blind retry repeated the error; manual feedback succeeded but also rewrote
valid wording. New eligible failures now receive one journaled, patch-only repair per seed.

## Runtime behavior and boundaries

Trusted validation identifies unissued observation, related-State, owner or target references in
an otherwise decodable response. The model receives the frozen original context, rejected output,
exact invalid paths and field-appropriate issued candidates. Its response contains replacements
only. Trusted code applies those patches, requires every other decoded field to remain identical,
and runs the ordinary reference, quote, owner, snapshot and admission checks before writing State.

The allowance is independent of Search and shared across the seed's hypothesis stages. Normal
calls plus one repair are counted explicitly. A nullable JSON journal on existing attempts retains
the original rejected response and immutable repair request/digest. Pending repair resumes once;
acknowledged output and completed writes replay without another call or duplicate State entry.
An unacknowledged inflight provider call remains indeterminate rather than being blindly repeated.
Schema failures, unsupported meaning, invalid repair output and exhausted allowance remain terminal.
This is not an unrestricted semantic rewrite or a replacement reviewer.

## Evidence

Provider-free gates: 58 focused tests passed before live execution, covering the saved failure,
patch-only provider contract, wrong replacements, valid-content mutation rejection, repair budget
across Search, crashes before repair/after acknowledgement/after State write, exact accounting,
call-free replay, existing Scientific Learning/admission/lifecycle behavior and migrations.
Ruff and mypy passed on the modified production modules. Completed v15/v16 compatibility is
additionally checked after the live assay; historical unfinished work is not silently reclaimed.

Bounded live receipt:
`artifacts/evaluation/learning-reference-repair-v1/live-20260907T190804Z/receipt.json`.
Runtime source digest: `a0c9f8381667e1d90dc94078aba8ae1a41213a5fbbb1edcb631c21aff52feedc`.
Exactly two physical model calls, both successful:

1. Exact saved real rejection: corrected
   `olstev_e78920bcb2d5e517633551dd8635bfd` to the issued reference ending in `7`.
   All other decoded output content remained identical.
2. Database-backed runtime control: a scripted original proposal injected an unissued reference;
   the runtime issued one real model repair, passed normal admission, persisted one synthesized
   entry, then replayed through a fresh loop with zero additional model calls or writes.
   The runtime journals two calls, including the injected original-call control; only its repair
   was a physical model call. Discovery and the initial proposal in this case were scripted.

Fresh database: `fyralis_reference_repair_beee5436a0b2`; retained with a custom-format dump and
SHA-256 manifest in the receipt directory. Runtime source was unchanged across the live assay.
The original story databases, failed receipts and manual recovery artifacts were untouched.
This qualifies targeted repair behavior, not a new uninterrupted full-company story run or a
resolution of the remaining temporal semantic-coherence failures.

## Lifecycle closeout

Added: pure reference-patch contracts, forward migration032, repair journal, exact historical
fixture, failure/restart tests and a fixed two-call live assay. Modified: Scientific v17/promptv20,
provider schema/parser, call accounting, restart path and migration checks. No new tables,
configuration, scheduler, Object registry behavior or State representation. General Assimilation
and shadow Learning contracts are unchanged.

Superseded for new eligible failures: manual reference recovery. No active runtime reviewer or
manual-recovery dependency was introduced. Deleted: no historical files or migrations. Preserved:
completed v15/v16 replay only, legacy batch transport with explicit rejection of repair requests,
original failed runs and their receipts. Consumer scan found old runtime version names only in
explicit compatibility paths; old migrations and historical fixtures remain evidence. No temporary
flag or dual-write path was added, and no new cleanup deferral is needed.

Journey, decision296 and reusable Learning notes record the change. TODO has no meaningful update:
this work adds no agreed deferral and does not close the broader temporal qualification issue.
