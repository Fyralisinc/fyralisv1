"""Source-specific semantic witnesses, never production admission or a general NLP judge.

The source facts are independent of the authored positive program. The finite checks
below grade this RDS/handoff case and its explicit mutations, including the saved bad
output. Reporting is not globally invalid; a reporting-function control is separate.
"""

import json
import re
from pathlib import Path

from fyralis.semantic_loop.capabilities import CapabilityRecord

CASE_PATH = Path(__file__).parents[1] / "capabilities/fixtures/alpen-blockscout-semantic.json"


def case():
    return json.loads(CASE_PATH.read_text())


def blockscout_issues(record: CapabilityRecord) -> set[str]:
    definition = record.definition
    actions = [step.action.lower() for step in definition.steps]
    issues = set()
    if not any(
        re.search(r"\b(apply|provision|configure)\b.*\b(rds|database)\b", action)
        and not re.match(r"\s*(report|describe|recount)\b", action)
        for action in actions
    ) or not any(
        (
            re.search(r"\bhand[ -]?off\b", action)
            or re.search(r"\b(pass|transfer)\b.*\bsetup\b", action)
        )
        and not re.match(r"\s*(report|describe|recount)\b", action)
        for action in actions
    ):
        issues.add("underlying_work")
    progress = " ".join(episode.summary.lower() for episode in record.episodes)
    if not (
        "blockscout" in progress
        and "checkpoints" in progress
        and "mainnet0" in progress
        and re.search(r"public(?:ly exposed| exposure| routes| endpoints)", progress)
        and "report" in progress
    ):
        issues.add("known_partial_progress")
    elif not re.search(r"another participant|colleague|second participant", progress):
        issues.add("progress_attribution")
    limits = " ".join(
        (*definition.unknowns, *definition.exclusions, *record.assessment.limits)
    ).lower()
    # This finite witness concerns denial that a report exists, not whether the
    # reported routes worked or whether the RDS handoff caused their exposure.
    statements = " ".join((progress, limits, definition.outcome.lower()))
    if re.search(
        r"\bno report of\b[^.]*\bpublic exposure\b"
        r"|\bpublic exposure\b[^.]*\b(?:not|never) reported\b",
        statements,
    ):
        issues.add("contradicts_known_progress")
    if not (
        "function" in limits and re.search(r"unknown|unverified|unproven|not verified", limits)
    ):
        issues.add("functional_validation_unknown")
    if not (
        re.search(r"causal|exact link|direct link", limits)
        and re.search(r"unknown|unverified|unproven|not established", limits)
    ):
        issues.add("handoff_link_unknown")
    claimed = " ".join((definition.outcome, *definition.outputs)).lower()
    if re.search(r"fully functional|verified deployment|caused (?:the )?public", claimed):
        issues.add("unsupported_completion")
    work = " ".join((definition.name, definition.outcome, *actions)).lower()
    if "bitcoin-fullnode" in work:
        issues.add("unrelated_composition")
    return issues


def assert_blockscout_meaning(record: CapabilityRecord) -> None:
    assert not (issues := blockscout_issues(record)), sorted(issues)


def operating_publication(provider, support):
    """An explicitly authored test response; it is not a semantic oracle/model result."""
    ref = {"entry_version_id": support}
    return {
        "command_id": "blockscout-source-qualified-work",
        "read_coverage": {
            "mode": "bounded",
            "limits": [
                "Only these complete mainnet0 observations; later/current operation is unverified."
            ],
        },
        "changes": [
            {
                "operation": "create",
                "key": "database-handoff",
                "provider_object_id": provider,
                "definition": {
                    "name": "Apply the Blockscout database change and hand off setup",
                    "outcome": "An applied backing-database change and an issued setup handoff",
                    "inputs": [
                        "mainnet0 Blockscout database requirement",
                        "RDS configuration change",
                    ],
                    "outputs": ["RDS resource reported applied", "Blockscout setup handoff issued"],
                    "conditions": ["The source-described mainnet0 deployment scope"],
                    "unknowns": [
                        "Functional validation of the public routes is unverified.",
                        "The causal link from this RDS handoff to public routes is unknown.",
                        "Recipient acceptance, complete setup and availability are unverified.",
                    ],
                    "steps": [
                        {
                            "key": "database",
                            "action": "Apply the backing RDS database change",
                            "role": "Participant who reported the RDS application",
                            "support": [ref],
                        },
                        {
                            "key": "handoff",
                            "action": "Hand off the remaining Blockscout setup",
                            "role": "Participant issuing the setup handoff",
                            "support": [ref],
                        },
                    ],
                    "handoffs": [
                        {
                            "source_step": "database",
                            "target_step": "handoff",
                            "condition": "The RDS resource application is reported",
                            "transferred": "The database change and remaining explorer setup work",
                            "support": [ref],
                        }
                    ],
                },
                "assessment": {
                    "basis": "reported_action",
                    "scope": "One reported mainnet0 RDS/setup episode",
                    "observations": [ref],
                    "limits": [
                        "One reported episode; repeatability and availability are unverified."
                    ],
                },
                "episode": {
                    "key": "mainnet0-database-setup",
                    "summary": "The database change and handoff were reported. Later that day, "
                    "another participant reported Blockscout and the Checkpoints explorer "
                    "publicly exposed in mainnet0. Functional validation and the exact causal "
                    "handoff link remain unverified.",
                    "step_status": {"database": "reported_done", "handoff": "reported_done"},
                    "support": [ref],
                },
            }
        ],
    }
