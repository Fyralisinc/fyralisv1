"""Independent OFFLINE G0 witnesses; no implementation-test fixtures are imported."""

from __future__ import annotations

import copy
import json
import os
import socket
import subprocess
import sys
from pathlib import Path

import pytest

from fyralis.app import sap_b1_partner_onboarding as onboarding

READY = "ready_for_authorized_sandbox_qualification"


def declaration() -> dict:
    """Synthetic QA owner data, independently specified; references contain no secrets."""
    return {
        "schema_version": "sap-b1-partner-profile-v1",
        "private_ticket_ref": "qa-case:orion-043",
        "identity": {
            "source_instance_id": "qa-source:orion-east",
            "company_db": "QA_ORION_043",
            "environment": "sandbox",
            "confirmed_source_instance_id": "qa-source:orion-east",
            "confirmed_company_db": "QA_ORION_043",
            "confirmed_environment": "sandbox",
            "independent_confirmation_ref": "qa-attestation:identity-29",
            "known_record_evidence_ref": "qa-evidence:known-item-82",
        },
        "access": {
            "service_root": "https://orion-qa.invalid:50000/b1s/v2",
            "b1_version_patch": "10.0 QA patch 043",
            "database_engine": "sql",
            "api_version": "v2",
            "authentication": "standard",
            "route": "direct",
            "api_permission": True,
            "network_permission": True,
            "integration_account_permitted": True,
            "sandbox_approved": True,
            "ca_trust_ref": "qa-ca:orion-root",
            "account_restrictions_ref": "qa-policy:readonly-043",
            "network_approval_ref": "qa-route:approved-egress",
        },
        "approved_resources": [
            {
                "resource": "Items",
                "expected_records": 37,
                "visibility_ref": "qa-visibility:items-only",
                "independent_control_ref": "qa-control:37-items",
                "approval_ref": "qa-approval:items-043",
            }
        ],
        "discovered_resources": ["Items", "Orders", "Invoices", "IncomingPayments"],
        "additional_data_or_change_required": False,
        "targets": {
            "largest_record_bytes": 937,
            "page_bytes": 8191,
            "records_per_page": 7,
            "concurrency": 1,
            "physical_calls": 23,
            "calls_per_minute": 19.0,
            "contact_timeout_seconds": 1.7,
            "session_limit": 2,
            "session_lifetime_seconds": 887.0,
            "initial_import_seconds": 93.0,
            "refresh_seconds": 71.0,
            "maximum_source_age_seconds": 211.0,
            "memory_bytes": 8388608,
            "spool_bytes": 65537,
            "storage_bytes": 262147,
            "recovery_time_seconds": 101.0,
            "recovery_point_seconds": 0.0,
        },
        "operations": {
            "reporting_timezone": "Asia/Kathmandu",
            "reporting_cutoffs_ref": "qa-cutoffs:08-17",
            "maintenance_windows_ref": "qa-maintenance:sunday",
            "retention_days": 13.0,
            "retention_policy_ref": "qa-retention:13-days",
            "partner_contact_ref": "qa-owner:partner",
            "administrator_ref": "qa-owner:admin",
            "data_owner_ref": "qa-owner:data",
            "finance_owner_ref": "qa-owner:finance",
            "incident_owner_ref": "qa-owner:incident",
        },
    }


def evaluate(profile: object):
    result = onboarding.evaluate_sap_b1_partner_onboarding(profile)
    assert result.scope == "offline_declarations_only"
    assert result.activation_authorized is False
    return result


def issue_codes(report) -> set[str]:
    assert all(issue.action.strip() for issue in report.issues)
    return {issue.code for issue in report.issues}


def test_on01_complete_declaration_is_only_sandbox_qualification_eligibility(monkeypatch):
    def forbidden_contact(*args, **kwargs):
        pytest.fail("Offline declaration evaluation attempted network I/O")

    monkeypatch.setattr(socket, "create_connection", forbidden_contact)
    monkeypatch.setattr(socket.socket, "connect", forbidden_contact)
    profile = declaration()
    original = copy.deepcopy(profile)
    result = evaluate(profile)
    assert result.status == READY
    assert result.issues == []
    assert result.required_packages == []
    assert profile == original
    public = result.model_dump_json()
    for private_value in (
        profile["private_ticket_ref"],
        profile["identity"]["company_db"],
        profile["identity"]["source_instance_id"],
        profile["access"]["service_root"],
    ):
        assert private_value not in public


@pytest.mark.parametrize(
    ("section", "field", "value", "status", "code", "packages"),
    [
        ("access", "authentication", "alternate", "compatibility_required", "G9_required", ["G9"]),
        (
            "access",
            "authentication",
            "interactive_only",
            "partner_blocked",
            "machine_auth_required",
            ["G9"],
        ),
        ("access", "route", "gateway", "compatibility_required", "G9_required", ["G9"]),
        ("access", "route", "outbound_only", "compatibility_required", "G10_required", ["G10"]),
        ("access", "route", "unavailable", "partner_blocked", "route_unavailable", []),
        ("access", "api_permission", False, "partner_blocked", "api_permission_required", []),
        (
            "access",
            "network_permission",
            False,
            "partner_blocked",
            "network_permission_required",
            [],
        ),
        (
            "access",
            "integration_account_permitted",
            False,
            "partner_blocked",
            "account_permission_required",
            [],
        ),
        ("access", "sandbox_approved", False, "partner_blocked", "sandbox_required", []),
    ],
)
def test_on01_on04_negative_then_explicit_correction(section, field, value, status, code, packages):
    profile = declaration()
    correction = profile[section][field]
    profile[section][field] = value
    result = evaluate(profile)
    assert result.status == status
    assert code in issue_codes(result)
    assert result.required_packages == packages
    assert evaluate(profile).status == status  # No implicit retry or self-correction.
    profile[section][field] = correction
    assert evaluate(profile).status == READY


@pytest.mark.parametrize("field", ["company_db", "source_instance_id", "environment"])
def test_on02_wrong_company_source_or_environment_requires_explicit_correction(field):
    profile = declaration()
    profile["identity"][field] = "production" if field == "environment" else "QA_OTHER"
    result = evaluate(profile)
    assert result.status == "partner_blocked"
    assert "identity_mismatch" in issue_codes(result)
    profile["identity"][field] = profile["identity"]["confirmed_" + field]
    assert evaluate(profile).status == READY


def test_on02_consistently_declared_production_is_still_blocked():
    profile = declaration()
    profile["identity"]["environment"] = "production"
    profile["identity"]["confirmed_environment"] = "production"
    result = evaluate(profile)
    assert result.status == "partner_blocked"
    assert "sandbox_required" in issue_codes(result)
    profile["identity"]["environment"] = "sandbox"
    profile["identity"]["confirmed_environment"] = "sandbox"
    assert evaluate(profile).status == READY


@pytest.mark.parametrize(
    "field", ["expected_records", "visibility_ref", "independent_control_ref", "approval_ref"]
)
def test_on03_resource_controls_must_be_explicit_and_correctable(field):
    profile = declaration()
    previous = profile["approved_resources"][0].pop(field)
    assert evaluate(profile).status == "incomplete"
    profile["approved_resources"][0][field] = previous
    assert evaluate(profile).status == READY


def test_on03_unknown_count_is_not_zero_and_discovery_never_expands_approval():
    profile = declaration()
    profile["approved_resources"][0]["expected_records"] = None
    assert evaluate(profile).status == "incomplete"
    profile["approved_resources"][0]["expected_records"] = 0
    assert evaluate(profile).status == READY
    assert [r["resource"] for r in profile["approved_resources"]] == ["Items"]
    profile["approved_resources"][0]["resource"] = "IncomingPayments"
    assert evaluate(profile).required_packages == ["G11"]
    profile["approved_resources"][0]["resource"] = "Items"
    assert evaluate(profile).status == READY


def test_on03_empty_or_duplicate_resource_approval_rejects_then_corrects():
    profile = declaration()
    resources = copy.deepcopy(profile["approved_resources"])
    profile["approved_resources"] = []
    assert evaluate(profile).status == "incomplete"
    profile["approved_resources"] = resources * 2
    assert evaluate(profile).status == "incomplete"
    profile["approved_resources"] = resources
    assert evaluate(profile).status == READY


@pytest.mark.parametrize("target", list(declaration()["targets"]))
def test_on03_every_numeric_target_required_then_explicit_correction(target):
    profile = declaration()
    value = profile["targets"].pop(target)
    assert evaluate(profile).status == "incomplete"
    profile["targets"][target] = value
    assert evaluate(profile).status == READY


@pytest.mark.parametrize("invalid", [True, "37", -1, float("nan"), float("inf")])
def test_on03_numeric_controls_reject_coercion_nonfinite_and_negative(invalid):
    profile = declaration()
    profile["approved_resources"][0]["expected_records"] = invalid
    assert evaluate(profile).status == "incomplete"
    profile["approved_resources"][0]["expected_records"] = 37
    assert evaluate(profile).status == READY


def test_on01_multiple_blockers_retain_compatibility_tasks_when_incomplete():
    profile = declaration()
    del profile["targets"]["physical_calls"]
    profile["access"]["api_permission"] = False
    profile["access"]["authentication"] = "alternate"
    profile["access"]["route"] = "outbound_only"
    profile["additional_data_or_change_required"] = True
    result = evaluate(profile)
    assert result.status == "incomplete"
    assert result.required_packages == ["G9", "G10", "G11"]
    assert {
        "missing_declarations",
        "api_permission_required",
        "G9_required",
        "G10_required",
        "G11_required",
    } <= issue_codes(result)
    assert evaluate(declaration()).status == READY


def run_cli(tmp_path, content: bytes):
    source_root = Path(onboarding.__file__).resolve().parents[2]
    script = source_root.parent / "scripts/check_sap_b1_partner_onboarding.py"
    profile_path = tmp_path / "private-profile.json"
    profile_path.write_bytes(content)
    env = dict(os.environ, PYTHONPATH=str(source_root))
    completed = subprocess.run(
        [sys.executable, str(script), str(profile_path)],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    assert completed.stderr == ""
    return completed.returncode, json.loads(completed.stdout)


def test_cli_corrected_profile_completes_actual_local_boundary(tmp_path):
    profile = declaration()
    profile["access"]["network_permission"] = False
    code, report = run_cli(tmp_path, json.dumps(profile).encode())
    assert code == 2
    assert report["status"] == "partner_blocked"
    profile["access"]["network_permission"] = True
    code, report = run_cli(tmp_path, json.dumps(profile).encode())
    assert code == 0
    assert report["status"] == READY
    assert report["activation_authorized"] is False
    assert report["scope"] == "offline_declarations_only"


@pytest.mark.parametrize(
    "content",
    [
        b'{"schema_version":"sap-b1-partner-profile-v1","schema_version":"overwritten"}',
        b'{"access":{"api_permission":false,"api_permission":true}}',
        b'{"targets":{"refresh_seconds":NaN}}',
        b'{"targets":{"refresh_seconds":Infinity}}',
        b'{"targets":{"refresh_seconds":1e9999}}',
        b'{"broken":',
        b"\xff",
        b"[]",
        b"{}" + b" " * 65536,
    ],
)
def test_cli_strict_bounded_json_rejection_then_explicit_correction(tmp_path, content):
    code, report = run_cli(tmp_path, content)
    assert code == 2
    assert report["status"] == "incomplete"
    assert report["activation_authorized"] is False
    assert run_cli(tmp_path, json.dumps(declaration()).encode())[0] == 0


@pytest.mark.parametrize("field", ["password", "token", "cookie", "B1SESSION", "authorization"])
def test_cli_unknown_secret_fields_reject_without_echo_then_correct(tmp_path, field):
    profile = declaration()
    sentinel = "QA_SECRET_REJECT_SENTINEL_043"
    profile["access"][field] = sentinel
    code, report = run_cli(tmp_path, json.dumps(profile).encode())
    assert code == 2
    assert report["status"] == "incomplete"
    assert sentinel not in json.dumps(report)
    assert profile["access"]["service_root"] not in json.dumps(report)
    del profile["access"][field]
    assert run_cli(tmp_path, json.dumps(profile).encode())[0] == 0


@pytest.mark.parametrize(
    ("field", "bad", "corrected"),
    [
        ("largest_record_bytes", 8192, 8191),
        ("concurrency", 3, 2),
        ("physical_calls", 2, 3),
    ],
)
def test_numeric_target_relationships_reject_then_correct(field, bad, corrected):
    profile = declaration()
    profile["targets"][field] = bad
    assert evaluate(profile).status == "incomplete"
    profile["targets"][field] = corrected
    assert evaluate(profile).status == READY


@pytest.mark.parametrize("control", ["\x00", "\x01", "\x1f", "\x7f"])
def test_reference_control_characters_reject_then_correct(control):
    profile = declaration()
    profile["private_ticket_ref"] = "qa-before" + control + "after"
    assert evaluate(profile).status == "incomplete"
    profile["private_ticket_ref"] = "qa-case:orion-043"
    assert evaluate(profile).status == READY


def test_native_company_length_boundary_and_correction():
    profile = declaration()
    profile["identity"]["company_db"] = "Q" * 257
    profile["identity"]["confirmed_company_db"] = "Q" * 257
    assert evaluate(profile).status == "incomplete"
    profile["identity"]["company_db"] = "Q" * 256
    profile["identity"]["confirmed_company_db"] = "Q" * 256
    assert evaluate(profile).status == READY


def test_cli_valid_json_size_boundary_and_explicit_correction(tmp_path):
    body = json.dumps(declaration()).encode()
    exact = body + b" " * (65536 - len(body))
    assert len(exact) == 65536
    assert run_cli(tmp_path, exact)[0] == 0
    code, report = run_cli(tmp_path, exact + b" ")
    assert code == 2
    assert report["status"] == "incomplete"
    assert run_cli(tmp_path, exact)[0] == 0
