.PHONY: setup format lint typecheck architecture contracts test migrate check test-current test-unit test-historical test-demo package-check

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

test-historical:
	PYTHONPATH=src:. uv run pytest --historical tests/evaluation tests/scripts tests/historical

test-demo:
	PYTHONPATH=src:. uv run pytest demo/rook/tests/test_server.py

package-check:
	PYTHONPATH=src:. uv run python scripts/check_package.py

migrate:
	PYTHONPATH=src:. uv run python scripts/migrate.py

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
