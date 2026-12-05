"""A model's surplus prose cannot veto or authorize its typed Ask operation."""

import json

import pytest
from pydantic import ValidationError

from fyralis.providers.ask_turn import AskTurnIntent, ask_turn_schema


def test_model_prose_alongside_invoice_approval_routes_to_the_native_command():
    intent = AskTurnIntent.model_validate_json(json.dumps({
        "route": "invoice_workflow",
        "search_question": None,
        "reply": "The active plan is approved to run.",
        "saved_view": None,
        "invoice_workflow": {
            "action": "run",
            "invoice": None,
            "reply": "Execution and verification are pending.",
            "next_action": None,
        },
        "evidence_rows": [],
    }))
    assert intent.invoice_workflow.action == "run"
    assert intent.route == "invoice_workflow"


@pytest.mark.parametrize("route", ["data", "clarify", "invoice_workflow", "saved_view"])
def test_selected_operation_still_requires_its_own_fields(route):
    with pytest.raises(ValidationError):
        AskTurnIntent(route=route)


def test_installed_staff_workflow_schema_only_offers_current_choices():
    ordinary = ask_turn_schema({})
    assert "staff_preset" not in ordinary["properties"]["route"]["enum"]
    offered = ask_turn_schema({"staff_presets": {"daily": "Daily finished-stock reconciliation"}})
    assert "staff_preset" in offered["properties"]["route"]["enum"]
    assert offered["properties"]["staff_preset"]["anyOf"][0]["enum"] == ["daily"]
    assert AskTurnIntent(route="staff_preset", staff_preset="daily").staff_preset == "daily"
    with pytest.raises(ValidationError):
        AskTurnIntent(route="staff_preset")
    with pytest.raises(ValidationError):
        AskTurnIntent(route="answer", staff_preset="daily")
