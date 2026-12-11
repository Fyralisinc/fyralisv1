.PHONY: setup format lint typecheck architecture contracts test migrate check test-current test-all test-unit test-historical test-demo package-check consolidation-check setup format lint typecheck architecture contracts test migrate check test-current test-all test-unit test-historical test-demo package-check release-contracts release-check release-candidate deployment-check long-horizon-corpus

setup:
	uv sync --all-groups

format:
	uv run ruff format src fyralis_evaluation tests scripts demo plugins/web/python/src plugins/whatsapp/python/src plugins/sap_b1/python/src
	uv run ruff check --fix src fyralis_evaluation tests scripts demo plugins/web/python/src plugins/whatsapp/python/src plugins/sap_b1/python/src

lint:
	PYTHONPATH=src:. uv run ruff format --check src fyralis_evaluation tests scripts demo plugins/web/python/src plugins/whatsapp/python/src plugins/sap_b1/python/src
	PYTHONPATH=src:. uv run ruff check src fyralis_evaluation tests scripts demo plugins/web/python/src plugins/whatsapp/python/src plugins/sap_b1/python/src

typecheck:
	PYTHONPATH=src:. uv run mypy

architecture: active-paths-check
	PYTHONPATH=src:. uv run python scripts/check_architecture.py

contracts:
	PYTHONPATH=src:. uv run python scripts/check_contract_snapshot.py

# Smallest cloud prerequisite. This does not qualify the complete ERP core.
.PHONY: test-erp-core-phase1
test-erp-core-phase1:
	PYTHONPATH=src:. .venv/bin/python deploy/local/erp-core/run.py -- \
	  .venv/bin/python -m pytest -q --tb=short --show-capture=no \
	  tests/connectors/test_erp_synthetic.py \
	  tests/connectors/test_erp_acquisition_postgres.py

test: test-current

.PHONY: test-gateway-contracts
test-gateway-contracts: consolidation-check
	PYTHONPATH=src:. .venv/bin/python -m pytest -x --tb=short \
	  tests/gateway/test_contracts.py tests/gateway/test_native_application.py \
	  tests/product/test_workspace_actions.py::test_same_chat_native_review_confirmation_and_monitor_outcome

.PHONY: test-gateway-channel-core test-gateway-web test-gateway-whatsapp test-gateway-source-sap test-gateway-packaging test-gateway-integrated test-gateway-boundaries test-gateway-current
test-gateway-channel-core: consolidation-check
	PYTHONPATH=src:. .venv/bin/python -m pytest -x --tb=short \
	  tests/gateway/test_channel_core.py tests/gateway/test_adoption.py

test-gateway-web: consolidation-check
	PYTHONPATH=src:. .venv/bin/python -m pytest -x --tb=short \
	  tests/gateway/test_web.py \
	  tests/product/test_ask_http.py tests/product/test_ask_threads.py \
	  tests/product/test_ask_delivery_authority.py tests/product/test_browser_session.py

test-gateway-whatsapp: test-whatsapp-workspace
	PYTHONPATH=src:. .venv/bin/python -m pytest -x --tb=short \
	  tests/gateway/test_whatsapp.py tests/gateway/test_work_review.py

test-gateway-source-sap: consolidation-check
	PYTHONPATH=src:. .venv/bin/python -m pytest -p tests.connectors.test_sap_b1_acquisition_postgres -x --tb=short \
	  tests/gateway/test_source_sap.py \
	  tests/connectors/test_sap_b1_acquisition_postgres.py::test_receipt_persisted_recovery_skips_unavailable_raw_reader \
	  tests/connectors/test_sap_b1_acquisition_postgres.py::test_alt02_exact_bytes_own_native_progress_not_callback_metadata \
	  tests/deployment/test_sap_b1_runtime.py::test_configured_cli_runs_actual_role_once_with_source_identity_and_cleanup \
	  tests/deployment/test_sap_b1_runtime.py::test_lazy_adapter_refusal_and_explicit_correction_reaches_selected_callback \
	  tests/connectors/test_sap_b1_cutover_postgres.py::test_cutover_operator_refusal_has_no_mutation_and_same_assessment_corrects \
	  tests/connectors/test_sap_b1_cutover_postgres.py::test_four_resource_loss_member_refusal_corrected_cutover_and_strictly_newer_sl_rollback

test-gateway-packaging: consolidation-check
	CODEX_CLI_PATH=/usr/bin/false PYTHONPATH=src:. .venv/bin/python -m pytest -x --tb=short \
	  tests/gateway/test_packaging.py tests/gateway/test_release_bundle.py \
	  tests/product/test_company_release.py \
	  tests/product/test_workflow_workspace_browser_contract.py
	CODEX_CLI_PATH=/usr/bin/false PYTHONPATH=src:. .venv/bin/python -m pytest -x --tb=short \
	  tests/execution/test_qualification_dependencies.py

.PHONY: gateway-static test-gateway-installed
gateway-static:
	.venv/bin/python -m pytest -q tests/gateway/test_architecture.py
	.venv/bin/python -m ruff check src/fyralis/gateway src/fyralis/product/gateway_application.py src/fyralis/ingestion/gateway_application.py src/fyralis/app/gateway_runtime.py src/fyralis/app/source_gateway_runtime.py plugins/web/python/src plugins/whatsapp/python/src plugins/sap_b1/python/src tests/gateway tests/e2e/test_gateway_core_journey.py scripts/gateway_plugin_build.py scripts/build_gateway_bundle.py scripts/check_gateway_installed.py
	.venv/bin/python -m ruff format --check src/fyralis/gateway src/fyralis/product/gateway_application.py src/fyralis/ingestion/gateway_application.py src/fyralis/app/gateway_runtime.py src/fyralis/app/source_gateway_runtime.py plugins/web/python/src plugins/whatsapp/python/src plugins/sap_b1/python/src tests/gateway tests/e2e/test_gateway_core_journey.py scripts/gateway_plugin_build.py scripts/build_gateway_bundle.py scripts/check_gateway_installed.py
	.venv/bin/python -m mypy --strict --follow-imports=silent src/fyralis/gateway src/fyralis/product/gateway_application.py src/fyralis/ingestion/gateway_application.py src/fyralis/app/gateway_runtime.py src/fyralis/app/source_gateway_runtime.py plugins/web/python/src plugins/whatsapp/python/src plugins/sap_b1/python/src

test-gateway-installed: test-gateway-packaging
	.venv/bin/python scripts/check_gateway_installed.py

test-gateway-integrated: consolidation-check test-sap-state-refresh
	PYTHONPATH=src:. .venv/bin/python -m pytest -x --tb=short -s \
	  tests/execution/test_required_decisions.py tests/e2e/test_gateway_core_journey.py \
	  tests/e2e/test_sap_b1_ceo_company.py

.PHONY: test-sap-state-refresh
test-sap-state-refresh: consolidation-check
	CODEX_CLI_PATH=/usr/bin/false PYTHONPATH=src:. .venv/bin/python -m pytest -x --tb=short \
	  tests/app/test_sap_b1_reconciliation_scope.py \
	  tests/workflows/test_recovered_processing_coverage.py::test_native_shared_runner_completes_explicit_recovery_and_idle_replay \
	  tests/workflows/test_coverage_authorization_work.py \
	  tests/app/test_sap_b1_authority_postgres.py::test_sap_guard_forward_migration_preserves_old_body_and_invoker \
	  tests/app/test_joint_identity_state.py::test_joint_terminal_writes_state_in_one_model_stage_and_replays \
	  tests/app/test_joint_identity_state.py::test_preissued_exact_owner_stages_identity_and_state_together \
	  tests/app/test_joint_identity_state.py::test_joint_terminal_restart_preserves_identity_and_state

test-gateway-boundaries: consolidation-check
	PYTHONPATH=src:. .venv/bin/python -m pytest -x --tb=short \
	  tests/gateway/test_contracts.py tests/gateway/test_native_application.py \
	  tests/gateway/test_channel_core.py tests/gateway/test_adoption.py \
	  tests/gateway/test_web.py \
	  tests/gateway/test_whatsapp.py tests/gateway/test_work_review.py \
	  tests/product/test_ask_http.py tests/product/test_ask_threads.py \
	  tests/product/test_ask_delivery_authority.py tests/product/test_browser_session.py \
	  tests/product/test_app_assignment_handoffs.py::test_assignment_authority_recovery_checks_capacity_before_native_resume \
	  tests/execution/test_goal_pursuit_execution_contract.py::test_pause_resume_never_replenishes_capacity

# Retained current native gates run once as shared Make prerequisites. The new
# boundary gate avoids duplicating the original 89-case/four-edge obligation.
test-gateway-current: test-consolidation-behaviors test-whatsapp-workspace test-gateway-boundaries test-gateway-source-sap test-gateway-packaging test-gateway-integrated gateway-static test-gateway-installed

.PHONY: active-paths-check test-learning-delivery-active

active-paths-check:
	python3 scripts/check_active_paths.py

consolidation-check: active-paths-check
	python3 scripts/check_consolidation_preservation.py

# Positive local pilot transfer checks. The historical mixed permission cases stay separate.
.PHONY: test-r14-pilot-transfer
test-r14-pilot-transfer: consolidation-check
	PYTHONDONTWRITEBYTECODE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONPATH=src:. $(PILOT_PYTHON) -m pytest -x --tb=short \
	tests/execution/test_database_history_compaction.py \
	tests/execution/test_workflow_authoring_store.py::test_method_journal_reopens_legacy_and_compact_revisions \
	tests/app/test_learning_scheduler_capacity.py \
	tests/app/test_background_learning.py::test_grouping_during_learning_claim_preserves_exact_members_on_restart \
	tests/app/test_background_learning.py::test_concurrent_grouping_and_singleton_completion_leave_one_receipt \
	tests/app/test_background_learning.py::test_reopened_learning_claim_resumes_after_restart_with_newer_completion \
	tests/app/test_background_learning.py::test_real_ingestion_five_batches_then_learning_and_pending_tail \
	tests/app/test_background_learning.py::test_fifth_batch_triggers_once_and_restart_keeps_cadence \
	tests/app/test_learning_worker_backlog.py::test_later_time_pause_resumes_exact_pass_without_revisiting_completed_prefix \
	tests/app/test_learning_worker_backlog.py::test_drains_all_frozen_state_and_replays_every_pass \
	tests/goals/test_person_goal_service.py::test_submitted_publication_recovers_without_another_model_call \
	tests/workflows/test_reconciliation.py::test_source_revision_waits_for_old_head_assimilation_then_reselects_impacts \
	tests/workflows/test_reconciliation.py::test_crash_after_semantic_commit_replays_exact_attempt_without_duplicate_effect \
	tests/connectors/test_trial_observation_spool.py::test_seal_retry_retires_duplicates_and_reopens_original_observation \
	tests/connectors/test_slack_governed_acquisition.py::test_restart_after_raw_custody_does_not_refetch \
	tests/connectors/test_notion_governed_acquisition.py::test_governed_notion_restart_after_custody_does_not_refetch \
	tests/connectors/test_jira_governed_acquisition.py::test_restart_after_custody_discovers_comments_without_refetch \
	tests/app/test_source_trial_postgres.py::test_trial_import_replays_with_exact_bindings_routes_and_content_free_receipt \
	tests/app/test_jira_trial_import_postgres.py::test_jira_import_replays_with_exact_issue_project_actor_bindings \
	tests/app/test_jira_trial_import_postgres.py::test_jira_import_resumes_after_interruption_and_concurrent_replay \
	tests/app/test_database_transactions.py \
	tests/app/test_shared_identity_batch.py::test_restart_after_accepted_checkpoint_does_not_duplicate_effects \
	'tests/system/test_connected_company_flow.py::test_source_learning_goal_ask_share_one_native_company_and_recover[positive]' \
	tests/product/test_unified_ask.py::test_host_loss_after_native_report_recovers_exact_answer_without_another_model_call \
	tests/product/test_unified_ask.py::test_stale_report_basis_is_corrected_in_place_without_regenerating_answer \
	tests/product/test_unified_ask.py::test_same_report_from_two_signed_hosts_has_one_durable_effect \
	tests/product/test_goal_audit_arrival.py \
	tests/product/test_goal_work_process_recovery.py::test_committed_simulator_action_survives_worker_process_kill \
	tests/execution/test_parallel_read_join.py \
	tests/execution/test_work_context_capacity.py::test_many_native_results_fit_without_discarding_history \
	tests/execution/test_modular_maintained_work.py::test_native_worker_keeps_supplier_report_current_with_original_mandate \
	'tests/execution/test_modular_teaching.py::test_app_capture_native_state_learning_same_capability_and_held_out_transfer[positive]' \
	tests/execution/test_modular_origins.py::test_request_native_assess_commit_launch_corrected_defaults_report_accept_and_replay \
	tests/product/test_goal_work_boundary_recovery.py::test_pause_winning_race_preserves_wait_then_source_closes_original_link \
	tests/goals/test_goal_outcome_service.py::test_concurrent_completion_preserves_newer_head \
	tests/execution/test_work_scan_progress.py::test_cold_dispatch_rechecks_own_condition_when_condition_page_points_elsewhere \
	tests/execution/test_work_scan_progress.py::test_fault_in_first_dispatch_keeps_same_page_tail_eligible \
	tests/execution/test_work_history_indexes.py \
	tests/execution/test_goal_work_loop_gate.py::test_parallel_core_gate_runs_every_collected_node_and_finishes_cleanup \
	tests/execution/test_qualification_dependencies.py::test_gate_covers_relative_import_helpers_and_changes_their_closure

# Complex positive cases from the R14 behavior reconciliation.
.PHONY: test-r14-pilot-complex
test-r14-pilot-complex: consolidation-check
	PYTHONDONTWRITEBYTECODE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONPATH=src:. $(PILOT_PYTHON) -m pytest -x --tb=short \
	tests/app/test_r14_assimilation_revision_recovery.py \
	tests/app/test_r14_intake_recovery.py \
	tests/app/test_r14_learning_interruption.py \
	tests/app/test_shared_identity_journal.py \
	tests/app/test_database_transactions.py::test_goal_work_handoff_and_closure_recover_through_host_pool \
	tests/goals/test_learning_publication_review.py::test_worker_restart_continues_claimed_publication_review \
	tests/goals/test_goal_store.py::test_current_goal_head_cost_is_independent_of_history \
	tests/goals/test_goal_learning.py::test_goal_oriented_learning_claim_uses_its_existing_pool_connection \
	tests/objects/test_binding_pool.py \
	tests/goals/test_goal_store.py::test_mid_publication_database_failure_rolls_back_and_retry_preserves_sequence \
	tests/product/test_goal_notification_reads.py \
	tests/product/test_committed_work_reply.py \
	tests/product/test_work_slack_reply_recovery.py \
	tests/product/test_unified_ask.py::test_same_report_from_two_signed_hosts_has_one_durable_effect \
	tests/product/test_goal_audit_arrival.py \
	tests/product/test_goal_work_loop_journey.py::test_serialization_abort_replays_complete_handoff_on_original_assignment \
	tests/product/test_goal_work_loop_journey.py::test_committed_pursuit_close_recovers_lost_response \
	tests/product/test_goal_work_recovery_journey.py::test_cold_committed_goal_verification_resumes_without_repeating_read \
	tests/execution/test_maintenance_proof_expiry.py \
	tests/execution/test_wide_work_composition.py \
	tests/execution/test_work_queue_waves.py \
	tests/execution/test_work_connector_disconnect.py \
	tests/execution/test_parallel_read_join.py \
	tests/system/test_connector_learning_ask.py \
	tests/system/test_signed_ask_search_stress.py \
	'tests/execution/test_workflow_selected_recovery.py::test_missing_case_input_and_lost_issuance_recover_same_selected_method[positive]' \
	'tests/system/test_connected_company_flow.py::test_source_learning_goal_ask_share_one_native_company_and_recover[positive]'

.PHONY: alp-644-work-check
alp-644-work-check:
	PYTHONPATH=src:. $(PILOT_PYTHON) scripts/qualify_goal_work_loop.py --alp-644 --receipts "$(RECEIPTS)"

.PHONY: test-learning-source-reads
test-learning-source-reads: consolidation-check
	PYTHONDONTWRITEBYTECODE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONPATH=src:. $(PILOT_PYTHON) -m pytest --tb=short \
	  tests/retrieval/test_source_reference_contract.py \
	  tests/retrieval/test_learning_source_feedback.py \
	  tests/retrieval/test_source_lookup_work.py \
	  tests/answering/test_product_exact_sources.py \
	  tests/semantic_loop/test_learning_source_read_contract.py \
	  tests/semantic_loop/test_learning_source_identity_contract.py \
	  tests/semantic_loop/test_learning_standalone_source_feedback.py \
	  tests/semantic_loop/test_learning_standalone_read_contract.py \
	  tests/semantic_loop/test_learning_conversation_reads.py \
	  tests/providers/test_learning_instruction_owner.py \
	  tests/providers/test_learning_native_host_fault_contract.py::test_existing_prepare_and_search_host_fault_controls \
	  tests/providers/test_learning_native_host_fault_contract.py::test_invalid_trusted_material_view_aborts_before_model_feedback \
	  tests/providers/test_learning_native_host_fault_contract.py::test_bad_model_arguments_can_correct_without_host_abort

# Provider-free deadline/ordinary continuation and genuine fault/budget holds.
.PHONY: test-learning-deadline-recovery
test-learning-deadline-recovery: consolidation-check
	PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:. $(PILOT_PYTHON) -m pytest -x --tb=short \
	  tests/app/test_learning_continuation_work.py \
	  tests/providers/test_learning_accounting_handoff.py \
	  tests/providers/test_learning_question_contacts.py \
	  tests/providers/test_learning_phase_deadlines.py \
	  tests/providers/test_learning_graceful_budget_stop.py \
	  tests/providers/test_learning_contact_control.py \
	  tests/app/test_learning_deadline_continuation.py \
	  tests/app/test_learning_pending_recovery_contract.py::test_earlier_pending_pass_recovers_once_after_later_research_and_cold_replays \
	  tests/app/test_learning_worker_backlog.py \
	  tests/app/test_pilot_automation.py \
	  tests/semantic_loop/test_native_learning_pass.py::test_actual_mcp_question_contacts_preserve_whole_pass \
	  tests/providers/test_learning_native_host_fault_contract.py \
	  tests/providers/test_conversation_usage.py

# Functional measurement controls are separate from retained-data performance acceptance.
.PHONY: test-learning-host-measurement qualify-learning-host
LEARNING_HOST_EVIDENCE ?= artifacts/complete-learning-host-gate-20261103/qualification.json
LEARNING_HOST_RUNTIME ?= .

test-learning-host-measurement: consolidation-check
	PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:. $(PILOT_PYTHON) -m pytest -x --tb=short \
	  tests/providers/test_learning_host_qualification.py \
	  tests/providers/test_learning_qualification_harness.py

# Required for a Learning host-performance qualification. Missing or partial proof is failure.
# Does not run a model, resume Alpen, mutate a DB or claim functional promotion is performance proof.
qualify-learning-host: consolidation-check
	python3 scripts/check_learning_host_qualification.py \
	  --evidence "$(LEARNING_HOST_EVIDENCE)" --runtime-root "$(LEARNING_HOST_RUNTIME)"

.PHONY: test-learning-host-latency-repair
test-learning-host-latency-repair: consolidation-check
	PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:. $(PILOT_PYTHON) -m pytest -x --tb=short \
	  tests/semantic_loop/test_learning_provider_inquiry_batches.py \
	  tests/semantic_loop/test_learning_authorization_batching.py \
	  tests/semantic_loop/test_learning_source_page_batches.py \
	  tests/semantic_loop/test_capability_verified_receipts.py \
	  tests/retrieval/test_notion_lookup_work.py \
	  tests/semantic_loop/test_learning_authorization_work.py::test_grouped_capability_readback_and_goal_inputs_recheck_uncited_sources \
	  tests/capabilities/test_cross_cycle_admission.py::test_local_graph_rejection_precedes_historical_basis_and_new_write \
	  tests/execution/test_work_boundary_regressions.py::test_recursive_currentness_releases_connections_before_child_reads \
	  tests/execution/test_work_boundary_regressions.py::test_episode_only_grandchild_progress_preserves_compatible_parent_currentness \
	  tests/semantic_loop/test_learning_lookup_input_contract.py::test_initial_inquiry_input_revocation_denies_then_restores_publication_and_cold_replay \
	  tests/semantic_loop/test_learning_lookup_input_contract.py::test_lookup_only_inquiry_input_revocation_denies_then_restores_publication_and_cold_replay

# Structural owner controls use generated work bounds and native scripted consumers; no inference.
.PHONY: test-structural-host-work
test-structural-host-work: consolidation-check
	PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:. $(PILOT_PYTHON) -m pytest -x --tb=short \
	  tests/semantic_loop/test_capability_graph_work.py \
	  tests/semantic_loop/test_capability_verified_receipts.py \
	  tests/semantic_loop/test_learning_authorization_batching.py \
	  tests/semantic_loop/test_learning_authorization_work.py \
	  tests/capabilities/test_reviewed_successor.py::test_reviewed_successor_clears_staleness_then_new_revision_invalidates_again \
	  tests/app/test_state_original_batching.py \
	  tests/providers/test_native_projection_work.py \
	  tests/app/test_state_original_selection.py \
	  tests/providers/test_state_originals_native.py \
	  tests/app/test_state_original_selection_postgres.py \
	  tests/app/test_identity_occurrence_choices.py::test_native_ambiguous_mention_choices_correct_publish_and_cold_replay \
	  tests/providers/test_product_preparation_owner.py \
	  tests/goals/test_goal_question_preparation_handoff.py \
	  tests/goals/test_goal_callback_read_boundaries.py \
	  tests/answering/test_product_context_budget.py::test_new_search_facet_keeps_relevance_through_merge_and_overflow

# Recursive Learning inputs share fresh source/State unions before returning authority.
.PHONY: test-learning-authorization-batching
test-learning-authorization-batching: consolidation-check
	PYTHONPATH=src:. uv run python -m pytest -q \
	  tests/semantic_loop/test_learning_authorization_batching.py \
	  tests/semantic_loop/test_learning_authorization_work.py \
	  tests/semantic_loop/test_learning_lookup_input_contract.py \
	  tests/providers/test_shared_learning_native_hardening.py::test_shared_sdk_learning_capability_gap_next_and_fresh_cold_replay

# Real Goal ports, prior-original handoff and current authorization after waits/saves.
.PHONY: test-goal-read-ownership
test-goal-read-ownership: consolidation-check
	PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:. $(PILOT_PYTHON) -m pytest -x --tb=short \
	  tests/goals/test_goal_read_ownership.py \
	  tests/goals/test_goal_source_handoff.py \
	  tests/goals/test_goal_callback_read_boundaries.py \
	  tests/goals/test_goal_question_preparation_handoff.py \
	  tests/providers/test_goal_prior_original.py \
	  tests/providers/test_goal_reference_continuity.py \
	  tests/providers/test_goal_object_reference_continuity.py \
	  tests/providers/test_native_goal_hardening.py \
	  tests/providers/test_shared_learning_native_hardening.py::test_shared_sdk_learning_capability_gap_next_and_fresh_cold_replay

# Provider-free pilot controls; never starts an intake or live model worker.
PILOT_PYTHON ?= python3

.PHONY: test-ask-selection-attribution
test-ask-selection-attribution: consolidation-check
	PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:. $(PILOT_PYTHON) -m pytest -x --tb=short \
	  tests/semantic_loop/test_comparison_content_coverage.py \
	  tests/semantic_loop/test_state_identity_support.py \
	  tests/semantic_loop/test_state_identity_support_admission.py \
	  tests/semantic_loop/test_state_owner_self_reference.py \
	  tests/answering/test_product_context_budget.py
.PHONY: test-pilot-settings
test-pilot-settings: consolidation-check
	PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:. $(PILOT_PYTHON) -m pytest -x --tb=short \
	  tests/app/test_runtime_settings.py \
	  tests/app/test_pilot_automation.py \
	  tests/app/test_settings_entrypoint.py \
	  tests/product/test_runtime_settings.py \
	  tests/product/test_configured_ask.py \
	  tests/product/test_pilot_settings_wiring.py \
	  tests/product/test_capability_pilot_settings.py \
	  tests/execution/test_preparation_defaults.py \
	  tests/providers/test_configured_native_limits.py

# Semantic authors select meaning; existing hosts bind publication/execution metadata.
# Native scripted proof only. No paid call or paused company run is authorized.
.PHONY: test-model-host-ownership
test-model-host-ownership: consolidation-check architecture contracts
	PYTHONPATH=src:. uv run pytest -x --tb=short \
	  tests/providers/test_model_host_ownership.py \
	  tests/providers/test_host_owned_learning_native.py \
	  tests/providers/test_host_owned_goal_acquisition.py \
	  tests/providers/test_learning_capability_authoring_contract.py \
	  tests/providers/test_learning_support_continuity.py \
	  tests/providers/test_shared_learning_native_hardening.py \
	  tests/providers/test_goal_reference_continuity.py \
	  tests/providers/test_goal_source_prerequisites.py \
	  tests/providers/test_native_goal_hardening.py \
	  tests/goals/test_unified_goal_reasoning.py \
	  tests/goals/test_person_goal_core.py \
	  tests/goals/test_goal_review_core.py \
	  tests/semantic_loop/test_learning_standalone_read_contract.py \
	  tests/providers/test_learning_read_boundary.py \
	  tests/retrieval/test_source_scope_identity.py \
	  tests/semantic_loop/test_learning_saved_model_flow.py \
	  tests/providers/test_learning_qualification_harness.py::test_frozen_harness_reconstructs_saved_model_flow_replays_then_retires \
	  tests/providers/test_goal_next_answer.py \
	  tests/providers/test_goal_outcome_answer.py \
	  tests/goals/test_goal_outcome_service.py::test_atomic_expectation_assessment_feedback_and_replay \
	  tests/app/test_learning_identity_evidence_seeking.py::test_worker_native_search_read_rejection_correction_and_acknowledgment \
	  tests/app/test_learning_identity_evidence_seeking.py::test_acquired_document_entitlement_is_rechecked_at_every_boundary \
	  tests/execution/test_work_provider.py \
	  tests/execution/test_runner.py \
	  tests/execution/test_handoffs.py \
	  tests/capabilities/test_core.py
	PYTHONPATH=src:. uv run pytest -x --tb=short tests/capabilities/test_partial_alpen.py
	PYTHONPATH=src:. uv run pytest -x --tb=short \
	  tests/capabilities/test_inquiry_loop.py::test_gap_question_human_intake_capability_revision_and_reassessment \
	  tests/architecture/test_consolidation_preservation.py

# Actual SDK contract delivery/correction/publication; paid qualification is separate.
.PHONY: test-learning-model-contract
test-learning-model-contract: consolidation-check
	PYTHONPATH=src:. uv run pytest -x --tb=short \
	  tests/semantic_loop/test_learning_first_attempt_contract.py \
	  tests/semantic_loop/test_learning_combined_argument_repair.py \
	  tests/semantic_loop/test_learning_publication_prerequisites.py \
	  tests/providers/test_learning_native_host_fault_contract.py \
	  tests/providers/test_learning_capability_authoring_contract.py \
	  tests/providers/test_conversation_usage.py

# Current company lifecycle and saved-decision handoff; scripted transports, native stores.
.PHONY: test-active-company-flow
test-active-company-flow: consolidation-check
	PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:. $(PILOT_PYTHON) -m pytest -x --tb=short \
	  tests/product/test_ask_qualification_stream.py \
	  tests/system/test_connected_company_flow.py \
	  tests/providers/test_local_observation_choices.py \
	  tests/providers/test_learning_semantic_support.py \
	  tests/product/test_saved_goal_decision_content.py \
	  tests/product/test_saved_goal_assessment_ask.py

# Known Learning audit obligations, actual SDK paths, harness and cold replay.
# Provider-free only; completion does not authorize a paid run.
.PHONY: test-learning-audit
test-learning-audit: consolidation-check architecture contracts
	PYTHONPATH=src:. uv run mypy \
	  src/fyralis/semantic_loop/types.py \
	  src/fyralis/semantic_loop/runtime.py \
	  src/fyralis/semantic_loop/prompts.py \
	  src/fyralis/semantic_loop/goal_gap_admission.py \
	  src/fyralis/providers/goal_gap_wire.py \
	  src/fyralis/app/goal_gaps.py \
	  src/fyralis/app/goal_next.py \
	  src/fyralis/app/goal_reasoning.py \
	  src/fyralis/answering/service.py \
	  src/fyralis/answering/goal_gap_store.py \
	  src/fyralis/app/learning_worker.py \
	  src/fyralis/semantic_loop/learning.py \
	  src/fyralis/semantic_loop/learning_pending.py \
	  src/fyralis/semantic_loop/learning_work.py \
	  src/fyralis/providers/ask_responses.py \
	  src/fyralis/semantic_loop/learning_assessment.py \
	  src/fyralis/semantic_loop/capabilities.py \
	  src/fyralis/semantic_loop/scientific_learning.py \
	  src/fyralis/semantic_loop/learning_compat.py \
	  src/fyralis/providers/learning_wire.py \
	  src/fyralis/providers/learning_material.py \
	  src/fyralis/providers/capability_wire.py \
	  src/fyralis/providers/codex_cli.py \
	  src/fyralis/providers/conversation_usage.py \
	  src/fyralis/evidence/postgres.py \
	  src/fyralis/evidence/document_store.py \
	  src/fyralis/providers/question_quotes.py \
	  src/fyralis/providers/goal_next_wire.py
	PYTHONPATH=src:. uv run pytest --tb=short \
	  tests/app/test_learning_compact_inspection.py \
	  tests/semantic_loop/test_learning_current_dispatch.py \
	  tests/semantic_loop/test_learning_selection_owner.py \
	  tests/semantic_loop/test_learning_correction_custody.py \
	  tests/semantic_loop/test_learning_provider_refusal_checkpoint.py \
	  tests/providers/test_learning_normal_terminal.py \
	  tests/app/test_learning_normal_terminal.py \
	  tests/providers/test_learning_review_choices.py \
	  tests/providers/test_learning_instruction_owner.py \
	  tests/providers/test_terminal_process_completion.py \
	  tests/answering/test_feedback_visibility_work.py \
	  tests/semantic_loop/test_learning_authorization_work.py \
	  tests/semantic_loop/test_learning_authorization_batching.py \
	  tests/product/test_saved_goal_assessment_ask.py \
	  tests/capabilities/test_learning_semantic_contract.py \
	  tests/providers/test_learning_semantic_publication.py \
	  tests/providers/test_learning_semantic_transport.py \
	  tests/providers/test_learning_operational_invariants.py \
	  tests/providers/test_learning_input_work.py \
	  tests/providers/test_goal_reference_continuity.py \
	  tests/providers/test_learning_support_continuity.py \
	  tests/providers/test_goal_source_prerequisites.py \
	  tests/semantic_loop/test_state_context_codec.py \
	  tests/semantic_loop/test_native_goal_state_selection.py \
	  tests/providers/test_native_goal_hardening.py \
	  tests/providers/test_shared_learning_native_hardening.py \
	  tests/providers/test_goal_gap_grounding_projection.py \
	  tests/goals/test_goal_gap_grounding_flow.py \
	  tests/providers/test_learning_retirement_diagnostics.py \
	  tests/goals/test_goal_gap_failure_diagnostics.py \
	  tests/providers/test_learning_publication_handoff_core.py \
	  tests/goals/test_unified_goal_reasoning.py \
	  tests/goals/test_pending_learning_goal_reasoning.py \
	  tests/providers/test_ask_responses.py::test_source_navigation_reserves_a_read_without_truncating_originals \
	  tests/semantic_loop/test_learning_bounded_coverage.py \
	  tests/providers/test_learning_qualification_harness.py \
	  tests/semantic_loop/test_learning_saved_model_flow.py \
	  tests/capabilities/test_learning_coverage_records.py \
	  tests/semantic_loop/test_learning_source_identity_contract.py \
	  tests/semantic_loop/test_learning_first_attempt_contract.py \
	  tests/semantic_loop/test_learning_combined_argument_repair.py \
	  tests/semantic_loop/test_learning_combined_submission.py \
	  tests/semantic_loop/test_learning_publication_prerequisites.py \
	  tests/semantic_loop/test_learning_standalone_read_contract.py \
	  tests/semantic_loop/test_learning_standalone_source_feedback.py \
	  tests/semantic_loop/test_learning_source_read_contract.py \
	  tests/retrieval/test_source_reference_contract.py \
	  tests/semantic_loop/test_learning_draft_continuity.py \
	  tests/semantic_loop/test_learning_complete_reads.py \
	  tests/providers/test_learning_read_boundary.py \
	  tests/providers/test_learning_capability_authoring_contract.py \
	  tests/providers/test_learning_native_host_fault_contract.py \
	  tests/providers/test_conversation_usage.py \
	  tests/goals/test_learning_receipt_read_contract.py \
	  tests/app/test_learning_pending_progress_contract.py \
	  tests/app/test_learning_pending_recovery_contract.py \
	  tests/semantic_loop/test_learning_lookup_input_contract.py \
	  tests/retrieval/test_source_scope_identity.py \
	  tests/retrieval/test_notion_source_scopes.py \
	  tests/capabilities/test_reference_support_contract.py \
	  tests/capabilities/test_reviewed_successor.py \
	  tests/goals/test_pending_learning_goal_reasoning.py::test_two_pending_results_publish_gap_and_next_in_one_shared_conversation \
	  tests/goals/test_learning_publication_review.py::test_approved_publication_recovers_transaction_and_lost_ack_without_model \
	  tests/capabilities/test_request_work_events.py::test_planned_question_verified_native_reply_restart_and_same_inquiry_learning

test-current: test-consolidation-behaviors test-whatsapp-workspace test-gateway-current

.PHONY: test-whatsapp-workspace test-whatsapp-workspace-edge
test-whatsapp-workspace-edge:
	npm --prefix plugins/whatsapp/edge run build
	cd plugins/whatsapp/edge && node --test dist/work-outcomes.test.js dist/control-delivery.test.js

test-whatsapp-workspace: consolidation-check test-whatsapp-workspace-edge
	PYTHONPATH=src:. .venv/bin/python -m pytest -x --tb=short \
	  tests/product/test_ask_application.py \
	  tests/product/test_workspace_actions.py \
	  tests/product/test_workspace_native_actions.py \
	  tests/app/test_whatsapp_questions.py \
	  tests/app/test_whatsapp_questions_postgres.py \
	  tests/app/test_whatsapp_question_runtime.py \
	  tests/app/test_whatsapp_workspace_media.py \
	  tests/app/test_whatsapp_workspace_context_timing.py \
	  tests/app/test_whatsapp_conversation_reset.py \
	  tests/app/test_whatsapp_workspace_outcomes.py \
	  tests/app/test_whatsapp_workspace_selection.py \
	  tests/deployment/test_whatsapp_workspace_access.py

test-all: consolidation-check
	PYTHONPATH=src:. uv run pytest tests demo/rook/tests/test_server.py

# Same-operation work bounds with successful native publication and fresh authorization.
.PHONY: test-host-operation-work
test-host-operation-work: consolidation-check
	PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:. uv run pytest -x --tb=short \
	  tests/app/test_inquiry_delivery_work.py \
	  tests/semantic_loop/test_inquiry_lookup_visibility_work.py \
	  tests/semantic_loop/test_native_search_shared_discovery.py \
	  tests/goals/test_goal_watch_work.py \
	  tests/product/test_goal_ask_correction_loop.py::test_goal_ask_source_report_reassessment_and_access_recovery

.PHONY: test-pilot-native-qualification
test-pilot-native-qualification: consolidation-check
	PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:. $(PILOT_PYTHON) -m pytest -x --tb=short \
	  tests/semantic_loop/test_state_discovery.py::test_product_discovery_rank_merge_keeps_each_distinct_choice_without_duplicate_slots \
	  tests/answering/test_product_context_budget.py::test_irreducible_request_corrects_to_narrower_native_answer_without_limit_increase \
	  tests/answering/test_product_context_budget.py::test_new_search_facet_keeps_relevance_through_merge_and_overflow \
	  tests/product/test_pilot_tenant_scope.py \
	  tests/product/test_goal_ask_cli_journey.py \
	  tests/app/test_pilot_automation.py::test_custom_saved_cadence_executes_each_prefix_once \
	  tests/app/test_pilot_cadence_migration.py::test_cadence_upgrade_preserves_old_jobs_checksums_and_other_constraints \
	  tests/app/test_pilot_automation.py::test_automatic_prefixes_are_isolated_across_tenants \
	  tests/app/test_pilot_automation.py::test_automatic_outcome_matrix_prevents_unapproved_redispatch \
	  tests/app/test_pilot_automation.py::test_automatic_status_storage_failure_holds_next_dispatch \
	  tests/product/test_company_preview.py::test_parallel_cli_reservations_preserve_ordinals_limits_and_unknown_holds \
	  tests/product/test_company_preview.py::test_parallel_cli_reported_token_overrun_preserves_charge_and_holds_dispatch \
	  tests/app/test_learning_intent_host_progress.py::test_actual_pilot_preserves_pending_publication_and_learns_new_batches \
	  tests/app/test_learning_pending_recovery_contract.py::test_cli_watch_continues_only_acknowledged_publication_waiters

# Native handoffs before the connected real-model trial. A packaged checkout can
# select the installed Python source and write a JUnit receipt for its runner.
PILOT_CORE_SOURCE ?= src
PILOT_CORE_PYTEST_ARGS ?=
.PHONY: test-pilot-core-handoffs
test-pilot-core-handoffs: consolidation-check
	PYTHONDONTWRITEBYTECODE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONPATH="$(PILOT_CORE_SOURCE):." \
	  $(PILOT_PYTHON) -m pytest -x --tb=short -o "pythonpath=$(PILOT_CORE_SOURCE) ." $(PILOT_CORE_PYTEST_ARGS) \
	  tests/app/test_database_transactions.py \
	  tests/execution/test_unfamiliar_company_work_qualification.py::test_qualified_gateway_stops_stalled_json_without_settling_unknown_usage \
	  tests/providers/test_goal_next_answer.py::test_full_goal_next_catalog_fits_with_exact_shared_tool_schemas \
	  tests/goals/test_goal_next_core.py::test_structured_next_releases_with_selected_state_and_its_original \
	  tests/product/test_goal_execution_check.py::test_measured_goal_closes_with_an_advisory_unknown \
	  tests/product/test_goal_execution_check.py::test_compact_provider_reassessment_closes_from_current_evidence_on_original_link \
	  tests/product/test_goal_measured_proof.py::test_prose_goal_closure_distinguishes_a_prior_revision_from_a_current_conflict \
	  tests/app/test_assimilation_learning_handoff.py::test_real_assimilation_completion_reaches_cadence_learning_and_authorized_replay \
	  tests/system/test_connected_company_flow.py::test_source_learning_goal_ask_share_one_native_company_and_recover \
	  tests/execution/test_goal_completion.py::test_goal_chat_admits_one_native_pursuit_and_reuses_it \
	  tests/product/test_goal_work_loop_journey.py::test_atomic_handoff_lost_launch_response_reuses_same_work

.PHONY: test-product-context-budget
test-product-context-budget: consolidation-check
	PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:. uv run pytest -x --tb=short \
	  tests/answering/test_product_context_budget.py \
	  tests/providers/test_ask_responses.py::test_api_overflow_uses_prepared_state_for_prompt_schema_and_answer_decoder \
	  tests/answering/test_product_comparison_packet.py \
	  tests/providers/test_product_ask_cli.py::test_cli_retains_state_citations_and_explicit_bad_reference_correction \
	  tests/answering/test_product_source_packet_budget.py::test_optional_search_fits_without_model_repair_and_replays \
	  tests/semantic_loop/test_question_comparison_coverage.py::test_private_case_does_not_publish_a_truncation_signal \
	  tests/semantic_loop/test_question_comparison_coverage.py::test_old_snapshot_wire_shape_is_preserved \
	  tests/semantic_loop/test_question_state_retrieval_core.py::test_lexical_candidates_preserve_private_support_and_frozen_membership

.PHONY: test-product-comparison-packet
test-product-comparison-packet: consolidation-check
	PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:. uv run pytest -x --tb=short \
	  tests/answering/test_product_comparison_packet.py \
	  tests/providers/test_product_ask_cli.py \
	  tests/answering/test_product_source_packet_budget.py::test_optional_search_fits_without_model_repair_and_replays \
	  tests/answering/test_comparison_subject_coverage.py \
	  tests/semantic_loop/test_question_state_retrieval_core.py::test_lexical_candidates_preserve_private_support_and_frozen_membership

# Fail at primitive-work tripwires before broader native Learning qualification.
# These are provider-forbidden mechanics; no original Alpen worker is resumed.
.PHONY: test-learning-pass-core
test-learning-pass-core: consolidation-check
	PYTHONPATH=src:. uv run pytest -x --tb=short \
	  tests/providers/test_learning_material.py::test_unchanged_delivery_does_not_reproject_complete_material \
	  tests/providers/test_learning_material.py::test_added_material_projects_only_new_record_without_sharing_question_eligibility \
	  tests/app/test_background_learning.py::test_claim_freezes_only_snapshot_and_keeps_exact_bootstrap_cutoffs \
	  tests/semantic_loop/test_learning_acquisition_work.py \
	  tests/semantic_loop/test_learning_authorization_work.py \
	  tests/semantic_loop/test_learning_pass_work.py \
	  tests/semantic_loop/test_learning_publication_prerequisites.py \
	  tests/semantic_loop/test_learning_combined_argument_repair.py::test_native_mistake_saves_account_then_corrects_effect_and_replays \
	  tests/semantic_loop/test_learning_mechanical_reuse.py::test_history_pages_preserve_all_records_with_bounded_visibility_checks \
	  tests/semantic_loop/test_learning_mechanical_reuse.py::test_native_search_delivery_or_explicit_continuation_completes_publication_and_replay \
	  tests/semantic_loop/test_learning_mechanical_reuse.py::test_history_continuation_looks_past_invisible_records_without_delivering_them \
	  tests/goals/test_pending_learning_goal_reasoning.py::test_two_pending_results_publish_gap_and_next_in_one_shared_conversation \
	  tests/goals/test_pending_learning_goal_reasoning.py::test_observed_input_rejects_changed_seed_context_output_or_cutoff \
	  tests/goals/test_pending_learning_goal_reasoning.py::test_budget_checkpoint_defers_goal_without_sealing_or_fallback \
	  tests/goals/test_pending_learning_goal_reasoning.py::test_explicit_budget_resume_seals_acknowledged_context_from_both_sessions \
	  tests/goals/test_learning_publication_review.py::test_approved_publication_recovers_transaction_and_lost_ack_without_model \
	  tests/goals/test_learning_publication_review.py::test_publication_review_reauthorizes_sources_before_dispatch

# Native Learning contract and the directly affected continuation/compatibility paths.
# Uses provider-free fixtures and local SDK children, with no Alpen continuation.
.PHONY: test-learning-minimal-contract
test-learning-minimal-contract: consolidation-check
	PYTHONPATH=src:. uv run pytest --tb=short \
	  tests/semantic_loop/test_learning_source_identity_contract.py \
	  tests/semantic_loop/test_learning_first_attempt_contract.py \
	  tests/providers/test_learning_capability_authoring_contract.py \
	  tests/goals/test_learning_receipt_read_contract.py \
	  tests/app/test_learning_pending_progress_contract.py \
	  tests/providers/test_learning_native_host_fault_contract.py \
	  tests/semantic_loop/test_learning_lookup_input_contract.py \
	  tests/app/test_learning_pending_recovery_contract.py \
	  tests/semantic_loop/test_learning_standalone_read_contract.py \
	  tests/semantic_loop/test_learning_draft_continuity.py \
	  tests/retrieval/test_source_scope_identity.py \
	  tests/retrieval/test_notion_source_scopes.py \
	  tests/capabilities/test_reference_support_contract.py \
	  tests/capabilities/test_reviewed_successor.py::test_reviewed_successor_clears_staleness_then_new_revision_invalidates_again \
	  tests/semantic_loop/test_learning_combined_submission.py \
	  tests/semantic_loop/test_learning_explanation_freshness.py \
	  tests/semantic_loop/test_native_learning_pass.py::test_explanation_checkpoint_survives_search_and_publication

test-unit:
	PYTHONPATH=src:. uv run pytest tests -m "not postgres"

.PHONY: test-ingestion-http-admission
test-ingestion-http-admission: consolidation-check
	PYTHONPATH=src:. uv run pytest -q \
	  tests/app/test_source_onboarding_admin_http.py \
	  tests/app/test_remaining_listener_admission.py \
	  tests/app/test_github_code_health.py::test_running_code_health_distinguishes_dependencies_shutdown_and_safe_errors \
	  tests/app/test_telegram_onboarding.py \
	  tests/app/test_trial_onboarding_http.py::test_operator_bootstrap_is_one_time_and_ui_escapes_provider_names \
	  tests/app/test_trial_onboarding_http.py::test_authenticated_start_callback_and_origin_checked_selection \
	  tests/app/test_trial_onboarding_http.py::test_onboarding_server_is_loopback_only \
	  tests/app/test_trial_onboarding_http.py::test_native_partial_selection_corrects_to_private_disabled_configuration \
	  tests/app/test_source_onboarding_runtime.py::test_cli_closes_server_on_interrupt \
	  tests/app/test_jira_byoc_http.py \
	  tests/app/test_jira_byoc_service.py \
	  tests/app/test_webhook_ingress.py \
	  tests/app/test_source_webhook_runtime_environment.py \
	  tests/app/test_source_notion_webhook_postgres.py \
	  tests/app/test_notion_webhook_runtime_postgres.py \
	  tests/app/test_jira_byoc_native.py::test_broker_native_onboarding_refresh_cold_recompose_and_explicit_successor

.PHONY: test-code-index-build-memory
test-code-index-build-memory: consolidation-check
	PYTHONPATH=src:. uv run pytest -q \
	  tests/code_index/test_build_memory.py \
	  tests/code_index/test_postgres_runtime.py::test_multi_language_profile_builds_and_searches_rust_go_and_python \
	  tests/code_index/test_postgres_runtime.py::test_cocoindex_profile_builds_broad_chunks_and_preserves_python_symbols \
	  tests/code_index/test_postgres_runtime.py::test_build_promote_search_rebuild_and_incremental_blob_reuse \
	  tests/code_index/test_postgres_runtime.py::test_failed_build_is_not_queryable_and_retry_promotes_atomically \
	  tests/code_index/test_postgres_runtime.py::test_same_generation_with_different_content_is_an_integrity_conflict \
	  tests/code_index/test_postgres_runtime.py::test_embedding_checkpoint_survives_interrupted_generation_and_is_reused \
	  tests/code_index/test_postgres_runtime.py::test_embedding_batches_checkpoint_before_model_failure_and_resume_only_missing_work \
	  tests/code_index/test_postgres_runtime.py::test_lexical_generation_remains_current_until_hybrid_upgrade_is_complete \
	  tests/code_index/test_postgres_runtime.py::test_staged_hybrid_generation_cannot_promote_after_access_revocation \
	  tests/code_index/test_postgres_runtime.py::test_scip_import_enriches_the_selected_cocoindex_generation \
	  tests/code_index/test_postgres_runtime.py::test_embedding_retains_canonical_text_only_for_the_current_batch \
	  tests/code_index/test_postgres_runtime.py::test_build_releases_inventory_content_before_graph_hash_and_embedding \
	  tests/code_index/test_postgres_runtime.py::test_embedding_build_search_and_incremental_reuse_are_generation_bound \
	  tests/code_index/test_postgres_runtime.py::test_embedding_build_bounds_model_batch_size \
	  tests/code_index/test_postgres_runtime.py::test_manifest_dependencies_require_approved_mapping_and_both_repository_access

# Real composition, boundary values, local repair and recovery. The autouse
# test fixture blocks accidental Codex subprocess launches; this is not a network sandbox.
# Current replacements/lifecycle: scripts/consolidation_guarantees.json.
# Run before any separately authorized paid Alpen qualification.
.PHONY: test-assimilation-gate test-assimilation-fast test-assimilation-integration test-operation-lifecycle test-assimilation-context-core
test-assimilation-gate: consolidation-check
	$(MAKE) -k test-assimilation-fast typecheck architecture contracts test-assimilation-integration test-operation-lifecycle

# The affected operation boundaries, including successful bounded correction and
# durable publication recovery. Static and functional groups all report through
# the aggregate above; the existing provider-free subprocess guard stays active.
test-operation-lifecycle: consolidation-check
	PYTHONPATH=src:. uv run pytest -x --tb=short \
	  tests/app/test_author_only_assimilation.py \
	  tests/architecture/test_operation_lifecycle_gate.py \
	  tests/architecture/test_consolidation_preservation.py \
	  tests/architecture/test_provider_free_gate.py \
	  tests/architecture/test_public_seam_parity.py \
	  tests/architecture/test_boundaries.py \
	  tests/providers/test_reconciliation_formation_mode.py \
	  tests/providers/test_participation_identity_context.py \
	  tests/providers/test_participation_scope.py \
	  tests/providers/test_participation_reference_binding.py \
	  tests/providers/test_reviewer_short_references.py \
	  tests/architecture/test_reviewer_reference_preservation.py \
	  tests/semantic_loop/test_delivered_quote_references.py \
	  tests/semantic_loop/test_explicit_state_read_selection.py \
	  tests/app/test_catalog_state_lookup_flow.py \
	  tests/providers/test_subject_discovery.py \
	  tests/app/test_native_author_contract.py \
	  tests/app/test_participation_source_adjudication.py \
	  tests/app/test_participation_scope.py \
	  tests/providers/test_learning_submission_repair.py \
	  tests/semantic_loop/test_learning_combined_argument_repair.py \
	  tests/semantic_loop/test_learning_combined_submission.py \
	  tests/semantic_loop/test_learning_explanation_freshness.py \
	  tests/semantic_loop/test_learning_complete_reads.py \
	  tests/semantic_loop/test_learning_mechanical_reuse.py \
	  tests/semantic_loop/test_learning_publication_prerequisites.py \
	  tests/semantic_loop/test_learning_publication_pending.py \
	  tests/goals/test_learning_publication_review.py \
	  tests/goals/test_learning_publication_current_policy.py \
	  tests/goals/test_learning_publication_host_abort.py \
	  tests/goals/test_pending_learning_goal_reasoning.py \
	  tests/semantic_loop/test_inquiry_capacity_maintenance.py \
	  tests/semantic_loop/test_learning_local_settlement.py \
	  tests/semantic_loop/test_native_learning_pass.py \
	  tests/app/test_native_learning_worker_pilot.py \
	  tests/providers/test_host_defect_abort.py \
	  tests/semantic_loop/test_native_learning_runtime.py \
	  tests/retrieval/test_learning_source_feedback.py \
	  tests/semantic_loop/test_learning_standalone_source_feedback.py \
	  tests/semantic_loop/test_learning_source_read_contract.py \
	  tests/retrieval/test_source_reference_contract.py \
	  tests/providers/test_learning_selection_preparation.py \
	  tests/providers/test_learning_selected_material.py \
	  tests/providers/test_learning_batched_questions.py \
	  tests/providers/test_learning_read_boundary.py

test-assimilation-fast: consolidation-check
	PYTHONPATH=src:. uv run pytest -x --tb=short \
	  tests/providers/test_author_only_provider.py \
	  tests/providers/test_atomic_author_budget.py \
	  tests/providers/test_fail_fast_campaign_controller.py \
	  tests/retrieval/test_thread_context.py \
	  tests/providers/test_openai_embeddings.py \
	  tests/semantic_loop/test_company_state_fallback.py \
	  tests/semantic_loop/test_cross_object_write_selection.py \
	  tests/providers/test_state_review_diagnostics.py \
	  tests/providers/test_evidence_navigation.py \
	  tests/providers/test_native_joint_wire.py \
	  tests/providers/test_conversation_budget_boundaries.py \
	  tests/providers/test_identity_wire.py \
	  tests/providers/test_integrated_goal_scope.py \
	  tests/providers/test_author_participation_context.py \
	  tests/architecture/test_consolidation_preservation.py \
	  tests/architecture/test_provider_free_gate.py \
	  tests/providers/test_state_draft_recovery.py

test-assimilation-author-references: consolidation-check
	PYTHONPATH=src:. uv run pytest -x --tb=short \
	  tests/providers/test_author_short_references.py \
	  tests/providers/test_atomic_joint_contract.py \
	  tests/providers/test_native_staging_consistency.py \
	  tests/app/test_author_only_assimilation.py

test-assimilation-context-core: consolidation-check
	PYTHONPATH=src:. uv run pytest -x --tb=short \
	  tests/app/test_native_recovery_core.py \
	  tests/app/test_native_goal_withdrawal.py \
	  tests/app/test_native_author_contract.py \
	  tests/app/test_current_command.py \
	  tests/providers/test_native_mcp_transport.py \
	  tests/app/test_native_preview_reuse.py \
	  tests/semantic_loop/test_lexical_prepared_extension.py \
	  tests/app/test_context_scope_extension.py \
	  tests/app/test_scoped_goal_native_flow.py \
	  tests/goals/test_scoped_goal_context.py \
	  tests/providers/test_scoped_goal_navigation.py \
	  tests/semantic_loop/test_lexical_nomination_scope.py \
	  tests/semantic_loop/test_lexical_batch_preparation.py \
	  tests/app/test_native_staging_full_flow.py \
	  tests/app/test_author_only_assimilation.py

.PHONY: test-assimilation-single-admission
test-assimilation-single-admission: consolidation-check
	PYTHONPATH=src:. uv run pytest -x --tb=short \
	  tests/providers/test_state_change_review.py \
	  tests/providers/test_state_draft_recovery.py \
	  tests/providers/test_native_staging_consistency.py \
	  tests/providers/test_author_short_references.py \
	  tests/app/test_author_only_assimilation.py \
	  tests/app/test_native_author_contract.py \
	  tests/app/test_atomic_joint_validator.py \
	  tests/app/test_native_staging_full_flow.py \
	  tests/app/test_native_preview_reuse.py \
	  tests/app/test_native_recovery_core.py \
	  tests/app/test_native_goal_withdrawal.py \
	  tests/app/test_native_staging_preparation.py \
	  tests/app/test_review_only_source_reads.py \
	  tests/app/test_context_scope_extension.py \
	  tests/app/test_created_identity_context.py \
	  tests/objects/test_identity_reference_scope.py \
	  tests/semantic_loop/test_state_entry_routing.py \
	  tests/semantic_loop/test_state_history_before.py \
	  tests/semantic_loop/test_retention_projection_repair.py \
	  tests/app/test_batch_request_workspace.py \
	  tests/app/test_canonical_read_versions.py \
	  tests/app/test_workspace_scope_derivatives.py \
	  tests/semantic_loop/test_workspace_derivatives.py \
	  tests/semantic_loop/test_sparse_lexical_recall.py \
	  tests/semantic_loop/test_routing_name_scope.py \
	  tests/semantic_loop/test_identity_family_union.py

.PHONY: test-assimilation-workspace
test-assimilation-workspace: consolidation-check
	PYTHONPATH=src:. uv run pytest -x --tb=short \
	  tests/retrieval/test_paired_search_materialization.py \
	  tests/retrieval/test_known_handle_resolution.py \
	  tests/app/test_authored_context_precision.py \
	  tests/app/test_batch_request_workspace.py \
	  tests/app/test_canonical_read_versions.py \
	  tests/app/test_workspace_scope_derivatives.py \
	  tests/semantic_loop/test_workspace_derivatives.py \
	  tests/semantic_loop/test_state_entry_routing.py \
	  tests/semantic_loop/test_sparse_lexical_recall.py \
	  tests/semantic_loop/test_routing_name_scope.py \
	  tests/semantic_loop/test_identity_family_union.py \
	  tests/semantic_loop/test_identity_continuity.py \
	  tests/goals/test_goal_store.py \
	  tests/db/test_migrations.py::test_migrations_apply_cleanly_and_replay \
	  tests/app/test_native_staging_full_flow.py

.PHONY: test-assimilation-object-lookup-core
test-assimilation-object-lookup-core: consolidation-check
	PYTHONPATH=src:. uv run pytest -x --tb=short \
	  tests/objects/test_identity_batch_context.py \
	  tests/semantic_loop/test_history_demand.py \
	  tests/app/test_native_staging_full_flow.py::test_native_stage_amend_publication_and_cold_replay_bound_total_work[compact_search] \
	  tests/app/test_native_lookup_scope_recovery.py \
	  tests/app/test_shared_identity_batch.py::test_shared_lookup_pages_past_128_and_replay_preserves_issued_candidates \
	  tests/app/test_created_identity_context.py::test_creation_with_new_binding_to_previously_read_owner_matches_fresh_context \
	  tests/app/test_workspace_scope_derivatives.py::test_scope_growth_traverses_only_new_frontier_and_keeps_unchanged_history \
	  tests/semantic_loop/test_workspace_derivatives.py::test_history_query_keeps_late_source_beyond_unrelated_prefix

.PHONY: test-assimilation-native-failfast
test-assimilation-native-failfast: consolidation-check
	PYTHONPATH=src:. uv run pytest -x --tb=short \
	  tests/app/test_native_lookup_scope_recovery.py \
	  tests/app/test_native_staging_full_flow.py::test_compact_native_gate_rejects_redundant_search_work_before_publication \
	  tests/app/test_native_staging_full_flow.py::test_native_search_handoff_failure_rolls_back_then_explicit_retry_publishes_and_replays \
	  tests/app/test_native_staging_full_flow.py::test_native_stage_amend_publication_and_cold_replay_bound_total_work[compact_search] \
	  tests/app/test_native_recovery_core.py::test_late_identity_context_corrects_in_same_native_author_and_replays \
	  tests/app/test_batch_request_workspace.py::test_new_original_reuses_checked_bootstrap_but_revocation_is_freshly_denied \
	  tests/app/test_authored_context_precision.py

.PHONY: test-assimilation-selective-core
test-assimilation-selective-core: consolidation-check
	PYTHONPATH=src:. uv run pytest -x --tb=short \
	  tests/app/test_initial_native_preparation.py \
	  tests/semantic_loop/test_assimilation_candidate_recall.py \
	  tests/semantic_loop/test_compact_state_lineage.py \
	  tests/semantic_loop/test_partial_state_admission.py \
	  tests/semantic_loop/test_state_entry_routing.py \
	  tests/semantic_loop/test_routing_name_scope.py \
	  tests/semantic_loop/test_workspace_derivatives.py::test_explicit_read_reuses_raw_features_across_presentation_change \
	  tests/semantic_loop/test_runtime_state_entry_routing.py \
	  tests/providers/test_incremental_belief_delivery.py \
	  tests/providers/test_state_context_delivery.py \
	  tests/app/test_context_scope_extension.py \
	  tests/app/test_native_staging_full_flow.py

test-assimilation-integration: consolidation-check
	PYTHONPATH=src:. uv run pytest -x --tb=short \
	  tests/app/test_native_goal_withdrawal.py \
	  tests/providers/test_native_mcp_transport.py \
	  tests/app/test_native_preview_reuse.py \
	  tests/semantic_loop/test_lexical_prepared_extension.py \
	  tests/app/test_context_scope_extension.py \
	  tests/app/test_scoped_goal_native_flow.py \
	  tests/goals/test_scoped_goal_context.py \
	  tests/providers/test_scoped_goal_navigation.py \
	  tests/semantic_loop/test_lexical_nomination_scope.py \
	  tests/app/test_author_only_assimilation.py \
	  tests/app/test_thread_context_flow.py \
	  tests/semantic_loop/test_state_discovery.py \
	  tests/app/test_native_recovery_core.py \
	  tests/app/test_native_staging_full_flow.py \
	  tests/app/test_created_identity_context.py \
	  tests/app/test_review_only_source_reads.py \
	  tests/app/test_native_review_state_impact.py \
	  tests/app/test_participation_acquisition.py \
	  tests/app/test_goal_read_citation_flow.py \
	  tests/app/test_rebased_participation_sources.py \
	  tests/providers/test_goal_participation_source_prerequisite.py \
	  tests/app/test_native_staging_preparation.py \
	  tests/app/test_shared_context_reuse.py \
	  tests/app/test_prepared_identity_context.py \
	  tests/goals/test_inquiry_document_authority.py \
	  tests/app/test_native_identity_admission.py \
	  tests/app/test_current_command_recovery.py \
	  tests/app/test_current_command.py \
	  tests/architecture \
	  tests/app/test_atomic_joint_validator.py \
	  tests/app/test_shared_identity_batch.py \
	  tests/app/test_identity_repair_prevention.py \
	  tests/app/test_shared_state_readiness.py \
	  tests/app/test_system_soundness.py \
	  tests/providers/test_atomic_joint_contract.py \
	  tests/providers/test_codex_search_mcp.py \
	  tests/providers/test_state_context_delivery.py \
	  tests/providers/test_host_defect_abort.py \
	  tests/providers/test_state_entry_catalog_contract.py \
	  tests/semantic_loop/test_inquiry_lookup.py \
	  tests/semantic_loop/test_investigations.py \
	  tests/workflows/test_assimilation.py \
	  tests/evidence/test_document_store.py \
	  tests/connectors/test_document_runtime_namespace.py \
	  tests/goals/test_goal_safety.py \
	  tests/goals/test_goal_lookup_runtime.py \
	  tests/goals/test_goal_native_lookup_recovery.py \
	  tests/goals/test_goal_shared_lookup.py \
	  tests/providers/test_source_passages.py \
	  tests/objects/test_source_local_history.py \
	  tests/semantic_loop/test_runtime_state_entry_routing.py \
	  tests/semantic_loop/test_state_entry_routing.py \
	  tests/semantic_loop/test_state_discovery_operation.py \
	  tests/semantic_loop/test_object_states.py::test_referenced_active_state_returns_all_entries_above_mutation_bound \
	  tests/semantic_loop/test_transitive_dependency_scope.py \
	  tests/semantic_loop/test_runtime_loop.py::test_selected_state_history_is_journaled_projected_lineaged_and_replayed_without_reread \
	  tests/semantic_loop/test_runtime_loop.py::test_state_history_accepts_a_current_state_target_outside_canonical_exposure \
	  tests/semantic_loop/test_state_lexical_memberships.py \
	  tests/objects/test_native_identity.py::test_public_native_rename_cannot_publish_an_old_private_canonical_label \
	  tests/semantic_loop/test_object_states.py::test_question_state_search_returns_only_matching_active_dimension_with_full_support \
	  tests/retrieval/test_fusion.py \
	  tests/app/test_company_sources.py

test-historical:
	PYTHONPATH=src:. uv run pytest --historical tests/evaluation tests/scripts tests/historical

test-demo:
	PYTHONPATH=src:. uv run pytest demo/rook/tests/test_server.py

package-check:
	PYTHONPATH=src:. uv run python scripts/check_package.py

migrate:
	PYTHONPATH=src:. uv run python scripts/migrate.py

release-contracts:
	PYTHONPATH=src:. uv run pytest tests/deployment

release-check:
	PYTHONPATH=src:. uv run python scripts/check_release.py

release-candidate:
	@test -n "$(CODE_MODEL_ROOT)" || (echo "CODE_MODEL_ROOT is required" && exit 2)
	PYTHONPATH=src:. uv run python -m scripts.build_release --code-model-root "$(CODE_MODEL_ROOT)"

deployment-check:
	@test -n "$(HELM)" || (echo "HELM is required" && exit 2)
	@test -n "$(DEPLOY_VALUES)" || (echo "DEPLOY_VALUES is required" && exit 2)
	@test -n "$(RELEASE_DIR)" || (echo "RELEASE_DIR is required" && exit 2)
	@test -n "$(WHEEL)" || (echo "WHEEL is required" && exit 2)
	PYTHONPATH=src:. uv run python scripts/check_deployment.py \
		--helm "$(HELM)" \
		--values "$(DEPLOY_VALUES)" \
		--manifest "$(RELEASE_DIR)/release-manifest.json" \
		--signature-bundle "$(RELEASE_DIR)/manifest.sigstore.json" \
		--wheel "$(WHEEL)" \
		--sbom "$(RELEASE_DIR)/sbom.cdx.json" \
		--scan-report "$(RELEASE_DIR)/grype-report.json"

long-horizon-corpus:
	PYTHONPATH=src:. uv run python scripts/materialize_long_horizon_corpus.py

check: consolidation-check lint typecheck architecture contracts package-check frontend-check test-current

# Existing behavior checks at the boundaries affected by cleanup; no live provider calls.
.PHONY: test-parity
test-parity:
	PYTHONPATH=src:. uv run pytest \
	  tests/app/test_company_sources.py \
	  tests/app/test_identity_repair_prevention.py \
	  tests/app/test_shared_identity_batch.py::test_actual_search_is_shared_with_identity_and_state_and_not_repeated \
	  tests/app/test_shared_identity_batch.py::test_real_prior_state_is_selected_and_only_changed_question_is_revised \
	  tests/semantic_loop/test_background_learning_concurrency.py \
	  tests/answering/test_question_service.py \
	  tests/providers/test_state_claim_boundaries.py \
	  tests/workflows/test_assimilation.py::test_crash_after_semantic_outcome_rehydrates_fixed_snapshot_and_replays_journal

.PHONY: frontend-check
frontend-check:
	npx --yes prettier@3.6.2 --check demo/rook/web
	node --input-type=module --check < demo/rook/web/app.js
	node --input-type=module --check < demo/rook/web/data.js
	cd plugins/web/client && npm run format:check
	cd plugins/web/client && npm run typecheck
	cd plugins/web/client && npm test
	cd plugins/web/client && npm run build

.PHONY: test-consolidation-behaviors
test-consolidation-behaviors: consolidation-check
	PYTHONPATH=src:. uv run pytest -x --tb=short \
	  tests/app/test_author_only_assimilation.py \
	  tests/providers/test_author_only_provider.py \
	  tests/providers/test_atomic_author_budget.py \
	  tests/providers/test_fail_fast_campaign_controller.py \
	  tests/app/test_assimilation_fail_fast_fixtures.py \
	  tests/app/test_native_staging_full_flow.py \
	  tests/app/test_created_identity_context.py \
	  tests/app/test_review_only_source_reads.py \
	  tests/app/test_native_review_state_impact.py \
	  tests/app/test_participation_acquisition.py \
	  tests/app/test_goal_read_citation_flow.py \
	  tests/app/test_rebased_participation_sources.py \
	  tests/providers/test_goal_participation_source_prerequisite.py \
	  tests/app/test_native_staging_preparation.py \
	  tests/providers/test_author_participation_context.py \
	  tests/capabilities/test_alpen_loop.py::test_alpen_goal_capability_program_later_update_and_restart \
	  tests/app/test_shared_context_reuse.py \
	  tests/semantic_loop/test_lexical_batch_preparation.py \
	  tests/app/test_document_continuation.py \
	  tests/providers/test_acquisition_continuation.py \
	  tests/app/test_atomic_joint_validator.py::test_native_issued_goal_basis_read_corrects_unknown_ref_and_completes_replay \
	  tests/goals/test_native_continuation_guarantees.py \
	  tests/semantic_loop/test_dependency_evidence_packet.py::test_empty_support_only_target_keeps_scope_in_first_model_packet \
	  tests/semantic_loop/test_state_entry_routing.py::test_semantic_agreement_is_scoped_to_its_original_signal \
	  tests/semantic_loop/test_state_discovery.py::test_state_semantic_discovery_history_reuse_and_no_evidence_embeddings \
	  tests/semantic_loop/test_state_discovery.py::test_native_routing_credits_semantic_hit_only_to_its_discovering_trigger \
	  tests/architecture/test_consolidation_preservation.py \
	  tests/architecture/test_provider_free_gate.py \
	  tests/providers/test_learning_reference_shape.py \
	  tests/semantic_loop/test_learning_inquiry_input_reuse.py::test_inquiry_reuse_keeps_fresh_source_and_changed_record_checks \
	  tests/providers/test_learning_effective_contract.py::test_actual_sdk_uses_current_phase_schema_for_validation_feedback_and_correction \
	  tests/providers/test_learning_effect_phase_contract.py::test_strict_admission_phase_feedback_matches_decoder_without_decoding_raw_handles \
	  tests/providers/test_learning_restore.py::test_native_binding_selects_delivered_observed_bodies_without_attaching_unread_tail \
	  tests/providers/test_product_ask_host_contract.py::test_product_direct_and_inherited_search_use_same_prepared_schema_and_state_compiler \
	  tests/providers/test_product_ask_host_contract.py::test_quote_choice_binds_its_own_citation_without_recopying_source_and_keeps_bad_refs \
	  tests/providers/test_assimilation_intent_ownership.py::test_typed_native_correction_preserves_siblings_and_current_authority \
	  tests/app/test_state_original_selection_postgres.py::test_native_changed_entry_body_reference_resolves_and_rechecks_full_source_authority \
	  tests/semantic_loop/test_native_learning_pass.py::test_actual_mcp_question_contacts_preserve_whole_pass \
	  tests/providers/test_goal_fixed_fields.py::test_actual_mcp_no_people_omission_then_explicit_copied_field_correction_completes \
	  tests/providers/test_product_ask_host_contract.py::test_current_next_state_support_does_not_require_model_to_classify_capability_storage

# Offline intake recovery, reference discovery and bounded native source reads.
.PHONY: test-notion-recovery
test-notion-recovery: consolidation-check
	PYTHONPATH=src:. uv run pytest -x --tb=short \
	  tests/connectors/test_offline_company.py \
	  tests/ingestion/test_trial_adapter.py \
	  tests/app/test_source_trial_postgres.py \
	  tests/app/test_notion_section_recovery.py \
	  tests/evidence/test_document_store.py \
	  tests/workflows/test_document_semantic_revision.py \
	  tests/retrieval/test_notion_references.py \
	  tests/retrieval/test_document_retrieval.py \
	  tests/retrieval/test_complete_source_reads.py \
	  tests/app/test_document_continuation.py \
	  tests/providers/test_evidence_navigation.py \
	  tests/providers/test_codex_search_mcp.py::test_private_mcp_exposes_only_search_and_stays_alive_between_calls \
	  tests/providers/test_codex_search_mcp.py::test_search_breadth_defaults_focused_and_can_expand_the_same_question \
	  tests/architecture/test_consolidation_preservation.py

.PHONY: test-search-budgets
test-search-budgets: consolidation-check
	PYTHONPATH=src:. uv run pytest -x --tb=short \
	  tests/providers/test_codex_search_mcp.py::test_search_breadth_defaults_focused_and_can_expand_the_same_question \
	  tests/app/test_shared_identity_batch.py::test_actual_search_is_shared_with_identity_and_state_and_not_repeated \
	  tests/semantic_loop/test_runtime_loop.py::test_inline_search_uses_one_provider_attempt_and_replays_without_search_or_provider \
	  tests/product/test_ask_http.py \
	  tests/providers/test_company_overview_packet.py \
	  tests/providers/test_ask_responses.py \
	  tests/answering/test_ask_core_preparation.py \
	  tests/answering/test_product_state_first.py \
	  tests/retrieval/test_search_candidate_budget.py \
	  tests/retrieval/test_embedding_retrieval.py

# Actual dynamic references and explicit State lookup under protected overflow.
.PHONY: test-reference-state-handoff
test-reference-state-handoff: consolidation-check
	PYTHONDONTWRITEBYTECODE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONPATH=src:. uv run pytest -x --tb=short \
	  tests/app/test_author_only_assimilation.py \
	  tests/providers/test_participation_reference_binding.py \
	  tests/providers/test_reviewer_short_references.py \
	  tests/providers/test_participation_scope.py \
	  tests/semantic_loop/test_delivered_quote_references.py \
	  tests/goals/test_person_goal_core.py \
	  tests/goals/test_goal_review_core.py \
	  tests/app/test_participation_source_adjudication.py \
	  tests/app/test_core_goal_participation.py \
	  tests/semantic_loop/test_explicit_state_read_selection.py \
	  tests/app/test_catalog_state_lookup_flow.py \
	  tests/app/test_prepared_identity_context.py \
	  tests/providers/test_state_context_delivery.py \
	  tests/providers/test_state_review_diagnostics.py \
	  tests/architecture/test_consolidation_preservation.py \
	  tests/architecture/test_provider_free_gate.py \
	  tests/app/test_learning_identity_review.py::test_native_sdk_rejection_source_expansion_and_correction_share_one_call \
	  tests/app/test_learning_identity_review.py::test_total_accounting_pair_citations_and_budget_have_actionable_correction \
	  tests/app/test_learning_identity_review.py::test_identity_source_limit_reserves_correction_and_preserves_exact_quote_case \
	  tests/goals/test_person_goal_native.py::test_native_person_link_omission_corrects_and_independent_review_releases \
	  tests/goals/test_person_goal_native.py::test_source_reviewer_catches_material_goal_excluded_then_native_correction_completes

# Native host-owned bookkeeping choices, canonical publication and durable recovery.
.PHONY: test-host-owned-model-interfaces
test-host-owned-model-interfaces: consolidation-check
	PYTHONPATH=src:. uv run pytest -x --tb=short \
	  tests/capabilities/test_host_bookkeeping.py \
	  tests/capabilities/test_core.py \
	  tests/providers/test_host_owned_draft_edits.py \
	  tests/providers/test_native_owner_correction.py \
	  tests/providers/test_native_structural_corrections.py \
	  tests/providers/test_native_read_continuations.py \
	  tests/execution/test_work_identities.py \
	  tests/execution/test_goal_next_selection.py \
	  tests/app/test_identity_occurrence_choices.py \
	  tests/app/test_exact_state_question_recovery.py \
	  tests/app/test_host_owned_author_version.py

# Union of the three evidenced native boundaries; no paid/model/company calls.
.PHONY: test-fyralis-consolidation
test-fyralis-consolidation: consolidation-check architecture contracts
	PYTHONPATH=src:. uv run pytest -x --tb=short --junitxml=artifacts/fyralis-consolidation-20261030/qualification.xml \
	  tests/capabilities/test_host_bookkeeping.py \
	  tests/capabilities/test_core.py \
	  tests/providers/test_host_owned_draft_edits.py \
	  tests/providers/test_native_owner_correction.py \
	  tests/providers/test_native_structural_corrections.py \
	  tests/providers/test_native_read_continuations.py \
	  tests/execution/test_work_identities.py \
	  tests/execution/test_goal_next_selection.py \
	  tests/app/test_identity_occurrence_choices.py \
	  tests/app/test_exact_state_question_recovery.py \
	  tests/app/test_host_owned_author_version.py \
	  tests/providers/test_model_host_ownership.py \
	  tests/providers/test_host_owned_learning_native.py \
	  tests/providers/test_host_owned_goal_acquisition.py \
	  tests/providers/test_learning_capability_authoring_contract.py \
	  tests/providers/test_learning_support_continuity.py \
	  tests/providers/test_shared_learning_native_hardening.py \
	  tests/providers/test_goal_reference_continuity.py \
	  tests/providers/test_goal_source_prerequisites.py \
	  tests/providers/test_native_goal_hardening.py \
	  tests/goals/test_unified_goal_reasoning.py \
	  tests/goals/test_person_goal_core.py \
	  tests/goals/test_goal_review_core.py \
	  tests/semantic_loop/test_learning_standalone_read_contract.py \
	  tests/providers/test_learning_read_boundary.py \
	  tests/retrieval/test_source_scope_identity.py \
	  tests/semantic_loop/test_learning_saved_model_flow.py \
	  tests/providers/test_learning_qualification_harness.py::test_frozen_harness_reconstructs_saved_model_flow_replays_then_retires \
	  tests/providers/test_goal_next_answer.py \
	  tests/providers/test_goal_outcome_answer.py \
	  tests/goals/test_goal_outcome_service.py::test_atomic_expectation_assessment_feedback_and_replay \
	  tests/app/test_learning_identity_evidence_seeking.py::test_worker_native_search_read_rejection_correction_and_acknowledgment \
	  tests/app/test_learning_identity_evidence_seeking.py::test_acquired_document_entitlement_is_rechecked_at_every_boundary \
	  tests/execution/test_work_provider.py \
	  tests/execution/test_runner.py \
	  tests/execution/test_handoffs.py \
	  tests/capabilities/test_partial_alpen.py \
	  tests/capabilities/test_inquiry_loop.py::test_gap_question_human_intake_capability_revision_and_reassessment \
	  tests/architecture/test_consolidation_preservation.py \
	  tests/capabilities/test_learning_semantic_contract.py \
	  tests/providers/test_learning_semantic_publication.py \
	  tests/providers/test_learning_semantic_transport.py \
	  tests/providers/test_learning_native_host_fault_contract.py

.PHONY: test-assimilation-binding-read-work
test-assimilation-binding-read-work: consolidation-check
	$(PYTHON) -m pytest tests/app/test_existing_binding_context.py tests/app/test_created_identity_context.py tests/app/test_shared_context_reuse.py tests/app/test_native_staging_full_flow.py tests/semantic_loop/test_state_history_shared_text.py tests/semantic_loop/test_oversized_state_history.py tests/semantic_loop/test_state_history_selection.py tests/semantic_loop/test_workspace_derivatives.py::test_history_content_features_survive_query_budget_changes_and_replace_only_changed_text

# Repeated Assimilation boundary failures: actual issued choices, explicit correction,
# current authority, finite contacts, canonical publication and fresh-process recovery.
# Provider-free proof; this gate does not resume a paused company run.
.PHONY: test-assimilation-contract-laws
test-assimilation-contract-laws: consolidation-check
	PYTHONPATH=src:. uv run pytest -x --tb=short \
	  tests/providers/test_reference_codec_wrappers.py \
	  tests/providers/test_native_state_precheck_laws.py \
	  tests/providers/test_common_state_precheck_laws.py \
	  tests/providers/test_common_sibling_prechecks.py \
	  tests/providers/test_assimilation_first_attempt.py \
	  tests/app/test_assimilation_first_attempt.py \
	  tests/providers/test_required_state_review_boundaries.py \
	  tests/providers/test_required_review_routing.py \
	  tests/providers/test_assimilation_draft_currentness.py \
	  tests/providers/test_assimilation_last_settled.py \
	  tests/providers/test_assimilation_historical_schema.py \
	  tests/providers/test_assimilation_refresh_transport.py \
	  tests/providers/test_assimilation_contact_budget.py \
	  tests/providers/test_lookup_only_assimilation.py \
	  tests/providers/test_state_read_recipe_modes.py \
	  tests/app/test_assimilation_contact_preparation.py \
	  tests/app/test_native_required_review_contract.py \
	  tests/app/test_late_required_review_recovery.py \
	  tests/app/test_lookup_name_scope.py \
	  tests/app/test_semantic_workspace.py::test_sparse_rebased_identity_refresh_retains_existing_state_for_update \
	  tests/objects/test_authorized_resolution_paths.py \
	  tests/objects/test_native_binding_reference_work.py \
	  tests/objects/test_resolution_path_publication.py \
	  tests/architecture/test_consolidation_preservation.py

# Known source failures survive native correction/recovery; approval is host-owned.
.PHONY: test-assimilation-source-review
test-assimilation-source-review: consolidation-check
	PYTHONPATH=src:. uv run pytest -x --tb=short \
	  tests/providers/test_state_source_review.py \
	  tests/app/test_source_review_native_recovery.py \
	  tests/providers/test_assimilation_draft_currentness.py \
	  tests/providers/test_assimilation_last_settled.py \
	  tests/providers/test_state_change_review.py

# Selective existing-State original access and unchanged Evidence readers; no real providers.
.PHONY: test-assimilation-state-originals
test-assimilation-state-originals: consolidation-check
	PYTHONPATH=src:. uv run pytest -x --tb=short \
	  tests/app/test_state_original_selection.py \
	  tests/app/test_state_original_selection_postgres.py \
	  tests/providers/test_state_originals_native.py \
	  tests/providers/test_evidence_navigation.py \
	  tests/providers/test_assimilation_refresh_transport.py

# Provider-free native continuation, bounded source work and fresh Goal publication fences.
.PHONY: test-goal-context-pagination
test-goal-context-pagination: consolidation-check
	PYTHONPATH=src:. uv run pytest -x --tb=short \
	  tests/providers/test_goal_context_pagination.py \
	  tests/providers/test_native_goal_hardening.py \
	  tests/providers/test_goal_reference_continuity.py \
	  tests/providers/test_goal_source_prerequisites.py \
	  tests/providers/test_native_read_continuations.py::test_native_goal_choices_retry_pages_and_reject_replaced_scope \
	  tests/providers/test_learning_publication_handoff_core.py::test_native_clock_reserves_goal_time_without_extra_contact_and_cold_replays

.PHONY: test-goal-callback-source-work
test-goal-callback-source-work: consolidation-check
	PYTHONPATH=src:. uv run pytest -x --tb=short \
	  tests/retrieval/test_source_lookup_work.py::test_exact_source_authorizes_only_matching_candidates_and_keeps_known_ids \
	  tests/retrieval/test_source_lookup_work.py::test_hidden_locator_duplicate_is_filtered_before_source_ambiguity \
	  tests/retrieval/test_source_lookup_work.py::test_learning_page_batch_resolves_once_and_rechecks_withdrawn_membership \
	  tests/goals/test_goal_callback_read_boundaries.py::test_native_compute_rechecks_withdrawal_after_model_yield_and_restores \
	  tests/goals/test_goal_callback_read_boundaries.py::test_post_save_read_stays_fresh_and_recovers_after_withdrawal \
	  tests/providers/test_goal_callback_continuation.py::test_persisted_learning_callbacks_check_unique_provenance_correct_publish_and_cold \
	  tests/goals/test_goal_next_core.py::test_saved_next_authorizes_current_once_and_falls_back_for_history \
	  tests/goals/test_goal_next_core.py::test_stale_gap_and_cross_principal_cannot_accept_or_recompute \
	  tests/goals/test_goal_next_core.py::test_same_gap_text_new_assessment_is_stale \
	  tests/providers/test_learning_capability_authoring_contract.py::test_reference_only_support_retains_withdrawal_and_atomic_rollback_controls \
	  tests/semantic_loop/test_learning_authorization_work.py::test_failed_nested_boundary_discards_checked_inputs_and_success_cannot_leak \
	  tests/providers/test_model_host_ownership.py::test_capability_authoring_does_not_request_publication_identity_or_flat_metadata \
	  tests/providers/test_learning_support_continuity.py::test_required_support_survives_real_capability_pressure_then_immediate_next_and_cold

.PHONY: test-company-harness-integration
# Imported workflow teaching/product boundaries, preserving the current host contracts.
# Scripted native fixtures only; does not authorize company/model calls or Alpen continuation.
test-company-harness-integration: consolidation-check
	PYTHONPATH=src:. uv run pytest -x --tb=short \
	  tests/answering/test_release_digest.py \
	  tests/answering/test_product_state_first.py \
	  tests/product/test_product_read_repairs.py \
	  tests/providers/test_shared_learning_native_hardening.py \
	  tests/execution/test_workflow_authoring.py \
	  tests/execution/test_workflow_authoring_native.py \
	  tests/execution/test_workflow_authoring_reuse.py \
	  tests/execution/test_workflow_authoring_service.py \
	  tests/execution/test_workflow_conversation.py \
	  tests/execution/test_workflow_learning_native.py \
	  tests/execution/test_workflow_policy_scope.py \
	  tests/execution/test_workflow_qualification.py \
	  tests/execution/test_workflow_selected_recovery.py \
	  tests/execution/test_workflow_selection_native.py \
	  tests/execution/test_preparation_contracts.py \
	  tests/execution/test_work_provider.py \
	  tests/execution/test_http.py \
	  tests/execution/test_saved_work_read.py \
	  tests/product/test_workflow_saved_ask.py \
	  tests/product/test_work_context_ask.py \
	  tests/product/test_document_previews.py \
	  tests/product/test_workflow_teaching_preview.py \
	  tests/product/test_workflow_demo_goals.py \
	  tests/tools/test_document_handoff.py \
	  tests/providers/test_workflow_authoring.py \
	  tests/providers/test_model_host_ownership.py

# Known-reference continuity through native reads, correction and durable recovery. No inference.
.PHONY: test-learning-reference-continuity
test-learning-reference-continuity: consolidation-check
	PYTHONPATH=src:. uv run pytest -x --tb=short \
	  tests/providers/test_known_reference_reads.py \
	  tests/providers/test_goal_reference_continuity.py \
	  tests/providers/test_goal_source_prerequisites.py \
	  tests/providers/test_learning_selection_preparation.py \
	  tests/providers/test_goal_context_pagination.py \
	  tests/semantic_loop/test_learning_saved_model_flow.py \
	  tests/goals/test_goal_callback_read_boundaries.py

.PHONY: test-learning-core-closure
test-learning-core-closure: consolidation-check
	PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:. uv run pytest -x --tb=short \
	  tests/capabilities/test_cross_cycle_admission.py \
	  tests/providers/test_learning_restore.py \
	  tests/answering/test_feedback_visibility_work.py \
	  tests/evidence/test_citation_metadata_reads.py \
	  tests/semantic_loop/test_learning_boundary_closure.py \
	  tests/semantic_loop/test_learning_authorization_work.py \
	  tests/providers/test_learning_cross_cycle_native.py \
	  tests/providers/test_learning_support_continuity.py \
	  tests/goals/test_goal_callback_read_boundaries.py \
	  tests/goals/test_goal_next_core.py::test_private_uncited_input_blocks_declassification_and_revoked_replay \
	  tests/providers/test_learning_operational_invariants.py \
	  tests/providers/test_learning_preflight_order.py \
	  tests/providers/test_learning_quote_reassessment.py \
	  tests/providers/test_model_host_ownership.py::test_capability_authoring_does_not_request_publication_identity_or_flat_metadata \
	  tests/providers/test_model_host_ownership.py::test_historical_canonical_publication_keeps_its_command_and_exact_bytes \
	  tests/providers/test_model_host_ownership.py::test_learning_authors_never_declare_a_publication_receipt \
	  tests/providers/test_model_host_ownership.py::test_capability_selection_binds_exact_issued_version_without_model_copying_it \
	  tests/providers/test_known_reference_reads.py::test_learning_known_material_read_preserves_question_eligibility_and_checks_authority \
	  tests/providers/test_known_reference_reads.py::test_learning_discovery_body_can_reopen_without_search_or_support_expansion

.PHONY: test-learning-provider-callback-phases
test-learning-provider-callback-phases: consolidation-check
	PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:. uv run pytest -x --tb=short \
	  tests/semantic_loop/test_learning_provider_continuity.py \
	  tests/providers/test_learning_cross_cycle_native.py \
	  tests/providers/test_learning_phase_deadlines.py \
	  tests/providers/test_learning_selection_preparation.py \
	  tests/providers/test_learning_publication_handoff_core.py \
	  tests/providers/test_shared_learning_native_hardening.py \
	  tests/goals/test_goal_question_preparation_handoff.py \
	  tests/goals/test_goal_callback_read_boundaries.py \
	  tests/semantic_loop/test_learning_authorization_work.py \
	  tests/app/test_compose.py::test_shared_learning_lease_covers_combined_contact_without_multiplying_retries \
	  tests/app/test_compose.py::test_leases_cover_long_provider_calls_and_repairs_before_connecting

.PHONY: test-company-learning-conformance
test-company-learning-conformance: consolidation-check
	PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:. uv run pytest -x --tb=short \
	  tests/system/test_company_learning_conformance.py \
	  tests/goals/test_goal_temporal_conformance.py \
	  tests/goals/test_goal_coverage_product_gap.py \
	  tests/providers/test_learning_intent_boundaries.py \
	  tests/providers/test_learning_capability_material_handoff.py \
	  tests/semantic_loop/test_learning_intent_dispositions.py \
	  tests/app/test_learning_intent_host_progress.py \
	  tests/semantic_loop/test_capability_frontier_selection.py \
	  tests/semantic_loop/test_learning_hydration_scope.py \
	  tests/capabilities/test_human_loop_conformance.py \
	  tests/capabilities/test_retired_need_conformance.py \
	  tests/capabilities/test_retired_need_native.py \
	  tests/capabilities/test_design_program_conformance.py \
	  tests/capabilities/test_learning_semantic_contract.py \
	  tests/execution/test_retired_capability_work_history.py \
	  tests/semantic_loop/test_learning_historical_sources.py \
	  tests/semantic_loop/test_learning_source_identity_contract.py::test_source_scope_identity_survives_native_read_publication_and_cold_replay \
	  tests/connectors/test_notion_trial_lifecycle.py \
	  tests/app/test_notion_revision_import.py \
	  tests/app/test_company_sources.py::test_three_sources_state_search_answer_learning_and_replay \
	  tests/providers/test_shared_learning_native_hardening.py \
	  tests/semantic_loop/test_native_learning_runtime.py::test_native_completion_survives_lost_provider_tail

# Same canonical people survive Goal phase changes through the real native boundary.
.PHONY: test-goal-identity-continuity
test-goal-identity-continuity: consolidation-check
	PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:. uv run pytest -x --tb=short \
	  tests/answering/test_selected_goal_identity_context.py \
	  tests/providers/test_goal_identity_choices.py \
	  tests/providers/test_goal_object_reference_continuity.py \
	  tests/providers/test_goal_gap_answer.py \
	  tests/providers/test_goal_next_answer.py \
	  tests/providers/test_goal_reference_continuity.py \
	  tests/goals/test_goal_identity_continuity.py \
	  tests/providers/test_learning_support_continuity.py::test_required_support_survives_real_capability_pressure_then_immediate_next_and_cold \
	  tests/providers/test_shared_learning_native_hardening.py::test_shared_sdk_learning_capability_gap_next_and_fresh_cold_replay

# Acquisition, exact input scope, fresh permissions, native correction/publication and cold replay.
.PHONY: test-learning-operation-reuse
test-learning-operation-reuse: consolidation-check
	PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:. uv run pytest -x --tb=short \
	  tests/goals/test_learning_operation_reuse.py \
	  tests/answering/test_feedback_visibility_work.py \
	  tests/semantic_loop/test_learning_authorization_work.py \
	  tests/providers/test_learning_material.py::test_known_capability_catalog_reuses_delivery_but_exact_reads_and_restore_stay_complete \
	  tests/providers/test_shared_learning_native_hardening.py::test_shared_sdk_learning_capability_gap_next_and_fresh_cold_replay \
	  tests/providers/test_goal_callback_continuation.py \
	  tests/goals/test_goal_callback_read_boundaries.py \
	  tests/goals/test_goal_next_core.py::test_saved_next_authorizes_current_once_and_falls_back_for_history \
	  tests/goals/test_goal_next_core.py::test_stale_gap_and_cross_principal_cannot_accept_or_recompute \
	  tests/goals/test_goal_next_core.py::test_same_gap_text_new_assessment_is_stale \
	  tests/goals/test_goal_next_core.py::test_completed_semantic_run_recovers_after_app_release_interruption \
	  tests/goals/test_goal_next_maintenance.py::test_new_authorized_evidence_reassesses_and_replaces_next_in_background \
	  tests/goals/test_goal_next_maintenance.py::test_unlinked_state_connection_and_correction_prepare_the_complete_view \
	  tests/goals/test_goal_next_maintenance.py::test_restart_after_next_journal_recovers_original_command_without_inference \
	  tests/providers/test_learning_capability_authoring_contract.py::test_reference_only_support_retains_withdrawal_and_atomic_rollback_controls \
	  tests/retrieval/test_known_handle_resolution.py \
	  tests/retrieval/test_exposure_contract.py \
	  tests/retrieval/test_source_authorship.py \
	  tests/retrieval/test_correction_scope.py \
	  tests/semantic_loop/test_learning_historical_sources.py \
	  tests/semantic_loop/test_learning_source_identity_contract.py::test_source_scope_identity_survives_native_read_publication_and_cold_replay

.PHONY: test-source-verification
test-source-verification: consolidation-check
	PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:. uv run pytest -x --tb=short \
	  tests/providers/test_product_original_boundary.py \
	  tests/providers/test_ask_responses.py \
	  tests/providers/test_question_evidence_projection.py \
	  tests/product/test_preview_cli_ask.py \
	  tests/product/test_pilot_settings_wiring.py \
	  tests/app/test_pilot_automation.py

.PHONY: test-goal-inquiry-binding
test-goal-inquiry-binding: consolidation-check
	PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:. uv run pytest -x --tb=short \
	  tests/providers/test_goal_inquiry_review_binding.py \
	  tests/providers/test_goal_gap_answer.py \
	  tests/providers/test_goal_next_answer.py \
	  tests/goals/test_goal_gap_inquiries.py \
	  tests/goals/test_inquiry_input_provenance.py


.PHONY: test-original-source-choice
test-original-source-choice: consolidation-check
	PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:. $(PILOT_PYTHON) -m pytest -x --tb=short \
	  tests/providers/test_original_source_choices.py \
	  tests/providers/test_product_original_boundary.py \
	  tests/answering/test_product_context_budget.py::test_irreducible_request_corrects_to_narrower_native_answer_without_limit_increase \
	  tests/product/test_configured_ask.py \
	  tests/product/test_preview_cli_ask.py


.PHONY: test-goal-budget-recovery
test-goal-budget-recovery: consolidation-check
	PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:. $(PILOT_PYTHON) -m pytest -x --tb=short \
	  tests/app/test_goal_budget_http.py \
	  tests/product/test_goal_brief_pipeline.py::test_next_permission_failure_preserves_assessment_and_can_recover


.PHONY: test-followup-source-references
test-followup-source-references: consolidation-check
	PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:. $(PILOT_PYTHON) -m pytest -x --tb=short \
	  tests/answering/test_followup_source_references.py \
	  tests/product/test_pilot_journey_boundaries.py::test_company_question_followup_and_goal_switch_preserve_native_scope


.PHONY: test-goal-source-batches
test-goal-source-batches: consolidation-check
	PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:. $(PILOT_PYTHON) -m pytest -x --tb=short \
	  tests/providers/test_interaction_path_coverage.py::test_current_goal_reasoning_registration_is_mapped_in_actual_scope \
	  tests/providers/test_goal_source_batches.py \
	  tests/providers/test_host_owned_goal_acquisition.py::test_advertised_original_uses_canonical_acquisition_without_model_cursor \
	  tests/providers/test_configured_native_limits.py::test_configured_tool_limit_through_sdk_counts_invalid_calls_and_preserves_checkpoint[goal] \
	  tests/providers/test_native_goal_hardening.py::test_failed_local_packet_build_does_not_commit_context_catalog_or_schema


.PHONY: test-goal-flow-core
test-goal-flow-core: consolidation-check
	PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:. $(PILOT_PYTHON) -m pytest -x --tb=short \
	  tests/providers/test_goal_handoff_correction.py \
	  tests/providers/test_goal_deadlines.py \
	  tests/product/test_saved_goal_assessment_ask.py \
	  tests/system/test_goal_flow_core.py \
	  tests/providers/test_interaction_path_coverage.py::test_current_goal_reasoning_registration_is_mapped_in_actual_scope \
	  tests/providers/test_goal_source_batches.py \
	  tests/providers/test_configured_native_limits.py::test_configured_tool_limit_through_sdk_counts_invalid_calls_and_preserves_checkpoint[goal] \
	  tests/app/test_goal_budget_http.py \
	  tests/answering/test_followup_source_references.py \
	  tests/product/test_pilot_journey_boundaries.py::test_company_question_followup_and_goal_switch_preserve_native_scope

.PHONY: test-goal-host-core
test-goal-host-core: consolidation-check
	PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:. $(PILOT_PYTHON) -m pytest -x --tb=short \
	  tests/providers/test_goal_batch_work.py \
	  tests/semantic_loop/test_question_inquiry_authorization_work.py \
	  tests/product/test_goal_host_read_work.py \
	  tests/product/test_state_goal_impacts.py \
	  tests/product/test_scenarios_and_delegations.py \
	  tests/goals/test_goal_store.py::test_goal_support_authorizes_current_and_same_snapshot_in_one_read \
	  tests/app/test_goal_gap_human_http.py::test_http_reply_then_explicit_revision_have_distinct_effects \
	  tests/goals/test_goal_outcome_source_flow.py \
	  tests/goals/test_goal_change_scan_work.py \
	  tests/system/test_goal_flow_core.py \
	  tests/providers/test_goal_handoff_correction.py \
	  tests/providers/test_goal_source_batches.py::test_native_batch_reads_publish_gap_next_with_acl_recovery_and_cold_replay \
	  tests/goals/test_goal_next_core.py::test_private_uncited_input_blocks_declassification_and_revoked_replay \
	  tests/goals/test_goal_next_core.py::test_saved_next_authorizes_current_once_and_falls_back_for_history \
	  tests/goals/test_goal_gap_worker.py::test_new_watch_catches_transaction_in_progress_at_snapshot \
	  tests/product/test_goal_brief_pipeline.py::test_selected_goal_original_support_is_delivered_when_keyword_bootstrap_misses_it \
tests/product/test_goal_brief_pipeline.py::test_legacy_frozen_gap_question_keeps_its_original_source_acquisition \
tests/product/test_goal_brief_pipeline.py::test_known_goal_sources_stay_bounded_when_the_declared_budget_cannot_fit_them \
tests/product/test_goal_brief_pipeline.py::test_explicit_refresh_releases_generated_brief_and_next_and_replays \
tests/product/test_goal_brief_pipeline.py::test_cut_off_brief_corrects_before_native_http_publication \
tests/product/test_goal_brief_pipeline.py::test_authority_and_expected_version_precede_inference \
tests/product/test_goal_brief_pipeline.py::test_next_permission_failure_preserves_assessment_and_can_recover \
tests/product/test_goal_brief_pipeline.py::test_revision_between_read_and_enqueue_requires_explicit_corrected_request \
	  tests/app/test_goal_budget_http.py::test_goal_timeout_after_gap_preserves_completed_assessment_and_failed_next_without_retry

.PHONY: test-goal-dominant-latency
test-goal-dominant-latency: consolidation-check
	PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:. $(PILOT_PYTHON) -m pytest -x --tb=short \
	  tests/retrieval/test_candidate_visibility_work.py \
	  tests/retrieval/test_source_lexicon_work.py \
	  tests/semantic_loop/test_inquiry_admission_authorization_work.py \
	  tests/semantic_loop/test_goal_parallel_search.py

.PHONY: test-goal-save-latency
test-goal-save-latency: consolidation-check
	PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:. $(PILOT_PYTHON) -m pytest -x --tb=short \
	  tests/workflows/test_coverage_authorization_work.py \
	  tests/workflows/test_recovered_processing_coverage.py

.PHONY: test-goal-pilot-release
test-goal-pilot-release: consolidation-check
	PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:. $(PILOT_PYTHON) -m pytest -x --tb=short \
	  tests/goals/test_saved_next_denial.py \
	  tests/product/test_goal_ask_cli_journey.py \
	  tests/system/test_goal_flow_core.py

.PHONY: test-pilot-final-check
test-pilot-final-check: consolidation-check
	PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:. uv run pytest -x --tb=short \
	  tests/providers/test_search_budget_feedback.py \
	  tests/answering/test_product_state_first.py::test_full_packet_search_budget_corrects_before_consuming_search_allowance \
	  tests/product/test_goal_conversation_history.py
	npm --prefix plugins/web/client run test -- src/app/GoalConversationRecovery.test.tsx

.PHONY: test-assimilation-learning-handoff
test-assimilation-learning-handoff: consolidation-check
	PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=.:src uv run pytest -x --tb=short \
	  tests/app/test_assimilation_learning_handoff.py \
	  tests/providers/test_learning_graceful_budget_stop.py \
	  tests/providers/test_learning_phase_deadlines.py \
	  tests/providers/test_learning_native_budget.py

# Current entry-point lifecycle plus complete native Learning wire/recovery proof; no inference.
test-learning-delivery-active: consolidation-check
	PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src:. $(PILOT_PYTHON) -m pytest -x --tb=short \
	  tests/providers/test_process_cleanup_permissions.py \
	  tests/providers/test_terminal_process_completion.py \
	  tests/providers/test_learning_contact_control.py \
	  tests/providers/test_interaction_path_coverage.py \
	  tests/providers/test_learning_delivery_budget.py \
	  tests/providers/test_learning_delivery_invariants.py \
	  tests/providers/test_learning_selection_preparation.py \
	  tests/providers/test_learning_restore.py \
	  tests/providers/test_shared_learning_native_hardening.py::test_shared_sdk_learning_capability_gap_next_and_fresh_cold_replay \
	  tests/semantic_loop/test_learning_lookup_input_contract.py::test_initial_inquiry_input_revocation_denies_then_restores_publication_and_cold_replay \
	  tests/semantic_loop/test_learning_lookup_input_contract.py::test_lookup_only_inquiry_input_revocation_denies_then_restores_publication_and_cold_replay

# Pilot consolidation: Understand + Ask + native source setup. Founder Work is deferred.
.PHONY: pilot-runtime-names-check test-pilot-understand-ask
pilot-runtime-names-check:
	PYTHONPATH=src:. uv run --no-sync ruff check --select F821,F822,F823 src/fyralis
	PYTHONPATH=src:. uv run --no-sync python scripts/check_architecture.py

test-pilot-understand-ask: consolidation-check pilot-runtime-names-check
	PYTHONPATH=src:. uv run --no-sync pytest --tb=short \
	  tests/product/test_browser_session.py \
	  tests/product/test_company_operator_host.py \
	  tests/product/test_company_release.py \
	  tests/product/test_company_preview.py \
	  tests/product/test_ask_http.py \
	  tests/product/test_unified_ask.py \
	  tests/product/test_goal_conversation_history.py \
	  tests/product/test_first_read_latency.py \
	  tests/product/test_goal_intervention_projection.py \
	  tests/answering/test_product_state_first.py \
	  tests/providers/test_product_original_boundary.py \
	  tests/providers/test_codex_search_mcp.py \
	  tests/providers/test_native_read_continuations.py \
	  tests/providers/test_model_budget.py \
	  tests/evidence/test_document_store.py \
	  tests/connectors/test_document_runtime_namespace.py \
	  tests/product/test_saved_goal_assessment_ask.py \
	  tests/app/test_jira_trial_import_postgres.py \
	  tests/app/test_source_trial_think_postgres.py \
	  tests/app/test_document_projection_runtime.py \
	  tests/app/test_notion_document_projection.py \
	  tests/app/test_google_drive_document_projection.py \
	  tests/db/test_migrations.py

.PHONY: test-pilot-source-onboarding
test-pilot-source-onboarding: consolidation-check pilot-runtime-names-check
	PYTHONPATH=src:. uv run --no-sync pytest --tb=short \
	  tests/app/test_aws_sap_authority_convergence_postgres.py \
	  tests/deployment/test_follow_up_policy_roundtrip.py \
	  tests/app/test_source_onboarding_runtime.py::test_composed_hub_authenticates_and_mounts_only_jira \
	  tests/deployment/test_migration_bundle.py \
	  tests/deployment/test_database_access_contract.py \
	  tests/deployment/test_release_contract.py \
	  tests/deployment/test_release_build.py \
	  tests/deployment/test_upgrade_recovery_contract.py

# Fictional source content; actual native intake, Learning, Goal, Ask, correction and recovery.
# This gate never contacts a real model or a source account.
.PHONY: test-simulated-founder-journey
test-simulated-founder-journey: consolidation-check
	PYTHONPATH=src:. $(PILOT_PYTHON) -m pytest -x --tb=short \
	  tests/system/test_simulated_founder_sources.py \
	  tests/system/test_simulated_founder_journey.py \
	  tests/app/test_learning_normal_terminal.py \
	  tests/semantic_loop/test_learning_provider_inquiry_batches.py \
	  tests/evidence/test_signal_types.py \
	  tests/product/test_focus_read_authorization.py \
	  tests/app/test_grafana_authorization.py

# Source-bound provider-free human inquiry acceptance; never activates processing.
.PHONY: test-human-inquiries
test-human-inquiries:
	PYTHONPATH=src:. $(PILOT_PYTHON) scripts/qualify_human_inquiries.py --output docs/reports/artifacts/learning-from-people-20261109/native-proof.json

# Prompt precision plus the affected native inquiry/reply/correction/read/recovery lifecycle.
# Provider-free; this does not renew a model allowance or qualify autonomous semantic quality.
.PHONY: test-inquiry-precision
test-inquiry-precision: consolidation-check architecture contracts
	PYTHONPATH=src:. $(PILOT_PYTHON) -m pytest -x --tb=short \
	  tests/semantic_loop/test_assimilation_inquiry_containment.py \
	  tests/providers/test_codex_cli.py::test_inline_provider_only_offers_inquiry_opening_with_lookup \
	  tests/providers/test_source_claim_precision.py \
	  tests/providers/test_learning_instruction_owner.py \
	  tests/semantic_loop/test_semantic_topology_prompt.py \
	  tests/semantic_loop/test_runtime_loop.py::test_object_state_synthesis_uses_authorized_bootstrap_and_search_evidence \
	  tests/capabilities/test_inquiry_precision.py \
	  tests/capabilities/test_human_inquiry_loop.py \
	  tests/capabilities/test_contextual_walkthrough.py \
	  tests/app/test_host_owned_author_version.py \
	  tests/app/test_native_author_contract.py::test_author_contract_is_frozen_only_for_native_atomic_staging \
	  tests/app/test_author_only_assimilation.py::test_native_author_only_publication_and_cold_replay \
	  tests/app/test_human_inquiry_qualification.py

# Exact-source author assessment and native correction/publication/recovery. No paid contacts.
.PHONY: test-state-source-support
test-state-source-support: consolidation-check architecture contracts
	PYTHONPATH=src:. $(PILOT_PYTHON) -m pytest -x --tb=short \
	  tests/providers/test_state_source_support.py \
	  tests/providers/test_state_review_native.py \
	  tests/providers/test_shared_identity_core.py \
	  tests/providers/test_dynamic_investigation_schema.py \
	  tests/providers/test_native_structural_corrections.py \
	  tests/app/test_source_review_native_recovery.py \
	  tests/app/test_host_owned_author_version.py \
	  tests/app/test_author_only_assimilation.py::test_native_author_only_publication_and_cold_replay \
	  tests/capabilities/test_source_support_loop.py \
	  tests/app/test_human_inquiry_qualification.py

.PHONY: test-qualified-findings
test-qualified-findings: consolidation-check
	PYTHONPATH=src:. $(PILOT_PYTHON) -m mypy \
	  src/fyralis/providers/answer_wire.py \
	  src/fyralis/providers/product_ask_cli.py \
	  src/fyralis/providers/native_joint_policy.py
	PYTHONPATH=src:. $(PILOT_PYTHON) -m pytest -q \
	  tests/providers/test_state_answer_assembly.py \
	  tests/providers/test_state_composition.py \
	  tests/providers/test_ask_meaning_prompt.py \
	  tests/providers/test_ask_correction_wording.py \
	  tests/product/test_state_answer_loop.py \
	  tests/product/test_state_reconciliation_loop.py \
	  tests/product/test_state_normalization_loop.py \
	  tests/providers/test_answer_findings.py \
	  tests/answering/test_answer_basis_correction.py \
	  tests/answering/test_product_finding_context.py \
	  tests/product/test_qualified_findings_loop.py \
	  tests/providers/test_product_ask_cli.py \
	  tests/product/test_saved_goal_assessment_ask.py \
	  tests/answering/test_followup_current_version.py \
	  tests/answering/test_product_state_first.py \
	  tests/architecture/test_contract_snapshot.py \
	  tests/product/test_configured_ask.py

# Complete serial provider-free ERP gate. Requires a NEW output directory; no paid/model calls.
.PHONY: qualify-erp-core
ERP_CORE_OUTPUT ?=
ERP_CORE_RUNTIME_EVIDENCE ?= docs/reports/artifacts/erp-ingestion-core-20261125/agent-runtime-selection.json
qualify-erp-core:
	@test -n "$(ERP_CORE_OUTPUT)" || { echo 'Set ERP_CORE_OUTPUT to a new qualification directory'; exit 2; }
	PYTHONPATH=src:. .venv/bin/python scripts/qualify_erp_core.py \
	  --output-dir "$(ERP_CORE_OUTPUT)" --runtime-evidence "$(ERP_CORE_RUNTIME_EVIDENCE)"

.PHONY: qualify-sap-b1
SAP_B1_OUTPUT ?=
SAP_B1_RUNTIME_EVIDENCE ?= docs/reports/artifacts/sap-b1-plugin-20261126/agent-runtime-selection-v2.json
qualify-sap-b1:
	@test -n "$(SAP_B1_OUTPUT)" || { echo 'Set SAP_B1_OUTPUT to a new qualification directory'; exit 2; }
	PYTHONPATH=src:. .venv/bin/python scripts/qualify_sap_b1.py --output-dir "$(SAP_B1_OUTPUT)" --runtime-evidence "$(SAP_B1_RUNTIME_EVIDENCE)"

# Supported media no-prefix routing, exact stored-source Ask, authority and durable recovery.
.PHONY: test-whatsapp-media-ask
test-whatsapp-media-ask:
	PYTHONPATH=src:. uv run pytest -q \
	  tests/app/test_whatsapp_questions.py \
	  tests/app/test_whatsapp_media.py \
	  tests/app/test_whatsapp_media_runtime.py \
	  tests/app/test_whatsapp_media_ask_provider_free.py \
	  tests/app/test_whatsapp_media_postgres.py
