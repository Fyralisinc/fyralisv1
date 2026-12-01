# Native validator cross-layer audit — 2026-09-26

## Conclusion

The previous cleanup was incomplete. This audit found eight further classes of
unnecessary rejection, reproduced their boundaries, and fixed the active paths.
We cannot prove absence of every possible false rejection. The evidence supports
the specific behaviors below, plus the retained negative controls. It does not
establish fresh live-model quality or production readiness.

Scope: active native identity, direct State/Goal parsing, unpublished draft tools,
reconciliation compilation, canonical admission and PostgreSQL writers, including
Investigation opening and restart. The initial AST inventory contains 868 raise
sites across 15 files, including historical and experimental paths; that is a
discovery inventory, not 868 independently adjudicated failures. Current code and
executable counterexamples take precedence over earlier audit prose.

## Findings and changes

| Unnecessary rejection | Cause | Implemented behavior and proof |
| --- | --- | --- |
| Qualified State using older, undated, ambiguous-time or stale-replica Evidence | Staging had relaxed the policy, but the transactional entry writer still imposed source-time and quality vetoes. An admissible draft could fail at commit. | Remove those writer vetoes. Keep derived source time and quality flags in readback. Seven PostgreSQL cases exercise old/stale/ambiguous/undated reports, prior-support extension, actual source revision and an uncertain-time initial answer, with replay. |
| State ADD, REVISE, CLOSE or independent SUPPORT citing only issued Search Evidence | Normalizer/compiler/support admission still required an unrelated trigger citation. The support writer also rejected stale-replica flags categorically. | Allow issued visible Evidence throughout these current paths. Support still requires a distinct source lineage and an active observed entry. Parser/compiler tests cover all four operations; actual admission and writer tests cover Search-only corroboration with and without the quality flag. |
| An unchanged answer with a redundant inheritance flag | Parser and compiler treated a harmless flag as an invalid revision instruction. | Exact unchanged answers become independent support or an appropriate no-op/KEEP; no new State version is forced. The flag cannot authorize an unissued entry or Evidence. |
| A complete corrected draft following a rejected draft | The draft session insisted on a scoped amendment solely because a rejection existed. | Permit complete restaging through the same current-context validator. Scoped amendments remain available. Stale repair/draft digests and invalid finalization still reject. |
| A source-supported collective match to distinct Objects sharing a label | Name equality was treated as proof the collective could not denote both Objects. | Remove the name-only veto. Issued target, action cardinality, exact source-span/support and authenticated-author checks remain. A namesake collective counterexample now passes. |
| Repeated context upserts interpreted as newly exposed State | Owner metadata or source-quality changes repeated already visible entry handles. The provider demanded another review of identical content. | Compare issued State-entry/Goal handles before and after identity, resolve accepted local owners, and gate relevant writes only on genuinely new handles. Repeated metadata passes; a genuinely new entry still requires reconsideration. |
| Investigation seeded by issued Search Evidence | Both compiler and canonical admission required a current trigger even when it was unrelated to the question. | Remove both trigger-intersection gates. Issued focus and visible seed Evidence, capability, registry fences, question identity and budgets remain. Test compiler and admission separately, including an invented seed rejection. |
| Newly noticed Object after initial identity acceptance | Accepted-source corrections allowed matches and uncertainty but prohibited creation, forcing a separate workflow for demand-driven discovery. | Permit creation with fresh local IDs through the existing exact-collision check and immutable correction receipts. Merge creation mappings during replay. Test interruption after commit, stable old/new mappings, exact replay, reused local-ID rejection and a collision resolved to the existing Object without duplication. |

## Why the earlier audit missed these

1. **The same rule existed at several layers.** Removing a staging veto did not
   remove its writer copy. Investigation compilation and canonical admission had
   separate trigger gates. Acceptance at one layer was insufficient proof.
2. **Workflow metadata was used as semantic authority.** Trigger membership,
   source timestamps, label equality and an inheritance flag were made to decide
   whether a source-supported answer could be saved.
3. **Delivery events were confused with new information.** A repeated Object
   upsert was interpreted as a new State prerequisite even when the entry handle
   was already visible.
4. **Sequencing restrictions outlived the intended product flow.** Draft repair
   and accepted-source identity restrictions prevented valid self-correction and
   later discovery during the existing conversation.

The remedy uses existing parsers, admission and receipts; it adds no validator
framework or configurable exception list. New focused tests cross layer boundaries
and pair positive cases with concrete invalid controls.

## Retained checks and their limits

| Boundary | Checks retained | Why they remain |
| --- | --- | --- |
| Identity | Issued source-specific selectors, exact source occurrence/support, unique local IDs, target cardinality, exact authenticated author, registry fence and creation lookup | Prevent wrong target interpretation, overwritten references and stale/unauthorized identity writes. Names remain labels rather than unique keys. A collision prompts model review; it does not prove two Objects are identical. |
| State | Typed operations, issued current entry handles, writable target scope, unique active questions, compatible operation groups, Evidence access and independent corroboration | Preserve executable storage identities, authorized write scope and meaningful support lineage. Source meaning and qualifications remain model judgments. |
| Goals | Issued support/Objects, source-bound owner and participants, owner's complete catalog for ADD, exact predecessor/lifecycle, standing/adoption rules and budgets | Goal readback and access depend on grounded identity and catalog completeness. A useful pursuit with unresolved ownership can still need identity resolution; changing this requires a different ownership/readback contract. |
| Draft tools | Current-context revalidation, digest freshness, complete corrected envelopes and inability to finalize rejected drafts | Prevent publishing stale or unvalidated proposals. Full restaging no longer requires a special permission flag after rejection. |
| Commit/replay | Tenant/access reauthorization, version/catalog fences, atomic writes, receipt consistency and unchanged replay membership | Protect publication against races and revocation. These checks do not judge prose truth. |
| Resources | Declared per-operation/schema budgets, bounded lookup and execution ceilings | Bound actual work. A semantically valid oversized proposal can require splitting; this audit does not claim all resource limits are optimal. |

Historical whole-State v1, legacy Memory `same_as` trigger semantics and synthesized
Learning contracts remain distinct, preserved paths. They are not silently
substituted for current entry-based observed State. Learning's separate validators
were not qualified by this audit. Historical repair records and failed/live bundles
remain evidence; no migration or stored schema was rewritten.

## Verification and lifecycle

251 distinct focused checks pass. The combined run passed 249 and exposed two
obsolete repair fixtures; after correcting those fixtures, their three-test file
passed in 2.37s (one check overlaps the combined run). The combined run took 223.55s;
the earlier 106-check core took 32.71s. Runtime code was unchanged for the fixture
rerun. This is a focused qualification, not a full-repository test result.

Final focused test results and hashes are in the private immutable qualification
bundle at
`/Users/rachinkalakheti/fyralis-company-trial-alpen/qualification-20260926-validator-cross-layer/`:
`final-focused.log`, `final-focused.xml`, `repair-fixtures.log`, `repair-fixtures.xml`,
`proof.json`, `before-hashes.json`, `after-hashes.json`,
before/after code snapshots, rejection inventories and investigation notes.

The first regression run exposed an older fixture assumption that named owners
were absent from initial context. Loading the frozen before-provider reproduced
that failure. The fixture now uses a collective source mention to test genuinely
new context and the current terminal grammar. Another initial counterexample
reused an active question and was correctly rejected; it now uses a distinct
question. Neither harness mistake is counted as a validator defect.

The combined run's two repair-budget fixtures relied on a retired source-form
veto to enter repair. They now use an unissued Evidence handle, then correct it
to the issued handle, preserving withdrawal rejection, repair accounting and
restart proof without reinstating the semantic veto.

Scoped Ruff and mypy pass for the changed runtime paths. Tests use scripted
providers and actual PostgreSQL publication/replay; no live model call was made.
Do not infer fewer tokens, better extraction, complete Goal coverage or lower
production repair rates from deterministic proof alone.

- Added focused boundary tests, before/after inventories, snapshots and this report.
- Modified current parser/compiler/admission/writer, native staging and correction
  coordinator, draft replacement, identity validation, tests and prompt guidance.
- Removed the eight overbroad gates and obsolete trigger-repair instructions;
  renamed the private support helper to reflect issued Evidence rather than triggers.
- Reused the exact-collision gate for initial and later creation; no duplicate
  creation policy or dual write path was added.
- Advanced State prompt v118 to v119 and native inline prompt v129 to v130. Native
  batch wire v12, persisted contracts, migrations and configuration remain unchanged.
- Preserved legacy contracts, all historical receipts and paused production v114.
  Existing live quality/coverage/cost gates remain open; every future repair still
  requires source/draft/host attribution and a minimal regression when the host is wrong.

See the [implementation plan](../plans/fyralis-v1-validator-cross-layer-audit-20260926.md).
