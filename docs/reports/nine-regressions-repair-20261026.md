# Nine consolidation regressions repaired — 2026-10-26

The nine losses in the integration-history audit are repaired on
`codex/alpen-harness-live-loop-20261024`, in the existing consolidated checkout. The implementation
uses current authorized readers, native staging, canonical publication, session recovery and State
routing. No second knowledge store, writer, identity system or recovery architecture is introduced.
The historical audit and earlier failed closeout remain evidence; this report supersedes only their
statement that these nine current requirements are still unimplemented.

## Requirement → affected paths → executed proof

| ID | Requirement and affected current paths | Provider-disabled proof |
| --- | --- | --- |
| H1 | Read frozen neighboring document sections through `PostgresRetrieval.document_neighbor_ids`, authorized hydration, session membership, reconciliation DTO, author callback/MCP and native staging. Preserve original trigger membership. | Three native app cases follow sections, publish only the original trigger, recover a saved section read, and deny revoked recovery. Actual Codex adapter with an injected SDK transport delivers a long neighboring section in full before staging. |
| H2 | Treat authorized EOF as normal, and give actionable invalid-range feedback through `EvidenceNavigation` and MCP. | Actual loopback MCP interaction receives a safe range error, corrects the read, gets normal EOF with no unread-source credit, and continues. Existing source-read tests retain validation and revision checks. |
| H3 | Native independent Goal queries share the existing tool-call allowance; they do not inherit staged model-round limits. Thread wire → atomic shared read → prior receipts → journal → publication/replay. | Sixteen native app cases cover owner/history, direct read/Search fallback, interruption and multiple queries. The strengthened witness uses 20 distinct queries. A separate staged test saves its eighth read, loses its acknowledgment, recovers and publishes State plus Goal. A ninth new attempt cannot borrow the eighth receipt. |
| H4 | Remove the retired cumulative Goal-text cap from canonical reads, without dropping knowledge or increasing configured allowances. | The long-Goal cases return more than 64,000 characters of Goal material, recover all 20 receipts, publish through the native boundary and replay without another author call. Individual page bounds and the shared tool-call ceiling remain. |
| H5 | An issued continuation owns its frozen query, scope and page size. Reauthorize every page. | Actual prepared reader accepts cursor-only continuation; redundant owner/limit inputs cannot redirect it. Unknown cursors leave receipts unchanged. Existing current-access revocation test still denies an inaccessible page. |
| H6 | Empty support-only State must retain `visible_support_only` through projection, DTO validation, reconciliation and the compact native packet. | A native-packet test carries the empty scope intact. The dependent prompt-size test still omits unrelated empty `affected_existing` owners; restoring the required supporting scope does not restore the old full-catalog expansion. |
| H7 | Currently issued Goal and history basis originals must be readable without an extra Search, using current identity/evidence authority. | Native publication/recovery cases read originals directly without spending Search. Unknown handles deny, then the corrected issued handle succeeds. Navigation tests revoke current access and change a revision: neither yields false original-read credit. Actual author SDK wiring exposes the narrow read callback. |
| H8 | Exhausted Search is normal terminal feedback, not a generic tool failure. | Actual loopback MCP receives `status=exhausted`, uses another permitted tool, completes the unchanged 32 charged calls, then denies call 33. Budget metadata is restricted to native shared-tool results; typed Learning results retain their closed schema. |
| H9 | Semantic relevance belongs to the need that discovered it; another signal cannot borrow that vote. Thread discovery attribution → snapshot merge → native routing. | Producer/cache tests retain positive-query digests, exclude zero-cosine votes and union independent attribution. Routing tests distinguish same-need agreement from separate needs. A native preview with two real synthetic triggers proves the discovery producer's semantic hit reaches only its originating trigger at the actual router boundary. |

Current code and proof selectors are mapped in `scripts/consolidation_guarantees.json`.
Executable receipts are in `artifacts/nine-regressions-repair-20261026/`.

## Consolidation gate

The existing manifest/checker now covers 20 named guarantees: the preceding 11 and these nine.
All 20 requirement IDs are pinned in the checker, and the original 31 incoming-path dispositions
remain accounted for. Concrete test functions, assertions, rejection contexts, parameter decorators,
full witness bodies and named setup/helper bodies are checked. Python-version-independent AST
fingerprints avoid interpreter-format differences. Mutation checks prove that missing witnesses,
changed same-name inputs, changed helpers and deleted requirements fail the gate.

`make test-consolidation-behaviors` runs the static mapping, restored behavioral witnesses, gate
mutation checks and the existing provider-free process guard. An AGENTS appendix requires review
of the original guarantee and input before updating a fingerprint. A manually refreshed manifest
is a review record; this mechanism cannot prove arbitrary semantic equivalence or prevent someone
from deliberately weakening both the checker and its evidence.

## Verification and limits

The consolidated behavioral target passes 63 checks, using real native SDK loopback interactions
and canonical PostgreSQL boundaries with scripted decisions. Additional affected-reader, State,
Goal, recovery, current-command, participation and prepared-context checks are retained separately;
the final machine receipt records their exact executed selections and corrections. Test counts
summarize execution, not model quality or broad reliability.

The dependent checks exposed two necessary compatibility controls. First, restoring all empty
non-direct rows would reintroduce unrelated prompt/catalog growth: keep the required empty
support-only scope and retain current omission of unrelated empty affected-existing State. Second,
the participation test mixed compact State with full Goal rows at the strict current author tool;
its simulated author now uses the advertised compact Goal form, while the retained canonical
corrector continues using its full historical reader. No writer validation was loosened.

The saved-eighth-read test additionally found that replay checked its newly exhausted advertised
tools before recognizing the exact saved call. Replay now recognizes only the same attempt and
query, after current receipt authorization. It cannot issue another query or borrow an older
attempt's receipt. New staged reads stay capped at eight.

Scoped typing passes for all 18 changed executable modules/checker. The contract snapshot updates
only 43 properties for the new optional acquisition and relevance fields; the earlier 37 unrelated
model differences remain visible. Existing unrelated lint/dependency/snapshot debt is not repaired
or represented as green. This is backend acquisition/routing work; no frontend change or browser
claim is needed.

No real model, embedding service or company API was called. No company database was contacted or
copied. Fresh UUID test databases use the existing native fixture and exact-OID/zero-client
retirement; there is no independent company proof copy to retain. Both frozen runtimes (703 and
702 files), all 10,071 original run files and all 14 pause/accounting files match their retained
hashes. Alpen is not resumed. Frozen database rows are not reread for this task; preservation claims
are file custody plus the absence of company-database operations, not a fresh row-level audit.

A real-model Alpen run, accumulated-data latency qualification, first-attempt semantic quality and
production failure incidence remain unverified by this provider-disabled work. The original held
draft and human pauses are preserved. This repair grants no new runtime selection or allowance.

## Replacement and cleanup lifecycle

Added: focused test/gate witnesses, current plan/report and compact proof artifacts. Modified:
existing retrieval, DTOs, native provider/MCP wiring, session recovery, Goal wire/reader/journal,
State attribution/routing, manifest/Makefile, optional public snapshot properties and meaningful
working records. The current native acquisition contract is versioned v33 and the prompt binding
v3; the State-discovery cache key is v5. The existing atomic writer receipt format stays v2 because
its publication semantics have not changed.

Superseded/removed from active native paths: eight-total-query and cumulative text caps,
caller-owned continuation filters, generic EOF/Search-exhaustion failures, unscoped semantic votes
and unsupported broad replacement labels. Preserved: staged-only eight-read allowance, page limits,
shared tool ceiling, authority/revocation/admission controls, strict identity writer, all historical
migrations/receipts, deliberate retained submission readers and unrelated dirty work. There are no
new tables, migrations, stores, workers, flags, dependencies or dual-write/dual-read rollout paths.
The task-created unused empty local environment is retired after verification; the pre-existing
shared test environment is preserved. No new compatibility cleanup is postponed.

Current position, Journey, Decisions and Learnings record the new behavior and reusable prevention
lesson. TODO is unchanged: this work introduces no agreed postponement and does not release the
existing human holds. Primary-checkout source and instructions are not promoted from this worktree.
