import json
from datetime import UTC, datetime

from fyralis.app.condition_observer import (
    ConditionEvidenceObserver,
    ConditionProbe,
    ConditionReading,
    ConditionSource,
)
from fyralis.evidence import EvidenceLedger, RevisionCapability
from fyralis.execution import condition_source_digest
from fyralis.foundation import AccessLabel, FrozenClock, SourceInstanceId, TenantId
from fyralis.tools import ToolRef
from tests.retrieval.conftest import commit_evidence, principal


def test_native_sources_correction_history_withdrawal_and_mid_check_race(connection_factory):
    now = datetime(2026, 10, 29, tzinfo=UTC)
    tenant = TenantId("neutral-conditions")
    p = principal(tenant, "private")
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(now))

    def publish(revision, value, order):
        return commit_evidence(
            ledger,
            tenant,
            source="supplier-files",
            item="report",
            revision=revision,
            order=order,
            capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
            content=json.dumps({"valid_report": value}),
            compartments=frozenset({"private"}),
            source_created_at=now,
        )

    first = publish("r1", False, 1)
    physical_current = [True]
    observer = ConditionEvidenceObserver(ledger, source_current=lambda p, e: physical_current[0])

    def verify(items):
        value = json.loads(items[0].candidate.content)["valid_report"]
        return ConditionReading("satisfied" if value else "unsatisfied", "report_verified")

    probe = ConditionProbe(
        subject_id="PO100",
        check_key="report_current",
        checker=ToolRef(tool_id="supplier.verify", version=1),
        sources=(ConditionSource(SourceInstanceId("supplier-files"), "report"),),
        evaluate=verify,
    )
    failed = observer.read(p, probe)
    assert failed.status == "unsatisfied" and failed.sources[0].evidence_id == first.evidence_id
    assert observer.read(p, probe, failed) == failed
    old_input = observer.work_input(failed)
    assert observer.authorize_input(p, old_input) and observer.input_is_current(p, old_input)
    fabricated = failed.model_copy(update={"status": "satisfied"})
    fabricated_input = observer.work_input(fabricated)
    # Custody authorizes the immutable sources, while native publication/current
    # use must independently establish the verdict. A caller cannot publish this.
    assert observer.authorize_input(p, fabricated_input)
    assert not observer.authorize_observation(p, fabricated)
    assert not observer.input_is_current(p, fabricated_input)
    bad_receipts = (failed.sources[0].model_copy(update={"payload_digest": "a" * 64}),)
    forged_receipt = failed.model_copy(
        update={
            "sources": bad_receipts,
            "source_vector_digest": condition_source_digest(bad_receipts),
        }
    )
    assert not observer.authorize_input(p, observer.work_input(forged_receipt))
    forged_labels = failed.model_copy(
        update={
            "access": AccessLabel(
                tenant_id=tenant,
                required_compartments=frozenset({"private", "invented"}),
            )
        }
    )
    assert not observer.authorize_input(p, observer.work_input(forged_labels))
    renewed = failed.model_copy(update={"observed_at": now.replace(hour=1)})
    assert not observer.authorize_input(p, observer.work_input(renewed))
    publish("r2", True, 2)
    corrected = observer.read(p, probe, failed)
    assert corrected.status == "satisfied" and corrected.cursor == 2
    assert observer.authorize_input(p, old_input) and not observer.input_is_current(p, old_input)
    physical_current[0] = False
    withdrawn = observer.read(p, probe, corrected)
    assert withdrawn.status == "unknown" and not withdrawn.sources
    physical_current[0] = True
    restored = observer.read(p, probe, withdrawn)
    assert restored.status == "satisfied"
    assert observer.read(principal(tenant), probe).status == "unknown"

    def racing(items):
        publish("r3", False, 3)
        return ConditionReading("satisfied", "attempted_old_success")

    racing_probe = ConditionProbe(
        subject_id=probe.subject_id,
        check_key=probe.check_key,
        checker=probe.checker,
        sources=probe.sources,
        evaluate=racing,
    )
    raced = ConditionEvidenceObserver(ledger, probes=(racing_probe,)).read(
        p, racing_probe, restored
    )
    assert raced.status == "unknown" and not raced.sources
    final = observer.read(p, probe, raced)
    assert final.status == "unsatisfied"
