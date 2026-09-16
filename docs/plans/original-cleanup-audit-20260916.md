# Original read-only cleanup audit

Preserved from the original task response. Paths and measurements describe the audited baseline;
implementation status is tracked separately in the cleanup checklist.

**The main cleanup opportunity is to separate the current product from accumulated experiments, historical compatibility, and operational scaffolding—and make the selected product path consistent.** There is a valuable core here. Its maintenance burden comes largely from how much unrelated history and execution machinery surrounds it.

I audited local `main` at `632e581c` in [fyralis-main](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-main). The original working directory is a different, older integration branch. **I made no changes to code, documentation, migrations, databases, receipts, or branches.**

I inventoried all tracked files and parsed all 206 source Python files, covering 2,672 function/method definitions. I traced the principal ingestion, identity, assimilation, retrieval, State, Learning, answering, and recovery paths in detail. This is a repository-wide structural audit with deep inspection of those paths; it is **not a completed manual verification of every individual line**.

The architectural anchor I would use is:

> Fyralis turns fragmented company evidence into a coherent, evolving, source-grounded understanding of the company. It preserves who said what, uncertainty, differing perspectives, corrections, and history, and uses that understanding to answer questions and discover warranted conclusions.

That implies five enduring responsibilities:

- **Evidence:** preserve source observations, revisions, provenance, and access.
- **Objects:** establish governed identities and their evidence-backed relationships.
- **State:** maintain useful answers to independently changing company questions.
- **Learning and Investigations:** develop supported conclusions and preserve unresolved questions.
- **Retrieval and answering:** recover relevant material and explain conclusions with valid citations.

For example, “Engineering says Harbor is implemented” and “Security has not accepted Harbor” should coexist. New acceptance evidence should update the affected answers while preserving the earlier history. Cleanup should make that behavior easier to understand, maintain, and prove.

The repository’s size makes the priorities clearer:

| Committed area | Inventory |
|---|---:|
| Entire repository | 3,161 tracked files |
| Python under `src` | 206 files; 100,135 lines |
| Evaluation code inside `src` | 21,109 lines |
| Scripts | 160 files; 75,310 lines |
| Python tests under `tests` | 359 files; 96,980 lines |
| Markdown documentation | 90,015 lines |
| Four required learning records | 33,777 lines |
| Tracked artifacts | 1,648 files; about 190.8 MiB |
| Migration manifest | 80 migrations |

Size alone is not a defect. The findings below concern ownership, active consumers, reproducibility, and work that grows unnecessarily.

**First, restore a main branch that is trustworthy to work on.**

1. **Remove numbered duplicates from active discovery directories after preserving and comparing them.** I found 119 untracked numbered copies, including 35 source files, 31 test files, and a migration. All 76 copies checked across source, tests, scripts, migrations, and demo matched their originals byte-for-byte. Some duplicate documentation/artifact files differ, so blanket deletion would be inappropriate.

2. **Treat the duplicate migration as an immediate execution blocker.** The migration loader currently fails with:
   ```
   migration manifest inventory mismatch:
   extra=['evidence/008_ingestion_route_readiness 2.sql']
   ```
   This was reproduced without connecting to a database. Adding an ignore rule would not fix the loader’s filesystem discovery. Preserve the duplicate outside the migration directory and identify why these copies returned after consolidation. [Migration loader](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-main/src/fyralis/app/migrations.py:90)

3. **Establish one green, reproducible current-system gate.** The saved broad sweep stopped after 1,719 passes and 124 failures; 85 failures involved missing historical files. The later core accounting is stronger but still not a wholly green suite. These are documented results, not fresh test results from this audit. Every remaining failure needs a disposition: current defect, obsolete expectation, missing fixture, or explicitly historical test. [Consolidation report](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-main/docs/reports/consolidation-20260916.md)

4. **Fix the ten architecture violations instead of accepting a permanently failing checker.** I reproduced all ten. Most are imports of another component’s internals; one is a provider importing Retrieval outside its declared boundary. Resolve the actual ownership problem rather than broadly relaxing the rules. [Architecture rules](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-main/architecture/dependencies.json)

5. **Correct the empty-capability default.** `normal_write_capabilities or default` treats an explicitly empty set as permission to use State writes and Search. A database-free probe confirmed that behavior. Use an explicit `None` default and either honor or reject an empty set deliberately. [Composition](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-main/src/fyralis/app/compose.py:141)

6. **Finish packaging the migration resources.** The loader supports packaged migrations, but the wheel configuration includes only `src/fyralis`, while migrations live outside that package. Add explicit resource packaging and verify an installed wheel from outside the repository. This is a static packaging finding; I did not build or install a wheel. [Packaging](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-main/pyproject.toml:27), [resource lookup](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-main/src/fyralis/app/migrations.py:44)

**Next, make “the current system” mean one clearly selected execution path.**

7. **Publish a small executable composition contract.** It should identify the selected ingestion path, identity flow, semantic model interface, prompt/protocol pair, Learning executor, and optional embedding behavior. Tests should verify those choices at real entrypoints. Currently, knowing that a feature exists on main is insufficient to know which command uses it.

8. **Resolve the background-Learning selection gap.** The normal worker invokes discovery and individual seed execution. The continuous conversation path is exercised through tests and an artifact runner, rather than selected by the normal background command. Choose its intended operational status explicitly and qualify any default change. [Worker](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-main/src/fyralis/app/learning_worker.py:286), [native worker pilot](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-main/tests/app/test_native_learning_worker_pilot.py:1)

9. **Give the shared identity/assimilation flow a supported operational entrypoint.** `SharedIdentityBatchRunner` is a substantial implementation, but its tracked consumers are predominantly tests and qualification infrastructure. A supported command should invoke the accepted application service without reconstructing its orchestration in experiment scripts. [Shared runner](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-main/src/fyralis/app/shared_identity_batch.py:66)

10. **Converge real-source execution deliberately.** The real-source controller composes a different path from the shared identity/assimilation conversation. Its reviewed grounding remains a legitimate qualification boundary. Integration with automatic identity should be a named behavior change with source-to-answer proof, rather than an incidental consequence of cleanup. [Source controller](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-main/src/fyralis/app/source_trial.py:1679)

11. **Move runtime call limits and accounting out of the evaluation package.** Real-source execution uses `EvaluationOnlyModelAdapter` for controls that are operationally useful. Extract the small runtime budget/accounting facility, then let evaluation add scoring around it. Preserve physical-call limits and prompt limits throughout. [Current adapter](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-main/src/fyralis/evaluation/model_adapter.py:94)

12. **Make selected configuration inspectable before execution.** Composition rewrites prompt/protocol selections for State-only runs. Commands should expose the resolved configuration and persist it alongside the actual rendered request. This reduces ambiguity about what was qualified and prevents documentation from becoming the selector. [Configuration selection](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-main/src/fyralis/app/compose.py:141)

**The largest architectural simplification is to remove research machinery from the application’s normal dependency graph.**

13. **Separate evaluation from the installed runtime.** Importing `fyralis.app` currently loads 17 evaluation modules in a fresh process. Runtime composition imports evaluation fakes for Phase 0. Move Phase 0 composition to testing/evaluation infrastructure and make dependency direction genuinely one-way. [Composition imports](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-main/src/fyralis/app/compose.py:9)

14. **Move CompanyYear execution and bundle reporting into evaluation tooling.** These two application modules explicitly describe themselves as evaluation-only and contain 5,625 lines. Combined with `src/fyralis/evaluation`, roughly **26,700 lines are candidates for relocation out of the product package**, after extracting the few operational utilities that current commands depend on. [CompanyYear](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-main/src/fyralis/app/companyyear.py:1), [bundles](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-main/src/fyralis/app/companyyear_bundle.py:1)

15. **Separate current execution contracts from historical receipt decoding.** Current `SemanticTurnResponse` validation also translates old finalization envelopes and exposes historical compatibility accessors. Put version-specific decoding at the replay boundary, producing the current internal representation. Preserve original bytes and digest behavior. [Compatibility handling](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-main/src/fyralis/semantic_loop/types.py:1243)

16. **Extract the trusted Learning transition builder before retiring the older Learning loop.** Current Scientific Learning constructs an older `PostgresLearningLoop`, casts the model to `Any`, and calls its private transition method. Therefore, deleting the “old Learning file” would break current behavior. Extract the shared admission/transition core first; then isolate historical orchestration. [Current dependency](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-main/src/fyralis/semantic_loop/scientific_learning.py:3888)

17. **Give legacy Proposition execution an explicit retirement boundary.** The normal write path is State-oriented, but Memory remains involved in retrieval, reconciliation, historical records, and compatibility. Inventory those consumers before removing any capability. A plausible first step is isolating obsolete write orchestration while retaining required readers and replay support. [Runtime composition](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-main/src/fyralis/app/compose.py:176)

18. **Separate provider transport from business orchestration.** The 4,853-line Codex adapter owns subprocess handling, identity, reconciliation, Learning, schemas, parsers, corrections, and tool sessions. Keep transport mechanics together; put domain decisions and session coordination with their respective application/domain services. [Provider adapter](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-main/src/fyralis/providers/codex_cli.py:209)

19. **Move the pure State review core to its domain owner.** `StateChangeReview` governs draft identity, amendments, affected-answer review, and settlement. Those are semantic workflow responsibilities. The provider should adapt that core to tools and wire formats. Preserve the existing single authoritative draft. [Review core](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-main/src/fyralis/providers/state_change_review.py:95)

20. **Simplify MCP tool registration.** `CodexSearchMcpServer.__init__` is 533 lines and accepts numerous mutually constrained callback combinations. Extract explicit registration functions for the existing tool surfaces—Search, shared identity, Learning, and review. A general plugin framework would add unnecessary machinery. [MCP constructor](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-main/src/fyralis/providers/codex_search_mcp.py:219)

21. **Replace implicit provider capability discovery with narrow typed contracts.** Important paths rely on `getattr`, optional methods, and `cast(Any, ...)`. Define the few interfaces actually required by standalone execution and native conversations, and validate the selected interface at composition. [Reconciliation delegation](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-main/src/fyralis/semantic_loop/belief_reconciliation.py:512)

22. **Reduce the public API to deliberate boundaries.** `semantic_loop` exports 197 names, and the contract snapshot contains 371 models. Distinguish external wire contracts, persisted replay contracts, and internal implementation types. Preserve compatibility checks for the first two without treating every helper model as permanently public. [Public exports](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-main/src/fyralis/semantic_loop/__init__.py), [snapshot checker](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-main/scripts/check_contract_snapshot.py)

**Several large files need responsibility-level refactoring. Merely splitting them into smaller files would leave their complexity intact.**

| Target | Concrete separation |
|---|---|
| [`runtime.py`](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-main/src/fyralis/semantic_loop/runtime.py:1489), 4,867 lines | Conversation/recovery coordination; context preparation; admission; effect application |
| [`scientific_learning.py`](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-main/src/fyralis/semantic_loop/scientific_learning.py:984), 4,557 lines | Contracts; frontier selection; question execution; persistence; publication |
| [`retrieval/postgres.py`](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-main/src/fyralis/retrieval/postgres.py:1680), 4,285 lines | Candidate loading; authorization/hydration; context assembly |
| [`object_states.py`](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-main/src/fyralis/semantic_loop/object_states.py:1349), 3,340 lines | Contracts; authorized reads; support lineage; transactional writes |
| [`reconcile.py`](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-main/src/fyralis/workflows/reconcile.py:254), 3,106 lines | Impact selection; durable store; worker execution; coverage reads |

23. **Make finalization a short, explicit sequence.** `_finalize` spans 703 lines. Separate proposal validation, trusted effect construction, effect application, and outcome construction. Preserve the exact crash/replay ordering across Memory, Investigations, State, and the journal.

24. **Break State admission into named policy checks.** `bind_object_states` spans 762 lines and includes temporal checks, epistemic strength, grounding, identity authorization, operation validation, and mutation construction. Those deserve distinct functions with explicit inputs and outputs, while retaining one admission authority. [Admission](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-main/src/fyralis/semantic_loop/admission.py:487)

25. **Reduce context assembly’s control combinations.** `_assemble_context` spans 590 lines with many interacting optional parameters. Represent the already-decided retrieval allocation as a small typed input, then render it. Keep ranking and selection decisions outside rendering. [Context assembly](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-main/src/fyralis/retrieval/postgres.py:1680)

26. **Consolidate demonstrated duplicate implementations.** Exact duplicated bodies exist for assimilation outcome classification, Memory edit canonicalization, atomic trial-file writing, and Jira JSON handling. Share helpers within the appropriate component. Preserve domain-specific digest formats; similar-looking hashes are not automatically interchangeable. [Outcome classification](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-main/src/fyralis/workflows/ingest.py:1167), [canonicalization](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-main/src/fyralis/memory/payload.py:52)

27. **Remove narrowly proven dead definitions.** `_ScientificLearningSeedBatchState` has no other reference in the scanned tracked Python files. It is a concrete removal candidate. The audit did **not** establish that large portions of the core are simply unused; most large reductions require separating responsibilities or relocating evaluation. [Unused candidate](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-main/src/fyralis/semantic_loop/scientific_learning.py:793)

**The following are the strongest scalability improvements supported by the code inspection. They need measurements and parity checks before implementation.**

28. **Stop repeatedly storing cumulative Learning batch membership.** Each due pass reads all completed batch IDs and stores that cumulative list. Across many passes, retained membership can grow quadratically. Track newly consumed membership or an equivalent durable incremental boundary while preserving exact replay and singleton/batch deduplication. [Worker claim](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-main/src/fyralis/app/learning_worker.py:99)

29. **Bound pending-work selection before locking the entire backlog.** `pending_rows` fetches all unclaimed work with `FOR UPDATE`, while execution selects only a few opportunities. Push eligible, fair selection closer to the query and lock the selected work. Preserve maintenance priority, subject opportunity, and unselected obligations. [Pending work](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-main/src/fyralis/semantic_loop/learning_pending.py:49)

30. **Rework optional vector State discovery’s full-history scan.** It loads eligible historical entries, hydrates their support, obtains vectors, and ranks them in Python before applying result limits. Cold requests can also embed all missing candidate texts. Introduce bounded, access-correct candidate retrieval and incremental embedding preparation only where measured demand justifies it. This concerns the optional embedding path, not every ordinary Search. [State discovery](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-main/src/fyralis/semantic_loop/state_discovery.py:46)

31. **Batch State visibility and corroboration reads.** Current entry loading performs additional queries per entry. Use set-based reads while preserving per-entry support closure and snapshot/current-access distinctions. [Authorized State reads](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-main/src/fyralis/semantic_loop/object_states.py:2911)

32. **Avoid grounding each successful State addition twice.** Admission first grounds additions to collect errors, then grounds them again during mutation construction. Reuse validated results within the same frozen admission context, without removing registry-drift checks. [First pass](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-main/src/fyralis/semantic_loop/admission.py:954), [second pass](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-main/src/fyralis/semantic_loop/admission.py:1000)

33. **Reduce repeated predecessor-chain reads.** Support closure follows explicit `extend` revisions one query at a time. Batch traversal or use a request-local closure cache keyed by immutable version identity. Preserve lineage checks and access validation. [Support closure](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-main/src/fyralis/semantic_loop/object_states.py:3151)

34. **Repair the demonstrated provenance-capacity boundary.** A retained qualification case had seven State references expanding to 71 sources, exceeding the 64-source guard. Decide how legitimate long-lived support should be represented and bounded. Raising the constant alone postpones the problem. Also fix diagnostics that still say “sixteen-Evidence limit.” [Capacity report](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-main/docs/reports/learning-extensive-20260916.md), [stale diagnostic](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-main/src/fyralis/semantic_loop/object_states.py:3189)

35. **Batch answer-release reads while preserving the final authorization check.** Answering revalidates coverage and citations and then reloads source details. Those protections deserve their place; repeated individual reads can be consolidated behind a clearly defined release operation. [Answer release](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-main/src/fyralis/answering/service.py:48)

36. **Budget complete conversations, not only bootstrap text.** State packets, schemas, tool results, review packets, and repeated conversation input all contribute to cost. Measure complete rendered input, actual usage, output, and retries separately. Preserve the recent material-delivery deduplication and its per-question eligibility rules. [Material delivery](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-main/src/fyralis/providers/learning_material.py)

37. **Validate lease durations against execution deadlines.** Composition defaults include five-minute workflow leases and fifteen-minute semantic leases; some operational paths allow 480-second provider calls. Test long-running and multi-call cases with competing workers. Decide explicitly whether renewal or a different deadline relationship is required. This is a configuration/recovery concern from inspection, not a newly reproduced concurrency failure. [Composition defaults](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-main/src/fyralis/app/compose.py:118), [journal lease](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-main/src/fyralis/semantic_loop/postgres.py:68)

38. **Make failed Learning recovery an explicit operation.** Tests deliberately require failed jobs not to retry on every poll. Preserve that cost-control behavior, but expose how an operator inspects and resumes eligible failed work without waiting for unrelated future ingestion or editing database rows manually. [Existing policy](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-main/tests/app/test_background_learning.py:159)

**Testing and historical proof need a substantial reorganization.**

39. **Separate test suites by their purpose.** Current behavior, PostgreSQL integration, historical replay, frozen experiments, and live qualification should have distinct commands and requirements. The ordinary developer gate should be deterministic and runnable from a clean checkout.

40. **Make required fixtures portable.** Replace dependencies on untracked local run directories with compact checked-in fixtures or explicitly retrieved immutable bundles with checksums. Historical replay should clearly report a missing required bundle rather than failing deep inside an unrelated-looking test.

41. **Stop comparing evolving main against frozen experimental contracts.** For example, a preservation test compares the current protocol to an old baseline protocol and invokes a historical Git commit. Keep that as a frozen experiment check, or rewrite the current regression around the behavior being protected. Do not change historical expectations merely to obtain green results. [Example](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-main/tests/scripts/test_knowledge_preservation.py:20)

42. **Extract shared test support from other test modules.** Tests currently import helper fixtures and model classes from other tests. Move genuinely shared builders/fakes into explicit support modules; retain scenario-specific setup near its test. [Example](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-main/tests/app/test_native_learning_worker_pilot.py:8)

43. **Make database-test requirements enforceable.** The fixture skips when local PostgreSQL is unavailable, while PostgreSQL markers are sparsely applied. A required integration job should fail clearly if its database is unavailable; developer-only runs can retain an explicit skip mode. Measure database-per-test overhead before changing isolation. [Database fixture](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-main/tests/conftest.py:61)

44. **Add checked-in continuous verification for the selected gate.** There is no `.github` workflow in this checkout. Whatever CI system is selected should enforce current contracts, architectural boundaries, package installation, and the current behavior suite. Historical qualification can run separately.

45. **Bring the demo into the appropriate checks.** `Makefile` lint targets exclude `demo`, and default pytest discovery covers `tests` only. My read-only lint check found three diagnostics outside the demo and 76 inside it; formatting reported 74 files across the checked areas. The demo should have its own explicit gate or be included in the ordinary checks. [Makefile](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-main/Makefile:10), [pytest configuration](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-main/pyproject.toml:30)

46. **Create a compact cleanup parity suite.** It should protect source correction, identity ambiguity, access revocation, independent State questions, plural perspectives, learned-support invalidation, real Search recovery, crash recovery, and call-free replay. This is the evidence required to simplify safely—not another large general evaluation framework.

**Finally, make the repository understandable and portable.**

47. **Classify the 160 scripts and retire obsolete entrypoints from everyday use.** Some scripts are reusable libraries imported by many other scripts; others are frozen one-off experiments. Extract shared operational utilities, keep current commands thin, and archive historical runners with their execution manifests. [Scripts](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-main/scripts)

48. **Separate bulk artifacts from ordinary source checkout.** Keep compact manifests, checksums, conclusions, and indispensable regression fixtures close to code. Put large database dumps and raw traces in an explicit evidence archive with a verified retrieval path. Preserve existing Git history and original receipts; do not begin with history rewriting.

49. **Replace the enormous “current context” reading requirement with a concise current index.** Preserve the 33,777 lines of learning history, but make current architecture, active decisions, known defects, and open deferrals directly discoverable. Historical entries should remain dated and searchable. [Learning records](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-main/docs/learnings)

50. **Rewrite the README around today’s product.** It begins with a current-checkout pointer, then mostly explains early phase gates and statements that predate present capabilities. Lead with the current flow and commands; move the I0–I8 historical explanations to qualification documentation. [README](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-main/README.md)

51. **Preserve historical migrations and make compatibility ownership explicit.** The duplicate numeric prefixes are valid distinct historical filenames in the manifest. Renumbering them would damage upgrade identity. Keep the known alternate branch-order handling until supported databases and replay fixtures satisfy its recorded retirement gate. [Migration compatibility](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-main/src/fyralis/app/migrations.py:248)

52. **Remove machine-specific executable paths from maintained tooling.** Several recovery scripts hardcode `/opt/homebrew/bin/pg_restore`. Resolve required tools explicitly and fail with useful diagnostics. Keep exact historical environment information in their manifests.

53. **Keep source-format parsing inside source adapters.** The application identity ingestor contains a parser for a specific pipe-delimited employee-directory format. Move that parsing into the appropriate adapter while retaining generic trusted directory registration. Avoid making application orchestration understand fixture-specific syntax. [Directory parser](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-main/src/fyralis/app/identity_ingestion.py:17)

54. **Separate demo presentation from reusable company reads.** The Rook browser contains hardcoded tenant/date assumptions, whole-source loading, and per-version history reads. Preserve its useful product experience, but extract reusable authorized read operations before expanding it to larger companies. Make its frozen “latest” snapshot behavior explicit or provide controlled refresh. [Company browser](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-main/demo/rook/company.py:16)

55. **Make the demo maintainable without introducing a large frontend stack.** Format the JavaScript/CSS, separate data access from rendering, and add a small interaction gate for navigation, dates, citations, and question submission. Its current recorded/live distinction and isolated live-question database are useful boundaries worth retaining. [Demo](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-main/demo/rook)

56. **Keep behavioral experiments separate from mechanical cleanup.** Prompt shortening, review regrouping, candidate selection changes, and switching to continuous Learning may improve the system, but can change semantic quality. Review regrouping is explicitly deferred in the current records. List these as separate proposals with frozen comparisons, rather than hiding them inside a refactor. [Recorded deferral](/Users/rachinkalakheti/Documents/ChatGPT/fyralis-main/docs/learnings/todo.md)

Several existing parts deserve to remain: the small foundation contracts, immutable Evidence and revision classification, governed identity, parameterized retrieval, access checks, support lineage, independent Learning scheduling, durable pending work, and replay/fencing machinery. Their complexity protects concrete behavior. Cleanup should clarify those guarantees and reduce the work needed to enforce them.

I would execute the cleanup in this order:

| Stage | Work | Required exit evidence |
|---|---|---|
| 1 | Duplicate pollution, current gate, packaging | Clean active tree; migration inventory loads; installed package works |
| 2 | Evaluation/scripts/artifact separation | Application imports no evaluation; current behavior remains equivalent |
| 3 | Supported composition and entrypoints | Each command selects its declared runtime; source-to-answer/recovery tests pass |
| 4 | Domain refactoring and compatibility isolation | Same accepted effects, authorization, historical decoding, and replay |
| 5 | Measured scalability repairs | Bounded query/work growth and preserved result quality |
| 6 | Separately approved semantic changes | Frozen quality/cost comparison and explicit adoption decision |

For each stage, the cleanup record should name what is added, moved, modified, retired, deleted, and preserved. New abstractions should be limited to demonstrated shared responsibilities. Schema changes should be forward migrations only where an identified persistence problem requires them.

The result I would aim for is **one coherent modular monolith, a small set of supported commands, a portable green verification gate, bounded work as company history grows, and a clearly separated historical evidence archive**.

The checks I ran here were read-only: source parsing, dependency inspection, architecture validation, contract validation, lint/format checks, migration-bundle loading, and database-free composition probes. Public contracts passed; architecture and the polluted migration directory failed as described. I did not run database suites, provider calls, or new performance experiments. All repository records remain unchanged.


