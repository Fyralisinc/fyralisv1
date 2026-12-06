"""Independent native acceptance; fabricated literals, no engine/SDK qualification."""

import hashlib
import json
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal
from urllib.parse import quote

import pytest

from fyralis.app.sap_b1_ingestion_capability import sap_b1_evidence_registration_v1
from fyralis.connectors.runtime import (
    AcquisitionStateConflict,
    RawDeliveryV1,
    deserialize_raw_capture_message,
)
from fyralis.connectors.sap_b1.alternate_types import (
    METHOD_CONFIG_ADAPTER,
    sap_b1_alternate_authority_digest,
)
from fyralis.connectors.sap_b1.coverage import SapB1CoverageControlV1, SapB1CoverageVerifierV1
from fyralis.connectors.sap_b1.extraction import encode_extraction
from fyralis.connectors.sap_b1.normalization import SapB1RawNormalizerV1
from fyralis.connectors.sap_b1.types import FINAL_CURSOR
from fyralis.evidence import EvidenceLedger, RevisionCapability, SourceDescriptor
from fyralis.ingestion import deserialize_normalized_envelope, serialize_normalized_envelope_v1
from fyralis.ingestion.commands import derive_evidence_append_command_assertion_v1
from fyralis.ingestion.outcomes import NormalizedDeliveryV1
from fyralis.ingestion.sap_b1 import sap_source_prefix
from fyralis.ingestion.types import TrustedSourceAuthorityV1
from tests.connectors.test_sap_b1_acquisition_postgres import NOW, Native

pytest_plugins = ["tests.connectors.test_sap_b1_acquisition_postgres"]
pytestmark = pytest.mark.postgres


@pytest.fixture(autouse=True)
def qa_database_identity(request):
    """Retain exact owned OIDs so the external receipt verifies fixture retirement."""
    if "native" not in request.fixturenames:
        return
    connect = request.getfixturevalue("connection_factory")
    with connect() as connection:
        name, oid = connection.execute(
            "SELECT datname,oid FROM pg_database WHERE datname=current_database()"
        ).fetchone()
    print("QA_NATIVE_DATABASE " + json.dumps(dict(name=name, oid=oid)))


def qa_config(method, company="QA_NATIVE_COMPANY"):
    common = dict(
        method=method,
        company_db=company,
        credential_ref="secret://qa/native",
        visibility_policy_ref="qa:filtered-items",
        independent_control_ref="qa:literal-members",
        stable_extract_id="qa:immutable-20261206",
        cutoff_ref="qa:opaque-cutoff",
        consistency="immutable_fixture",
    )
    if method == "database":
        common.update(
            engine="sqlserver",
            host="qa-db.invalid",
            port=1433,
            database=company,
            schema_name="dbo",
            driver_profile=dict(name="odbc18", version="18.5.1", artifact_sha256="b" * 64),
            tls=dict(ca_ref="qa:ca"),
        )
    else:
        common.update(
            server="qa-sap.invalid",
            sld_server="qa-sld.invalid",
            sld_port=40000,
            db_server_type="dst_MSSQL2019",
            windows_identity_ref="qa:windows",
            sdk_profile=dict(
                b1_patch="10.0-FP2608",
                sdk_version="10.0.2608",
                bitness=64,
                windows_version="Windows2022",
            ),
        )
    return METHOD_CONFIG_ADAPTER.validate_python(common)


# Input and expected content are deliberately separate literals; no mapper creates the oracle.
def qa_item(key="A"):
    return dict(
        ItemCode=key,
        ItemName="काँसा",
        Valid="tNO",
        UpdateDate="2026-12-06",
        UpdateTime="03:04:05",
        AvgPrice=Decimal("17"),
    )


EXPECTED_A = '{"AvgPrice":17,"ItemCode":"A","ItemName":"काँसा","UpdateDate":"2026-12-06","UpdateTime":"03:04:05","Valid":"tNO"}'
EXPECTED_a = '{"AvgPrice":17,"ItemCode":"a","ItemName":"काँसा","UpdateDate":"2026-12-06","UpdateTime":"03:04:05","Valid":"tNO"}'


def qa_executor(native, method, *, records=None, company="QA_NATIVE_COMPANY"):
    config = qa_config(method, company)
    native.installation = native.installation.model_copy(
        update={
            "authority_digest": sap_b1_alternate_authority_digest(config),
            "credential_reference": config.credential_ref,
        }
    )
    native.advance_generation()
    page = encode_extraction(
        config, (qa_item(),) if records is None else records, "", FINAL_CURSOR, True
    )

    def read(before, check):
        check()
        assert before == ""
        native.calls.append("qa-source")
        return page

    return replace(native.executor(), config=config, alternate_page_reader=read), page


def normalized(native, executor, page):
    capture = executor.process_one(resource_id="Items:live")
    delivery = RawDeliveryV1(
        stream_name="fyralis.v1.raw.sap_b1",
        partition=0,
        offset=0,
        message=native.broker.messages[-1],
    )
    bindings = {
        (str(native.installation.tenant_id), str(native.installation.source_instance_id)): (
            executor.config,
        )
    }
    outputs = SapB1RawNormalizerV1(bindings)(
        deserialize_raw_capture_message(delivery.message), page.raw_response, delivery
    )
    envelope = deserialize_normalized_envelope(outputs[0].payload)
    descriptor = SourceDescriptor(
        tenant_id=native.installation.tenant_id,
        source_instance_id=native.installation.source_instance_id,
        descriptor_version=1,
        source_type="sap_b1",
        semantic_role="independent native QA",
        authority_notes="fabricated only",
        freshness_notes="not a live snapshot",
        revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
    )
    EvidenceLedger(native.connect).register_source(descriptor)
    registration = sap_b1_evidence_registration_v1(
        native.connect,
        (native.installation,),
        authority_connect=native.connect,
        clock=lambda: NOW,
        bindings=bindings,
    )
    return capture, envelope, descriptor, registration


def forged(envelope, record, resource="Items"):
    content = json.dumps(record, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    prefix = sap_source_prefix(str(envelope.authority_assertion.source_instance_id))
    key = record["DocEntry" if resource == "Orders" else "ItemCode"]
    item = f"{prefix}/{resource}/{quote(str(key), safe='')}"
    revision = envelope.raw_lineage.delivery_id + ":" + hashlib.sha256(content.encode()).hexdigest()
    command = derive_evidence_append_command_assertion_v1(
        TrustedSourceAuthorityV1(active=True, **envelope.authority_assertion.model_dump()),
        source_item_key=item,
        revision_key=revision,
    )
    payload = envelope.root.payload.model_copy(
        update=dict(
            content=content,
            source_item_key=item,
            source_locator="sap-b1://" + item,
            revision_key=revision,
            attributes=(("sap_b1_resource", resource),),
            primary_object_claim=envelope.root.payload.primary_object_claim.model_copy(
                update={"reference_value": f"{prefix}/{resource}"}
            ),
        )
    )
    return envelope.model_copy(
        update={
            "root": envelope.root.model_copy(
                update=dict(
                    payload=payload,
                    command_domain=command.basis.domain,
                    command_id_assertion=command.command_id,
                )
            )
        }
    )


def coordinate(registration, authority, descriptor, envelope, offset):
    return registration.coordinator(
        NormalizedDeliveryV1(
            cluster_id="qa-native-independent",
            stream_name="fyralis.v1.normalized.sap_b1",
            partition=0,
            offset=offset,
            envelope_bytes=serialize_normalized_envelope_v1(envelope),
        ),
        authority,
        descriptor,
    )


@pytest.mark.parametrize("method", ["database", "di_api"])
def test_canonical_profile_and_typed_content_denied_then_integer_decimal_corrects(
    native: Native, method
):
    executor, page = qa_executor(native, method)
    # Native grants genuinely include Orders; profile approval remains Items only.
    native.state.register_resource(
        native.resource.model_copy(update={"resource_id": "Orders"}), now=NOW
    )
    capture, envelope, descriptor, registration = normalized(native, executor, page)
    authority = registration.authority_loader(envelope.authority_assertion)
    assert set(authority.allowed_resources) == {"Items", "Orders"}
    assert envelope.root.payload.content == EXPECTED_A
    base = json.loads(EXPECTED_A)
    invalid = [
        ("foreign-resource", {"DocEntry": 71, "DocTotal": 9}, "Orders"),
        ("missing-field", {k: v for k, v in base.items() if k != "ItemName"}, "Items"),
        ("extra-field", {**base, "Hidden": "unexpected"}, "Items"),
        ("invalid-enum", {**base, "Valid": "YES"}, "Items"),
        ("invalid-date", {**base, "UpdateDate": "2026-02-30"}, "Items"),
        ("invalid-time", {**base, "UpdateTime": "03:04"}, "Items"),
        ("key-bound", {**base, "ItemCode": "X" * 257}, "Items"),
        ("key-control", {**base, "ItemCode": "A\nB"}, "Items"),
        ("name-type", {**base, "ItemName": 19}, "Items"),
        ("decimal-string", {**base, "AvgPrice": "17"}, "Items"),
        ("decimal-bool", {**base, "AvgPrice": True}, "Items"),
    ]
    failures = []
    for offset, (label, record, resource) in enumerate(invalid, 1):
        bad = forged(envelope, record, resource)
        result = coordinate(registration, authority, descriptor, bad, offset)
        if result.outcome != "QUARANTINED":
            failures.append((label, "coordinator", result.outcome, getattr(result, "reason", None)))
        try:
            registration.authority_observer(bad, authority)
        except PermissionError:
            pass
        else:
            failures.append((label, "observer", "accepted"))
    with native.connect() as connection:
        evidence_count = connection.execute("SELECT count(*) FROM evidence.items").fetchone()[0]
        metadata_counts = tuple(
            connection.execute("SELECT count(*) FROM " + table).fetchone()[0]
            for table in (
                "ingestion.installation_authorization_heads",
                "ingestion.scope_authorization_heads",
                "ingestion.primary_lifecycle_heads",
                "ingestion.item_lifecycle_heads",
            )
        )
    print(
        "independent canonical observations",
        json.dumps(
            dict(
                method=method,
                failures=failures,
                evidence_count=evidence_count,
                metadata_counts=metadata_counts,
            ),
            ensure_ascii=False,
        ),
    )
    assert evidence_count == 0, (failures, "unauthorized durable Evidence", evidence_count)
    assert metadata_counts == (0, 0, 0, 0)
    assert failures == []
    assert native.cursor_version() == 1 and native.slot() == 0 and native.calls == ["qa-source"]
    registration.authority_observer(envelope, authority)
    result = coordinate(registration, authority, descriptor, envelope, 99)
    assert result.outcome == "EVIDENCE_STORED_PENDING_GROUNDING"
    assert coordinate(registration, authority, descriptor, envelope, 99) == result
    with native.connect() as connection:
        assert connection.execute("SELECT count(*) FROM evidence.items").fetchone() == (1,)
    assert capture.attempt.page_digest == hashlib.sha256(page.raw_response).hexdigest()


@pytest.mark.parametrize("method", ["database", "di_api"])
@pytest.mark.parametrize(
    "stage",
    [
        "response",
        "prepared",
        "object_lost",
        "broker_lost",
        "custody_confirmed",
        "receipt_persisted",
        "cursor_lost",
    ],
)
def test_stage_fault_preserves_slot_and_recovers_only_durable_original(
    native: Native, monkeypatch, method, stage
):
    executor, page = qa_executor(native, method)

    def stop(at):
        if at == stage:
            raise RuntimeError("qa-stage-crash")

    original_put = native.objects.put_if_absent
    original_publish = native.broker.publish_confirmed
    original_advance = executor.state.advance_cursor

    def put(*args, **kwargs):
        original_put(*args, **kwargs)
        raise RuntimeError("qa-stage-crash")

    def publish(*args, **kwargs):
        original_publish(*args, **kwargs)
        raise RuntimeError("qa-stage-crash")

    def advance(*args, **kwargs):
        original_advance(*args, **kwargs)
        raise RuntimeError("qa-stage-crash")

    executor.after_stage = stop
    if stage == "object_lost":
        monkeypatch.setattr(native.objects, "put_if_absent", put)
    if stage == "broker_lost":
        monkeypatch.setattr(native.broker, "publish_confirmed", publish)
    if stage == "cursor_lost":
        monkeypatch.setattr(executor.state, "advance_cursor", advance)
    with pytest.raises(RuntimeError, match="qa-stage-crash"):
        executor.process_one(resource_id="Items:live")
    assert native.calls == ["qa-source"]
    assert native.cursor_version() == (1 if stage == "cursor_lost" else 0)
    assert native.slot() == (0 if stage == "cursor_lost" else 1)
    assert native.objects.write_count == (0 if stage in {"response", "prepared"} else 1)
    monkeypatch.setattr(native.objects, "put_if_absent", original_put)
    monkeypatch.setattr(native.broker, "publish_confirmed", original_publish)
    monkeypatch.setattr(executor.state, "advance_cursor", original_advance)
    executor.after_stage = lambda _: None
    if stage in {"response", "prepared"}:
        with pytest.raises(AcquisitionStateConflict, match="slot exhausted"):
            executor.process_one(resource_id="Items:live")
        assert native.calls == ["qa-source"]
        old = native.installation
        native.advance_generation()
        executor = replace(executor, installation=native.installation)
        result = executor.process_one(resource_id="Items:live")
        assert native.calls == ["qa-source", "qa-source"]
        with native.connect() as connection:
            assert connection.execute(
                "SELECT provider_attempts_for_cursor FROM connector_runtime.ingestion_resources WHERE installation_generation=%s AND resource_id='Items:live'",
                (old.installation_generation,),
            ).fetchone() == (1,)
    elif stage == "cursor_lost":
        assert executor.process_one(resource_id="Items:live") is None
        result = None
    else:

        def no_source(*_):
            raise AssertionError("durable original recovery must not refetch")

        executor.alternate_page_reader = no_source
        if stage == "receipt_persisted":

            class NoRead:
                def read(self, _):
                    raise AssertionError("receipt handoff must not read object")

            executor.reader = NoRead()
        result = executor.process_one(resource_id="Items:live")
        assert native.calls == ["qa-source"]
    assert native.cursor_version() == 1 and native.slot() == 0
    assert native.objects.write_count == native.broker.publish_count == 1
    assert executor.process_one(resource_id="Items:live") is None
    if result is not None:
        assert native.objects.read(result.receipt.object_receipt.object_key) == page.raw_response
        assert result.attempt.page_digest == hashlib.sha256(page.raw_response).hexdigest()


@pytest.mark.parametrize("method", ["database", "di_api"])
@pytest.mark.parametrize(
    "withdraw_at", ["response", "prepared", "custody_confirmed", "receipt_persisted"]
)
def test_withdrawal_at_publication_stages_then_explicit_restore(
    native: Native, method, withdraw_at
):
    executor, _ = qa_executor(native, method)

    def withdraw(stage):
        if stage == withdraw_at:
            native.state.set_paused(
                native.installation, paused=True, operator_id="qa", reason="reported loss", now=NOW
            )

    executor.after_stage = withdraw
    with pytest.raises(AcquisitionStateConflict):
        executor.process_one(resource_id="Items:live")
    assert native.cursor_version() == 0 and native.slot() == 1
    assert native.calls == ["qa-source"]
    expected_objects = 0 if withdraw_at in {"response", "prepared"} else 1
    assert native.objects.write_count == native.broker.publish_count == expected_objects
    native.state.set_paused(
        native.installation,
        paused=False,
        operator_id="qa",
        reason="explicit approved restore",
        now=NOW,
    )
    executor.after_stage = lambda _: None
    if expected_objects == 0:
        with pytest.raises(AcquisitionStateConflict, match="slot exhausted"):
            executor.process_one(resource_id="Items:live")
        native.advance_generation()
        executor = replace(executor, installation=native.installation)
    result = executor.process_one(resource_id="Items:live")
    assert result.cursor.cycle_complete and native.cursor_version() == 1
    assert native.calls == ["qa-source"] * (2 if expected_objects == 0 else 1)


@pytest.mark.parametrize("method", ["database", "di_api"])
def test_literal_controls_case_keys_alias_cutoffs_pending_refresh_and_final_fence(
    native: Native, method
):
    executor, _ = qa_executor(native, method, records=(qa_item("A"), qa_item("a")))
    executor.process_one(resource_id="Items:live")
    members = (
        ("A", hashlib.sha256(EXPECTED_A.encode()).hexdigest()),
        ("a", hashlib.sha256(EXPECTED_a.encode()).hexdigest()),
    )
    control = SapB1CoverageControlV1(
        native.installation,
        native.resource,
        0,
        NOW,
        "qa:immutable-20261206",
        "qa:literal-members",
        members,
    )
    verifier = SapB1CoverageVerifierV1((executor,))
    assert verifier.verify((control,)).verified_collection_eligible
    assert not verifier.verify(()).verified_collection_eligible
    for wrong in [
        None,
        (),
        members[:1],
        (*members, ("B", "c" * 64)),
        (("A", members[0][1]), ("B", members[1][1])),
        (("A", "d" * 64), members[1]),
        tuple(reversed(members)),
    ]:
        assert not verifier.verify(
            (replace(control, expected_members=wrong),)
        ).verified_collection_eligible
    assert not verifier.verify(
        (replace(control, stable_extract_window="wrong"),)
    ).verified_collection_eligible
    assert not verifier.verify(
        (replace(control, control_reference="wrong"),)
    ).verified_collection_eligible
    alias = native.resource.model_copy(update={"resource_id": "Items"})
    native.state.register_resource(alias, now=NOW)
    assert verifier.verify((control,)).state == "incomplete"
    executor.process_one(resource_id="Items")
    alias_control = replace(control, resource=alias)
    assert not verifier.verify(
        (control, replace(alias_control, cutoff=NOW + timedelta(seconds=1)))
    ).verified_collection_eligible
    assert verifier.verify((control, alias_control)).verified_collection_eligible
    original_reader = executor.reader

    class WithdrawDuringRead:
        def read(self, key):
            raw = original_reader.read(key)
            native.state.set_paused(
                native.installation,
                paused=True,
                operator_id="qa",
                reason="during reconciliation",
                now=NOW,
            )
            return raw

    executor.reader = WithdrawDuringRead()
    with pytest.raises(AcquisitionStateConflict):
        verifier.verify((control, alias_control))
    native.state.set_paused(
        native.installation, paused=False, operator_id="qa", reason="approved restore", now=NOW
    )
    executor.reader = original_reader
    assert verifier.verify((control, alias_control)).verified_collection_eligible
    lease = native.state.acquire_next_lease(
        native.installation,
        owner_id="qa-pending",
        now=NOW,
        ttl=timedelta(seconds=60),
        resource_id="Items:live",
    )
    native.state.reserve_sap_b1_provider_attempt(
        native.installation, lease, expected_cursor_version=1, now=NOW, start_new_cycle=True
    )
    native.state.release_lease(native.installation, lease, now=NOW)
    assert verifier.verify((control, alias_control)).state == "incomplete"


@pytest.mark.parametrize("method", ["database", "di_api"])
def test_native_grounding_app_withdrawal_claim_ack_restore_and_canonical_replay(
    native: Native, method
):
    from fyralis.app.sap_b1_authority import set_sap_b1_collection_access_v1
    from fyralis.evidence import OutboxClaimConflict
    from fyralis.foundation import FrozenClock, PrincipalContext, PrincipalId
    from fyralis.ingestion.sap_b1 import sap_compartments
    from tests.deployment.test_sap_b1_demo import demo

    executor, page = qa_executor(native, method)
    _, envelope, descriptor, registration = normalized(native, executor, page)
    authority = registration.authority_loader(envelope.authority_assertion)
    registration.authority_observer(envelope, authority)
    committed = []

    def commit_then_lose_ack():
        committed.append(coordinate(registration, authority, descriptor, envelope, 1))
        raise RuntimeError("qa-canonical-commit-ack-lost")

    with pytest.raises(RuntimeError, match="qa-canonical-commit-ack-lost"):
        commit_then_lose_ack()
    stored = committed[0]
    assert stored.outcome == "EVIDENCE_STORED_PENDING_GROUNDING"
    # The acknowledgement is deliberately lost AFTER the native canonical commit.
    replay = coordinate(registration, authority, descriptor, envelope, 1)
    assert replay == stored
    duplicate = coordinate(registration, authority, descriptor, envelope, 2)
    assert duplicate.evidence_id == stored.evidence_id
    clock = FrozenClock(NOW)
    grounded = demo.ground_pending(native.connect, native.installation, clock=clock)
    app = demo.read_existing_app(native.connect, native.installation, clock=clock)
    assert [item["candidate"]["content"] for item in app["originals"]] == [EXPECTED_A]
    assert app["outbox_consumed"] is False and app["observed_handoff"]["tenant_semantic_runs"] == 0
    ledger = EvidenceLedger(native.connect, clock=clock)
    principal = PrincipalContext(
        tenant_id=native.installation.tenant_id,
        principal_id=PrincipalId("qa-reader"),
        compartments=sap_compartments(str(native.installation.source_instance_id)),
        policy_version=1,
    )
    with native.connect() as connection:
        assert connection.execute("SELECT count(*) FROM evidence.items").fetchone() == (1,)
    event = grounded["decisions"][0]["route_event_id"]
    assert (
        len(
            ledger.claim_outbox_events(
                native.installation.tenant_id, (event,), "qa-held", NOW + timedelta(minutes=1)
            )
        )
        == 1
    )
    set_sap_b1_collection_access_v1(
        native.connect,
        native.installation,
        resource="Items",
        enabled=False,
        operator_id="qa",
        reason="reported upstream loss",
        now=NOW,
    )
    with pytest.raises(PermissionError):
        registration.authority_loader(envelope.authority_assertion)
    assert ledger.get(native.installation.tenant_id, stored.evidence_id, principal) is None
    with pytest.raises(RuntimeError, match="unavailable"):
        demo.read_existing_app(native.connect, native.installation, clock=clock)
    with pytest.raises(OutboxClaimConflict):
        ledger.acknowledge_outbox(native.installation.tenant_id, event, "qa-held")
    ledger.release_outbox_batch(native.installation.tenant_id, (event,), "qa-held")
    assert (
        ledger.claim_outbox_events(
            native.installation.tenant_id, (event,), "qa-denied", NOW + timedelta(minutes=1)
        )
        == ()
    )
    assert native.cursor_version() == 1 and native.slot() == 0
    set_sap_b1_collection_access_v1(
        native.connect,
        native.installation,
        resource="Items",
        enabled=True,
        operator_id="qa",
        reason="independently approved restoration",
        now=NOW,
    )
    assert registration.authority_loader(envelope.authority_assertion) == authority
    restored = demo.read_existing_app(native.connect, native.installation, clock=clock)
    assert restored["originals"] == app["originals"]
    assert (
        len(
            ledger.claim_outbox_events(
                native.installation.tenant_id, (event,), "qa-restored", NOW + timedelta(minutes=1)
            )
        )
        == 1
    )
    ledger.acknowledge_outbox(native.installation.tenant_id, event, "qa-restored")
    assert native.calls == ["qa-source"] and native.cursor_version() == 1


@pytest.mark.parametrize("method", ["database", "di_api"])
def test_unrepresentable_decimal_exponent_is_classified_and_valid_exact_bytes_correct(method):
    from fyralis.connectors.sap_b1.extraction import decode_extraction
    from fyralis.connectors.sap_b1.types import SapB1Failure

    config = qa_config(method)
    page = encode_extraction(config, (qa_item(),), "", FINAL_CURSOR, True)
    bad = page.raw_response.replace(
        b'"AvgPrice":17', b'"AvgPrice":1e999999999999999999999999999999'
    )
    assert bad != page.raw_response
    with pytest.raises(SapB1Failure, match="invalid_extraction"):
        decode_extraction(config, bad)
    assert decode_extraction(config, page.raw_response).records == (qa_item(),)


@pytest.mark.parametrize("method", ["database", "di_api"])
def test_equal_key_companies_and_successor_keep_history_but_fence_old_raw_canonical_app(
    native: Native, method
):
    from fyralis.foundation import FrozenClock, PrincipalContext, PrincipalId, SourceInstanceId
    from fyralis.ingestion.sap_b1 import sap_compartments
    from tests.deployment.test_sap_b1_demo import demo

    second_installation = native.installation.model_copy(
        update={
            "source_instance_id": SourceInstanceId("qa-independent-company-b"),
            "connector_installation_id": "qa-company-b",
        }
    )
    second_resource = native.resource.model_copy(
        update={
            "source_instance_id": second_installation.source_instance_id,
            "connector_installation_id": second_installation.connector_installation_id,
        }
    )
    native.state.register_installation(second_installation, now=NOW)
    native.state.register_resource(second_resource, now=NOW)
    second = replace(
        native,
        installation=second_installation,
        resource=second_resource,
        objects=type(native.objects)(),
        broker=type(native.broker)(),
        calls=[],
    )
    cases = []
    for harness, company in ((native, "QA_NATIVE_COMPANY"), (second, "QA_SECOND_COMPANY")):
        executor, page = qa_executor(harness, method, company=company)
        capture, envelope, descriptor, registration = normalized(harness, executor, page)
        authority = registration.authority_loader(envelope.authority_assertion)
        registration.authority_observer(envelope, authority)
        result = coordinate(registration, authority, descriptor, envelope, len(cases))
        assert result.outcome == "EVIDENCE_STORED_PENDING_GROUNDING"
        demo.ground_pending(harness.connect, harness.installation, clock=FrozenClock(NOW))
        app = demo.read_existing_app(harness.connect, harness.installation, clock=FrozenClock(NOW))
        assert [item["candidate"]["content"] for item in app["originals"]] == [EXPECTED_A]
        cases.append((executor, page, capture, envelope, registration, app))
    assert cases[0][3].root.payload.source_item_key != cases[1][3].root.payload.source_item_key
    assert cases[0][1].raw_digest != cases[1][1].raw_digest
    principal_a = PrincipalContext(
        tenant_id=native.installation.tenant_id,
        principal_id=PrincipalId("qa-company-a-only"),
        policy_version=1,
        compartments=sap_compartments(str(native.installation.source_instance_id)),
    )
    other_id = cases[1][5]["originals"][0]["evidence_id"]
    assert (
        EvidenceLedger(native.connect).get(native.installation.tenant_id, other_id, principal_a)
        is None
    )
    old_executor, page, capture, envelope, registration, _ = cases[0]
    old_installation = native.installation
    native.advance_generation()
    with pytest.raises(AcquisitionStateConflict):
        old_executor.process_one(resource_id="Items:live")
    with pytest.raises(PermissionError):
        registration.authority_loader(envelope.authority_assertion)
    with pytest.raises(RuntimeError, match="unavailable"):
        demo.read_existing_app(native.connect, old_installation, clock=FrozenClock(NOW))
    # Historical exact bytes remain decodable, but their generation cannot regain authority.
    assert native.objects.read(capture.receipt.object_receipt.object_key) == page.raw_response
    assert second.calls == ["qa-source"]
    unaffected = demo.read_existing_app(second.connect, second.installation, clock=FrozenClock(NOW))
    assert unaffected["originals"] == cases[1][5]["originals"]
    successor = replace(old_executor, installation=native.installation)
    corrected = successor.process_one(resource_id="Items:live")
    assert corrected.cursor.cycle_complete and native.calls == ["qa-source", "qa-source"]
    with native.connect() as connection:
        assert connection.execute("SELECT count(*) FROM evidence.items").fetchone() == (2,)
        assert connection.execute(
            "SELECT count(*) FROM connector_runtime.raw_capture_attempts WHERE connector_installation_id=%s",
            (native.installation.connector_installation_id,),
        ).fetchone() == (2,)


@pytest.mark.parametrize("method", ["database", "di_api"])
def test_empty_alternate_scan_needs_affirmative_independent_zero(native: Native, method):
    executor, _ = qa_executor(native, method, records=())
    executor.process_one(resource_id="Items:live")
    control = SapB1CoverageControlV1(
        native.installation,
        native.resource,
        0,
        NOW,
        "qa:immutable-20261206",
        "qa:literal-members",
        None,
    )
    verifier = SapB1CoverageVerifierV1((executor,))
    assert not verifier.verify((control,)).verified_collection_eligible
    assert verifier.verify((replace(control, expected_members=()),)).verified_collection_eligible
    assert not verifier.verify(
        (replace(control, expected_members=(), stable_extract_window=None),)
    ).verified_collection_eligible


@pytest.mark.parametrize("method", ["database", "di_api"])
def test_typed_item_identity_mismatch_denied_before_metadata_then_corrects(native: Native, method):
    executor, page = qa_executor(native, method)
    _, envelope, descriptor, registration = normalized(native, executor, page)
    authority = registration.authority_loader(envelope.authority_assertion)
    original = envelope.root.payload
    mismatched_key = original.source_item_key + "-mismatch"
    command = derive_evidence_append_command_assertion_v1(
        authority.installation, source_item_key=mismatched_key, revision_key=original.revision_key
    )
    bad = envelope.model_copy(
        update={
            "root": envelope.root.model_copy(
                update={
                    "payload": original.model_copy(
                        update={
                            "source_item_key": mismatched_key,
                            "source_locator": "sap-b1://" + mismatched_key,
                        }
                    ),
                    "command_domain": command.basis.domain,
                    "command_id_assertion": command.command_id,
                }
            )
        }
    )
    assert bad.root.payload.content == EXPECTED_A
    with pytest.raises(PermissionError):
        registration.authority_observer(bad, authority)
    outcome = coordinate(registration, authority, descriptor, bad, 1)
    assert outcome.outcome == "QUARANTINED"
    assert outcome.reason == "adapter_rejected:native_signal_semantics_mismatch"
    with native.connect() as connection:
        for table in (
            "evidence.items",
            "ingestion.installation_authorization_heads",
            "ingestion.scope_authorization_heads",
            "ingestion.primary_lifecycle_heads",
            "ingestion.item_lifecycle_heads",
        ):
            assert connection.execute("SELECT count(*) FROM " + table).fetchone() == (0,)
    assert native.cursor_version() == 1 and native.slot() == 0
    registration.authority_observer(envelope, authority)
    assert (
        coordinate(registration, authority, descriptor, envelope, 2).outcome
        == "EVIDENCE_STORED_PENDING_GROUNDING"
    )


@pytest.mark.parametrize("method", ["database", "di_api"])
def test_normalization_pause_after_retained_object_read_denies_canonical_then_restores(
    native: Native, method
):
    from fyralis.app.evidence_coordinator import (
        EvidenceCoordinatorWorker,
        PostgresPipelineDeliveryStore,
        StaticEvidenceCapabilityRegistry,
    )
    from fyralis.app.raw_normalizer import RawNormalizerWorker, StaticRawNormalizerRegistry
    from fyralis.app.sap_b1_ingestion_capability import sap_b1_raw_registration_v1
    from fyralis.connectors.runtime import InMemoryNormalizationBroker
    from fyralis.foundation import FrozenClock
    from tests.deployment.test_sap_b1_demo import demo
    from tests.support.sap_b1_native import QueueConsumer

    executor, page = qa_executor(native, method)
    captured = executor.process_one(resource_id="Items:live")
    bindings = {
        (str(native.installation.tenant_id), str(native.installation.source_instance_id)): (
            executor.config,
        )
    }
    raw_consumer = QueueConsumer(
        [
            RawDeliveryV1(
                stream_name="fyralis.v1.raw.sap_b1",
                partition=0,
                offset=0,
                message=native.broker.messages[-1],
            )
        ]
    )
    normalized_broker = InMemoryNormalizationBroker()
    reads = []

    class PauseAfterObjectRead:
        def read(self, key):
            original = native.objects.read(key)
            reads.append(key)
            native.state.set_paused(
                native.installation,
                paused=True,
                operator_id="qa",
                reason="permission withdrawn after raw read before decoding",
                now=NOW,
            )
            return original

    normalizer = RawNormalizerWorker(
        raw_consumer,
        PauseAfterObjectRead(),
        normalized_broker,
        StaticRawNormalizerRegistry((sap_b1_raw_registration_v1(bindings),)),
    )
    receipt = normalizer.process_one()
    assert receipt is not None and len(raw_consumer.commits) == 1
    assert reads == [captured.receipt.object_receipt.object_key]
    assert len(normalized_broker.messages) == 1
    # Raw decoding is deliberately credential-free; its bytes do not authorize Evidence.
    output = normalized_broker.messages[0]
    envelope = deserialize_normalized_envelope(output.payload)
    assert envelope.root.payload.content == EXPECTED_A
    assert envelope.raw_lineage.raw_content_digest == hashlib.sha256(page.raw_response).hexdigest()
    registration = sap_b1_evidence_registration_v1(
        native.connect,
        (native.installation,),
        authority_connect=native.connect,
        clock=lambda: NOW,
        bindings=bindings,
    )
    canonical_consumer = QueueConsumer(
        [
            RawDeliveryV1(
                stream_name=output.stream_name, partition=0, offset=0, message=output.payload
            )
        ]
    )
    canonical = EvidenceCoordinatorWorker(
        canonical_consumer,
        StaticEvidenceCapabilityRegistry((registration,)),
        PostgresPipelineDeliveryStore(native.connect, clock=lambda: NOW),
        "qa-normalization-pause",
    )
    denied = canonical.process_one()
    assert denied.outcome == "QUARANTINED" and denied.reason == "source_authority_denied"
    assert len(canonical_consumer.commits) == 1
    with native.connect() as connection:
        for table in (
            "evidence.items",
            "ingestion.grounding_readiness_work",
            "ingestion.installation_authorization_heads",
            "ingestion.scope_authorization_heads",
        ):
            assert connection.execute("SELECT count(*) FROM " + table).fetchone() == (0,)
    assert (
        demo.read_existing_app(native.connect, native.installation, clock=FrozenClock(NOW))[
            "originals"
        ]
        == []
    )
    assert native.cursor_version() == 1 and native.slot() == 0 and native.calls == ["qa-source"]
    native.state.set_paused(
        native.installation,
        paused=False,
        operator_id="qa",
        reason="explicit independently approved normalization restore",
        now=NOW,
    )
    # A new delivery position retries the ORIGINAL normalized bytes, not a new extraction.
    canonical_consumer.deliveries.append(
        RawDeliveryV1(stream_name=output.stream_name, partition=0, offset=1, message=output.payload)
    )
    corrected = canonical.process_one()
    assert corrected.outcome == "EVIDENCE_STORED_PENDING_GROUNDING"
    demo.ground_pending(native.connect, native.installation, clock=FrozenClock(NOW))
    app = demo.read_existing_app(native.connect, native.installation, clock=FrozenClock(NOW))
    assert [item["candidate"]["content"] for item in app["originals"]] == [EXPECTED_A]
    assert not app["outbox_consumed"] and app["observed_handoff"]["tenant_semantic_runs"] == 0
    assert native.objects.read(reads[0]) == page.raw_response
    assert native.calls == ["qa-source"] and native.cursor_version() == 1 and native.slot() == 0


@pytest.mark.parametrize("method", ["database", "di_api"])
def test_grounding_finalize_pause_after_actual_registration_denies_then_redrives(
    native: Native, monkeypatch, method
):
    from fyralis.app.grounding import ExactGroundingWorker
    from fyralis.foundation import FrozenClock
    from tests.deployment.test_sap_b1_demo import demo

    executor, page = qa_executor(native, method)
    captured, envelope, descriptor, registration = normalized(native, executor, page)
    authority = registration.authority_loader(envelope.authority_assertion)
    registration.authority_observer(envelope, authority)
    stored = coordinate(registration, authority, descriptor, envelope, 0)
    assert stored.outcome == "EVIDENCE_STORED_PENDING_GROUNDING"
    owner = ExactGroundingWorker(
        native.connect,
        EvidenceLedger(native.connect),
        clock=FrozenClock(NOW),
        max_workers=1,
        tenant_id=native.installation.tenant_id,
        source_instance_id=native.installation.source_instance_id,
    )
    finalize = owner._finalize
    interleaved = []

    def pause_before_finalize(*args, **kwargs):
        if kwargs["decision"] == "GROUNDING_COMPLETE_PENDING_AUTHORIZATION":
            with native.connect() as connection:
                assert connection.execute("SELECT count(*) FROM objects.objects").fetchone() == (1,)
            interleaved.append("actual-object-registered")
            native.state.set_paused(
                native.installation,
                paused=True,
                operator_id="qa",
                reason="permission withdrawn after registration before finalization",
                now=NOW,
            )
        return finalize(*args, **kwargs)

    monkeypatch.setattr(owner, "_finalize", pause_before_finalize)
    denied = owner.run_batch(
        worker_id="qa-finalize-paused", limit=1, lease_until=NOW + timedelta(minutes=1)
    )
    assert interleaved == ["actual-object-registered"]
    assert denied.claimed == 1 and denied.completed_pending_authorization == 0
    assert denied.retryable_failure == 1
    with native.connect() as connection:
        assert connection.execute("SELECT count(*) FROM objects.objects").fetchone() == (1,)
        assert connection.execute(
            "SELECT count(*) FROM ingestion.grounding_reference_decisions"
        ).fetchone() == (0,)
        assert connection.execute(
            "SELECT current_state FROM ingestion.grounding_readiness_work"
        ).fetchone() == ("RETRYABLE_FAILURE",)
        assert connection.execute(
            "SELECT count(*) FROM ingestion.grounding_attempts WHERE decision='GROUNDING_COMPLETE_PENDING_AUTHORIZATION'"
        ).fetchone() == (0,)
    with pytest.raises(RuntimeError, match="unavailable"):
        demo.read_existing_app(native.connect, native.installation, clock=FrozenClock(NOW))
    assert native.calls == ["qa-source"] and native.cursor_version() == 1 and native.slot() == 0
    native.state.set_paused(
        native.installation,
        paused=False,
        operator_id="qa",
        reason="explicit independently approved grounding restore",
        now=NOW,
    )
    monkeypatch.setattr(owner, "_finalize", finalize)
    owner.redrive(
        tenant_id=native.installation.tenant_id,
        grounding_work_id=stored.grounding_work_id,
        requested_by="qa",
        reason="restored exact native authority after finalize denial",
    )
    corrected = owner.run_batch(
        worker_id="qa-finalize-corrected", limit=1, lease_until=NOW + timedelta(minutes=1)
    )
    assert corrected.completed_pending_authorization == 1 and corrected.retryable_failure == 0
    demo.ground_pending(native.connect, native.installation, clock=FrozenClock(NOW))
    app = demo.read_existing_app(native.connect, native.installation, clock=FrozenClock(NOW))
    assert [item["candidate"]["content"] for item in app["originals"]] == [EXPECTED_A]
    assert not app["outbox_consumed"] and app["observed_handoff"]["tenant_semantic_runs"] == 0
    with native.connect() as connection:
        assert connection.execute("SELECT count(*) FROM objects.objects").fetchone() == (1,)
        assert connection.execute(
            "SELECT count(*) FROM ingestion.grounding_reference_decisions"
        ).fetchone() == (1,)
        assert connection.execute(
            "SELECT count(*) FROM ingestion.grounding_redrives"
        ).fetchone() == (1,)
    assert native.objects.read(captured.receipt.object_receipt.object_key) == page.raw_response
    assert native.calls == ["qa-source"] and native.cursor_version() == 1 and native.slot() == 0
