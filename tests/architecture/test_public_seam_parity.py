"""Owner facades must retain persisted identities and the exact native codec."""

import hashlib
import importlib

import pytest

from fyralis.foundation import PrincipalContext
from fyralis.semantic_loop import scientific_learning_digest, state_access_scope_digest


@pytest.mark.parametrize(
    ("owner", "public", "module", "internal"),
    [
        ("semantic_loop", "scientific_learning_digest", "scientific_learning", "_digest"),
        ("semantic_loop", "state_access_scope_digest", "object_states", "_access_scope_digest"),
        ("semantic_loop", "validate_state_vectors", "state_discovery", "_vectors"),
        ("semantic_loop", "inquiry_writers_visible", "investigations", "_inquiry_writers_visible"),
        ("semantic_loop", "repair_diagnostic_guidance", "prompts", "_repair_diagnostic_guidance"),
        (
            "providers",
            "belief_reconciliation_output_schema",
            "codex_cli",
            "_belief_reconciliation_output_schema",
        ),
        (
            "providers",
            "belief_reconciliation_payload",
            "codex_cli",
            "_belief_reconciliation_payload",
        ),
        (
            "providers",
            "parse_belief_reconciliation_response",
            "codex_cli",
            "_parse_belief_reconciliation_response",
        ),
    ],
)
def test_public_seam_retains_exact_owner_implementation(owner, public, module, internal):
    facade = importlib.import_module(f"fyralis.{owner}")
    implementation = importlib.import_module(f"fyralis.{owner}.{module}")
    assert getattr(facade, public) is getattr(implementation, internal)


def test_learning_digest_preserves_unicode_receipt_bytes():
    # A superficially similar Goal digest escapes Unicode and changes saved commands.
    value = {"z": ["café", "नेपाल"], "a": "Δ"}
    expected = hashlib.sha256('{"a":"Δ","z":["café","नेपाल"]}'.encode()).hexdigest()
    assert scientific_learning_digest(value) == expected


def test_access_scope_digest_retains_order_and_unicode_bytes():
    principal = PrincipalContext(
        tenant_id="tenant-élan",
        principal_id="person-Δ",
        policy_version=1,
        compartments=frozenset({"z", "café"}),
    )
    expected = hashlib.sha256('["tenant-élan","person-Δ",1,["café","z"]]'.encode()).hexdigest()
    assert state_access_scope_digest(principal) == expected


def test_sap_projected_record_public_alias_retains_exact_codec_owner():
    from fyralis.connectors import SapB1Failure, decode_projected_record_v1
    from fyralis.connectors.sap_b1.extraction import decode_projected_record_v1 as implementation
    from fyralis.connectors.sap_b1.types import SapB1Failure as failure_owner

    assert decode_projected_record_v1 is implementation
    assert SapB1Failure is failure_owner


def test_sap_real_profile_public_aliases_retain_exact_owner():
    from fyralis import connectors
    from fyralis.connectors.sap_b1 import real_types

    for name in (
        "REAL_CONFIG_ADAPTER",
        "SapB1DatabaseBoundsV2",
        "SapB1DatabaseConfigV2",
        "SapB1DiApiBoundsV2",
        "SapB1DiApiConfigV2",
        "SapB1HanaEndpointV2",
        "SapB1RealBoundsV2",
        "SapB1RealConfigV2",
        "SapB1SdkProfileV2",
        "SapB1SqlServerEndpointV2",
        "sap_b1_real_authority_digest",
    ):
        assert getattr(connectors, name) is getattr(real_types, name)
        assert name in connectors.__all__


def test_sap_native_codec_public_aliases_retain_exact_owner():
    from fyralis import connectors
    from fyralis.connectors.sap_b1 import extraction_v2

    for name in (
        "EXTRACTION_VERSION_V2",
        "decode_native_cursor_v2",
        "decode_native_extraction_v2",
        "decode_projected_record_v2",
        "encode_native_cursor_v2",
        "encode_native_extraction_v2",
        "native_key_order_for_config_v2",
    ):
        assert getattr(connectors, name) is getattr(extraction_v2, name)
        assert name in connectors.__all__


def test_sap_cutover_preflight_public_alias_retains_exact_mapping_owner():
    from fyralis.connectors import require_projection_compatibility_v2
    from fyralis.connectors.sap_b1.mapping import require_projection_compatibility_v2 as owner

    assert require_projection_compatibility_v2 is owner


def test_sap_source_composition_aliases_retain_exact_owners():
    from fyralis import connectors

    for module, names in (
        (
            "alternate_types",
            ("SapB1DatabaseConfigV1", "SapB1DiApiConfigV1", "SapB1ServiceLayerMethodV1"),
        ),
        ("types", ("SapB1CredentialsV1",)),
        ("acquisition", ("sap_b1_authority_digest",)),
        ("database", ("read_database_page",)),
        ("database_v2", ("read_database_page_v2",)),
        ("database_hana", ("HdbcliFactory",)),
        ("database_odbc", ("Odbc18Factory",)),
        ("di_api", ("DiApiHelperCommand", "read_di_api_page")),
        (
            "di_api_v2",
            ("DiApiHelperCommandV2", "read_di_api_page_v2", "verify_local_helper_artifacts_v2"),
        ),
        ("mapping", ("service_layer_projection_v2",)),
        ("normalization", ("SapB1RawNormalizerV1",)),
        ("coverage", ("read_sap_b1_retained_capture_v1",)),
    ):
        owner = importlib.import_module("fyralis.connectors.sap_b1." + module)
        for name in names:
            assert getattr(connectors, name) is getattr(owner, name)
            assert name in connectors.__all__


def test_native_effect_guard_public_aliases_retain_one_runtime_owner():
    from fyralis.connectors import guard_acquisition_effects_v1
    from fyralis.connectors.runtime import guard_acquisition_effects_v1 as runtime
    from fyralis.connectors.runtime.acquisition import guard_acquisition_effects_v1 as owner

    assert guard_acquisition_effects_v1 is runtime is owner


def test_invoice_and_workflow_report_resources_keep_distinct_public_owners():
    from fyralis import connectors
    from fyralis.connectors.operations import jagadamba_invoice, workflow_records

    assert connectors.REPORTS_RESOURCE is jagadamba_invoice.REPORTS_RESOURCE
    assert connectors.WORKFLOW_REPORTS_RESOURCE is workflow_records.REPORTS_RESOURCE
    assert connectors.REPORTS_RESOURCE == "invoice-reports"
    assert connectors.WORKFLOW_REPORTS_RESOURCE == "workflow-reports"
