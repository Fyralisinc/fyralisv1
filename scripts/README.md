# Command inventory

Use `run_current.py inspect` to see the supported runtime selection. Operational commands are
listed in [the current runbook](../docs/runbooks/current-system.md). `make check` is the developer
gate. Commands in the qualification/research groups are explicit experiments, not alternate
production compositions; their module help, frozen inputs and receipts define their scope.
No experiment implicitly authorizes a live provider call or reuse of a retained database.

Dedicated Proposition execution commands and the incremental Learning runner were retired;
[the retirement manifest](../docs/archive/20260916/retired-runtime.json) records exact original
source hashes and revision. No compatibility executable remains for those commands. Other
phase tools remain repository-only research; their shared functions still have test/qualification
consumers. They are absent from the runtime wheel and everyday Make targets.

| File | Role | Purpose |
| --- | --- | --- |
| `adjudicate_object_belief_reconciliation_v6.py` | Explicit qualification / research | Adjudicate preserved bounded-recovery receipts under the frozen v6 policy. |
| `analyze_companyyear_retrieval_forensics.py` | Explicit qualification / research | Classify a hidden CompanyYear Retrieval funnel with zero provider calls or database writes. |
| `background_learning_checkpoints.py` | Shared tool library | Evaluation-only wait boundary using the same five-batch worker as the runtime. |
| `build_changing_company_story.py` | Explicit qualification / research | Materialize the frozen known-entity changing-company story; no model " |
| `build_knowledge_preservation.py` | Explicit qualification / research | Freeze a small knowledge-preservation company trajectory using native source adapters. |
| `build_persisted_scope_packets.py` | Explicit qualification / research | Build transfer packets using real Retrieval/context serialization; zero model calls. |
| `build_semantic_meaning_benchmark.py` | Explicit qualification / research | Materialize the v1 meaning contrasts; expected decisions never enter model packets. |
| `build_temporal_transfer.py` | Explicit qualification / research | Materialize the frozen twelve-case sequential extension using native source adapters. |
| `changing_story_prefix.py` | Shared tool library | Evaluation-only reconstruction of an exact saved model-call prefix. |
| `check_architecture.py` | Verification | check architecture |
| `check_contract_snapshot.py` | Verification | check contract snapshot |
| `check_identity_core.py` | Verification | Three bounded, non-writing live identity cases. No assimilation or database. |
| `check_identity_sequences.py` | Verification | Bounded source-only semantic identity gate. Gold is evaluated only after model execution. |
| `check_package.py` | Verification | Build and verify the installed product outside the source checkout. |
| `check_rook_identity_anchoring.py` | Verification | One live T001 anchoring check with prior source-driven decisions replayed as setup. |
| `diagnose_changing_company_story_search.py` | Explicit qualification / research | Read-only reconstruction of the frozen Q2 conjunctive-Search failure. |
| `evaluate_changing_company_story.py` | Explicit qualification / research | Mechanical evidence/access/discovery checks; semantic rubric is adjudicated separately. |
| `evidence_archive.py` | Current operation | Verify or retrieve immutable bulk evidence using its checked-in checksum manifest. |
| `fork_practical_story_checkpoint.py` | Explicit qualification / research | Create a separately journaled, migrated clone for an authorized story continuation. |
| `fork_temporal_story_recovery.py` | Explicit qualification / research | Clone a frozen failed story; recover only verified saved Learning bytes in the clone. |
| `generate_jira_trial_population.py` | Explicit qualification / research | Generate deterministic sanitized Jira CSVs for the owner-sandbox trial. |
| `maintain_evidence_object_postings.py` | Explicit qualification / research | Verify or transactionally rebuild the derived Object-to-Evidence postings. |
| `materialize_long_horizon_corpus.py` | Explicit qualification / research | materialize long horizon corpus |
| `migrate.py` | Current operation | migrate |
| `old_prompt_policy.py` | Shared tool library | Compose the old semantic policy with the current runtime repair contract for comparisons. |
| `persisted_scope_answer_adapter.py` | Shared tool library | Evaluation-only final-answer wire shape compiled into existing State operations. |
| `postgres_tools.py` | Shared tool library | Resolve PostgreSQL client programs from the invoking environment. |
| `prepare_rook_demo.py` | Explicit qualification / research | Freeze source-only Rook inputs and supplied identities; never runs models or assimilation. |
| `query_companyyear_state.py` | Explicit qualification / research | Ask a retrieval-backed question against a saved CompanyYear run bundle. |
| `recover_scoped_claim_packets.py` | Explicit qualification / research | Reparse retained development responses without model calls or receipt mutation. |
| `recover_varied_change_questions.py` | Explicit qualification / research | Run only blocked varied-case questions on a final State dump clone, within original cap. |
| `render_trial_oauth_setup.py` | Explicit qualification / research | render trial oauth setup |
| `replay_state_embedding_comparison.py` | Explicit qualification / research | Replay a frozen comparison with exact retained OpenAI vectors; never calls a provider. |
| `replay_varied_change_proposals.py` | Explicit qualification / research | Provider-free admission/persistence replay of the original six State proposals. |
| `rook_demo_inputs.py` | Shared tool library | Evaluation-only fixed identity adapter using existing Evidence/registry contracts. |
| `run_25_signal_assay.py` | Explicit qualification / research | Run a frozen 25-signal Northstar Systems biography through Fyralis. |
| `run_answer_cohort_recovery.py` | Explicit qualification / research | Retest only the correction question on a preserved post-Learning checkpoint clone. |
| `run_answer_scope_validation.py` | Explicit qualification / research | Retest correction and source-audit questions on a post-Learning checkpoint clone. |
| `run_answerability_ablation.py` | Explicit qualification / research | Write the provider-free, equal-budget early answerability ablation receipt. |
| `run_assimilation_only_pilot_200.py` | Explicit qualification / research | One bounded live assimilation run over a retained input, without Learning. |
| `run_automatic_scientific_learning_live_canary.py` | Explicit qualification / research | Run one falsification-rich width-20 batch through automatic Scientific Learning. |
| `run_canonical_learning_20_canary.py` | Explicit qualification / research | Run one genuine width-20 natural-ingestion batch through canonical State and Learning. |
| `run_capability_shaped_prompt_assay.py` | Explicit qualification / research | Qualify the reviewer prompt candidate before any production prompt replacement. |
| `run_changing_company_story.py` | Explicit qualification / research | One bounded, gold-blind known-entity company-story qualification. |
| `run_changing_story_checkpoint.py` | Explicit qualification / research | Bounded evaluation-only continuation from the immutable passed B5 database dump. |
| `run_chronological_automatic_learning_live_canary.py` | Explicit qualification / research | Prove automatic Scientific Learning from naturally versioned current State. |
| `run_cloudflare_30_signal_retrieval_assay.py` | Explicit qualification / research | Run the sealed 30-signal Cloudflare forced-Retrieval qualification. |
| `run_codex_cli_smoke.py` | Explicit qualification / research | Run three explicit open-synthetic Codex CLI transport-smoke calls. |
| `run_company_demo_live_canary_v2_adjudication.py` | Explicit qualification / research | Adjudicate the immutable v2 demo canary after the negation-scoring correction. |
| `run_company_sources.py` | Current operation | Import, preflight, understand and query one sealed company snapshot. |
| `run_company_trial_handoff.py` | Explicit qualification / research | Activate and verify the local Slack/Notion company-trial handoff. |
| `run_companyyear_corpus.py` | Explicit qualification / research | Run one provider-shaped CompanyYear partition through the real Fyralis runtime. |
| `run_companyyear_learning_lifecycle_assay.py` | Explicit qualification / research | Qualify explicitly requested Learning lifecycle checkpoints over two three-record drains. |
| `run_complex_10_assay.py` | Explicit qualification / research | Run ten adversarial Northstar Systems signals through the governed Fyralis core loop. |
| `run_complex_20_assay.py` | Explicit qualification / research | Run twenty dependency-aware Northstar Systems signals through the Fyralis core loop. |
| `run_conditional_scope_diagnostic.py` | Explicit qualification / research | Localize why generic expansion activates the candidate prompt's EMEA condition. |
| `run_conditional_scope_full_diagnostic.py` | Explicit qualification / research | Run every frozen conditional-scope request without an early semantic stop. |
| `run_consequential_search_live_assay.py` | Explicit qualification / research | Prove one real reconciliation Search round followed by finalization. |
| `run_correction_followthrough.py` | Explicit qualification / research | Bounded native-correction continuation from the immutable story B5 checkpoint. |
| `qualify_assimilation_fail_fast.py` | Explicit qualification / research | Run bounded small-company native assimilation with source adjudication and provider-forbidden cold replay. |
| `run_current.py` | Current operation | Inspect or execute the supported shared-assimilation and independent-Learning paths. |
| `run_delta_first_persistence_diagnostic.py` | Explicit qualification / research | Test whether delta-first framing restores narrow writes without production mutation. |
| `run_dependency_live_embeddings.py` | Explicit qualification / research | Live dependency lifecycle probes with real State embeddings and immutable receipts. |
| `run_full_system_e2e_100.py` | Explicit qualification / research | Run the 100-signal full-system qualification in five batches of 20. |
| `run_fyralis_world_model_benchmark.py` | Explicit qualification / research | Run frozen world-model v1 through Fyralis, then optionally project and score it. |
| `run_general_state_holdout.py` | Explicit qualification / research | One frozen two-arm, twenty-trigger State assay; no Learning or automatic reruns. |
| `run_i0.py` | Frozen phase research | run i0 |
| `run_i1.py` | Frozen phase research | run i1 |
| `run_i2.py` | Frozen phase research | run i2 |
| `run_i3.py` | Frozen phase research | run i3 |
| `run_i4.py` | Frozen phase research | run i4 |
| `run_i5.py` | Frozen phase research | run i5 |
| `run_i6.py` | Frozen phase research | run i6 |
| `run_i7.py` | Frozen phase research | run i7 |
| `run_i8.py` | Frozen phase research | run i8 |
| `run_i9.py` | Frozen phase research | run i9 |
| `run_investigation_reference_repair_live_canary.py` | Explicit qualification / research | Run two exact State-plus-Investigation reference-repair cases through the real runtime. |
| `run_investigation_selectivity_assay.py` | Explicit qualification / research | Score the preserved CompanyYear run against provider-hidden selectivity labels. |
| `run_investigation_selectivity_live_assay.py` | Explicit qualification / research | Run a three-call live record/case/holding assay against the current Semantic contract. |
| `run_jira_trial_handoff.py` | Explicit qualification / research | Run the protected, explicitly activated Jira Cloud trial stages. |
| `run_jira_trial_scale_rehearsal.py` | Explicit qualification / research | Run the deterministic provider-free Jira trial scale rehearsal. |
| `run_learning_meaning_saved_packets.py` | Explicit qualification / research | Real Scientific Learning provider contract over three immutable story contexts; no writes. |
| `run_learning_reference_repair_assay.py` | Explicit qualification / research | Two explicitly authorized live repair calls; no full-story rerun or existing DB mutation. |
| `run_lifecycle_state_cleanliness_diagnostic.py` | Explicit qualification / research | Diagnose lifecycle-event versus clean current-State separation. |
| `run_live_retrieval_canary.py` | Explicit qualification / research | Run one capped live-model Search-to-cited-Answer canary over disposable PostgreSQL. |
| `run_long_plan_investigation_assay.py` | Explicit qualification / research | Qualify the exact CompanyYear long plan as State plus one Investigation. |
| `run_mandatory_investigation_assay.py` | Explicit qualification / research | Run the frozen mandatory in-call Investigation assessment gate. |
| `run_material_claim_live.py` | Explicit qualification / research | Bounded claim-fidelity assay; operational checks are not semantic qualification. |
| `run_memory_feedback_ablation.py` | Explicit qualification / research | Run the fixed-context Memory-feedback A/B/C ablation without canonical writes. |
| `run_multisource_automatic_learning_pilot_200.py` | Explicit qualification / research | Run a 200-signal multi-source pilot with automatic Scientific Learning. |
| `run_multisource_automatic_learning_scale_1000.py` | Explicit qualification / research | Run a 1,000-signal multi-source pilot with automatic Scientific Learning. |
| `run_object_belief_external_recovery_assay.py` | Explicit qualification / research | Qualify E014 recovery from the preserved wrong-owner E012 State. |
| `run_object_belief_reconciliation_shadow.py` | Explicit qualification / research | Run the frozen E001-E020 Object-belief reconciliation shadow gate. |
| `run_object_belief_root_assay.py` | Explicit qualification / research | Repeat root reconciliation decisions with exact known-good preceding State. |
| `run_object_dossier_p4_assay.py` | Explicit qualification / research | Run the capped P4 chronological-versus-Object-dossier live assay. |
| `run_object_evidence_retrieval_scale.py` | Explicit qualification / research | Run the provider-free Object-to-Evidence physical scale assay. |
| `run_persisted_scope_packets.py` | Explicit qualification / research | Frozen A/B full-provider-packet comparison; proposed operations only, no DB writes. |
| `run_positive_lifecycle_canary.py` | Explicit qualification / research | Run a deterministic positive Replace/Retire/Support lifecycle qualification. |
| `run_practical_company_story.py` | Explicit qualification / research | Resumable width-20 story with practical context, real embeddings and retained failures. |
| `run_public_company_retrieval_assay.py` | Explicit qualification / research | Run a retrieval-forced public-company Semantic Loop assay over disposable PostgreSQL. |
| `run_question_continuity_qa.py` | Explicit qualification / research | Consumer checks over a cloned persisted trajectory; never supplies ideal State or answers. |
| `run_real_core_loop.py` | Explicit qualification / research | Run a bounded disposable PostgreSQL core-loop assay with a selected provider. |
| `run_retention_forensics.py` | Explicit qualification / research | Reconstruct and ablate the preserved 50-signal retention failure without production wiring. |
| `run_retrieval_ablation.py` | Explicit qualification / research | Run one deterministic, provider-free Retrieval ablation and write its receipt. |
| `run_retrieval_scale.py` | Explicit qualification / research | Disposable 100k/100k indexed Retrieval functional scale proof. |
| `run_rook_demo.py` | Current operation | Resumable known-identity Rook runner. Default: offline preflight; live needs explicit budgets. |
| `run_rook_identity.py` | Explicit qualification / research | Source-only Rook identity pilot. No assimilation, State mutation, or evaluator catalog. |
| `run_scientific_learning_lifecycle_assay.py` | Explicit qualification / research | Qualify one challenge-first Scientific Learning revision with at most three live calls. |
| `run_scientific_learning_live_assay.py` | Explicit qualification / research | Run the frozen falsification-first Learning assay provider-free or with a bounded live model. |
| `run_scientific_learning_retained_shadow.py` | Explicit qualification / research | Run one bounded scientific Learning shadow over the retained 10k-signal database. |
| `run_scientific_learning_world_model.py` | Explicit qualification / research | Run the direct observed-State Scientific Learning corpus. |
| `run_scope_guard_adversarial_assay.py` | Explicit qualification / research | Evaluate the scope-guarded candidate on all eight reviewer adversarial cases. |
| `run_scoped_claim_packets.py` | Explicit qualification / research | Frozen development packets for scoped claims; classify Search as unfinished workflow. |
| `run_semantic_compiler_live_qualification.py` | Explicit qualification / research | Qualify the frozen semantic compiler cases with zero-call and bounded live gates. |
| `run_semantic_meaning_core.py` | Explicit qualification / research | Evaluation-only meaning contract assay; no database or State write path is composed. |
| `run_semantic_reconciliation_qualification.py` | Explicit qualification / research | Qualify declarative belief semantics separately from deterministic State compilation. |
| `run_semantic_temporal_packets.py` | Explicit qualification / research | Proposal-only temporal controls using the original complete Assimilation packets. |
| `run_shadow_learning_analogous_live_canary.py` | Explicit qualification / research | Run the five-call, non-writing H4 analogous-Object shadow Learning canary. |
| `run_shadow_learning_connected_live_canary.py` | Explicit qualification / research | Run the five-call, non-writing H3 connected-Object shadow Learning canary. |
| `run_shadow_learning_live_canary.py` | Explicit qualification / research | Run the five-call, non-writing live canary for shadow Learning proposals. |
| `run_shadow_learning_loop_assay.py` | Explicit qualification / research | Run the provider-free, non-writing Shadow Learning Loop qualification. |
| `run_signal_semantics_plurality.py` | Explicit qualification / research | Run the frozen signal-semantics/plurality reconciliation gate. |
| `run_source_trial.py` | Explicit qualification / research | Run explicitly selected, bounded Slack/Notion trial stages. |
| `run_state_admission_context_competition.py` | Explicit qualification / research | Diagnose whether mixed batch context destabilizes consequential State admission. |
| `run_state_extension_repair_assay.py` | Explicit qualification / research | Repeat the exact B58C12 predecessor-support repair boundary. |
| `run_state_first_company_state_assay.py` | Explicit qualification / research | Run the capped paired State-first assay with and without read-only Company State. |
| `run_state_first_longitudinal_assay.py` | Explicit qualification / research | Run a fresh 50-signal longitudinal Object-State assay in batches of exactly ten. |
| `run_state_history_automatic_oracle_assay.py` | Explicit qualification / research | Compare automatic same-Object history with the frozen oracle trajectory. |
| `run_state_history_direct_read_assay.py` | Explicit qualification / research | Measure bounded same-Object State-history reads before considering another index. |
| `run_state_history_discovery_assay.py` | Explicit qualification / research | Run the provider-free same-Object State-history discovery experiment. |
| `run_state_history_h4_adjudication.py` | Explicit qualification / research | Adjudicate the immutable H4 v2 outputs under input-conditioned correctness. |
| `run_state_history_h7_adjudication.py` | Explicit qualification / research | Adjudicate the immutable H7 v2 live receipt against longitudinal invariants. |
| `run_state_history_longitudinal_assay.py` | Explicit qualification / research | Run H7's 50-signal automatic State-history longitudinal qualification. |
| `run_state_history_oracle_live_assay.py` | Explicit qualification / research | Run the authorized capped four-arm State-history oracle comparison. |
| `run_state_history_oracle_projection.py` | Explicit qualification / research | Build a provider-free four-arm preflight for the State-history oracle projection. |
| `run_state_history_runtime_integration_assay.py` | Explicit qualification / research | Issue the provider-free H3 history-projection and lineage receipt. |
| `run_state_history_synthesis_routing_assay.py` | Explicit qualification / research | Factor historical-State synthesis and downstream decisions in one bounded assay. |
| `run_state_history_synthesis_routing_reliability_assay.py` | Explicit qualification / research | Run a broader frozen reliability gate for oracle-supplied historical State. |
| `run_state_only_companyyear_650.py` | Explicit qualification / research | Qualify temporal State-only CompanyYear maintenance on a 650-signal prefix. |
| `run_state_only_normal_live_canary.py` | Explicit qualification / research | Run the frozen eight-call live canary for State-only normal assimilation. |
| `run_state_origin_20_live.py` | Explicit qualification / research | One authorized width-20 State-origin/claim-fidelity assay; never a scale runner. |
| `run_state_question_continuity.py` | Explicit qualification / research | Bounded source-to-persisted-State trajectories; gold never enters the runtime. |
| `run_story_stage_continuation.py` | Explicit qualification / research | Resume the paired story at a passed State boundary; record question failures separately. |
| `run_trial_credentials.py` | Explicit qualification / research | Store or verify trial provider credentials without command-line secret values. |
| `run_trial_onboarding.py` | Explicit qualification / research | run trial onboarding |
| `run_typed_state_projection_adversarial_assay.py` | Explicit qualification / research | Evaluate typed State projection v2 on all eight reviewer adversarial cases. |
| `run_typed_state_projection_diagnostic.py` | Explicit qualification / research | Evaluate typed current-State projection across six lifecycle frames. |
| `run_typed_state_projection_v2_diagnostic.py` | Explicit qualification / research | Evaluate deterministic lifecycle action and current-State projection across six frames. |
| `run_typed_state_prompt_production_integration.py` | Explicit qualification / research | Prove the v21 runtime cutover against the exact passing live prompt bytes. |
| `run_varied_change_validation.py` | Explicit qualification / research | Three bounded source-to-State-to-answer lifecycle probes; no runtime changes. |
| `run_world_model_benchmark.py` | Explicit qualification / research | run world model benchmark |
| `run_world_model_prompt_comparison.py` | Explicit qualification / research | Frozen, evaluation-only prompt comparison: eight cases, two arms, sixteen calls maximum. |
| `scoped_claim_prototype.py` | Shared tool library | Evaluation-only scoped meaning compiler. No database or production wiring. |
