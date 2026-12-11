"""Provider-free checks of business rules at the actual WhatsApp rendering boundary."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from fyralis.app.jagadamba_staff_presets import PRESETS
from fyralis.app.staff_cases import STAFF_PRESET_PREFIX
from fyralis.app.staff_preset_runtime import StaffPresetInputs, StaffPresetRuntime
from fyralis.app.whatsapp_questions import OVERSIZED_ANSWER_REPLY, _workspace_reply_text
from fyralis.app.whatsapp_staff_messages import render_staff_message
from fyralis.execution import CapabilityBindingRef
from fyralis.product.staff_cases import StaffCasePreview
from fyralis.tools import ArtifactRef

NOW = datetime(2026, 12, 11, 8, 30, tzinfo=UTC)


def preview(name):
    preset = PRESETS[name]
    refs = {
        filename: ArtifactRef(
            resource_id="private-source",
            artifact_id=f"private-{i}",
            logical_revision=7,
            sha256="a" * 64,
            media_type="text/csv",
            byte_count=123,
        )
        for i, filename in enumerate(preset.sources)
    }
    runtime = object.__new__(StaffPresetRuntime)
    runtime.configs = {
        name: StaffPresetInputs(
            sources={
                key: {"resource_id": ref.resource_id, "artifact_id": ref.artifact_id}
                for key, ref in refs.items()
            },
            staff={role: f"private-staff-{i}" for i, role in enumerate(preset.roles)},
        )
    }
    runtime.mailbox = SimpleNamespace(channel="web")
    runtime.cases = SimpleNamespace(
        authoring=SimpleNamespace(policy=SimpleNamespace(expires_at=NOW + timedelta(days=17)))
    )
    authoring_id = STAFF_PRESET_PREFIX + name
    plan = runtime._plan(authoring_id, refs)
    return StaffCasePreview(
        token="f" * 64,
        plan=plan,
        method=CapabilityBindingRef(
            capability_id=authoring_id, capability_version=1, binding_version=1
        ),
        expires_at=NOW + timedelta(minutes=20),
        title=preset.label,
    ).model_dump(mode="json")


@pytest.mark.parametrize("name", PRESETS)
def test_all_six_actual_runtime_plans_have_readable_bounded_proposals(name):
    review = preview(name)
    payload = {"staff_case_preview": review, "answer": "Raw model narrative is not authority"}
    before = review.copy()
    text = _workspace_reply_text(payload)
    assert text.startswith("Review: " + PRESETS[name].label)
    assert "all eligible records" in text
    for key in review["plan"]["opening"]["sources"][0]["keys"]:
        assert key.replace("_", " ") in text
    for expected in (
        "Open a case when",
        "Close when",
        "1 day",
        "web inboxes",
        "10 cases total",
        "20 task runs total",
        "not daily allowances",
        "28 Dec 2026 at 14:15:00 Asia/Kathmandu",
        "11 Dec 2026 at 14:35:00 Asia/Kathmandu",
        "Reply confirm to activate this exact review.",
    ):
        assert expected in text
    for internal in (
        "private-source",
        "private-staff",
        "private-0",
        "f" * 64,
        "key slots",
        "source slots",
        "logical revision",
        "capability version",
        "Raw model narrative",
    ):
        assert internal not in text
    for filename in PRESETS[name].sources:
        assert filename in text
    for role in PRESETS[name].roles:
        assert role.capitalize() + " will be asked:" in text
    assert "{key_" not in text
    assert "[case amount or quantity]" in text or name in {"orders", "lost_sales", "management"}
    assert len(text) < 8192
    assert review == before


def test_filters_and_distinct_opening_and_settlement_are_exact():
    collections = _workspace_reply_text({"staff_case_preview": preview("collections")})
    assert "at least 15 days overdue" in collections
    assert "more than NPR 100,000" in collections
    assert "posted NPR allocations" in collections
    assert "at most NPR 0" in collections
    assert "does not by itself prove cash" in collections
    lost = _workspace_reply_text({"staff_case_preview": preview("lost_sales")})
    assert "75% of the 6-period average" in lost
    assert "review-period sales" in lost
    assert "later posted sales" in lost
    daily = _workspace_reply_text({"staff_case_preview": preview("daily")})
    assert "exactly one opening movement" in daily
    management = _workspace_reply_text({"staff_case_preview": preview("management")})
    assert "current electricity use per posted tonne" in management
    assert "greater than 0" in management and "at most 0" in management
    assert "does not require a rise in cost" in management


def test_rendering_uses_reviewed_values_instead_of_preset_defaults():
    review = preview("collections")
    review["plan"].update(max_cases=37, max_runs=91, follow_up_seconds=5400)
    review["plan"]["opening"]["threshold"] = "234567"
    review["plan"]["settlement"]["threshold"] = "12"
    text = _workspace_reply_text({"operation": "preset.read", "result": review})
    for expected in (
        "37 cases total",
        "91 task runs total",
        "90 minutes",
        "more than NPR 234,567",
        "at most NPR 12",
    ):
        assert expected in text


@pytest.mark.parametrize("reused", [True, False])
def test_confirmation_uses_native_metadata_without_claiming_execution_or_unpausing(reused):
    review = preview("orders")
    payload = {
        "operation": "preset.confirm",
        "result": {"subscription_id": "private-subscription", "method": review["method"]},
        "staff_case_confirmation": {"plan": review["plan"], "activation_reused": reused},
    }
    text = _workspace_reply_text(payload)
    assert ("Existing installation confirmed" if reused else "Workflow confirmed") in text
    assert "no second copy created" in text if reused else "no second copy created" not in text
    assert "A paused workflow stays paused" in text
    assert "Reply confirm" not in text
    assert "private-subscription" not in text
    assert "grouped by dealer, request, line" in text
    assert "will be asked" not in text and "Close when" not in text
    assert len(text) < 600


def test_legacy_confirmation_is_readable_and_other_native_results_keep_fallback():
    text = _workspace_reply_text(
        {
            "operation": "preset.confirm",
            "result": {"subscription_id": "private-old", "method": {"binding_version": 1}},
        }
    )
    assert text.startswith("Workflow confirmation recorded")
    assert "private-old" not in text
    assert render_staff_message({"answer": "Ordinary answer"}) is None
    assert _workspace_reply_text({"answer": "Ordinary answer"}) == "Ordinary answer"
    assert _workspace_reply_text({"proposed_action": {"choice": "approve"}}).endswith(
        "Choice: approve"
    )


def test_malformed_control_characters_and_oversize_are_not_exposed():
    review = preview("collections")
    review["token"] = "unsafe-token"
    assert "cannot be displayed safely" in _workspace_reply_text({"staff_case_preview": review})
    review = preview("collections")
    review["plan"]["opening"]["sources"][0]["where"] = {"currency": "NPR\x00hidden"}
    assert "cannot be displayed safely" in _workspace_reply_text({"staff_case_preview": review})
    review = preview("collections")
    for check in ("opening", "settlement"):
        for source in review["plan"][check]["sources"]:
            source["where"] = {f"column{i}": "x" * 1000 for i in range(12)}
    assert _workspace_reply_text({"staff_case_preview": review}) == OVERSIZED_ANSWER_REPLY


def test_signed_collection_cutoff_and_actual_question_text_are_rendered():
    review = preview("collections")
    review["plan"].update(
        follow_up_seconds=None,
        collections_cutoff="16:45:00",
        collections_promises=["signed-sales", "signed-promises"],
    )
    review["plan"]["text_slots"]["question0"] = "Confirm the disputed invoice for {key_0}."
    text = _workspace_reply_text({"staff_case_preview": review})
    assert "16:45:00 Asia/Kathmandu cutoff" in text
    assert "missed promises" in text
    assert "Sales will be asked: Confirm the disputed invoice for [account]." in text
    assert "and signed Sales promises, grouped by" in text
    assert "Follow up every 1 day" not in text
    assert "signed-sales" not in text and "signed-promises" not in text


@pytest.mark.parametrize("name", PRESETS)
def test_changed_rule_structure_keeps_explicit_actual_detail(name):
    review = preview(name)
    review["plan"]["opening"]["sources"][0]["where"]["approval"] = "reviewed-only"
    text = _workspace_reply_text({"staff_case_preview": review})
    assert "approval = reviewed-only" in text
    assert "Open a case when" in text and "Close when" in text
    # Domain prose must not conceal this nonstandard restriction.
    assert "Reviewed calculation" not in text


def test_changed_sales_weight_and_period_count_are_not_described_as_default_recovery():
    review = preview("lost_sales")
    for check in ("opening", "settlement"):
        review["plan"][check]["sources"][0].update(weight="0.6", expected_rows=4)
    text = _workspace_reply_text({"staff_case_preview": review})
    assert "60% of (average tonnes across 4 records)" in text
    assert "75%" not in text and "6-period" not in text
