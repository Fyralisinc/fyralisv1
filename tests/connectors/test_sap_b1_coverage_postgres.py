"""Declared-control coverage on native acquisition receipts, never source completeness by count."""

import hashlib

import pytest

from fyralis.connectors.sap_b1.coverage import SapB1CoverageControlV1, SapB1CoverageVerifierV1
from fyralis.connectors.sap_b1.normalization import canonical
from tests.connectors.test_sap_b1_acquisition_postgres import NOW, Native

pytest_plugins = ["tests.connectors.test_sap_b1_acquisition_postgres"]
pytestmark = pytest.mark.postgres


def test_terminal_transport_requires_independent_membership_and_content(native: Native):
    native.raw = b'{"value":[{"ItemCode":"A","ItemName":"one"}]}'
    executor = native.executor()
    executor.process_one(resource_id=native.resource.resource_id)
    verifier = SapB1CoverageVerifierV1((executor,))
    assert verifier.verify(()).state == "unreconciled"
    control = SapB1CoverageControlV1(
        installation=native.installation,
        resource=native.resource,
        expected_scan_start_cursor_version=0,
        cutoff=NOW,
        stable_extract_window="independent-frozen-extract-1",
        control_reference="independently-issued-control-1",
        expected_members=(
            ("A", hashlib.sha256(canonical({"ItemCode": "A", "ItemName": "one"})).hexdigest()),
        ),
    )
    assert verifier.verify((control,)).state == "verified_under_declared_controls"


def declared(native: Native, members, start=0, window="stable-1", cutoff=NOW):
    return SapB1CoverageControlV1(
        native.installation, native.resource, start, cutoff, window, "attestation-1", members
    )


def member(key="A", name="one"):
    return ((key, hashlib.sha256(canonical({"ItemCode": key, "ItemName": name})).hexdigest()),)


def scan(native: Native):
    native.raw = b'{"value":[{"ItemCode":"A","ItemName":"one"}]}'
    executor = native.executor()
    executor.process_one(resource_id=native.resource.resource_id)
    return executor, SapB1CoverageVerifierV1((executor,))


def test_empty_requires_affirmative_control_and_unknown_is_not_zero(native: Native):
    native.raw = b'{"value":[]}'
    executor = native.executor()
    executor.process_one(resource_id=native.resource.resource_id)
    verifier = SapB1CoverageVerifierV1((executor,))
    assert verifier.verify((declared(native, None),)).state == "unreconciled"
    result = verifier.verify((declared(native, ()),))
    assert result.verified_collection_eligible and result.resources[0].member_count == 0
    assert verifier.verify((declared(native, (), window=None),)).state == "unreconciled"


def test_equal_count_ids_changed_content_and_stale_scan_cannot_verify(native: Native):
    executor, verifier = scan(native)
    assert verifier.verify((declared(native, member(name="changed")),)).state == "unreconciled"
    old = declared(native, member())
    executor.process_one(resource_id=native.resource.resource_id, start_new_cycle=True)
    assert verifier.verify((old,)).resources[0].reason == "scan_start_differs"
    assert verifier.verify((declared(native, member(), start=1),)).verified_collection_eligible


def test_reserved_refresh_slot_never_falls_back_to_old_terminal(native: Native):
    from datetime import timedelta

    _, verifier = scan(native)
    control = declared(native, member())
    lease = native.state.acquire_next_lease(
        native.installation,
        owner_id="pending-refresh",
        now=NOW,
        ttl=timedelta(seconds=60),
        resource_id=native.resource.resource_id,
    )
    native.state.reserve_sap_b1_provider_attempt(
        native.installation, lease, expected_cursor_version=1, now=NOW, start_new_cycle=True
    )
    native.state.release_lease(native.installation, lease, now=NOW)
    assert native.state.cursor(native.installation, native.resource).cycle_complete
    result = verifier.verify((control,))
    assert result.state == "incomplete" and not result.verified_collection_eligible


def test_raw_integrity_and_current_permission_are_fresh(native: Native):
    from fyralis.connectors.runtime import AcquisitionStateConflict

    executor, verifier = scan(native)
    control = declared(native, member())
    original = executor.reader

    class Changed:
        def read(self, key):
            return original.read(key) + b" "

    executor.reader = Changed()
    with pytest.raises(AcquisitionStateConflict, match="raw integrity"):
        verifier.verify((control,))

    class Revoked:
        def read(self, key):
            raw = original.read(key)
            native.state.set_paused(
                native.installation,
                paused=True,
                operator_id="fixture-owner",
                reason="explicit-source-permission-loss",
                now=NOW,
            )
            return raw

    executor.reader = Revoked()
    with pytest.raises(AcquisitionStateConflict, match="paused"):
        verifier.verify((control,))


def test_cross_page_duplicate_or_mutation_cannot_verify(native: Native):
    native.raw = b'{"value":[{"ItemCode":"A","ItemName":"one"}],"odata.nextLink":"Items?$orderby=ItemCode&$skip=1"}'
    executor = native.executor()
    executor.process_one(resource_id=native.resource.resource_id)
    verifier = SapB1CoverageVerifierV1((executor,))
    control = declared(native, member())
    assert verifier.verify((control,)).state == "incomplete"
    native.raw = b'{"value":[{"ItemCode":"A","ItemName":"one"}]}'
    executor.process_one(resource_id=native.resource.resource_id)
    assert verifier.verify((control,)).resources[0].reason == "member_order_differs"


def test_native_sync_consumer_reports_transport_separately(native: Native):
    from fyralis.app.sap_b1_sync import SapB1SyncRunnerV1

    native.raw = b'{"value":[]}'
    events = []
    runner = SapB1SyncRunnerV1(
        (native.executor(),),
        lambda: events.append("ordinary-delivery"),
        lambda: events.append("ordinary-grounding"),
    )
    result = runner.run_verified_cycle((declared(native, ()),))
    assert result.transport.completed_resources == (native.resource.resource_id,)
    assert result.coverage.verified_collection_eligible
    assert events == ["ordinary-delivery", "ordinary-grounding"] * 2


def test_all_resources_need_compatible_controls_and_final_fresh_status(native: Native):
    from dataclasses import replace
    from datetime import timedelta

    first, _ = scan(native)
    config = native.config.model_copy(update={"resource": "BusinessPartners"})
    resource = native.resource.model_copy(update={"resource_id": "BusinessPartners:live"})
    native.state.register_resource(resource, now=NOW)
    second = replace(first, config=config)
    verifier = SapB1CoverageVerifierV1((first, second))
    first_control = declared(native, member())
    second_control = SapB1CoverageControlV1(
        native.installation, resource, 0, NOW, "stable-1", "attestation-2", ()
    )
    assert verifier.verify((first_control, second_control)).state == "incomplete"
    native.raw = b'{"value":[]}'
    second.process_one(resource_id=resource.resource_id)
    assert verifier.verify((first_control,)).state == "unreconciled"
    assert (
        verifier.verify((first_control, replace(second_control, cutoff=NOW + timedelta(seconds=1))))
        .resources[0]
        .reason
        == "mixed_control_windows"
    )
    assert verifier.verify((first_control, second_control)).verified_collection_eligible
    original = second.reader

    class ProgressWhileSecondReads:
        def read(self, key):
            raw = original.read(key)
            native.raw = b'{"value":[{"ItemCode":"A","ItemName":"one"}]}'
            first.process_one(resource_id=native.resource.resource_id, start_new_cycle=True)
            return raw

    second.reader = ProgressWhileSecondReads()
    result = verifier.verify((first_control, second_control))
    assert result.state == "incomplete"
    assert result.resources[0].reason == "native_progress_changed"


def test_wrong_source_group_is_refused_before_io_and_correct_group_can_verify(native: Native):
    from dataclasses import replace

    from fyralis.connectors.runtime import AcquisitionStateConflict

    executor, verifier = scan(native)
    wrong = replace(
        executor,
        installation=native.installation.model_copy(
            update={"source_instance_id": "another-company"}
        ),
    )
    with pytest.raises(AcquisitionStateConflict, match="one exact installation"):
        SapB1CoverageVerifierV1((executor, wrong)).verify((declared(native, member()),))
    assert verifier.verify((declared(native, member()),)).verified_collection_eligible


def test_unknown_duplicate_and_oversized_controls_are_refused(native: Native):
    from dataclasses import replace

    control = declared(native, member())
    for values in (member() * 2, list(member()), (("A", "short"),), (["A", "0" * 64],)):
        with pytest.raises(ValueError, match="membership control"):
            replace(control, expected_members=values)
    with pytest.raises(ValueError, match="bounded strings"):
        replace(control, control_reference="x" * 1025)
    with pytest.raises(ValueError, match="aware"):
        replace(control, cutoff=NOW.replace(tzinfo=None))


def test_partial_cycle_recovers_native_receipt_then_reconciles_without_provider_retry(
    native: Native,
):
    native.raw = b'{"value":[{"ItemCode":"A","ItemName":"one"}],"odata.nextLink":"Items?$orderby=ItemCode&$skip=1"}'
    executor = native.executor()
    executor.process_one(resource_id=native.resource.resource_id)
    native.raw = b'{"value":[{"ItemCode":"B","ItemName":"two"}]}'

    def stop(stage):
        if stage == "receipt_persisted":
            raise RuntimeError("injected interruption")

    executor.after_stage = stop
    with pytest.raises(RuntimeError, match="injected interruption"):
        executor.process_one(resource_id=native.resource.resource_id)
    controls = (declared(native, member() + member("B", "two")),)
    assert SapB1CoverageVerifierV1((native.executor(),)).verify(controls).state == "incomplete"
    calls_before = tuple(native.calls)
    native.executor().process_one(resource_id=native.resource.resource_id)
    result = SapB1CoverageVerifierV1((native.executor(),)).verify(controls)
    assert result.verified_collection_eligible and result.resources[0].page_count == 2
    assert tuple(native.calls) == calls_before
    assert native.objects.write_count == native.broker.publish_count == 2


def test_readonly_status_rejects_changed_window_and_explicit_withdrawal_then_restores(
    native: Native,
):
    from datetime import timedelta

    from fyralis.connectors.runtime import AcquisitionStateConflict

    _, verifier = scan(native)
    control = declared(native, member())
    before = native.state.capture_status(native.installation, native.resource, now=NOW)
    with pytest.raises(AcquisitionStateConflict, match="changed in place"):
        native.state.capture_status(
            native.installation,
            native.resource.model_copy(update={"range_end": NOW + timedelta(seconds=1)}),
            now=NOW,
        )
    bindings = ((native.resource.resource_id, native.resource.lane),)
    native.state.set_resource_access(
        native.installation,
        resource_bindings=bindings,
        enabled=False,
        operator_id="fixture-owner",
        reason="explicit permission loss",
        now=NOW,
    )
    with pytest.raises(AcquisitionStateConflict, match="disabled"):
        verifier.verify((control,))
    native.state.set_resource_access(
        native.installation,
        resource_bindings=bindings,
        enabled=True,
        operator_id="fixture-owner",
        reason="explicit source restoration",
        now=NOW,
    )
    assert verifier.verify((control,)).verified_collection_eligible
    assert native.state.capture_status(native.installation, native.resource, now=NOW) == before
    assert native.objects.write_count == native.broker.publish_count == 1


def test_new_registered_alias_during_read_requires_explicit_corrected_coverage(native: Native):
    from dataclasses import replace

    from fyralis.connectors.runtime import AcquisitionStateConflict

    executor, verifier = scan(native)
    control = declared(native, member())
    alias = native.resource.model_copy(update={"resource_id": "Items"})
    original = executor.reader

    class AddAliasDuringRead:
        def read(self, key):
            raw = original.read(key)
            native.state.register_resource(alias, now=NOW)
            return raw

    executor.reader = AddAliasDuringRead()
    with pytest.raises(AcquisitionStateConflict, match="resource selection changed"):
        verifier.verify((control,))
    executor.reader = original
    executor.process_one(resource_id=alias.resource_id)
    corrected = (control, replace(control, resource=alias))
    assert verifier.verify(corrected).verified_collection_eligible
