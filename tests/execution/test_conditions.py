from datetime import UTC, datetime, timedelta

import pytest

from fyralis.execution.conditions import (
    ConditionObservation,
    ConditionSourceReceipt,
    MaintainedCondition,
    assess_conditions,
    condition_source_digest,
)
from fyralis.execution.contracts import CompletionCheck
from fyralis.foundation import AccessLabel, EvidenceId, SourceInstanceId, TenantId
from fyralis.tools import ToolRef

NOW = datetime(2026, 10, 29, tzinfo=UTC)
TOOL = ToolRef(tool_id="report.verify", version=1)
LABEL = AccessLabel(tenant_id=TenantId("supplier"))
MANDATE = MaintainedCondition(
    subject_ids=("PO100",), fresh_for_seconds=60, ends_at=NOW + timedelta(hours=1), max_repairs=3
)
CHECKS = tuple(
    CompletionCheck(
        key=key,
        description=key,
        tool=TOOL,
        depends_on_resource_ids=frozenset({"PO100"}),
        pointer="/status",
        equals_json='"satisfied"',
    )
    for key in ("report_current", "coverage")
)


def observation(key="report_current", status="satisfied", revision="r1", cursor=1, at=NOW):
    source = ConditionSourceReceipt(
        evidence_id=EvidenceId("ev-" + revision),
        payload_digest="a" * 64,
        source_instance_id=SourceInstanceId("orders"),
        source_item_key="PO100",
        revision_key=revision,
        author_locator="supplier:receipt",
        recorded_at=at,
        access=LABEL,
    )
    sources = (source,)
    return ConditionObservation(
        subject_id="PO100",
        check_key=key,
        checker=TOOL,
        cursor=cursor,
        observed_at=at,
        complete=True,
        status=status,
        reason_code="verified",
        sources=sources,
        source_vector_digest=condition_source_digest(sources),
        access=LABEL,
    )


def test_two_checks_for_one_subject_correct_then_ready_and_changed_success_invalidates():
    first = (observation(status="unsatisfied"), observation("coverage"))
    result = assess_conditions(MANDATE, CHECKS, (), first, NOW)
    assert result.condition == "needs_work"
    fixed = observation(revision="r2", cursor=2)
    ready = assess_conditions(MANDATE, CHECKS, result.observations, (fixed,), NOW)
    assert ready.condition == "ready" and ready.repair_subjects == ("PO100",)
    updated = observation(revision="r3", cursor=3)
    assert assess_conditions(
        MANDATE, CHECKS, ready.observations, (updated,), NOW
    ).repair_subjects == ("PO100",)


def test_expiry_missing_stale_incomplete_and_known_failure_precedence():
    stale = observation(status="unsatisfied", at=NOW - timedelta(seconds=61))
    assert assess_conditions(MANDATE, CHECKS, (), (stale,), NOW).condition == "unknown"
    assert (
        assess_conditions(MANDATE, CHECKS, (), (observation(status="unsatisfied"),), NOW).condition
        == "needs_work"
    )
    incomplete = observation().model_copy(update={"complete": False})
    assert assess_conditions(MANDATE, CHECKS, (), (incomplete,), NOW).condition == "unknown"
    assert assess_conditions(MANDATE, CHECKS, (), (), MANDATE.ends_at).condition == "ended"


def test_cursor_conflict_duplicate_lower_unrelated_and_fake_refresh():
    old = observation()
    assert not assess_conditions(MANDATE, CHECKS, (old,), (old,), NOW).repair_subjects
    assert not assess_conditions(
        MANDATE, CHECKS, (old,), (old.model_copy(update={"cursor": 2}),), NOW
    ).repair_subjects
    assert not assess_conditions(
        MANDATE, CHECKS, (old,), (old.model_copy(update={"subject_id": "OTHER"}),), NOW
    ).repair_subjects
    with pytest.raises(ValueError, match="conflicting"):
        assess_conditions(
            MANDATE, CHECKS, (old,), (old.model_copy(update={"status": "unsatisfied"}),), NOW
        )
    with pytest.raises(ValueError, match="checker"):
        assess_conditions(
            MANDATE,
            CHECKS,
            (),
            (old.model_copy(update={"checker": TOOL.model_copy(update={"version": 2})}),),
            NOW,
        )
    with pytest.raises(ValueError, match="Future"):
        assess_conditions(
            MANDATE,
            CHECKS,
            (),
            (old.model_copy(update={"observed_at": NOW + timedelta(seconds=1)}),),
            NOW,
        )


def test_digest_and_source_compartment_closure_cannot_be_fabricated():
    old = observation()
    with pytest.raises(ValueError, match="digest"):
        ConditionObservation.model_validate({**old.model_dump(), "source_vector_digest": "b" * 64})
    private = old.sources[0].model_copy(
        update={
            "access": LABEL.model_copy(update={"required_compartments": frozenset({"private"})})
        }
    )
    with pytest.raises(ValueError, match="compartment"):
        ConditionObservation.model_validate(
            {
                **old.model_dump(),
                "sources": (private,),
                "source_vector_digest": condition_source_digest((private,)),
            }
        )
