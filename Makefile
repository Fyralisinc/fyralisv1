.PHONY: setup format lint typecheck architecture contracts test migrate check test-current test-unit test-historical test-demo package-check release-contracts release-check release-candidate deployment-check long-horizon-corpus

setup:
	uv sync --all-groups

format:
	uv run ruff format src fyralis_evaluation tests scripts demo
	uv run ruff check --fix src fyralis_evaluation tests scripts demo

lint:
	PYTHONPATH=src:. uv run ruff format --check src fyralis_evaluation tests scripts demo
	PYTHONPATH=src:. uv run ruff check src fyralis_evaluation tests scripts demo

typecheck:
	PYTHONPATH=src:. uv run mypy

architecture:
	PYTHONPATH=src:. uv run python scripts/check_architecture.py

contracts:
	PYTHONPATH=src:. uv run python scripts/check_contract_snapshot.py

test: test-current

test-current:
	PYTHONPATH=src:. uv run pytest tests demo/rook/tests/test_server.py

test-unit:
	PYTHONPATH=src:. uv run pytest tests -m "not postgres"

# Real composition, boundary values, local repair and recovery; inference is
# forbidden by tests/conftest.py. Run before any paid Alpen qualification.
.PHONY: test-assimilation-gate test-assimilation-fast test-assimilation-integration
test-assimilation-gate:
	$(MAKE) test-assimilation-fast
	$(MAKE) typecheck architecture contracts
	$(MAKE) test-assimilation-integration

test-assimilation-fast:
	PYTHONPATH=src:. uv run --extra qualification pytest -x --tb=short \
	  tests/providers/test_openai_embeddings.py \
	  tests/semantic_loop/test_state_embedding_ranking.py \
	  tests/semantic_loop/test_company_state_fallback.py \
	  tests/semantic_loop/test_cross_object_write_selection.py \
	  tests/providers/test_joint_repair_gate.py \
	  tests/providers/test_evidence_navigation.py \
	  tests/goals/test_shared_goal_preparation.py \
	  tests/app/test_document_continuation.py \
	  tests/providers/test_native_joint_wire.py \
	  tests/app/test_assimilation_short_references.py \
	  tests/app/test_batched_resolve_read.py \
	  tests/app/test_alpen_recovery_timing.py \
	  tests/app/test_alpen_worker.py \
	  tests/app/test_alpen_recovery.py

test-assimilation-integration:
	PYTHONPATH=src:. uv run pytest -x --tb=short \
	  tests/architecture \
	  tests/app/test_atomic_joint_validator.py \
	  tests/app/test_current_command.py \
	  tests/app/test_shared_identity_batch.py \
	  tests/app/test_identity_repair_prevention.py \
	  tests/app/test_shared_state_readiness.py \
	  tests/app/test_shared_lookup_refresh.py \
	  tests/app/test_incremental_tool_context.py \
	  tests/app/test_system_soundness.py \
	  tests/providers/test_atomic_joint_contract.py \
	  tests/providers/test_precise_repair_feedback.py \
	  tests/providers/test_precise_context_delivery.py \
	  tests/providers/test_host_defect_abort.py \
	  tests/app/test_shared_evidence_reads.py \
	  tests/providers/test_codex_search_mcp.py \
	  tests/providers/test_assimilation_handles.py \
	  tests/providers/test_native_initial_packet.py \
	  tests/providers/test_object_lookup_refresh.py \
	  tests/semantic_loop/test_catalog_composition_gate.py \
	  tests/semantic_loop/test_inquiry_lookup.py \
	  tests/semantic_loop/test_investigations.py \
	  tests/workflows/test_assimilation.py \
	  tests/evidence/test_document_store.py \
	  tests/goals/test_goal_safety.py \
	  tests/goals/test_goal_rejection_diagnostics.py \
	  tests/goals/test_goal_continuation_sequences.py \
	  tests/goals/test_goal_shared_lookup.py \
	  tests/goals/test_goal_native_lookup_recovery.py \
	  tests/providers/test_goal_lookup_batch.py \
	  tests/objects/test_source_scoped_identity.py \
	  tests/semantic_loop/test_runtime_state_entry_routing.py \
	  tests/semantic_loop/test_state_entry_routing.py \
	  tests/semantic_loop/test_state_discovery.py \
	  tests/semantic_loop/test_state_discovery_operation.py \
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

check: lint typecheck architecture contracts package-check frontend-check test-current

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
	cd web && npm run format:check
	cd web && npm run typecheck
	cd web && npm test
	cd web && npm run build
