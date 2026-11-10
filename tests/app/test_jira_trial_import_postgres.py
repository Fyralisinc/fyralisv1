import json
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path

import psycopg
import pytest
from psycopg import Connection

from fyralis.app.source_trial import TrialImportLimitsV1
from fyralis.app.source_trial_jira import JiraTrialSourceImporterV3
from fyralis.connectors.runtime import (
    JiraTrialObservationSpoolV2,
    TrialCaptureAuthorityV1,
    TrialCaptureManifestV1,
    TrialSpoolConflict,
)
from fyralis.foundation import FrozenClock
from fyralis.ingestion import NormalizedObservationV2, deserialize_normalized_observation_v2

FIXTURES = Path(__file__).parents[1] / "ingestion" / "fixtures" / "jira" / "trial_observation_v2"


def _observation(name: str) -> NormalizedObservationV2:
    return deserialize_normalized_observation_v2((FIXTURES / name).read_bytes().rstrip(b"\n"))


def _authority(value: NormalizedObservationV2, marker: str) -> TrialCaptureManifestV1:
    assertion = value.authority_assertion
    return TrialCaptureManifestV1(
        authority=TrialCaptureAuthorityV1(
            tenant_id=assertion.tenant_id,
            source_instance_id=assertion.source_instance_id,
            connector_installation_id=assertion.connector_installation_id,
            installation_generation=assertion.installation_generation,
            configuration_digest=marker * 64,
        ),
        source_type="jira",
        resource_ids=("10001",),
        receipt_digests=(marker * 64,),
        raw_object_digests=(marker * 64,),
        capture_digest=marker * 64,
    )


def _spool(
    root: Path,
    values: tuple[NormalizedObservationV2, ...],
    *,
    marker: str = "a",
    skips: tuple[str, ...] = (),
) -> JiraTrialObservationSpoolV2:
    spool = JiraTrialObservationSpoolV2(root, _authority(values[0], marker))
    for value in values:
        spool.stage(value)
    spool.seal(skips=skips, truncations=())
    return spool


def _replace(
    value: NormalizedObservationV2,
    *,
    tenant_id: str | None = None,
    issue_key: str | None = None,
    updated_at: datetime | None = None,
    actor_account_id: str | None = None,
    actor_display_name: str | None = None,
    source_instance_id: str | None = None,
) -> NormalizedObservationV2:
    data = value.model_dump(mode="python")
    authority_changes: dict[str, object] = {}
    if tenant_id is not None:
        authority_changes["tenant_id"] = tenant_id
    if source_instance_id is not None:
        authority_changes.update(
            source_instance_id=source_instance_id,
            connector_installation_id=f"installation:{source_instance_id}",
        )
    if authority_changes:
        data["authority_assertion"] = value.authority_assertion.model_copy(update=authority_changes)
    payload = value.payload
    changes: dict[str, object] = {}
    if issue_key is not None:
        changes["issue_key"] = issue_key
        data["subject_claim"] = value.subject_claim.model_copy(
            update={"display_name": f"{issue_key} Café deployment"}
        )
    if updated_at is not None:
        changes["updated_at"] = updated_at
        data["source_updated_at"] = updated_at
        revision = updated_at.astimezone(UTC).isoformat(timespec="microseconds")
        data["provider_revision_id"] = revision
        data["immutable_event_id"] = f"{value.provider_item_id}:{revision}"
    if actor_account_id is not None:
        if payload.kind != "jira_comment":
            raise AssertionError("actor replacement helper expects a comment")
        if payload.author is None:
            raise AssertionError("actor replacement helper expects an authored comment")
        author = payload.author.model_copy(
            update={
                "account_id": actor_account_id,
                "display_name": actor_display_name or payload.author.display_name,
            }
        )
        changes["author"] = author
        data["author_locator"] = f"jira:user:{actor_account_id}"
    data["payload"] = payload.model_copy(update=changes)
    return NormalizedObservationV2.model_validate(data, strict=True)


def _db_counts(url: str, tenant_id: str = "tenant-synthetic") -> tuple[int, int, int, int]:
    with psycopg.connect(url) as connection:
        return tuple(
            int(value)
            for value in connection.execute(
                """
                SELECT
                  (SELECT count(*) FROM evidence.items WHERE tenant_id = %s),
                  (SELECT count(*) FROM objects.objects WHERE tenant_id = %s),
                  (SELECT count(*) FROM objects.current_evidence_bindings WHERE tenant_id = %s),
                  (SELECT count(*) FROM evidence.route_outbox WHERE tenant_id = %s)
                """,
                (tenant_id, tenant_id, tenant_id, tenant_id),
            ).fetchone()
        )


def test_jira_import_replays_with_exact_issue_project_actor_bindings(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    postgres_database_url: str,
    instant: datetime,
    tmp_path: Path,
) -> None:
    spool = _spool(
        tmp_path / "spool",
        (_observation("jira_comment.json"), _observation("jira_issue.json")),
        skips=("restricted_comment:30002", "deferred_attachment:40001"),
    )
    reversed_spool = _spool(
        tmp_path / "reversed",
        (_observation("jira_issue.json"), _observation("jira_comment.json")),
        skips=("restricted_comment:30002", "deferred_attachment:40001"),
    )
    assert spool.verified_manifest() == reversed_spool.verified_manifest()
    assert spool.read_verified() == reversed_spool.read_verified()
    importer = JiraTrialSourceImporterV3(connection_factory, clock=FrozenClock(instant))
    limits = TrialImportLimitsV1(
        max_observations=10,
        max_evidence=10,
        cohort_size=2,
        assimilation_batch_size=10,
    )

    first = importer.run(spool, tmp_path / "first.json", limits=limits)
    replay = importer.run(spool, tmp_path / "replay.json", limits=limits)

    assert first == replay
    assert (tmp_path / "first.json").read_bytes() == (tmp_path / "replay.json").read_bytes()
    assert first.schema_version == "trial-canonical-import-v3"
    assert first.observation_count == first.evidence_count == first.pending_routes == 2
    assert first.issue_observation_count == first.comment_observation_count == 1
    assert first.object_count == 5
    assert first.binding_count == 7
    assert first.container_binding_count == first.issue_binding_count == 2
    assert first.actor_binding_count == 3
    assert first.restricted_comment_count == first.deferred_content_count == 1
    assert _db_counts(postgres_database_url) == (2, 5, 7, 2)
    with psycopg.connect(postgres_database_url) as connection:
        references = connection.execute(
            "SELECT reference_namespace, reference_value FROM objects.object_source_refs "
            "WHERE tenant_id = %s ORDER BY reference_namespace, reference_value",
            ("tenant-synthetic",),
        ).fetchall()
    assert references == [
        ("author", "jira:user:account-assignee"),
        ("author", "jira:user:account-commenter"),
        ("author", "jira:user:account-reporter"),
        ("jira.issue.id", "20001"),
        ("jira.issue.key", "SAFE-1"),
        ("jira.project.id", "10001"),
        ("jira.user.id", "account-assignee"),
        ("jira.user.id", "account-commenter"),
        ("jira.user.id", "account-reporter"),
    ]
    with connection_factory() as connection:
        assert (
            connection.execute(
                "SELECT count(*) FROM objects.object_source_refs n "
                "JOIN objects.object_source_refs a USING (tenant_id,source_instance_id,object_id) "
                "WHERE n.reference_namespace='jira.user.id' AND a.reference_namespace='author' "
                "AND a.reference_value='jira:user:' || n.reference_value"
            ).fetchone()[0]
            == 3
        )
        names = dict(
            connection.execute(
                "SELECT r.reference_value,o.canonical_name FROM objects.object_source_refs r "
                "JOIN objects.objects o USING(tenant_id,object_id) "
                "WHERE r.reference_namespace IN ('jira.project.id','jira.issue.id','jira.user.id')"
            ).fetchall()
        )
        assert names["10001"] == "Safety Platform"
        assert names["20001"] == "SAFE-1 Café deployment"
        assert names["account-reporter"] == "Maya Example"
        assert names["account-assignee"] == "Ravi Example"
        assert connection.execute(
            "SELECT count(*) FROM objects.identity_definition_support"
        ).fetchone() == (5,)
        assert connection.execute(
            "SELECT count(*) FROM objects.identity_reference_support"
        ).fetchone() == (9,)
        assert connection.execute(
            "SELECT count(*) FROM objects.object_aliases a "
            "JOIN objects.identity_alias_support s USING(tenant_id,object_id,normalized_alias) "
            "WHERE a.alias='SAFE-1'"
        ).fetchone() == (1,)
    assert "Café deployment" not in (tmp_path / "first.json").read_text(encoding="utf-8")


def test_jira_import_preserves_anonymous_comment_without_actor_object_or_binding(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    postgres_database_url: str,
    instant: datetime,
    tmp_path: Path,
) -> None:
    issue = _observation("jira_issue.json")
    comment = _observation("jira_comment.json")
    assert comment.payload.kind == "jira_comment"
    anonymous = NormalizedObservationV2.model_validate(
        {
            **comment.model_dump(mode="python"),
            "payload": comment.payload.model_copy(update={"author": None}),
            "author_locator": None,
        },
        strict=True,
    )
    spool = _spool(tmp_path / "spool", (issue, anonymous))

    receipt = JiraTrialSourceImporterV3(connection_factory, clock=FrozenClock(instant)).run(
        spool, tmp_path / "receipt.json"
    )

    assert receipt.evidence_count == 2
    assert receipt.object_count == 4
    assert receipt.binding_count == 6
    assert receipt.actor_binding_count == 2
    with psycopg.connect(postgres_database_url) as connection:
        assert connection.execute(
            "SELECT count(*) FROM objects.object_source_refs "
            "WHERE reference_namespace = 'jira.user.id'"
        ).fetchone() == (2,)


def test_jira_issue_key_rename_keeps_one_issue_object_and_two_revisions(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    postgres_database_url: str,
    instant: datetime,
    tmp_path: Path,
) -> None:
    first = _observation("jira_issue.json")
    renamed = _replace(
        first,
        issue_key="PLAT-41",
        updated_at=first.source_updated_at + timedelta(minutes=1),
    )
    spool = _spool(tmp_path / "spool", (renamed, first))

    receipt = JiraTrialSourceImporterV3(connection_factory, clock=FrozenClock(instant)).run(
        spool, tmp_path / "receipt.json"
    )

    assert receipt.evidence_count == 2
    with psycopg.connect(postgres_database_url) as connection:
        assert connection.execute(
            "SELECT count(*) FROM objects.object_source_refs "
            "WHERE reference_namespace = 'jira.issue.id' AND reference_value = '20001'"
        ).fetchone() == (1,)
        assert connection.execute(
            "SELECT count(*) FROM evidence.items WHERE source_item_key = 'jira:issue:20001'"
        ).fetchone() == (2,)
        assert connection.execute(
            "SELECT a.alias FROM objects.object_aliases a "
            "JOIN objects.object_source_refs r USING(tenant_id,object_id) "
            "JOIN objects.identity_alias_support s USING(tenant_id,object_id,normalized_alias) "
            "WHERE r.reference_namespace='jira.issue.id' AND r.reference_value='20001' "
            "ORDER BY a.alias"
        ).fetchall() == [("PLAT-41",), ("PLAT-41 Café deployment",), ("SAFE-1",)]


def test_jira_actor_identity_is_source_scoped_and_tenant_scoped(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    postgres_database_url: str,
    instant: datetime,
    tmp_path: Path,
) -> None:
    comment = _observation("jira_comment.json")
    assert comment.payload.kind == "jira_comment"
    assert comment.payload.author is not None
    same_name = _replace(
        comment,
        actor_account_id="account-other",
        actor_display_name=comment.payload.author.display_name,
        updated_at=comment.source_updated_at + timedelta(seconds=1),
    )
    same_name_data = same_name.model_dump(mode="python")
    same_name_data["provider_item_id"] = "jira:comment:30002"
    same_name_data["immutable_event_id"] = f"jira:comment:30002:{same_name.provider_revision_id}"
    same_name_data["payload"] = same_name.payload.model_copy(update={"comment_id": "30002"})
    same_name = NormalizedObservationV2.model_validate(same_name_data, strict=True)
    first = _spool(tmp_path / "one", (comment, same_name))
    other_source_comment = _replace(comment, source_instance_id="jira:other")
    other_source = _spool(tmp_path / "source", (other_source_comment,), marker="c")
    other_tenant_comment = _replace(comment, tenant_id="tenant-other")
    other = _spool(tmp_path / "two", (other_tenant_comment,), marker="b")
    importer = JiraTrialSourceImporterV3(connection_factory, clock=FrozenClock(instant))

    importer.run(first, tmp_path / "one.json")
    importer.run(other_source, tmp_path / "source.json")
    importer.run(other, tmp_path / "two.json")

    with psycopg.connect(postgres_database_url) as connection:
        rows = connection.execute(
            "SELECT tenant_id, count(*) FROM objects.object_source_refs "
            "WHERE reference_namespace = 'jira.user.id' GROUP BY tenant_id ORDER BY tenant_id"
        ).fetchall()
    assert rows == [("tenant-other", 1), ("tenant-synthetic", 3)]
    with psycopg.connect(postgres_database_url) as connection:
        source_rows = connection.execute(
            "SELECT source_instance_id, count(*) FROM objects.object_source_refs "
            "WHERE tenant_id = 'tenant-synthetic' "
            "AND reference_namespace = 'jira.user.id' "
            "GROUP BY source_instance_id ORDER BY source_instance_id"
        ).fetchall()
    assert source_rows == [("jira:other", 1), ("jira:synthetic", 2)]


def test_jira_import_resumes_after_interruption_and_concurrent_replay(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    postgres_database_url: str,
    instant: datetime,
    tmp_path: Path,
) -> None:
    spool = _spool(
        tmp_path / "spool",
        (_observation("jira_issue.json"), _observation("jira_comment.json")),
    )
    raised = False

    def interrupt(stage: str) -> None:
        nonlocal raised
        if stage == "evidence_appended" and not raised:
            raised = True
            raise RuntimeError("synthetic interruption")

    with pytest.raises(RuntimeError, match="synthetic interruption"):
        JiraTrialSourceImporterV3(
            connection_factory, clock=FrozenClock(instant), after_stage=interrupt
        ).run(spool, tmp_path / "interrupted.json")
    assert _db_counts(postgres_database_url) == (1, 0, 0, 1)

    importer = JiraTrialSourceImporterV3(connection_factory, clock=FrozenClock(instant))
    with ThreadPoolExecutor(max_workers=2) as pool:
        receipts = tuple(
            pool.map(
                lambda name: importer.run(spool, tmp_path / name),
                ("concurrent-a.json", "concurrent-b.json"),
            )
        )
    assert receipts[0] == receipts[1]
    assert _db_counts(postgres_database_url) == (2, 5, 7, 2)


def test_jira_spool_rejects_cross_tenant_capture_authority(tmp_path: Path) -> None:
    value = _observation("jira_issue.json")
    spool = _spool(tmp_path / "spool", (value,))
    capture = _authority(value, "a").model_copy(
        update={
            "authority": _authority(value, "a").authority.model_copy(
                update={"tenant_id": "forged-tenant"}
            )
        }
    )
    with pytest.raises(TrialSpoolConflict, match=r"authority|capture"):
        spool.assert_capture(capture)
    assert not (tmp_path / "receipt.json").exists()


def test_frozen_v3_receipt_contract_remains_strict() -> None:
    from fyralis.app.source_trial import TrialCanonicalImportReceiptV3

    raw = (FIXTURES / "expected_import_receipt_v3.json").read_bytes()
    receipt = TrialCanonicalImportReceiptV3.model_validate_json(raw, strict=True)
    assert json.loads(raw)["binding_count"] == receipt.binding_count == 7
    with pytest.raises(ValueError):
        TrialCanonicalImportReceiptV3.model_validate(
            {**receipt.model_dump(mode="python"), "binding_count": 8}, strict=True
        )


def test_jira_import_workers_bind_concurrently_without_reordering_appends(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tmp_path: Path,
) -> None:
    from tests.app.test_jira_trial_think_postgres import _comment_copy

    comment = _observation("jira_comment.json")
    spool = _spool(
        tmp_path / "spool",
        (comment, *(_comment_copy(comment, ordinal) for ordinal in range(1, 4))),
    )
    rendezvous = threading.Barrier(4)

    def after_stage(stage: str) -> None:
        if stage == "evidence_binding_started":
            rendezvous.wait(timeout=5)

    receipt = JiraTrialSourceImporterV3(
        connection_factory,
        clock=FrozenClock(instant),
        after_stage=after_stage,
    ).run(
        spool,
        tmp_path / "receipt.json",
        limits=TrialImportLimitsV1(
            max_observations=4,
            max_evidence=4,
            cohort_size=4,
            assimilation_batch_size=2,
            import_workers=4,
        ),
    )

    assert receipt.evidence_count == 4
    with connection_factory() as connection:
        rows = connection.execute(
            """
            SELECT source_item_key, evidence_sequence
            FROM evidence.items
            WHERE tenant_id = %s
            ORDER BY evidence_sequence
            """,
            (str(comment.authority_assertion.tenant_id),),
        ).fetchall()
    assert [str(row[0]) for row in rows] == sorted(str(row[0]) for row in rows)
    assert [int(row[1]) for row in rows] == [1, 2, 3, 4]
