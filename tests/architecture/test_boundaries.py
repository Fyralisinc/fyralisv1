import ast
import inspect
from pathlib import Path

import fyralis.app.github_code_context as github_code_context
import fyralis.semantic_loop as semantic_loop
from fyralis.providers.codex_cli import CodexCliProvider
from fyralis.providers.codex_search_mcp import CodexSearchMcpServer
from scripts.check_architecture import check_file, check_tree, unbaselined_violations

ROOT = Path(__file__).resolve().parents[2]
FIXTURE_SOURCE = ROOT / "tests" / "architecture" / "fixtures" / "fyralis"


def test_repository_has_no_dependency_violations() -> None:
    assert unbaselined_violations(check_tree()) == []


def test_positive_and_negative_architecture_fixtures() -> None:
    allowed = FIXTURE_SOURCE / "memory" / "allowed.py"
    forbidden = FIXTURE_SOURCE / "evidence" / "forbidden.py"
    assert check_file(allowed, FIXTURE_SOURCE) == []
    violations = check_file(forbidden, FIXTURE_SOURCE)
    assert {item.message for item in violations} == {
        "evidence cannot import later/unapproved component memory",
        "cross-component import must use public package fyralis.memory",
    }


def test_ingestion_dependency_and_public_import_rules() -> None:
    allowed = FIXTURE_SOURCE / "ingestion" / "allowed.py"
    forbidden = FIXTURE_SOURCE / "ingestion" / "forbidden.py"
    assert check_file(allowed, FIXTURE_SOURCE) == []
    assert {item.message for item in check_file(forbidden, FIXTURE_SOURCE)} == {
        "ingestion cannot import later/unapproved component connectors",
        "cross-component import must use public package fyralis.evidence",
    }


def test_jira_connector_must_use_ingestion_instead_of_evidence() -> None:
    allowed = FIXTURE_SOURCE / "connectors" / "jira" / "allowed.py"
    forbidden = FIXTURE_SOURCE / "connectors" / "jira" / "forbidden.py"
    assert check_file(allowed, FIXTURE_SOURCE) == []
    assert {item.message for item in check_file(forbidden, FIXTURE_SOURCE)} == {
        "connectors/jira cannot import forbidden component fyralis.evidence"
    }


def test_github_connector_can_only_reach_foundation_and_public_ingestion_contracts() -> None:
    allowed = FIXTURE_SOURCE / "connectors" / "github" / "allowed.py"
    forbidden = FIXTURE_SOURCE / "connectors" / "github" / "forbidden.py"
    assert check_file(allowed, FIXTURE_SOURCE) == []
    assert {item.message for item in check_file(forbidden, FIXTURE_SOURCE)} == {
        "connectors cannot import later/unapproved component app",
        "connectors cannot import later/unapproved component code_index",
        "connectors cannot import later/unapproved component objects",
        "connectors cannot import later/unapproved component workflows",
        "connectors/github cannot import forbidden component fyralis.app",
        "connectors/github cannot import forbidden component fyralis.code_index",
        "connectors/github cannot import forbidden component fyralis.evidence",
        "connectors/github cannot import forbidden component fyralis.objects",
        "connectors/github cannot import forbidden component fyralis.workflows",
    }


def test_code_index_contracts_are_isolated_from_runtime_and_canonical_layers() -> None:
    allowed = FIXTURE_SOURCE / "code_index" / "allowed.py"
    forbidden = FIXTURE_SOURCE / "code_index" / "forbidden.py"
    assert check_file(allowed, FIXTURE_SOURCE) == []
    assert {item.message for item in check_file(forbidden, FIXTURE_SOURCE)} == {
        "code_index cannot import later/unapproved component app",
        "code_index cannot import later/unapproved component connectors",
        "code_index cannot import later/unapproved component evidence",
        "code_index cannot import later/unapproved component ingestion",
        "code_index cannot import later/unapproved component objects",
        "code_index cannot import later/unapproved component retrieval",
        "code_index cannot import later/unapproved component semantic_loop",
        "code_index cannot import later/unapproved component workflows",
        "code_index cannot import forbidden component fyralis.app",
        "code_index cannot import forbidden component fyralis.connectors",
        "code_index cannot import forbidden component fyralis.evidence",
        "code_index cannot import forbidden component fyralis.ingestion",
        "code_index cannot import forbidden component fyralis.objects",
        "code_index cannot import forbidden component fyralis.retrieval",
        "code_index cannot import forbidden component fyralis.semantic_loop",
        "code_index cannot import forbidden component fyralis.workflows",
    }


def test_only_the_code_index_adapter_may_import_cocoindex() -> None:
    allowed = FIXTURE_SOURCE / "code_index" / "cocoindex_adapter.py"
    forbidden = FIXTURE_SOURCE / "code_index" / "forbidden_cocoindex.py"

    assert check_file(allowed, FIXTURE_SOURCE) == []
    assert {item.message for item in check_file(forbidden, FIXTURE_SOURCE)} == {
        "external import cocoindex is restricted to code_index/cocoindex_adapter.py"
    }


def test_only_the_runtime_adapters_may_import_the_aws_sdk() -> None:
    allowed = FIXTURE_SOURCE / "connectors" / "runtime" / "s3.py"
    forbidden = FIXTURE_SOURCE / "connectors" / "jira" / "forbidden_s3_client.py"

    assert check_file(allowed, FIXTURE_SOURCE) == []
    assert {item.message for item in check_file(forbidden, FIXTURE_SOURCE)} == {
        "external import boto3 is restricted to connectors/runtime/aws_sdk.py, "
        "connectors/runtime/s3.py",
        "external import botocore is restricted to connectors/runtime/aws_sdk.py, "
        "connectors/runtime/s3.py",
    }


def test_only_the_kafka_runtime_adapter_may_import_the_kafka_sdk() -> None:
    allowed = FIXTURE_SOURCE / "connectors" / "runtime" / "kafka.py"
    forbidden = FIXTURE_SOURCE / "connectors" / "jira" / "forbidden_kafka_client.py"

    assert check_file(allowed, FIXTURE_SOURCE) == []
    assert {item.message for item in check_file(forbidden, FIXTURE_SOURCE)} == {
        "external import confluent_kafka is restricted to connectors/runtime/kafka.py"
    }


def test_provider_connectors_cannot_import_canonical_or_runtime_layers() -> None:
    expected = {
        "connectors cannot import later/unapproved component app",
        "connectors cannot import later/unapproved component objects",
        "connectors cannot import later/unapproved component workflows",
        "connectors/{provider} cannot import forbidden component fyralis.app",
        "connectors/{provider} cannot import forbidden component fyralis.evidence",
        "connectors/{provider} cannot import forbidden component fyralis.objects",
        "connectors/{provider} cannot import forbidden component fyralis.workflows",
    }
    for provider in (
        "slack",
        "notion",
        "fireflies",
        "gmail",
        "google_calendar",
        "grafana",
        "hibob",
        "ashby",
    ):
        forbidden = FIXTURE_SOURCE / "connectors" / provider / "forbidden.py"
        messages = {item.message for item in check_file(forbidden, FIXTURE_SOURCE)}
        assert messages == {message.format(provider=provider) for message in expected}


def test_telegram_connector_cannot_import_canonical_or_other_provider_layers() -> None:
    forbidden = FIXTURE_SOURCE / "connectors" / "telegram" / "forbidden.py"
    assert {item.message for item in check_file(forbidden, FIXTURE_SOURCE)} == {
        "connectors cannot import later/unapproved component app",
        "connectors cannot import later/unapproved component objects",
        "connectors cannot import later/unapproved component workflows",
        "connectors/telegram cannot import forbidden component fyralis.app",
        "connectors/telegram cannot import forbidden component fyralis.connectors.fireflies",
        "connectors/telegram cannot import forbidden component fyralis.evidence",
        "connectors/telegram cannot import forbidden component fyralis.objects",
        "connectors/telegram cannot import forbidden component fyralis.workflows",
    }


def test_runtime_donor_import_prefixes_are_rejected_exactly() -> None:
    forbidden = FIXTURE_SOURCE / "ingestion" / "forbidden_donor.py"
    assert {item.message for item in check_file(forbidden, FIXTURE_SOURCE)} == {
        "runtime import prefix fyraliscore is forbidden",
        "runtime import prefix lib.observability is forbidden",
        "runtime import prefix lib.shared is forbidden",
        "runtime import prefix services is forbidden",
    }


def test_runtime_donor_import_is_rejected_in_root_module() -> None:
    forbidden = FIXTURE_SOURCE / "forbidden_root.py"
    assert {item.message for item in check_file(forbidden, FIXTURE_SOURCE)} == {
        "runtime import prefix fyraliscore is forbidden"
    }


def test_relative_component_imports_are_resolved_before_enforcement() -> None:
    ingestion = FIXTURE_SOURCE / "ingestion" / "forbidden_relative.py"
    jira = FIXTURE_SOURCE / "connectors" / "jira" / "forbidden_relative.py"
    assert {item.message for item in check_file(ingestion, FIXTURE_SOURCE)} == {
        "ingestion cannot import later/unapproved component connectors"
    }
    assert {item.message for item in check_file(jira, FIXTURE_SOURCE)} == {
        "connectors/jira cannot import forbidden component fyralis.evidence"
    }


def test_split_from_imports_are_reconstructed_before_enforcement() -> None:
    ingestion = FIXTURE_SOURCE / "ingestion" / "forbidden_split.py"
    jira = FIXTURE_SOURCE / "connectors" / "jira" / "forbidden_split.py"
    assert {item.message for item in check_file(ingestion, FIXTURE_SOURCE)} == {
        "runtime import prefix lib.shared is forbidden"
    }
    assert {item.message for item in check_file(jira, FIXTURE_SOURCE)} == {
        "connectors/jira cannot import forbidden component fyralis.evidence"
    }


def test_constant_dynamic_donor_imports_are_rejected() -> None:
    forbidden = FIXTURE_SOURCE / "ingestion" / "forbidden_dynamic.py"
    assert {item.message for item in check_file(forbidden, FIXTURE_SOURCE)} == {
        "runtime import prefix fyraliscore is forbidden",
        "runtime import prefix services is forbidden",
    }


def test_github_v1_code_search_compatibility_surface_is_retired() -> None:
    assert not hasattr(semantic_loop, "InlineCodeSearchQuestions")
    assert not hasattr(github_code_context, "GitHubCodeContextCoordinatorV1")
    assert "execute_code_search" not in inspect.signature(CodexSearchMcpServer).parameters
    assert "code_search_executor" not in inspect.signature(CodexCliProvider).parameters
    mcp_source = (ROOT / "src/fyralis/providers/codex_search_mcp.py").read_text()
    assert 'name="search_code"' not in mcp_source
    assert '"github-code-context-use-v1"' not in mcp_source


def test_active_github_application_paths_do_not_select_legacy_chunk_profiles() -> None:
    forbidden = {
        "CODE_FILE_SELECTION_POLICY_DIGEST_V1",
        "MULTI_LANGUAGE_CODE_FILE_SELECTION_POLICY_DIGEST_V1",
        "PYTHON_GRAMMAR_BUNDLE_DIGEST_V1",
        "MULTI_LANGUAGE_GRAMMAR_BUNDLE_DIGEST_V1",
        "PYTHON_CHUNKING_POLICY_DIGEST_V1",
        "MULTI_LANGUAGE_CHUNKING_POLICY_DIGEST_V1",
    }
    paths = (
        *sorted((ROOT / "src/fyralis/app").glob("*.py")),
        ROOT / "scripts/run_github_company_trial.py",
    )

    for path in paths:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        imported = {
            alias.name
            for node in ast.walk(tree)
            if isinstance(node, ast.ImportFrom)
            for alias in node.names
        }
        assert imported.isdisjoint(forbidden), path.relative_to(ROOT)


def test_active_github_v1_path_cannot_select_scip_or_language_servers() -> None:
    forbidden_modules = {
        "fyralis.code_index.go_definition_navigation",
        "fyralis.code_index.go_session_supervisor",
        "fyralis.code_index.gopls_process",
        "fyralis.code_index.lsp_qualification",
        "fyralis.code_index.lsp_session_qualification",
        "fyralis.code_index.scip",
        "fyralis.code_index.scip_qualification",
        "fyralis.code_index.scip_runner",
    }
    forbidden_names = {
        "GoDefinitionNavigationServiceV1",
        "GoSessionSupervisorV1",
        "ScipEnrichmentPolicyV1",
        "ScipImportV1",
        "run_scip_indexer_v1",
    }
    paths = (
        *sorted((ROOT / "src/fyralis/app").glob("*.py")),
        ROOT / "scripts/run_github_company_trial.py",
    )

    for path in paths:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        imported_modules = {
            node.module
            for node in ast.walk(tree)
            if isinstance(node, ast.ImportFrom) and node.module is not None
        }
        imported_names = {
            alias.name
            for node in ast.walk(tree)
            if isinstance(node, ast.ImportFrom)
            for alias in node.names
        }
        assert imported_modules.isdisjoint(forbidden_modules), path.relative_to(ROOT)
        assert imported_names.isdisjoint(forbidden_names), path.relative_to(ROOT)

    command = ROOT / "scripts/run_github_company_trial.py"
    tree = ast.parse(command.read_text(encoding="utf-8"), filename=str(command))
    identities = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "CodeIndexGenerationIdentityV1"
    ]
    assert len(identities) == 1
    scip_values = [
        keyword.value
        for keyword in identities[0].keywords
        if keyword.arg == "scip_indexer_matrix_digest"
    ]
    assert len(scip_values) == 1
    assert isinstance(scip_values[0], ast.Constant) and scip_values[0].value is None

    parser_options = {
        argument.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "add_argument"
        for argument in node.args
        if isinstance(argument, ast.Constant) and isinstance(argument.value, str)
    }
    assert not any("scip" in option or "gopls" in option for option in parser_options)
