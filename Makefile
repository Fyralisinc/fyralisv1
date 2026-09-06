.PHONY: setup format lint typecheck architecture contracts test migrate release-contracts release-check release-candidate deployment-check long-horizon-corpus long-horizon-corpus-validate companyyear-execute companyyear-query i0 i1 i2 i3 i4 i5 i6 i7 i8 i9 i10 check

setup:
	uv sync --all-groups

format:
	uv run ruff format src tests scripts
	uv run ruff check --fix src tests scripts

lint:
	PYTHONPATH=src:. uv run ruff format --check src tests scripts
	PYTHONPATH=src:. uv run ruff check src tests scripts

typecheck:
	PYTHONPATH=src:. uv run mypy

architecture:
	PYTHONPATH=src:. uv run python scripts/check_architecture.py

contracts:
	PYTHONPATH=src:. uv run python scripts/check_contract_snapshot.py

test:
	PYTHONPATH=src:. uv run pytest

migrate:
	PYTHONPATH=src:. uv run python scripts/migrate.py

release-contracts:
	PYTHONPATH=src:. uv run pytest tests/deployment

release-check:
	PYTHONPATH=src:. uv run python scripts/check_release.py

release-candidate:
	PYTHONPATH=src:. uv run python scripts/build_release.py

deployment-check:
	@test -n "$(HELM)" || (echo "HELM is required" && exit 2)
	@test -n "$(DEPLOY_VALUES)" || (echo "DEPLOY_VALUES is required" && exit 2)
	@test -n "$(RELEASE_DIR)" || (echo "RELEASE_DIR is required" && exit 2)
	@test -n "$(WHEEL)" || (echo "WHEEL is required" && exit 2)
	PYTHONPATH=src:. uv run python scripts/check_deployment.py \
		--helm "$(HELM)" \
		--values "$(DEPLOY_VALUES)" \
		--manifest "$(RELEASE_DIR)/release-manifest.json" \
		--wheel "$(WHEEL)" \
		--sbom "$(RELEASE_DIR)/sbom.cdx.json" \
		--scan-report "$(RELEASE_DIR)/grype-report.json"

long-horizon-corpus:
	PYTHONPATH=src:. uv run python scripts/materialize_long_horizon_corpus.py

long-horizon-corpus-validate:
	PYTHONPATH=src:. uv run python scripts/materialize_long_horizon_corpus.py --validate-only

companyyear-execute:
	PYTHONPATH=src:. uv run python scripts/run_companyyear_corpus.py

companyyear-query:
	@test -n "$(RUN_DIR)" || (echo "RUN_DIR is required" && exit 2)
	@test -n "$(QUESTION)" || (echo "QUESTION is required" && exit 2)
	PYTHONPATH=src:. uv run python scripts/query_companyyear_state.py --run-dir "$(RUN_DIR)" --question "$(QUESTION)"

i0:
	PYTHONPATH=src:. uv run python scripts/run_i0.py

i1:
	PYTHONPATH=src:. uv run python scripts/run_i1.py

i2:
	PYTHONPATH=src:. uv run python scripts/run_i2.py

i3:
	PYTHONPATH=src:. uv run python scripts/run_i3.py

i4:
	PYTHONPATH=src:. uv run python scripts/run_i4.py

i5:
	PYTHONPATH=src:. uv run python scripts/run_i5.py

i6:
	PYTHONPATH=src:. uv run python scripts/run_i6.py

i7:
	PYTHONPATH=src:. uv run python scripts/run_i7.py

i8:
	PYTHONPATH=src:. uv run python scripts/run_i8.py

i9:
	PYTHONPATH=src:. uv run python scripts/run_i9.py

i10:
	PYTHONPATH=src:. uv run python scripts/run_i10.py

check: lint typecheck architecture contracts i10 test
