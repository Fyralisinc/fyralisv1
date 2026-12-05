"""Fixed, provider-free core gate. A passing receipt never grants model spending authority."""

import argparse
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from xml.etree import ElementTree

import psycopg
import pydantic

from scripts.qualification_dependencies import require_defined_runtime_names

ROOT = Path(__file__).resolve().parents[1]
JOURNEY = "tests/product/test_goal_work_loop_journey.py"
PROOF_VERSION = "goal-loop-core-v4"
EXECUTION_MATRIX = (
    "tests/product/test_goal_next_execution_matrix.py::"
    "test_execution_matrix_is_complete_and_retains_real_native_assertions"
)
VERIFICATION_RECOVERY = (
    "tests/product/test_goal_work_recovery_journey.py::"
    "test_goal_ask_recovers_and_verifies_on_original_assignment[product-resume]"
)
ALP_644_VERSION = "goal-loop-alp644-v1"
ALP_644_CONTRACT_NODES = (
    "tests/execution/test_workflow_authoring.py::test_alp_644_scoped_reference_compiles_to_the_installed_issue_predicate",
    "tests/execution/test_runner.py::test_goal_result_uses_exact_producer_account_and_latest_issued_attempt",
)
ALP_644_NODES = (
    *ALP_644_CONTRACT_NODES,
    "tests/product/test_goal_work_boundary_recovery.py::test_later_work_does_not_drop_an_uncited_native_check",
    "tests/product/test_goal_work_recovery_journey.py::test_goal_ask_recovers_and_verifies_on_original_assignment[native-alp-644]",
)
NODES = (
    *ALP_644_CONTRACT_NODES,
    "tests/execution/test_work_contract_audit.py",
    "tests/providers/test_usage_delivery.py",
    "tests/providers/test_pursuit_contact_window.py",
    "tests/execution/test_trial_progress_controls.py",
    "tests/execution/test_goal_retained_usage.py",
    "tests/execution/test_goal_original_projection.py",
    "tests/execution/test_loop_regression_registration.py",
    "tests/goals/test_goal_original_packet.py",
    "tests/goals/test_goal_next_execution_contract.py",
    "tests/execution/test_goal_pursuit_execution_contract.py",
    "tests/product/test_goal_next_host_offer.py",
    "tests/product/test_goal_next_preparation_scope.py",
    "tests/product/test_goal_next_execution_matrix.py",
    "tests/product/test_goal_work_feasibility.py",
    "tests/product/test_goal_work_assumption_closure.py",
    "tests/product/test_goal_work_boundary_recovery.py",
    "tests/product/test_goal_work_handoff_continuity.py",
    "tests/product/test_goal_work_required_outputs.py",
    "tests/product/test_goal_work_proof_constraints.py",
    "tests/product/test_goal_work_native_verifier_scheduling.py",
    "tests/product/test_goal_work_currentness_preflight.py",
    "tests/product/test_work_assignment_effect_status.py",
    "tests/tools/test_company_reads.py",
    "tests/tools/test_actions.py",
    "tests/tools/test_operational_http.py",
    "tests/product/test_goal_work_http_accounting.py",
    "tests/product/test_goal_work_runner_protocol.py",
    "tests/execution/test_conversation_controls.py",
    "tests/execution/test_required_decisions.py",
    "tests/execution/test_events.py",
    "tests/execution/test_runner.py::test_exact_readback_rejects_wrong_identity_account_and_superseded_attempt",
    "tests/product/test_work_reply_host.py",
    "tests/product/test_alpen_tool_stress.py",
    "tests/product/test_hard_work_cases.py::test_separate_approvals_share_one_verified_delivery",
    "tests/product/test_work_context_ask.py",
    "tests/providers/test_message_wire.py",
    "tests/execution/test_workflow_authoring_native.py::test_compiled_required_decision_guards_native_packet_then_checked_completion",
    "tests/product/test_company_preview.py::test_explicit_restart_retains_spending_and_excludes_another_host",
    "tests/product/test_company_preview.py::test_preview_allowance_reserves_failed_calls_and_cannot_restart",
    "tests/product/test_company_preview.py::test_restart_refuses_an_unsettled_dispatch_without_resetting_usage",
    JOURNEY,
    "tests/product/test_goal_work_recovery_journey.py",
    "tests/execution/test_goal_work_trial_driver.py",
    "tests/execution/test_goal_pursuit_capacity.py",
    "tests/execution/test_work_context_capacity.py",
    "tests/goals/test_goal_lookup_pursuit_metering.py",
    "tests/product/test_goal_work_binding_correction.py",
    "tests/product/test_goal_work_authoring_handoffs.py",
    "tests/product/test_goal_work_components.py",
    "tests/product/test_goal_work_achievement_attribution.py",
    "tests/execution/test_goal_work_source_packet.py",
    "tests/app/test_knowledge_tools.py",
    "tests/execution/test_workflow_components.py::test_native_two_component_journey_qualifies_and_reuses_after_reconstruction",
    "tests/execution/test_goal_pursuit.py",
    "tests/goals/test_goal_pursuit_assessment.py",
    "tests/product/test_goal_work_publication_lifecycle.py",
    "tests/goals/test_goal_clarifications.py",
    "tests/goals/test_goal_reply_publication_race.py",
    "tests/goals/test_goal_next_core.py::test_existing_inquiry_is_discovered_and_reused",
    "tests/answering/test_stored_answers.py::test_stored_answer_native_release_selection_ambiguity_scope_and_original",
    "tests/product/test_unified_ask.py::test_host_loss_after_native_report_recovers_exact_answer_without_another_model_call",
    "tests/product/test_unified_ask.py::test_lost_report_acknowledgement_recovers_one_native_report_without_new_generation",
    "tests/product/test_unified_ask.py::test_rescoped_report_attempt_survives_host_loss_and_a_later_goal_version",
    "tests/product/test_unified_ask.py::test_question_snapshot_tolerates_later_reports_but_rejects_changed_existing_processing",
    "tests/execution/test_workflow_learning_native.py::test_reviewed_method_native_publication_replays_without_contacts_or_ordinary_checkpoint_changes",
    "tests/goals/test_goal_next_core.py::test_new_availability_affects_only_authorized_reader",
    "tests/app/test_goal_gap_human_http.py",
    "tests/goals/test_inquiry_input_provenance.py::test_large_input_closure_admits_and_survives_native_access_correction",
    "tests/providers/test_goal_gap_answer.py",
    "tests/execution/test_goal_completion.py::test_goal_chat_admits_one_native_pursuit_and_reuses_it",
    "tests/execution/test_goal_work_source_delivery.py",
    "tests/execution/test_goal_work.py",
    "tests/execution/test_modular_origins.py::test_goal_next_product_launch_wrong_digest_corrected_defaults_native_completion_replay",
    "tests/product/test_goal_completion_journey.py::test_normal_goal_chat_people_decision_restart_and_verified_completion[True]",
    "tests/goals/test_goal_outcome_service.py::test_external_observation_correction_and_authorization",
    "tests/architecture/test_contract_snapshot.py",
    "tests/execution/test_goal_work_loop_gate.py",
    "tests/providers/test_goal_next_answer.py",
    "tests/providers/test_workflow_authoring.py::test_authoring_and_next_share_actual_oneoff_composition_limits",
    "tests/semantic_loop/test_inquiry_lookup.py",
    "tests/execution/test_work_system_gate.py",
    "tests/execution/test_unfamiliar_company_work_qualification.py::test_client_disconnect_drains_one_upstream_and_settles_before_gateway_close",
)

# Producer -> immediate consumer and recovery before the expensive regression matrix.
# Exact collection is still mandatory; passing this screen is not a dispatch proof.
FAST_NODE_IDS = (
    *ALP_644_NODES,
    EXECUTION_MATRIX,
    VERIFICATION_RECOVERY,
    "tests/product/test_goal_work_recovery_journey.py::"
    "test_goal_ask_recovers_and_verifies_on_original_assignment[product-resume-lost-ack]",
    "tests/product/test_goal_work_recovery_journey.py::"
    "test_goal_ask_recovers_and_verifies_on_original_assignment[native-read-only-recovery]",
    "tests/product/test_goal_work_proof_constraints.py::"
    "test_current_timed_native_read_requires_authority_and_source_revision",
    "tests/product/test_goal_work_proof_constraints.py::"
    "test_timed_approved_effect_uses_confirmed_write_time_when_readback_arrives_later",
    "tests/product/test_goal_work_native_verifier_scheduling.py::"
    "test_compiled_exact_readback_continues_after_worker_restart_without_model_contact",
    "tests/product/test_goal_work_currentness_preflight.py::"
    "test_native_goal_requires_authoritative_exact_current_verifier",
    "tests/tools/test_company_reads.py::test_real_paginated_company_reads_and_completeness_correction",
    "tests/tools/test_actions.py::test_revoked_effect_owner_releases_prepared_follower_with_no_effect_proof",
    "tests/tools/test_operational_http.py::"
    "test_named_jira_lost_response_and_revoked_readback_preserve_one_write",
    "tests/execution/test_work_contract_audit.py::test_bad_alias_corrects_to_issued_identity_and_executes_the_original_request",
    "tests/providers/test_usage_delivery.py::test_terminal_receipt_settles_usage_but_delivery_failure_stops_host_and_gateway",
    "tests/providers/test_pursuit_contact_window.py::test_short_remaining_window_denies_before_any_native_or_host_reservation",
    "tests/execution/test_goal_pursuit_capacity.py::test_oversized_required_history_is_capacity_not_replanning",
    "tests/execution/test_work_context_capacity.py::test_final_issued_context_fits_with_actual_pursuit_allowance",
    "tests/execution/test_goal_pursuit_capacity.py::test_multi_contact_phase_retains_owned_claim_without_extending_allowance",
    "tests/execution/test_goal_pursuit_capacity.py::test_expired_or_replaced_claim_cannot_dispatch_or_revive",
    "tests/execution/test_goal_pursuit_capacity.py::test_stopped_owned_claim_does_not_renew_or_dispatch",
    "tests/product/test_goal_next_host_offer.py::test_native_execution_offer_does_not_depend_on_first_discovery_page",
    "tests/product/test_goal_next_host_offer.py::test_approval_and_resources_do_not_inherit_display_limits",
    "tests/product/test_goal_next_host_offer.py::test_native_child_outside_discovery_page_is_issued_and_reauthorized",
    "tests/goals/test_goal_original_packet.py::test_original_allocation_preserves_total_and_typed_limits",
    "tests/goals/test_goal_original_packet.py::test_observation_selection_preserves_effects_cited_facts_and_latest_reads",
    "tests/goals/test_goal_original_packet.py::test_large_required_packet_corrects_legacy_next_and_outcome_without_more_allowance",
    "tests/product/test_goal_work_feasibility.py::test_unsupported_to_factual_reassessment_and_both_native_completion_branches",
    "tests/product/test_goal_next_execution_matrix.py::test_earlier_next_correction_then_unmanaged_goal_feedback_finishes_original_goal",
    "tests/product/test_goal_work_achievement_attribution.py::test_read_credit_cannot_hide_write_unknown_or_unfinished_effects",
    "tests/execution/test_goal_work_trial_driver.py::test_verifier_dates_actual_cohort_execution_without_rewriting_old_readings",
    "tests/product/test_goal_work_achievement_attribution.py::test_completed_read_returns_to_next_with_open_credit_and_recovers_legacy_wait",
    "tests/providers/test_goal_next_answer.py::test_next_discloses_oneoff_composition_and_progress_after_reconciliation",
    "tests/providers/test_workflow_authoring.py::test_authoring_and_next_share_actual_oneoff_composition_limits",
    "tests/execution/test_goal_work_trial_driver.py::test_conditional_rejection_read_reassessment_then_exact_action_completes",
    "tests/execution/test_goal_work_trial_driver.py::test_synthetic_measurement_replays_with_advancing_clock_and_current_access",
    "tests/execution/test_goal_work_trial_driver.py::test_synthetic_incident_lost_publication_ack_reuses_native_original",
    "tests/execution/test_goal_work_trial_driver.py::test_scripted_world_executes_only_its_compiled_steps",
    "tests/goals/test_goal_pursuit_assessment.py::test_answered_native_inquiry_settles_once_from_cited_original",
    "tests/product/test_goal_work_publication_lifecycle.py::test_current_question_projection_and_reply_use_canonical_state",
    "tests/product/test_goal_work_publication_lifecycle.py::test_gap_publication_fences_interleaved_inquiry_changes",
    "tests/product/test_goal_work_publication_lifecycle.py::test_new_required_original_blocks_old_achievement_closure",
    "tests/product/test_goal_work_publication_lifecycle.py::test_next_commit_ack_reuses_released_identity",
    JOURNEY + "::test_next_question_decision_and_child_use_native_handoffs[factual]",
    "tests/product/test_unified_ask.py::test_host_loss_after_native_report_recovers_exact_answer_without_another_model_call",
    "tests/product/test_goal_work_publication_lifecycle.py::test_goal_loop_settles_inquiry_and_completes_after_unsuccessful_work",
    JOURNEY + "::test_abstract_goal_two_interventions_outcome_feedback_and_canonical_closure",
)


def run_checks(root: Path, *, alp_644: bool = False) -> tuple[int, tuple[str, ...]]:
    """Run the fixed gate in four independent processes with isolated test fixtures."""
    requested = ALP_644_NODES if alp_644 else NODES
    critical_nodes = ALP_644_NODES if alp_644 else FAST_NODE_IDS
    collected = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "--collect-only",
            "-q",
            "-o",
            "addopts=",
            "--import-mode=importlib",
            "--strict-markers",
            "--strict-config",
            *requested,
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    (root / "collection.log").write_text(collected.stdout + collected.stderr)
    nodes = tuple(
        line for line in collected.stdout.splitlines() if line.startswith("tests/") and "::" in line
    )
    if collected.returncode or not nodes or len(set(nodes)) != len(nodes):
        (root / "pytest.log").write_text("Gate collection failed; see collection.log\n")
        return 1, nodes

    def matches(node: str, target: str) -> bool:
        return node == target or node.startswith(target + "[")

    if any(not any(matches(node, target) for node in nodes) for target in critical_nodes):
        (root / "pytest.log").write_text("Critical lifecycle target missing from collection\n")
        return 1, nodes
    screen = tuple(node for target in critical_nodes for node in nodes if matches(node, target))
    remaining = tuple(node for node in nodes if node not in screen)
    shards = tuple(remaining[offset::4] for offset in range(4) if remaining[offset::4])

    env = dict(os.environ)
    env.pop("FYRALIS_SHARED_EFFECT_LIVE", None)

    def run(shard: tuple[str, tuple[str, ...]]) -> int:
        index, selected = shard
        with (root / f"shard-{index}.log").open("w") as log:
            return subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "pytest",
                    "-q",
                    "-x",
                    "--junitxml=" + str(root / f"shard-{index}.xml"),
                    *selected,
                ],
                cwd=ROOT,
                stdout=log,
                stderr=subprocess.STDOUT,
                check=False,
            ).returncode

    executed = []
    codes = []
    if EXECUTION_MATRIX in screen:
        inventory = ("inventory", (EXECUTION_MATRIX,))
        executed.append(inventory)
        codes.append(run(inventory))
    if not any(codes):
        critical = tuple(node for node in screen if node != EXECUTION_MATRIX)
        early = [("screen-" + str(i), critical[i::4]) for i in range(min(4, len(critical)))]
        executed.extend(early)
        # Every started worker finishes fixture cleanup before the next phase.
        with ThreadPoolExecutor(max_workers=4) as pool:
            codes.extend(pool.map(run, early))
    if not any(codes):
        broad = [(str(i), shard) for i, shard in enumerate(shards)]
        executed.extend(broad)
        # Preserve fixture cleanup in already running regression processes.
        with ThreadPoolExecutor(max_workers=4) as pool:
            codes.extend(pool.map(run, broad))
    combined = ElementTree.Element("testsuites")
    for index, _ in executed:
        path = root / f"shard-{index}.xml"
        if path.exists():
            combined.extend(ElementTree.parse(path).getroot())
    ElementTree.ElementTree(combined).write(root / "junit.xml", encoding="utf-8")
    (root / "pytest.log").write_text(
        "\n".join((root / f"shard-{index}.log").read_text() for index, _ in executed)
    )
    (root / "shards.json").write_text(json.dumps(executed, indent=2) + "\n")
    return int(any(codes)), nodes


def runtime_versions() -> dict[str, str]:
    return {
        "python": platform.python_version(),
        "pydantic": pydantic.__version__,
        "psycopg": psycopg.__version__,
    }


def source_manifest() -> dict[str, str]:
    paths = set()
    for folder in ("src", "migrations", "tests", "scripts"):
        paths.update(
            p
            for p in (ROOT / folder).rglob("*")
            if p.is_file() and p.suffix in {".py", ".sql", ".json"}
        )
    paths.update(ROOT / node.split("::")[0] for node in NODES)
    paths.update((ROOT / "tests/support").glob("*.py"))
    paths.update(
        ROOT / name
        for name in (
            "tests/conftest.py",
            "tests/execution/test_goal_completion.py",
            "tests/execution/test_modular_company_preparation.py",
            "tests/retrieval/conftest.py",
            "tests/goals/test_goal_next_core.py",
            "scripts/unfamiliar_work_transport.py",
            "scripts/check_contract_snapshot.py",
            "scripts/migrate.py",
            "scripts/qualify_goal_work_loop.py",
            "pyproject.toml",
            "uv.lock",
            "architecture/public_api_snapshot.json",
        )
    )
    return {
        str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(paths)
    }


def require_goal_loop_proof(path: Path, *, qualification=None, alp_644: bool = False) -> dict:
    from scripts.company_release import manifest_digest

    try:
        proof = json.loads(path.read_bytes())
        log = path.parent / "pytest.log"
        junit = path.parent / "junit.xml"
        if qualification is None:
            matches = (
                proof["checkout"] == str(ROOT.resolve()) and proof["manifest"] == source_manifest()
            )
        else:
            matches = (
                hashlib.sha256(proof["checkout"].encode()).hexdigest()
                == qualification.goal_checkout_sha256
                and manifest_digest(proof["manifest"]) == qualification.goal_files_sha256
            )
        valid = (
            proof["version"] == (ALP_644_VERSION if alp_644 else PROOF_VERSION)
            and matches
            and proof["nodes"] == list(ALP_644_NODES if alp_644 else NODES)
            and proof["runtime"] == runtime_versions()
            and proof["passed"] is True
            and proof["physical_model_contacts"] == proof["company_account_contacts"] == 0
            and proof["log_sha256"] == hashlib.sha256(log.read_bytes()).hexdigest()
            and proof["junit_sha256"] == hashlib.sha256(junit.read_bytes()).hexdigest()
        )
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise PermissionError("Missing or malformed Goal loop core proof") from error
    if not valid:
        raise PermissionError("Failed, stale or foreign Goal loop core proof")
    return proof


def database_inventory() -> list[list]:
    with psycopg.connect(os.environ.get("FYRALIS_TEST_ADMIN_DSN", "postgresql:///postgres")) as c:
        return [
            list(row)
            for row in c.execute("SELECT datname, oid FROM pg_database ORDER BY datname").fetchall()
        ]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--receipts", type=Path, required=True)
    parser.add_argument(
        "--alp-644", action="store_true", help="run the focused ALP-644 release cases"
    )
    args = parser.parse_args()
    root = args.receipts.resolve()
    root.mkdir(parents=True, exist_ok=False)
    before = source_manifest()
    require_defined_runtime_names(ROOT)
    databases = database_inventory()
    started = datetime.now(UTC).isoformat()
    exit_code, collected_nodes = (
        run_checks(root, alp_644=True) if args.alp_644 else run_checks(root)
    )
    after = database_inventory()
    junit = root / "junit.xml"
    suites = ElementTree.parse(junit).getroot() if junit.exists() else None
    no_skips = suites is not None and all(
        int(s.get("skipped", "0")) == 0 for s in suites.iter("testsuite")
    )
    complete = suites is not None and len(list(suites.iter("testcase"))) == len(collected_nodes)
    passed = (
        exit_code == 0
        and no_skips
        and complete
        and before == source_manifest()
        and databases == after
    )
    proof = {
        "version": ALP_644_VERSION if args.alp_644 else PROOF_VERSION,
        "checkout": str(ROOT.resolve()),
        "started": started,
        "finished": datetime.now(UTC).isoformat(),
        "runtime": runtime_versions(),
        "manifest": before,
        "nodes": list(ALP_644_NODES if args.alp_644 else NODES),
        "passed": passed,
        "pytest_exit": exit_code,
        "collected_nodes": list(collected_nodes),
        "physical_model_contacts": 0,
        "company_account_contacts": 0,
        "synthetic_http_scope": (
            "Loopback gateway and fake upstream tests only; see selected test receipts."
        ),
        "database_inventory_before": databases,
        "database_inventory_after": after,
        "free_bytes": shutil.disk_usage(ROOT).free,
        "log_sha256": hashlib.sha256((root / "pytest.log").read_bytes()).hexdigest(),
        "junit_sha256": hashlib.sha256(junit.read_bytes()).hexdigest() if junit.exists() else None,
        "limits": "Scripted semantics; no live-model, frontend or production qualification.",
    }
    path = root / "proof.json"
    path.write_text(json.dumps(proof, indent=2) + "\n")
    if passed:
        require_goal_loop_proof(path, alp_644=args.alp_644)
    display = "ALP-644 release gate" if args.alp_644 else "Goal loop core"
    print(f"{display}: {'PASS' if passed else 'FAIL'}; {path}")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
