from datetime import timedelta

from fyralis.app.source_trial import (
    TrialEntitySeedV1,
    TrialGroundingCatalogV1,
    TrialSourceImporterV1,
    _command,
)
from fyralis.app.source_trial_jira import JiraTrialSourceImporterV3
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import AccessLabel, FrozenClock
from fyralis.ingestion import (
    FirefliesTranscriptObservationPayloadV1,
    NormalizedObservationV1,
    SourceContainerClaimV1,
    TrustedSourceAuthorityV1,
    adapt_trial_jira_evidence_v2,
    derive_evidence_append_command_v1,
    trial_source_descriptor_v2,
)
from fyralis.objects import ObjectKind, ObjectRegistry, RegisterObjectRequest, SourceReferenceInput
from tests.support.app_jira_trial_import_postgres import (
    _observation,
    _replace,
)
from tests.support.app_jira_trial_import_postgres import (
    _spool as jira_spool,
)
from tests.support.app_source_trial_postgres import _slack_observation, _spool
from tests.support.ingestion_trial_adapter import notion_observation


def test_jira_reimport_enriches_one_native_actor_without_body_link_claims(
    connection_factory, instant, tmp_path
):
    first = _observation("jira_comment.json")
    actor = first.payload.author
    renamed = _replace(
        first,
        actor_account_id=actor.account_id,
        actor_display_name="Maya Newname",
        updated_at=first.source_updated_at + timedelta(minutes=1),
    )
    renamed = renamed.model_copy(
        update={
            "payload": renamed.payload.model_copy(
                update={
                    "body": "Related https://example.invalid/browse/FAKE-99 and jira:user:untrusted"
                }
            )
        }
    )
    importer = JiraTrialSourceImporterV3(connection_factory, clock=FrozenClock(instant))
    importer.run(jira_spool(tmp_path / "initial", (first,)), tmp_path / "initial.json")
    importer.run(jira_spool(tmp_path / "revision", (renamed,)), tmp_path / "revision.json")
    with connection_factory() as connection:
        saved_receipts = connection.execute(
            "SELECT command_id,request_digest,result_json FROM objects.object_command_receipts "
            "ORDER BY command_id"
        ).fetchall()
    importer.run(jira_spool(tmp_path / "replay", (renamed,)), tmp_path / "replay.json")
    with connection_factory() as connection:
        assert (
            connection.execute(
                "SELECT command_id,request_digest,result_json FROM objects.object_command_receipts "
                "ORDER BY command_id"
            ).fetchall()
            == saved_receipts
        )
        assert connection.execute(
            "SELECT count(*) FROM objects.object_command_receipts "
            "WHERE command_kind IN ('add_alias','add_source_reference') "
            "AND result_json->>'disposition' IN "
            "('alias_already_present','source_reference_already_present')"
        ).fetchone() == (0,)
        assert connection.execute(
            "SELECT count(*) FROM objects.object_source_refs "
            "WHERE reference_namespace='jira.user.id'"
        ).fetchone() == (1,)
        assert connection.execute(
            "SELECT count(*) FROM objects.object_aliases a JOIN objects.identity_alias_support s "
            "USING(tenant_id,object_id,normalized_alias) WHERE a.alias='Maya Newname'"
        ).fetchone() == (1,)
        assert connection.execute(
            "SELECT count(*) FROM objects.object_source_refs WHERE reference_value='untrusted'"
        ).fetchone() == (0,)
        assert connection.execute(
            "SELECT count(*) FROM objects.object_aliases WHERE alias='FAKE-99'"
        ).fetchone() == (0,)
        assert connection.execute("SELECT count(*) FROM objects.objects").fetchone() == (3,)
        assert connection.execute("SELECT count(*) FROM evidence.items").fetchone() == (2,)


def test_native_source_scope_never_strips_export_date_suffixes(
    connection_factory, instant, tmp_path
):
    base = _observation("jira_comment.json")
    importer = JiraTrialSourceImporterV3(connection_factory, clock=FrozenClock(instant))
    for day in ("2026-10-24", "2026-10-25"):
        observation = _replace(base, source_instance_id=f"jira:workspace:{day}")
        importer.run(jira_spool(tmp_path / day, (observation,)), tmp_path / f"{day}.json")
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT source_instance_id,count(*) FROM objects.object_source_refs "
            "WHERE reference_namespace='jira.user.id' GROUP BY source_instance_id "
            "ORDER BY source_instance_id"
        ).fetchall() == [("jira:workspace:2026-10-24", 1), ("jira:workspace:2026-10-25", 1)]
        assert connection.execute(
            "SELECT count(DISTINCT object_id) FROM objects.object_source_refs "
            "WHERE reference_namespace='jira.user.id'"
        ).fetchone() == (2,)


def test_channel_project_and_system_with_same_label_remain_distinct(
    connection_factory, instant, tmp_path
):
    observation = _slack_observation(1)
    name = observation.container_claim.display_name
    receipt = TrialSourceImporterV1(connection_factory, clock=FrozenClock(instant)).run(
        (_spool(tmp_path / "same-label", (observation,)),),
        tmp_path / "same-label.json",
        grounding_catalog=TrialGroundingCatalogV1(
            entities=(
                TrialEntitySeedV1(kind=ObjectKind.PROJECT, canonical_name=name),
                TrialEntitySeedV1(kind=ObjectKind.SYSTEM, canonical_name=name),
            )
        ),
    )
    assert receipt.object_count == 4
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT object_kind FROM objects.objects WHERE canonical_name=%s ORDER BY object_kind",
            (name,),
        ).fetchall() == [("other",), ("project",), ("system",)]


def test_frozen_jira_append_and_native_registration_replay_without_payload_changes(
    connection_factory, instant, tmp_path
):
    observation = _observation("jira_comment.json")
    authority = observation.authority_assertion
    candidate = adapt_trial_jira_evidence_v2(
        observation, AccessLabel(tenant_id=authority.tenant_id)
    )
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    ledger.register_source(trial_source_descriptor_v2(observation))
    registry = ObjectRegistry(connection_factory, ledger, clock=FrozenClock(instant))
    native_facts = (
        ("jira.project.id", observation.payload.project_id, ObjectKind.PROJECT, "Jira Project"),
        ("jira.issue.id", observation.payload.issue_id, ObjectKind.OTHER, "Jira Issue"),
        ("jira.user.id", observation.payload.author.account_id, ObjectKind.PERSON, "Jira user"),
    )
    old_ids = {}
    old_commands = []
    for namespace, value, kind, prefix in native_facts:
        command = _command(
            "jira-register-object-v3",
            [str(authority.tenant_id), str(authority.source_instance_id), namespace, value],
        )
        old_commands.append(command)
        old_ids[(namespace, value)] = registry.register(
            RegisterObjectRequest(
                tenant_id=authority.tenant_id,
                kind=kind,
                canonical_name=f"{prefix} {value}",
                source_reference=SourceReferenceInput(
                    source_instance_id=authority.source_instance_id,
                    namespace=namespace,
                    value=value,
                ),
            ),
            command,
        ).object.object_id
    command = derive_evidence_append_command_v1(
        TrustedSourceAuthorityV1(
            active=True,
            tenant_id=authority.tenant_id,
            source_instance_id=authority.source_instance_id,
            connector_installation_id=authority.connector_installation_id,
            installation_generation=authority.installation_generation,
            source_type="jira",
        ),
        candidate,
    )
    original = ledger.append(candidate, str(command.command_id)).evidence
    with connection_factory() as connection:
        receipts = connection.execute(
            "SELECT command_id,request_digest,result_json FROM objects.object_command_receipts "
            "WHERE command_id=ANY(%s) ORDER BY command_id",
            (old_commands,),
        ).fetchall()
    importer = JiraTrialSourceImporterV3(connection_factory, clock=FrozenClock(instant))
    spool = jira_spool(tmp_path / "frozen", (observation,))
    first = importer.run(spool, tmp_path / "first.json")
    replay = importer.run(spool, tmp_path / "replay.json")
    assert first == replay
    assert first.object_count == 3
    with connection_factory() as connection:
        assert (
            connection.execute(
                "SELECT command_id,request_digest,result_json FROM objects.object_command_receipts "
                "WHERE command_id=ANY(%s) ORDER BY command_id",
                (old_commands,),
            ).fetchall()
            == receipts
        )
        current = dict(
            ((namespace, value), object_id)
            for namespace, value, object_id in connection.execute(
                "SELECT reference_namespace,reference_value,object_id "
                "FROM objects.object_source_refs WHERE reference_namespace=ANY(%s)",
                ([fact[0] for fact in native_facts],),
            ).fetchall()
        )
        assert current == old_ids
        assert connection.execute(
            "SELECT stable_payload_digest FROM evidence.items WHERE evidence_id=%s",
            (str(original.evidence_id),),
        ).fetchone() == (original.stable_payload_digest,)
        assert connection.execute("SELECT count(*) FROM evidence.items").fetchone() == (1,)


def test_same_titled_recordings_keep_distinct_native_objects(connection_factory, instant, tmp_path):
    base = notion_observation()
    values = []
    for native_id in ("recording-1", "recording-2"):
        values.append(
            NormalizedObservationV1(
                source_type="fireflies",
                authority_assertion=base.authority_assertion.model_copy(
                    update={
                        "source_instance_id": "fireflies:workspace",
                        "connector_installation_id": "ff-install",
                    }
                ),
                provider_item_id=native_id,
                provider_revision_id=base.provider_revision_id,
                immutable_event_id=f"fireflies:{native_id}:{base.provider_revision_id}",
                payload=FirefliesTranscriptObservationPayloadV1(
                    transcript_id=native_id,
                    title="Weekly product sync",
                    host_email=None,
                    participants=(),
                    blocks=base.payload.blocks,
                    duration_minutes=10,
                    truncated=False,
                ),
                source_created_at=base.source_created_at,
                source_updated_at=base.source_updated_at,
                author_locator=None,
                source_locator=f"https://fireflies.invalid/{native_id}",
                container_claim=SourceContainerClaimV1(
                    reference_namespace="fireflies.transcript.id",
                    reference_value=native_id,
                    display_name="Weekly product sync",
                    object_kind="document",
                ),
                attributes=(),
                raw_objects=base.raw_objects,
                normalizer_version="fixture-fireflies-v1",
            )
        )
    receipt = TrialSourceImporterV1(connection_factory, clock=FrozenClock(instant)).run(
        (_spool(tmp_path / "recordings", tuple(values)),), tmp_path / "recordings.json"
    )
    assert receipt.object_count == 2
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT count(DISTINCT object_id) FROM objects.object_source_refs "
            "WHERE reference_namespace='fireflies.transcript.id'"
        ).fetchone() == (2,)
        assert connection.execute(
            "SELECT count(*) FROM objects.objects WHERE canonical_name='Weekly product sync'"
        ).fetchone() == (2,)


def test_sealed_notion_exports_reuse_native_page_without_changing_snapshot_adapter(
    connection_factory, instant, tmp_path
):
    first = notion_observation()
    updated = first.source_updated_at + timedelta(minutes=1)
    revision = updated.isoformat(timespec="microseconds")
    revised = NormalizedObservationV1.model_validate(
        {
            **first.model_dump(mode="python"),
            "provider_revision_id": revision,
            "immutable_event_id": f"notion:page-root:{revision}",
            "source_updated_at": updated,
            "payload": first.payload.model_copy(update={"title": "Revised launch plan"}),
            "container_claim": first.container_claim.model_copy(
                update={"display_name": "Revised launch plan"}
            ),
        },
        strict=True,
    )
    importer = TrialSourceImporterV1(connection_factory, clock=FrozenClock(instant))
    initial = importer.run(
        (_spool(tmp_path / "notion-first", (first,)),), tmp_path / "notion-first.json"
    )
    second = importer.run(
        (_spool(tmp_path / "notion-second", (first, revised)),), tmp_path / "notion-second.json"
    )
    assert initial.object_count == second.object_count == 2
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT count(*) FROM objects.object_source_refs "
            "WHERE reference_namespace='notion.page.id' AND reference_value='page-root'"
        ).fetchone() == (1,)
        assert connection.execute(
            "SELECT count(*) FROM objects.object_aliases WHERE alias='Revised launch plan'"
        ).fetchone() == (1,)
        # Frozen trial documents remain per-export snapshots; identity uses native page ID.
        assert connection.execute(
            "SELECT document_key,revision_order FROM evidence.document_revisions "
            "ORDER BY revision_key"
        ).fetchall() == [(first.immutable_event_id, 1), (revised.immutable_event_id, 1)]
