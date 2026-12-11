"Run finite provider-free acceptance and bind the result to this exact candidate."

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

from fyralis.app.human_inquiry_qualification import source_files

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    before = source_files(ROOT)
    installed_before = source_files(ROOT, installed=True)
    commands = {
        "media_loop": [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "tests/capabilities/test_media_delivery.py",
            "tests/capabilities/test_media_inquiry_loop.py",
            "tests/capabilities/test_slack_media_loop.py",
            "tests/product/test_media_contributions.py",
            "tests/connectors/test_media_reading_core.py",
            "tests/connectors/test_media_document_flow.py",
            "tests/connectors/test_media_probe.py",
            "tests/providers/test_codex_media.py",
            "tests/connectors/test_local_speech.py",
            "tests/providers/test_conversation_usage.py",
            "tests/providers/test_learning_input_work.py::test_saved_total_is_exact_once_and_context_work_is_not_backend_usage",
            "tests/evidence/test_signal_types.py",
            "tests/connectors/test_slack_governed_events.py",
            "tests/connectors/test_slack_governed_acquisition.py",
        ],
        "native_loop": [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "tests/support/test_alpen_inquiry_inputs.py",
            "tests/retrieval/test_conversation_reads.py",
            "tests/semantic_loop/test_learning_conversation_reads.py",
            "tests/capabilities/test_source_inquiry_continuity.py",
            "tests/capabilities/test_human_inquiry_loop.py",
            "tests/capabilities/test_human_question_value_loop.py",
            "tests/capabilities/test_contextual_walkthrough.py",
            "tests/capabilities/test_inquiry_precision.py",
            "tests/capabilities/test_source_support_loop.py",
            "tests/providers/test_state_source_support.py",
            "tests/providers/test_dynamic_investigation_schema.py",
            "tests/semantic_loop/test_assimilation_inquiry_containment.py",
            "tests/providers/test_codex_cli.py::test_inline_provider_only_offers_inquiry_opening_with_lookup",
            "tests/providers/test_source_claim_precision.py",
            "tests/providers/test_ask_correction_wording.py",
            "tests/app/test_inquiry_update_handoff.py",
            "tests/app/test_authored_context_precision.py",
            "tests/providers/test_human_question_value.py",
            "tests/providers/test_product_ask_cli.py",
            "tests/providers/test_product_ask_host_contract.py",
            "tests/app/test_host_owned_author_version.py",
            "tests/app/test_contextual_reports.py",
            "tests/app/test_understanding.py",
            "tests/product/test_ask_feedback.py",
            "tests/product/test_ask_delivery_authority.py::test_fresh_delivery_rechecks_authority_and_restoration_reads_without_rerun[events-stored_state]",
            "tests/product/test_ask_delivery_authority.py::test_fresh_delivery_rechecks_authority_and_restoration_reads_without_rerun[events-synthesis]",
            "tests/product/test_ask_delivery_authority.py::test_disconnected_sse_stops_socket_writes_without_cancelling_durable_task",
            "tests/product/test_work_context_ask.py",
            "tests/app/test_human_contact.py",
            "tests/app/test_team_human_processing.py",
            "tests/product/test_company_operator_host.py",
            "tests/product/test_company_release.py",
            "tests/app/test_pilot_automation.py",
            "tests/goals/test_goal_outcome_source_flow.py",
            "tests/capabilities/test_inquiry_loop.py",
            "tests/providers/test_learning_instruction_owner.py",
            "tests/app/test_human_inquiry_qualification.py",
            "tests/app/test_human_requests.py",
            "tests/semantic_loop/test_learning_first_attempt_contract.py",
        ],
        "contracts": [sys.executable, "scripts/check_contract_snapshot.py"],
        "architecture": [sys.executable, "scripts/check_architecture.py"],
        "preservation": [sys.executable, "scripts/check_consolidation_preservation.py"],
        "typing": [
            sys.executable,
            "-m",
            "mypy",
            "src/fyralis/app/media_contributions.py",
            "src/fyralis/app/media_worker.py",
            "src/fyralis/app/slack_media.py",
            "src/fyralis/product/media.py",
            "src/fyralis/connectors/runtime/local_objects.py",
            "src/fyralis/app/human_requests.py",
            "src/fyralis/app/human_inquiry_worker.py",
            "src/fyralis/product/human_inquiries.py",
            "src/fyralis/app/capability_inquiries.py",
            "src/fyralis/app/understanding.py",
            "src/fyralis/app/human_contact.py",
            "src/fyralis/product/ask.py",
        ],
        "frontend_build": ["npm", "--prefix", "plugins/web/client", "run", "build"],
        "frontend": [
            "npm",
            "--prefix",
            "plugins/web/client",
            "run",
            "test",
            "--",
            "src/app/MediaAttachments.test.tsx",
            "src/app/HumanQuestions.test.tsx",
            "src/app/HumanReportComposer.test.tsx",
            "src/app/WorkflowCaseUnderstanding.test.tsx",
            "src/app/AskConversationContext.test.tsx",
        ],
    }
    results = {}
    logs = {}
    for name, command in commands.items():
        completed = subprocess.run(
            command,
            cwd=ROOT,
            env={**os.environ, "PYTHONPATH": ".:src"},
            capture_output=True,
            text=True,
        )
        results[name] = completed.returncode == 0
        logs[name] = {
            "command": command,
            "exit_code": completed.returncode,
            "output": completed.stdout + completed.stderr,
        }
        print(name + ": " + ("PASS" if results[name] else "FAIL"), flush=True)
    after = source_files(ROOT)
    if before != after or installed_before != source_files(ROOT, installed=True):
        results["native_loop"] = False
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(
            {
                "schema_version": "human-inquiry-native-proof-v1",
                "checks": results,
                "source_files": before,
                "installed_source_files": installed_before,
                "logs": logs,
                "qualification": (
                    "Provider-free mechanics; autonomous semantic and production quality unverified"
                ),
            },
            indent=2,
        )
        + "\n"
    )
    return 0 if all(results.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
