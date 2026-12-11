"""Business-facing text for validated native staff activation reviews and receipts."""

from __future__ import annotations

import json
from datetime import datetime
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

from pydantic import ValidationError

from fyralis.app.jagadamba_staff_presets import PRESETS
from fyralis.app.staff_cases import STAFF_PRESET_PREFIX, StaffCaseSubscription
from fyralis.connectors import RecordCheck, RecordSource

UNDISPLAYABLE_STAFF_REVIEW_REPLY = (
    "This workflow review cannot be displayed safely. Request a fresh preview."
)
_COMPARISONS = {
    "gt": "greater than",
    "ge": "at least",
    "lt": "less than",
    "le": "at most",
    "eq": "equal to",
    "ne": "different from",
}
_LABELS = {
    "overdue_rupees": "overdue balance (NPR)",
    "allocated_rupees": "posted allocations (NPR)",
    "requested_bags": "requested bags",
    "credit_approved_bags": "credit-approved bags",
    "accepted_bags": "signed accepted bags",
    "accepted": "signed accepted quantity",
    "actual_tonnes": "later posted tonnes",
    "posted_tonnes": "posted production tonnes",
    "counted_tonnes": "physical count (tonnes)",
    "kwh": "electricity use (kWh)",
    "days_late": "days overdue",
}


def _label(value: str) -> str:
    return _LABELS.get(value, value.replace("_", " "))


def _time(value: datetime) -> str:
    return value.astimezone(ZoneInfo("Asia/Kathmandu")).strftime(
        "%d %b %Y at %H:%M:%S Asia/Kathmandu"
    )


def _duration(seconds: int) -> str:
    for unit, size in (("day", 86400), ("hour", 3600), ("minute", 60), ("second", 1)):
        if seconds % size == 0:
            count = seconds // size
            return f"{count} {unit}{'' if count == 1 else 's'}"
    raise AssertionError("positive whole seconds required")


def _number(value: str) -> str:
    number = Decimal(value)
    return f"{number:,f}".rstrip("0").rstrip(".") if "." in value else f"{number:,f}"


def _source(source: RecordSource) -> str:
    text = _label(source.value)
    if source.multiply_by:
        text += " multiplied by " + _label(source.multiply_by)
    if source.aggregate == "sum":
        text = "total " + text
    elif source.aggregate == "average":
        text = f"average {text} across {source.expected_rows} records"
    if source.weight != "1":
        text = f"{_number(str(Decimal(source.weight) * 100))}% of ({text})"
    filters = [f"{_label(key)} = {value}" for key, value in source.where.items()]
    filters += [
        f"{_label(item.column)} {_COMPARISONS[item.comparison]} {_number(item.threshold)}"
        for item in source.where_numeric
    ]
    if filters:
        text += " [" + "; ".join(filters) + "]"
    if source.group_anchor:
        text += (
            f" [requires one {_label(source.group_anchor.column)} = "
            f"{source.group_anchor.value} record per group]"
        )
    return text


def _rule(check: RecordCheck) -> str:
    operands = [_source(source) for source in check.sources]
    if check.operation == "difference":
        expression = " minus ".join(operands)
    elif check.operation == "ratio":
        expression = " divided by ".join(operands)
    elif check.operation == "sum":
        expression = " plus ".join(operands)
    elif check.operation == "sum_products":
        expression = " plus ".join(
            " multiplied by ".join(f"({operands[index]})" for index in term)
            for term in check.products
        )
    else:
        left, right = {
            "unfulfilled": (0, 2),
            "accepted_pending": (1, 2),
            "unallocated": (0, 1),
        }[check.operation]
        expression = operands[left] + " minus " + operands[right]
    return f"{expression}: {_COMPARISONS[check.comparison]} {_number(check.threshold)}."


def _canonical_rules(plan: StaffCaseSubscription) -> bool:
    """Use domain wording only for the exact installed source/rule structure.

    Thresholds are displayed from the review, so they may vary. Every other check
    field, including filters, weights, keys, units and row requirements, must match.
    """
    preset = PRESETS[plan.authoring_id.removeprefix(STAFF_PRESET_PREFIX)]
    checks = {"opening": plan.opening, "settlement": plan.settlement}
    refs = {}
    for index, filename in enumerate(preset.sources):
        slot = plan.source_slots.get(f"source{index}")
        if slot is None or slot.index >= len(checks[slot.check].sources):
            return False
        refs[filename] = checks[slot.check].sources[slot.index].source
    _, opening, settlement, _ = preset.checks(refs)
    return all(
        actual == expected.model_copy(update={"threshold": actual.threshold})
        for actual, expected in ((plan.opening, opening), (plan.settlement, settlement))
    )


def _scope(plan: StaffCaseSubscription) -> str:
    name = plan.authoring_id.removeprefix(STAFF_PRESET_PREFIX)
    labels = {
        "collections": "overdue invoices and bank allocations",
        "orders": "order demand and signed acceptances",
        "lost_sales": "outlet sales history and later trading",
        "dispatch": "gate loads and receiving notes",
        "management": "electricity bills and plant output",
        "daily": "yard movements and physical surveys",
    }
    keys = ", ".join(_label(key) for key in plan.opening.sources[0].keys)
    files = ", ".join(PRESETS[name].sources)
    inputs = f"{labels[name]} ({files})"
    if plan.collections_promises is not None:
        inputs += " and signed Sales promises"
    return f"Scope: all eligible records in the reviewed {inputs}, grouped by {keys}."


def _business_rules(plan: StaffCaseSubscription) -> tuple[str, str]:
    if not _canonical_rules(plan):
        return "Open a case when " + _rule(plan.opening), "Close when " + _rule(plan.settlement)
    name = plan.authoring_id.removeprefix(STAFF_PRESET_PREFIX)
    opening = _number(plan.opening.threshold)
    closing = _number(plan.settlement.threshold)
    if name == "collections":
        days = _number(plan.opening.sources[0].where_numeric[0].threshold)
        return (
            f"Open a case when invoices are at least {days} days overdue with more than "
            f"NPR {opening} remaining after posted NPR allocations.",
            f"Close when the remaining overdue balance is at most NPR {closing}. "
            "A cleared balance does not by itself prove cash was received.",
        )
    if name == "orders":
        return (
            (
                "Open a case when requested bags exceed signed accepted bags. "
                if Decimal(plan.opening.threshold) == 0
                else f"Open a case when requested bags exceed signed accepted bags by more than {opening}. "
            )
            + "Use receipts only within the credit-approved and requested quantities, in matching units.",
            f"Close when no more than {closing} requested bags remain without signed acceptance. "
            "Arrival alone does not close the case.",
        )
    if name == "lost_sales":
        baseline = plan.opening.sources[0]
        percent = _number(str(Decimal(baseline.weight) * 100))
        periods = baseline.expected_rows
        return (
            (
                f"Open a case when review-period sales fall below {percent}% of the {periods}-period average."
                if Decimal(plan.opening.threshold) == 0
                else f"Open a case when review-period sales are more than {opening} tonnes below "
                f"{percent}% of the {periods}-period average."
            ),
            f"Close when later posted sales bring the gap to that recovery level to at most "
            f"{closing} tonnes. A staff sales promise alone does not close the case.",
        )
    if name == "dispatch":
        return (
            (
                "Open a case when shipped quantity exceeds signed accepted quantity. "
                if Decimal(plan.opening.threshold) == 0
                else f"Open a case when shipped quantity exceeds signed accepted quantity by more than {opening}. "
            )
            + "Use matching units and valid receipts within the shipped quantity.",
            f"Close when the quantity awaiting signed acceptance is at most {closing}. "
            "Unloading alone does not close the case.",
        )
    if name == "management":
        return (
            f"Open a case when current electricity use per posted tonne is greater than "
            f"{opening} kWh/t. This rule does not require a rise in cost or electricity use.",
            f"Close when current electricity use per posted tonne is at most {closing} kWh/t.",
        )
    return (
        (
            "Open a case when ledger stock exceeds the physical count for the same yard and cutoff. "
            if Decimal(plan.opening.threshold) == 0
            else f"Open a case when ledger stock exceeds the physical count by more than {opening} tonnes "
            "for the same yard and cutoff. "
        )
        + "The ledger must include exactly one opening movement.",
        f"Close when ledger stock minus the physical count is at most {closing} tonnes "
        "for that yard and cutoff.",
    )


def _plan_lines(plan: StaffCaseSubscription) -> list[str]:
    preset = PRESETS[plan.authoring_id.removeprefix(STAFF_PRESET_PREFIX)]
    columns = plan.opening.sources[0].keys
    opening, closing = _business_rules(plan)
    lines = [_scope(plan), opening]
    channel = plan.values.get("staff_channel")
    if channel == "web":
        lines.append("Staff follow-up: the assigned staff's web inboxes.")
    elif channel:
        lines.append(f"Staff follow-up channel: {channel}.")
    else:
        lines.append("Staff follow-up: the installed staff channel.")
    for index, role in enumerate(preset.roles):
        question = plan.text_slots.get(f"question{index}")
        if question is None:
            continue
        replacements = {f"key_{i}": f"[{_label(key)}]" for i, key in enumerate(columns)}
        replacements["value"] = "[case amount or quantity]"
        lines.append(f"{role.capitalize()} will be asked: {question.format_map(replacements)}")
    lines += [
        closing,
        "Closure needs current source evidence; a staff reply alone is not proof. "
        "Missing or invalid evidence leaves the case unverified.",
    ]
    if plan.follow_up_seconds is not None:
        lines.append(f"Follow up every {_duration(plan.follow_up_seconds)} while a case is open.")
    elif plan.collections_cutoff is not None:
        lines.append(
            "Follow-up: signed payment promises checked at the daily "
            f"{plan.collections_cutoff.isoformat()} Asia/Kathmandu cutoff; missed promises can "
            "open a staff inquiry."
        )
    else:
        lines.append("No regular follow-up interval is configured.")
    lines += [
        f"Limits: {plan.max_cases} cases total and {plan.max_runs} task runs total, including "
        "follow-ups. These are not daily allowances.",
        "Workflow ends at: " + _time(plan.ends_at) + ".",
    ]
    return lines


def render_staff_message(payload: dict[str, Any]) -> str | None:
    """Return None for other native results; never infer activation from prose."""
    preview = payload.get("staff_case_preview")
    operation = payload.get("operation")
    if preview is None and operation in {"preset.preview", "preset.review_setup", "preset.read"}:
        preview = payload.get("result")
    confirmation = payload.get("staff_case_confirmation")
    if operation == "preset.confirm" and confirmation is None:
        result = payload.get("result")
        if isinstance(result, dict) and result.get("subscription_id"):
            return (
                "Workflow confirmation recorded. Open the current workflow status to check "
                "its scope, limits and whether it is running or paused."
            )
    candidate = preview if isinstance(preview, dict) else confirmation
    if not isinstance(candidate, dict) or not isinstance(candidate.get("plan"), dict):
        return None
    authoring_id = candidate["plan"].get("authoring_id", "")
    if (
        not isinstance(authoring_id, str)
        or authoring_id.removeprefix(STAFF_PRESET_PREFIX) not in PRESETS
    ):
        return None
    if not authoring_id.startswith(STAFF_PRESET_PREFIX):
        return None
    try:
        if isinstance(preview, dict):
            from fyralis.product.staff_cases import StaffCasePreview

            review = StaffCasePreview.model_validate_json(json.dumps(preview))
            plan = review.plan
            lines = ["Review: " + PRESETS[authoring_id.removeprefix(STAFF_PRESET_PREFIX)].label]
            lines += _plan_lines(plan)
            lines += [
                "This review expires at: " + _time(review.expires_at) + ".",
                "Reply confirm to activate this exact review.",
            ]
        else:
            plan = StaffCaseSubscription.model_validate_json(json.dumps(candidate["plan"]))
            reused = candidate.get("activation_reused")
            if not isinstance(reused, bool):
                return None
            title = PRESETS[authoring_id.removeprefix(STAFF_PRESET_PREFIX)].label
            lines = [
                f"Existing installation confirmed: {title}; no second copy created."
                if reused
                else f"Workflow confirmed: {title}."
            ]
            lines.append(_scope(plan))
            lines.append(
                "A paused workflow stays paused. Check current workflow status for progress and results."
            )
    except (ValueError, TypeError, ValidationError):
        return UNDISPLAYABLE_STAFF_REVIEW_REPLY
    text = "\n\n".join(lines)
    if any(ord(char) < 32 and char not in "\n\t" for char in text):
        return UNDISPLAYABLE_STAFF_REVIEW_REPLY
    return text
