"""Implementation-level offline gate proof; all values are synthetic declarations."""

from __future__ import annotations

import copy
import json
import subprocess
import sys
from pathlib import Path

import pytest

from fyralis.app.sap_b1_partner_onboarding import evaluate_sap_b1_partner_onboarding

PYTHON = sys.executable
ROOT = Path(__file__).resolve().parents[2]


def profile():
    return {
        "schema_version": "sap-b1-partner-profile-v1",
        "private_ticket_ref": "synthetic-ticket",
        "identity": {
            "source_instance_id": "opaque-source-a",
            "company_db": "DEMO_A",
            "environment": "sandbox",
            "confirmed_source_instance_id": "opaque-source-a",
            "confirmed_company_db": "DEMO_A",
            "confirmed_environment": "sandbox",
            "independent_confirmation_ref": "confirmation-ref",
            "known_record_evidence_ref": "known-record-attestation",
        },
        "access": {
            "service_root": "https://sap.invalid/b1s/v2",
            "b1_version_patch": "10.0-test-patch",
            "database_engine": "hana",
            "api_version": "v2",
            "authentication": "standard",
            "route": "direct",
            "api_permission": True,
            "network_permission": True,
            "integration_account_permitted": True,
            "sandbox_approved": True,
            "ca_trust_ref": "ca-ref",
            "account_restrictions_ref": "account-ref",
            "network_approval_ref": "network-ref",
        },
        "approved_resources": [
            {
                "resource": "Items",
                "expected_records": 0,
                "visibility_ref": "visibility-ref",
                "independent_control_ref": "affirmative-zero-ref",
                "approval_ref": "approval-ref",
            }
        ],
        "discovered_resources": ["Items", "Invoices"],
        "additional_data_or_change_required": False,
        "targets": {
            "largest_record_bytes": 1024,
            "page_bytes": 8192,
            "records_per_page": 8,
            "concurrency": 1,
            "physical_calls": 100,
            "calls_per_minute": 10.0,
            "contact_timeout_seconds": 2.0,
            "session_limit": 1,
            "session_lifetime_seconds": 60.0,
            "initial_import_seconds": 120.0,
            "refresh_seconds": 60.0,
            "maximum_source_age_seconds": 300.0,
            "memory_bytes": 100000,
            "spool_bytes": 100000,
            "storage_bytes": 1000000,
            "recovery_time_seconds": 120.0,
            "recovery_point_seconds": 0.0,
        },
        "operations": {
            "reporting_timezone": "Asia/Kathmandu",
            "reporting_cutoffs_ref": "cutoffs-ref",
            "maintenance_windows_ref": "explicit-no-maintenance-ref",
            "retention_days": 30.0,
            "retention_policy_ref": "retention-ref",
            "partner_contact_ref": "partner-ref",
            "administrator_ref": "admin-ref",
            "data_owner_ref": "data-ref",
            "finance_owner_ref": "finance-ref",
            "incident_owner_ref": "incident-ref",
        },
    }


def codes(value):
    return {i.code for i in evaluate_sap_b1_partner_onboarding(value).issues}


def test_on01_variants_and_explicit_correction():
    value = profile()
    original = copy.deepcopy(value)
    assert (
        evaluate_sap_b1_partner_onboarding(value).status
        == "ready_for_authorized_sandbox_qualification"
    )
    assert value == original
    value["access"]["authentication"] = "alternate"
    value["access"]["route"] = "outbound_only"
    value["additional_data_or_change_required"] = True
    report = evaluate_sap_b1_partner_onboarding(value)
    assert report.status == "compatibility_required"
    assert report.required_packages == ["G9", "G10", "G11"]
    del value["private_ticket_ref"]
    assert evaluate_sap_b1_partner_onboarding(value).status == "incomplete"
    assert evaluate_sap_b1_partner_onboarding(value).required_packages == ["G9", "G10", "G11"]
    assert evaluate_sap_b1_partner_onboarding(original).activation_authorized is False


def test_on02_wrong_valid_company_and_production_need_explicit_correction():
    value = profile()
    value["identity"]["company_db"] = "OTHER_VALID_COMPANY"
    assert "identity_mismatch" in codes(value)
    value["identity"]["company_db"] = "DEMO_A"
    value["identity"]["environment"] = "production"
    value["identity"]["confirmed_environment"] = "production"
    assert "sandbox_required" in codes(value)
    value["identity"]["environment"] = value["identity"]["confirmed_environment"] = "sandbox"
    assert not codes(value)


def test_on03_discovery_does_not_approve_and_zero_needs_control():
    value = profile()
    value["discovered_resources"].append("Payments")
    assert not codes(value)
    assert len(value["approved_resources"]) == 1
    del value["approved_resources"][0]["independent_control_ref"]
    assert "missing_declarations" in codes(value)
    value["approved_resources"][0]["independent_control_ref"] = "affirmative-zero"
    assert not codes(value)
    value["approved_resources"][0]["resource"] = "Payments"
    assert "G11_required" in codes(value)


@pytest.mark.parametrize(
    "field,code",
    [
        ("api_permission", "api_permission_required"),
        ("network_permission", "network_permission_required"),
        ("integration_account_permitted", "account_permission_required"),
    ],
)
def test_on04_partner_task_and_corrected_same_scope(field, code):
    value = profile()
    value["access"][field] = False
    report = evaluate_sap_b1_partner_onboarding(value)
    assert report.status == "partner_blocked"
    assert code in codes(value)
    value["access"][field] = True
    assert not codes(value)


@pytest.mark.parametrize(
    "mutate",
    [
        lambda p: p.update(password="private-secret-canary"),
        lambda p: p["targets"].update(refresh_seconds=float("inf")),
        lambda p: p["targets"].update(concurrency=True),
        lambda p: p["operations"].update(reporting_timezone="Unknown/Example"),
        lambda p: p["access"].update(service_root="https://sap.invalid/b1s/v1"),
        lambda p: p.update(approved_resources=[]),
        lambda p: p["operations"].update(incident_owner_ref="   "),
    ],
)
def test_closed_invalid_profiles_redact(mutate):
    value = profile()
    mutate(value)
    report = evaluate_sap_b1_partner_onboarding(value)
    assert report.status == "incomplete"
    output = report.model_dump_json()
    assert "invalid_profile" in output
    assert "private-secret-canary" not in output
    assert "sap.invalid" not in output


def cli(path):
    return subprocess.run(
        [PYTHON, str(ROOT / "scripts/check_sap_b1_partner_onboarding.py"), str(path)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=30,
    )


def test_cli_regular_json_success_and_private_errors(tmp_path):
    path = tmp_path / "PRIVATE_PATH_CANARY"
    path.write_text(json.dumps(profile()))
    result = cli(path)
    assert result.returncode == 0 and not result.stderr
    assert json.loads(result.stdout)["activation_authorized"] is False
    for body in (
        '{"password":"PRIVATE_BODY_CANARY", "password":1}',
        '{"x": NaN}',
        '{"x": 1e999}',
        "[[" * 5000,
        "x" * 65537,
    ):
        path.write_text(body)
        result = cli(path)
        assert result.returncode == 2 and not result.stderr
        assert "PRIVATE_" not in result.stdout
        assert "invalid_json" in result.stdout
    path.write_bytes(b"\xff")
    assert "invalid_json" in cli(path).stdout
    link = tmp_path / "link"
    link.symlink_to(path)
    assert "input_unavailable" in cli(link).stdout
    assert "input_unavailable" in cli(tmp_path).stdout


def test_evaluation_has_no_provider_or_native_io(monkeypatch):
    import builtins
    import socket

    def forbidden(*args, **kwargs):
        raise AssertionError("unexpected I/O")

    # Warm timezone catalog lookup before fencing I/O; evaluation has no native clients.
    assert not codes(profile())
    monkeypatch.setattr(socket, "socket", forbidden)
    monkeypatch.setattr(builtins, "open", forbidden)
    assert not codes(profile())


@pytest.mark.parametrize(
    "field,bad,good",
    [("largest_record_bytes", 9000, 1024), ("concurrency", 2, 1), ("physical_calls", 2, 3)],
)
def test_contradictory_target_correction(field, bad, good):
    value = profile()
    value["targets"][field] = bad
    assert "invalid_profile" in codes(value)
    value["targets"][field] = good
    assert not codes(value)


def test_control_character_reference_correction():
    value = profile()
    value["private_ticket_ref"] = "ref\x00private"
    assert "invalid_profile" in codes(value)
    value["private_ticket_ref"] = "corrected-ref"
    assert not codes(value)


def test_public_sap_facade_reuses_exact_native_contracts():
    from fyralis.connectors import SAP_B1_RESOURCE_KEYS, SapB1ConfigV1
    from fyralis.connectors.sap_b1.types import RESOURCE_KEYS
    from fyralis.connectors.sap_b1.types import SapB1ConfigV1 as NativeSapB1ConfigV1

    assert SapB1ConfigV1 is NativeSapB1ConfigV1
    assert SAP_B1_RESOURCE_KEYS is RESOURCE_KEYS


def test_cli_wrong_company_then_explicit_correction(tmp_path):
    value = profile()
    path = tmp_path / "private-correction-profile.json"
    value["identity"]["company_db"] = "OTHER_VALID_COMPANY"
    path.write_text(json.dumps(value))
    rejected = cli(path)
    assert rejected.returncode == 2 and not rejected.stderr
    assert "identity_mismatch" in rejected.stdout
    assert "OTHER_VALID_COMPANY" not in rejected.stdout
    value["identity"]["company_db"] = "DEMO_A"
    path.write_text(json.dumps(value))
    corrected = cli(path)
    assert corrected.returncode == 0 and not corrected.stderr
    report = json.loads(corrected.stdout)
    assert report["status"] == "ready_for_authorized_sandbox_qualification"
    assert report["activation_authorized"] is False
