import json
from datetime import timedelta

import pytest

from fyralis.app.github_code_scheduler import GitHubCodeScheduler
from fyralis.code_index import CodeIndexAuthorityV1
from fyralis.connectors.runtime import InMemoryRawObjectStore
from tests.app.test_github_code_acquisition_postgres import responses, setup
from tests.app.test_github_code_snapshot_custody import _store
from tests.connectors.test_github_acquisition_runtime import mock_github
from tests.connectors.test_s3_raw_object_store import FakeS3Client


def scheduler(
    connect,
    instant,
    tmp_path,
    url,
    *,
    objects=None,
    code_objects=None,
    fault=None,
    embedding_model=None,
):
    acquirer = setup(connect, instant, url, objects=objects, fault=fault)
    a = acquirer.configuration.authority
    code = CodeIndexAuthorityV1(
        tenant_id=a.tenant_id,
        source_instance_id=a.source_instance_id,
        connector_installation_id=a.connector_installation_id,
        installation_generation=a.installation_generation,
        active=True,
        allowed_repository_ids=(501,),
    )
    # Keep this synthetic installation to one provider repository.
    from dataclasses import replace

    a = a.model_copy(update={"allowed_repository_ids": (501,)})
    acquirer.configuration = replace(acquirer.configuration, authority=a)
    acquirer.current_authority = lambda: a
    return GitHubCodeScheduler(
        connect,
        acquirer=acquirer,
        authority_reader=lambda _t, _s: code,
        code_objects=code_objects or _store(FakeS3Client()),
        workspace=tmp_path / "cache",
        clock=acquirer.clock,
        embedding_model=embedding_model,
    )


def test_workspace_on_group_shared_volume_is_private_and_existing_unsafe_path_is_rejected(
    connection_factory, instant, tmp_path
):
    import stat

    from fyralis.app.github_code_custody import GitHubCodeSnapshotError

    tmp_path.chmod(0o2770)
    with mock_github(responses()) as (url, _server):
        scheduler(connection_factory, instant, tmp_path, url)
        cache = tmp_path / "cache"
        assert stat.S_IMODE(cache.stat().st_mode) == 0o700
        scheduler(connection_factory, instant, tmp_path, url)
        cache.chmod(0o750)
        with pytest.raises(GitHubCodeSnapshotError, match="caller-owned with mode 0700"):
            scheduler(connection_factory, instant, tmp_path, url)
        assert stat.S_IMODE(cache.stat().st_mode) == 0o750


def test_managed_schedule_restart_custody_index_and_duplicate_free_handoff(
    connection_factory, instant, tmp_path
):
    raw = InMemoryRawObjectStore()
    code = _store(FakeS3Client())
    with mock_github(responses()) as (url, server):
        first = scheduler(
            connection_factory, instant, tmp_path, url, objects=raw, code_objects=code
        )
        first.tick(maximum_requests=2)
        restarted = scheduler(
            connection_factory, instant, tmp_path, url, objects=raw, code_objects=code
        )
        for _ in range(5):
            restarted.tick(maximum_requests=2)
        with connection_factory() as c:
            job = c.execute("SELECT state FROM retrieval.code_index_jobs").fetchall()
            acq = c.execute("SELECT status FROM retrieval.github_code_acquisitions").fetchall()
            assert job == [("COMPLETE",)] and acq == [("enqueued",)]
            assert c.execute("SELECT count(*) FROM evidence.items").fetchone() == (0,)
        assert restarted.service.search_lexical("checkpoint", authority=restarted._code(), limit=5)
        assert len(server.requests) == 5


def test_handoff_crash_after_enqueue_reuses_same_job(connection_factory, instant, tmp_path):
    raw = InMemoryRawObjectStore()
    code = _store(FakeS3Client())
    with mock_github(responses()) as (url, server):
        first = scheduler(
            connection_factory, instant, tmp_path, url, objects=raw, code_objects=code
        )
        acquisition = first.acquirer.schedule(501)
        while first.acquirer.tick(acquisition, maximum_requests=2):
            pass

        def fail(stage):
            if stage == "after_index_enqueue":
                raise RuntimeError("crash before handoff checkpoint")

        first.acquirer.fault = fail
        with pytest.raises(RuntimeError):
            first.handoff(acquisition)
        second = scheduler(
            connection_factory, instant, tmp_path, url, objects=raw, code_objects=code
        )
        second.tick(maximum_requests=2)
        with connection_factory() as c:
            assert c.execute("SELECT count(*) FROM retrieval.code_index_jobs").fetchone() == (1,)
            assert c.execute("SELECT state FROM retrieval.code_index_jobs").fetchone() == (
                "COMPLETE",
            )
        assert len(server.requests) == 5


def test_transient_provider_outage_defers_then_resumes_same_acquisition(
    connection_factory, instant, tmp_path
):
    from dataclasses import replace

    from fyralis.connectors.http import SourceHttpLimitsV1

    raw = InMemoryRawObjectStore()
    with mock_github([(503, {}, b"{}"), *responses()]) as (url, server):
        first = scheduler(connection_factory, instant, tmp_path, url, objects=raw)
        first.acquirer.configuration = replace(
            first.acquirer.configuration, http_limits=SourceHttpLimitsV1(max_attempts=1)
        )
        assert first.tick(maximum_requests=1) == {"deferred": True}
        with connection_factory() as c:
            row = c.execute(
                "SELECT acquisition_id,status,next_eligible_at FROM "
                "retrieval.github_code_acquisitions"
            ).fetchone()
        assert row[1] == "acquiring" and row[2] > instant
        first.acquirer.clock = type(first.clock)(instant + timedelta(seconds=31))
        first.clock = first.acquirer.clock
        for _ in range(8):
            first.tick(maximum_requests=1)
        with connection_factory() as c:
            assert c.execute(
                "SELECT count(*) FROM retrieval.github_code_acquisitions"
            ).fetchone() == (1,)
            assert c.execute("SELECT state FROM retrieval.code_index_jobs").fetchone() == (
                "COMPLETE",
            )
        assert len(server.requests) == 6


@pytest.mark.parametrize("upgrade_vectors", [False, True])
@pytest.mark.parametrize("detached_base", [False, True])
def test_managed_pr_waits_for_real_canonical_authority_then_registers_and_retires(
    connection_factory,
    instant,
    tmp_path,
    upgrade_vectors,
    detached_base,
    canonical_connect=None,
):
    from fyralis.app.github_installation_authority import trusted_github_authority_v1
    from fyralis.app.github_prethink import GitHubPreThinkWorker
    from fyralis.connectors.github import GitHubCapabilityV1
    from fyralis.evidence import EvidenceLedger
    from fyralis.foundation import FrozenClock
    from fyralis.ingestion import IngestionCoordinator, NormalizedDeliveryV1
    from tests.app.test_github_code_acquisition_postgres import pull_responses
    from tests.app.test_github_prethink_postgres import _setup
    from tests.app.test_github_pull_overlay_composition_postgres import _open_outputs
    from tests.connectors.test_github_acquisition_runtime import authority
    from tests.connectors.test_github_normalization_adapter import NOW, descriptor, versions

    outputs = responses()
    branch = json.loads(outputs[1][2])
    branch["commit"]["sha"] = ("d" if detached_base else "b") * 40
    outputs[1] = (200, {}, json.dumps(branch).encode())
    outputs[2] = (
        200,
        {},
        json.dumps([{"number": 94, "state": "open", "head": {"sha": "a" * 40}}]).encode(),
    )
    closing = responses()
    closing[1] = outputs[1]
    base_responses = (
        [
            pull_responses()[0],
            pull_responses()[1],
            (
                200,
                {},
                json.dumps({"sha": "b" * 40, "commit": {"tree": {"sha": "d" * 40}}}).encode(),
            ),
            pull_responses()[-1],
        ]
        if detached_base
        else []
    )
    # Base-only correction below deliberately receives a fresh provider contradiction.
    contradicted = pull_responses()[:2]
    with mock_github([*outputs, *pull_responses(), *base_responses, *contradicted, *closing]) as (
        url,
        _server,
    ):
        worker = scheduler(connection_factory, instant, tmp_path, url)
        for _ in range(14):
            worker.tick(maximum_requests=2)
        with connection_factory() as c:
            assert sorted(
                r[0]
                for r in c.execute("SELECT branch_role FROM retrieval.code_index_jobs").fetchall()
            ) == (
                ["default", "pull_request_base", "pull_request_head_overlay"]
                if detached_base
                else ["default", "pull_request_head_overlay"]
            )
        assert worker.registry.active_overlays(worker._code()) == ()

        source = authority(
            allowed_repository_ids=(501,),
            enabled_capabilities=(
                GitHubCapabilityV1.METADATA,
                GitHubCapabilityV1.CONTENTS,
                GitHubCapabilityV1.PULL_REQUESTS,
                GitHubCapabilityV1.ISSUES,
            ),
        )
        canonical_connect = canonical_connect or connection_factory
        _setup(canonical_connect, tmp_path / "canonical", source=source)
        ledger = EvidenceLedger(canonical_connect, clock=FrozenClock(NOW))
        coordinator = IngestionCoordinator(
            canonical_connect,
            ledger,
            clock=lambda: NOW,
            accepted_normalizer_version=versions().normalizer_version,
        )
        for offset, output in enumerate(_open_outputs(tmp_path / "pr-work"), start=1):
            coordinator.coordinate_github_v1(
                NormalizedDeliveryV1(
                    cluster_id="managed-code-test",
                    stream_name="normalized.github",
                    partition=0,
                    offset=offset,
                    envelope_bytes=output.payload,
                ),
                authority=trusted_github_authority_v1(source),
                active_descriptor=descriptor(),
            )
        prethink = GitHubPreThinkWorker(
            canonical_connect,
            tenant_id=source.tenant_id,
            source_instance_id=source.source_instance_id,
            connector_installation_id=source.connector_installation_id,
            clock=FrozenClock(NOW),
        )
        prethink.process_one()
        worker.tick(maximum_requests=2)
        overlays = worker.registry.active_overlays(worker._code())
        assert len(overlays) == 1 and overlays[0].pull_number == 94
        assert overlays[0].evidence_ids
        if upgrade_vectors:
            from tests.code_index.test_postgres_runtime import _EmbeddingModel

            worker.embedding_model = _EmbeddingModel()
            worker.worker._embedding_model = worker.embedding_model
            for _ in range(3 if detached_base else 2):
                worker.tick(maximum_requests=2)  # Upgrade default and both registered PR sides.
            vector_overlay = worker.registry.active_overlays(worker._code())
            assert len(vector_overlay) == 1
            with connection_factory() as c:
                assert c.execute(
                    "SELECT receipt->>'embedding_complete' FROM retrieval.code_index_generations "
                    "WHERE generation_id=%s",
                    (vector_overlay[0].head_generation_id,),
                ).fetchone() == ("true",)
        # A persisted fresh pull response changing only base invalidates the prior overlay
        # before the replacement graph can register. The native producer is covered above.
        with connection_factory() as c:
            c.execute(
                """UPDATE retrieval.github_code_acquisitions
                SET metadata=jsonb_set(metadata,'{base_sha}',to_jsonb(%s::text))
                WHERE pull_number=94 AND NOT pull_base AND status='enqueued'""",
                ("c" * 40,),
            )
        worker.tick(maximum_requests=2)
        assert worker.registry.active_overlays(worker._code()) == ()
        with connection_factory() as c:
            c.execute(
                """UPDATE retrieval.github_code_acquisitions
                SET metadata=jsonb_set(metadata,'{base_sha}',to_jsonb(%s::text))
                WHERE pull_number=94 AND NOT pull_base AND status='enqueued'""",
                ("b" * 40,),
            )
        worker.tick(maximum_requests=2)
        assert len(worker.registry.active_overlays(worker._code())) == 1
        # A complete provider closure inventory retires code even before canonical poll catches up.
        future = FrozenClock(instant + timedelta(minutes=6))
        worker.clock = future
        worker.acquirer.clock = future
        for _ in range(5):
            worker.tick(maximum_requests=2)
        assert worker.registry.active_overlays(worker._code()) == ()
        with connection_factory() as c:
            assert c.execute("SELECT count(*) FROM retrieval.code_index_jobs").fetchone() == (
                (3 if detached_base else 2) * (2 if upgrade_vectors else 1),
            )
            assert c.execute(
                "SELECT status FROM retrieval.github_code_acquisitions "
                "WHERE pull_number=94 AND NOT pull_base"
            ).fetchone() == ("superseded",)


@pytest.mark.parametrize("failure,recovers", [("transport", True), ("credential", False)])
def test_index_transport_retries_but_credential_failure_remains_fenced(
    connection_factory, instant, tmp_path, failure, recovers
):
    from fyralis.connectors.runtime import RawObjectPermissionDenied, RawObjectStoreUnavailable

    raw = InMemoryRawObjectStore()
    code = _store(FakeS3Client())
    with mock_github(responses()) as (url, server):
        first = scheduler(
            connection_factory, instant, tmp_path, url, objects=raw, code_objects=code
        )
        actual = first.worker._snapshot_resolver

        class FailingResolver:
            def resolve(self, _snapshot):
                raise (
                    RawObjectStoreUnavailable("synthetic outage")
                    if recovers
                    else RawObjectPermissionDenied("synthetic revoked credential")
                )

        first.worker._snapshot_resolver = FailingResolver()
        for _ in range(4):
            first.tick(maximum_requests=2)
        with connection_factory() as c:
            assert c.execute("SELECT state FROM retrieval.code_index_jobs").fetchone() == (
                "FAILED",
            )
        first.worker._snapshot_resolver = actual
        restarted = scheduler(
            connection_factory,
            instant + timedelta(seconds=61),
            tmp_path,
            url,
            objects=raw,
            code_objects=code,
        )
        restarted.tick(maximum_requests=2)
        with connection_factory() as c:
            assert c.execute("SELECT state FROM retrieval.code_index_jobs").fetchone() == (
                ("COMPLETE" if recovers else "FAILED"),
            )
            assert c.execute("SELECT count(*) FROM evidence.items").fetchone() == (0,)
        assert len(server.requests) == 5


def test_explicit_failed_capture_correction_preserves_bad_receipt_and_completes(
    connection_factory, instant, tmp_path
):
    import base64

    bad = responses()
    payload = json.loads(bad[-1][2])
    payload["content"] = base64.b64encode(b"x" * payload["size"]).decode()
    bad[-1] = (200, {}, json.dumps(payload).encode())
    with mock_github([*bad, *responses()]) as (url, _server):
        worker = scheduler(connection_factory, instant, tmp_path, url)
        from fyralis.connectors.github.errors import GitHubAcquisitionConflict

        with pytest.raises(GitHubAcquisitionConflict, match="Git SHA"):
            for _ in range(5):
                worker.tick(maximum_requests=2)
        with connection_factory() as c:
            old = c.execute(
                "SELECT acquisition_id,status FROM retrieval.github_code_acquisitions"
            ).fetchone()
        assert old[1] == "failed"
        new = worker.acquirer.retry_failed(old[0], requested_by="qualification-operator")
        assert new != old[0]
        for _ in range(5):
            worker.tick(maximum_requests=2)
        with connection_factory() as c:
            assert c.execute("SELECT state FROM retrieval.code_index_jobs").fetchone() == (
                "COMPLETE",
            )
            assert c.execute(
                "SELECT status,metadata->'retry'->>'requested_by' FROM "
                "retrieval.github_code_acquisitions WHERE acquisition_id=%s",
                (old[0],),
            ).fetchone() == ("superseded", "qualification-operator")


def test_managed_code_pipeline_uses_nonowner_role_and_tenant_rls(instant, tmp_path):
    import psycopg

    from fyralis.app.database_access import bind_tenant_session
    from tests.deployment.test_database_access_postgres import _disposable_database

    with _disposable_database() as (url, roles, passwords):

        def connect():
            c = psycopg.connect(url, user=roles["code-index"], password=passwords["code-index"])
            bind_tenant_session(c, "tenant-synthetic")
            return c

        test_managed_schedule_restart_custody_index_and_duplicate_free_handoff(
            connect, instant, tmp_path
        )
        with connect() as c:
            assert c.execute("SELECT current_user").fetchone() == (roles["code-index"],)
            assert c.execute(
                "SELECT count(*) FROM retrieval.github_code_acquisitions"
            ).fetchone() == (1,)
        with psycopg.connect(url, user=roles["code-index"], password=passwords["code-index"]) as c:
            assert c.execute(
                "SELECT count(*) FROM retrieval.github_code_acquisitions"
            ).fetchone() == (0,)
        with connect() as c, pytest.raises(psycopg.errors.InsufficientPrivilege):
            c.execute("UPDATE evidence.route_outbox SET status='published'")


def test_graceful_index_shutdown_requeues_and_restart_completes(
    connection_factory, instant, tmp_path, monkeypatch
):
    raw = InMemoryRawObjectStore()
    code = _store(FakeS3Client())
    stopped = [False]
    with mock_github(responses()) as (url, server):
        first = scheduler(
            connection_factory, instant, tmp_path, url, objects=raw, code_objects=code
        )
        first.acquirer.shutdown_requested = lambda: stopped[0]
        first.worker._shutdown_requested = first.acquirer.shutdown_requested
        actual = first.service.build

        def stop_build(*args, **kwargs):
            stopped[0] = True
            return actual(*args, **kwargs)

        monkeypatch.setattr(first.service, "build", stop_build)
        for _ in range(4):
            result = first.tick(maximum_requests=2)
            if stopped[0]:
                break
        assert result["index_state"] == "QUEUED"
        with connection_factory() as c:
            assert c.execute(
                "SELECT state,last_failure_code FROM retrieval.code_index_jobs"
            ).fetchone() == ("QUEUED", "worker_shutdown")
        resumed = scheduler(
            connection_factory, instant, tmp_path, url, objects=raw, code_objects=code
        )
        resumed.tick(maximum_requests=2)
        with connection_factory() as c:
            assert c.execute("SELECT state FROM retrieval.code_index_jobs").fetchone() == (
                "COMPLETE",
            )
            assert c.execute(
                "SELECT state,failure_code FROM retrieval.code_index_attempts ORDER BY "
                "attempt_number"
            ).fetchall() == [("FAILED", "worker_shutdown"), ("COMPLETE", None)]
        assert len(server.requests) == 5


def test_original_oversized_capture_can_explicitly_retry_into_index_with_coverage(
    connection_factory, instant, tmp_path
):
    values = responses()
    tree = json.loads(values[3][2])
    tree["tree"].append(
        {"path": "oversize.py", "type": "blob", "mode": "100644", "sha": "e" * 40, "size": 3453577}
    )
    values[3] = (200, {}, json.dumps(tree).encode())
    raw = InMemoryRawObjectStore()
    with mock_github(values[:4] + values) as (url, server):
        managed = scheduler(connection_factory, instant, tmp_path, url, objects=raw)
        failed = managed.acquirer.schedule(501)
        with connection_factory() as c:
            c.execute(
                "UPDATE retrieval.github_code_acquisitions SET "
                "metadata=metadata - 'coverage_policy_digest' WHERE acquisition_id=%s",
                (failed,),
            )
        from fyralis.connectors.github.errors import GitHubAcquisitionError

        with pytest.raises(GitHubAcquisitionError, match="legacy code capture"):
            for _ in range(4):
                managed.tick(maximum_requests=2)
        with connection_factory() as c:
            assert c.execute(
                "SELECT status FROM retrieval.github_code_acquisitions WHERE acquisition_id=%s",
                (failed,),
            ).fetchone() == ("failed",)
        retry = managed.acquirer.retry_failed(failed, requested_by="reviewed-coverage-policy")
        for _ in range(5):
            managed = scheduler(
                connection_factory,
                instant,
                tmp_path,
                url,
                objects=raw,
                code_objects=managed.custody._store,
            )
            managed.tick(maximum_requests=2)
        with connection_factory() as c:
            state, metadata, job_id = c.execute(
                "SELECT status,metadata,index_job_id FROM "
                "retrieval.github_code_acquisitions WHERE acquisition_id=%s",
                (retry,),
            ).fetchone()
            assert state == "enqueued" and metadata["coverage"]["excluded_files"] == 1
            assert metadata["coverage"]["content_complete_for_repository"] is False
            assert c.execute(
                "SELECT state FROM retrieval.code_index_jobs WHERE job_id=%s", (job_id,)
            ).fetchone() == ("COMPLETE",)
            assert c.execute("SELECT count(*) FROM retrieval.code_generation_files").fetchone() == (
                1,
            )
            assert c.execute(
                "SELECT status,failure_code FROM retrieval.github_code_acquisitions "
                "WHERE acquisition_id=%s",
                (failed,),
            ).fetchone() == ("superseded", "GitHubAcquisitionError")
        assert len(server.requests) == 9
        assert not any("/git/blobs/" + "e" * 40 in r["path"] for r in server.requests)
        manifest = json.loads(raw.read(metadata["coverage_manifest_key"]))
        assert len(manifest["files"]) == 2


def test_unchanged_head_refresh_reuses_visible_index_but_refreshes_open_inventory(
    connection_factory, instant, tmp_path
):
    raw = InMemoryRawObjectStore()
    code = _store(FakeS3Client())
    with mock_github([*responses(), *responses()[:3]]) as (url, server):
        first = scheduler(
            connection_factory, instant, tmp_path, url, objects=raw, code_objects=code
        )
        for _ in range(5):
            first.tick(maximum_requests=2)
        with connection_factory() as c:
            old_head = c.execute(
                "SELECT current_generation_id FROM retrieval.code_repository_heads"
            ).fetchone()
        later = scheduler(
            connection_factory,
            instant + timedelta(minutes=6),
            tmp_path,
            url,
            objects=raw,
            code_objects=code,
        )
        later.tick(maximum_requests=2)
        restarted = scheduler(
            connection_factory,
            instant + timedelta(minutes=6),
            tmp_path,
            url,
            objects=raw,
            code_objects=code,
        )
        restarted.tick(maximum_requests=2)
        with connection_factory() as c:
            assert c.execute("SELECT count(*) FROM retrieval.code_index_jobs").fetchone() == (1,)
            assert (
                c.execute(
                    "SELECT current_generation_id FROM retrieval.code_repository_heads"
                ).fetchone()
                == old_head
            )
            latest = c.execute(
                "SELECT status,metadata FROM retrieval.github_code_acquisitions "
                "ORDER BY created_at DESC LIMIT 1"
            ).fetchone()
            assert latest[0] == "enqueued" and latest[1]["complete_open_inventory"]
            assert latest[1]["reuse_index_job_id"]
        assert len(server.requests) == 8


def test_managed_embedding_upgrade_reuses_exact_snapshot_without_provider_reads(
    connection_factory, instant, tmp_path
):
    from tests.code_index.test_postgres_runtime import _EmbeddingModel

    raw = InMemoryRawObjectStore()
    code = _store(FakeS3Client())
    with mock_github(responses()) as (url, server):
        first = scheduler(
            connection_factory, instant, tmp_path, url, objects=raw, code_objects=code
        )
        for _ in range(5):
            first.tick(maximum_requests=2)
        model = (
            _EmbeddingModel()
        )  # Contract proof; the actual pinned runtime has separate live proof.
        upgrade = scheduler(
            connection_factory,
            instant,
            tmp_path,
            url,
            objects=raw,
            code_objects=code,
            embedding_model=model,
        )
        upgrade.tick(maximum_requests=2)
        with connection_factory() as c:
            assert c.execute(
                "SELECT count(*) FROM retrieval.code_index_jobs WHERE state='COMPLETE'"
            ).fetchone() == (2,)
            identity = c.execute(
                "SELECT g.identity FROM retrieval.code_repository_heads h "
                "JOIN retrieval.code_index_generations g ON g.tenant_id=h.tenant_id "
                "AND g.generation_id=h.current_generation_id"
            ).fetchone()[0]
            assert identity["embedding_model_digest"] == model.model_digest
        assert model.inputs and len(server.requests) == 5
        calls = len(model.inputs)
        upgrade.tick(maximum_requests=2)
        assert len(model.inputs) == calls and len(server.requests) == 5


def test_branch_revert_restores_completed_graph_without_duplicate_jobs(
    connection_factory, instant, tmp_path
):
    raw = InMemoryRawObjectStore()
    code = _store(FakeS3Client())
    middle = list(responses())
    branch = json.loads(middle[1][2])
    branch["commit"]["sha"] = "b" * 40
    middle[1] = (200, {}, json.dumps(branch).encode())
    with mock_github([*responses(), *middle, *responses()]) as (url, server):
        heads = []
        for minutes in [0, 6, 12]:
            runner = scheduler(
                connection_factory,
                instant + timedelta(minutes=minutes),
                tmp_path,
                url,
                objects=raw,
                code_objects=code,
            )
            for _ in range(5):
                runner.tick(maximum_requests=2)
            with connection_factory() as c:
                heads.append(
                    c.execute(
                        "SELECT current_generation_id FROM retrieval.code_repository_heads"
                    ).fetchone()[0]
                )
        assert heads[0] == heads[2] and heads[0] != heads[1]
        with connection_factory() as c:
            assert c.execute("SELECT count(*) FROM retrieval.code_index_jobs").fetchone() == (2,)
        assert len(server.requests) == 15


def test_shared_pr_head_and_changed_base_receive_distinct_graph_identities(
    connection_factory, instant, tmp_path
):
    from fyralis.foundation import FrozenClock
    from tests.app.test_github_code_acquisition_postgres import pull_responses

    with mock_github(
        [*pull_responses(94), *pull_responses(95), *pull_responses(94, base_sha="c" * 40)]
    ) as (url, server):
        worker = scheduler(connection_factory, instant, tmp_path, url)
        generations = []
        for index, number in enumerate([94, 95, 94]):
            worker.clock = FrozenClock(instant + timedelta(minutes=6 * index))
            worker.acquirer.clock = worker.clock
            acquisition = worker.acquirer.schedule(
                501, pull_number=number, expected_head_sha="a" * 40
            )
            while worker.acquirer.tick(acquisition, maximum_requests=2):
                pass
            job = worker.handoff(acquisition)
            generations.append(job.generation_id)
            completed = worker.worker.run_one(
                worker._code().tenant_id,
                worker_id="pr-context",
                lease_until=instant + timedelta(minutes=5),
            )
            assert completed.state == "COMPLETE"
        assert len(set(generations)) == 3
        assert len(server.requests) == 21


def test_fresh_configured_embeddings_publish_lexical_before_vector_upgrade(
    connection_factory, instant, tmp_path
):
    from tests.code_index.test_postgres_runtime import _EmbeddingModel

    model = _EmbeddingModel()
    with mock_github(responses()) as (url, server):
        runner = scheduler(connection_factory, instant, tmp_path, url, embedding_model=model)
        for _ in range(8):
            runner.tick(maximum_requests=2)
            with connection_factory() as c:
                head = c.execute(
                    "SELECT g.identity FROM retrieval.code_repository_heads h "
                    "JOIN retrieval.code_index_generations g "
                    "ON g.generation_id=h.current_generation_id"
                ).fetchone()
            if head:
                break
        assert head and head[0].get("embedding_model_digest") is None
        assert not model.inputs
        assert len(server.requests) == 5
        runner.tick(maximum_requests=2)
        with connection_factory() as c:
            assert c.execute(
                "SELECT g.receipt->>'embedding_complete' FROM retrieval.code_repository_heads h "
                "JOIN retrieval.code_index_generations g "
                "ON g.generation_id=h.current_generation_id"
            ).fetchone() == ("true",)
        assert model.inputs and len(server.requests) == 5


def test_embedding_opportunity_reuses_configured_budget_without_recursive_indexing(
    connection_factory, instant, tmp_path, monkeypatch
):
    from unittest.mock import Mock

    from fyralis.code_index import CodeIndexGenerationIdentityV1
    from tests.code_index.test_postgres_runtime import _EmbeddingModel

    with mock_github([*responses(), *responses()[:3]]) as (url, server):
        runner = scheduler(connection_factory, instant, tmp_path, url)
        for _ in range(5):
            runner.tick(maximum_requests=2)
        with connection_factory() as c:
            identity = CodeIndexGenerationIdentityV1.model_validate_json(
                json.dumps(
                    c.execute(
                        "SELECT identity FROM retrieval.code_index_generations "
                        "WHERE status='current'"
                    ).fetchone()[0]
                )
            )
        runner.embedding_model = _EmbeddingModel()
        runner.worker._embedding_model = runner.embedding_model
        runner._upgrade_completed_snapshot(runner._code())
        runner.clock._instant = instant + timedelta(minutes=6)
        runner.acquirer.clock._instant = runner.clock.now()
        claimed = runner.worker.claim_one(
            identity.tenant_id,
            worker_id="busy-model",
            lease_until=runner.clock.now() + timedelta(minutes=5),
        )
        assert claimed is not None and claimed.state == "RUNNING"
        recursive = Mock(side_effect=AssertionError("must not recursively execute an index"))
        monkeypatch.setattr(runner.worker, "run_one", recursive)
        heartbeat = Mock(return_value=True)
        original_authority = runner.acquirer.current_authority
        assert runner._between_embedding_batches(identity, heartbeat) is False
        assert heartbeat.call_count > 2
        assert runner.acquirer.current_authority is original_authority
        assert len(server.requests) == 7
        assert runner._between_embedding_batches(identity) is False
        assert len(server.requests) == 7
        runner.clock._instant += timedelta(seconds=5)
        runner.acquirer.clock._instant = runner.clock.now()
        assert runner._between_embedding_batches(identity) is False
        assert len(server.requests) == 8
        for _ in range(2):
            runner.clock._instant += timedelta(seconds=5)
            runner.acquirer.clock._instant = runner.clock.now()
            assert runner._between_embedding_batches(identity, heartbeat) is False
        assert len(server.requests) == 8  # Exactly fresh repository/branch/open-PR metadata.
        with connection_factory() as c:
            latest = c.execute(
                "SELECT acquisition_id,status,metadata FROM retrieval.github_code_acquisitions "
                "ORDER BY created_at DESC LIMIT 1"
            ).fetchone()
            assert latest[1] == "enqueued" and latest[2]["reuse_index_job_id"]
            assert c.execute(
                "SELECT count(*) FROM retrieval.github_code_requests WHERE acquisition_id=%s "
                "AND kind IN ('tree','blob')",
                (latest[0],),
            ).fetchone() == (0,)
        recursive.assert_not_called()
        assert not runner.embedding_model.inputs

        runner.clock._instant += timedelta(seconds=5)
        from fyralis.code_index import CodeIndexBuildInterrupted

        with pytest.raises(CodeIndexBuildInterrupted):
            runner._between_embedding_batches(identity, lambda: False)
        assert runner.acquirer.current_authority is original_authority
        assert len(server.requests) == 8


def test_embedding_opportunity_yields_captured_snapshot_before_memory_heavy_handoff(
    connection_factory, instant, tmp_path
):
    from unittest.mock import patch

    from fyralis.code_index import CodeIndexGenerationIdentityV1
    from tests.app.test_github_code_acquisition_postgres import pull_responses
    from tests.code_index.test_postgres_runtime import _EmbeddingModel

    initial = responses()
    initial[2] = (
        200,
        {},
        json.dumps([{"number": 94, "state": "open", "head": {"sha": "a" * 40}}]).encode(),
    )
    with mock_github([*initial, *pull_responses()]) as (url, server):
        runner = scheduler(connection_factory, instant, tmp_path, url)
        for _ in range(5):
            runner.tick(maximum_requests=2)
        with connection_factory() as c:
            identity = CodeIndexGenerationIdentityV1.model_validate_json(
                json.dumps(
                    c.execute("SELECT identity FROM retrieval.code_index_generations").fetchone()[0]
                )
            )
        acquisition = runner.acquirer.schedule(501, pull_number=94, expected_head_sha="a" * 40)
        while runner.acquirer.tick(acquisition, maximum_requests=2):
            pass
        runner.embedding_model = _EmbeddingModel()
        runner.worker._embedding_model = runner.embedding_model
        runner.clock._instant += timedelta(seconds=5)
        with (
            patch.object(runner, "handoff", side_effect=AssertionError("graph still resident")),
            patch.object(
                runner,
                "_upgrade_completed_snapshot",
                side_effect=AssertionError("graph still resident"),
            ),
            patch.object(runner.worker, "run_one", side_effect=AssertionError("recursive build")),
        ):
            assert runner._between_embedding_batches(identity) is True
        with connection_factory() as c:
            assert c.execute(
                "SELECT status,index_job_id FROM retrieval.github_code_acquisitions "
                "WHERE acquisition_id=%s",
                (acquisition,),
            ).fetchone() == ("captured", None)
        # After the caller has yielded/released its graph, the ordinary native tick
        # seals the same custody and gives the lexical job priority over vectors.
        runner.tick(maximum_requests=2)
        with connection_factory() as c:
            assert c.execute(
                "SELECT j.state,j.generation_identity->>'embedding_model_digest' "
                "FROM retrieval.github_code_acquisitions a JOIN retrieval.code_index_jobs j "
                "ON j.job_id=a.index_job_id WHERE a.acquisition_id=%s",
                (acquisition,),
            ).fetchone() == ("COMPLETE", None)
        assert not runner.embedding_model.inputs
        assert len(server.requests) == 12


def test_unchanged_pr_refresh_during_vector_build_reuses_exact_lexical_snapshot(
    connection_factory, instant, tmp_path, monkeypatch
):
    from unittest.mock import Mock

    from fyralis.app.github_pull_overlay import GitHubPullCodeOverlayV1
    from fyralis.foundation import EvidenceId
    from tests.app.test_github_code_acquisition_postgres import pull_responses
    from tests.code_index.test_postgres_runtime import _EmbeddingModel

    initial = responses()
    branch = json.loads(initial[1][2])
    branch["commit"]["sha"] = "b" * 40
    initial[1] = (200, {}, json.dumps(branch).encode())
    initial[2] = (
        200,
        {},
        json.dumps([{"number": 94, "state": "open", "head": {"sha": "a" * 40}}]).encode(),
    )
    with mock_github([*initial, *pull_responses(), *initial[:3], *pull_responses()[:2]]) as (
        url,
        server,
    ):
        runner = scheduler(connection_factory, instant, tmp_path, url)
        for _ in range(12):
            runner.clock._instant += timedelta(seconds=1)
            runner.tick(maximum_requests=2)
        with connection_factory() as c:
            head = c.execute(
                "SELECT j.job_id,j.generation_id,a.metadata "
                "FROM retrieval.github_code_acquisitions a JOIN retrieval.code_index_jobs j "
                "ON j.job_id=a.index_job_id WHERE a.pull_number=94 AND NOT a.pull_base"
            ).fetchone()
        base = runner._base_generation(runner._code(), 501, "b" * 40)
        runner.registry.register(
            GitHubPullCodeOverlayV1(
                tenant_id=runner._code().tenant_id,
                source_instance_id=runner._code().source_instance_id,
                connector_installation_id=runner._code().connector_installation_id,
                installation_generation=runner._code().installation_generation,
                provider_repository_id=501,
                pull_number=94,
                provider_pull_request_id=94001,
                evidence_ids=(EvidenceId("ev-component-authority"),),
                base_commit_sha="b" * 40,
                base_generation_id=base[0],
                head_commit_sha="a" * 40,
                head_generation_id=head[1],
                relationship_digest="6" * 64,
                capture_digest=head[2]["capture_digest"],
                changed_paths=("worker.py",),
            ),
            authority=runner._code(),
        )
        runner.embedding_model = _EmbeddingModel()
        runner.worker._embedding_model = runner.embedding_model
        runner._upgrade_completed_snapshot(runner._code())
        claimed = runner.worker.claim_one(
            runner._code().tenant_id,
            worker_id="component-model",
            lease_until=instant + timedelta(minutes=20),
        )
        assert claimed is not None and claimed.state == "RUNNING"
        monkeypatch.setattr(
            runner.worker, "run_one", Mock(side_effect=AssertionError("recursive index"))
        )
        runner.clock._instant = instant + timedelta(minutes=6)
        for _ in range(8):
            runner.tick(maximum_requests=2, run_index=False)
        with connection_factory() as c:
            latest = c.execute(
                "SELECT acquisition_id,status,index_job_id,metadata "
                "FROM retrieval.github_code_acquisitions WHERE pull_number=94 AND NOT pull_base "
                "ORDER BY created_at DESC LIMIT 1"
            ).fetchone()
            assert latest[1:3] == ("enqueued", head[0])
            assert latest[3]["reuse_index_job_id"] == head[0]
            assert c.execute(
                "SELECT kind FROM retrieval.github_code_requests "
                "WHERE acquisition_id=%s ORDER BY kind",
                (latest[0],),
            ).fetchall() == [("pull",), ("repository",)]
            assert c.execute(
                "SELECT state FROM retrieval.code_index_jobs WHERE job_id=%s", (claimed.job_id,)
            ).fetchone() == ("RUNNING",)
            assert c.execute("SELECT count(*) FROM retrieval.code_index_jobs").fetchone() == (3,)
        assert len(server.requests) == 17 and not runner.embedding_model.inputs


def test_managed_pr_base_pipeline_uses_applied_nonowner_authority_reads(instant, tmp_path):
    import psycopg

    from fyralis.app.database_access import bind_tenant_session
    from tests.deployment.test_database_access_postgres import _disposable_database

    with _disposable_database() as (url, roles, passwords):

        def code_connect():
            c = psycopg.connect(url, user=roles["code-index"], password=passwords["code-index"])
            bind_tenant_session(c, "tenant-synthetic")
            return c

        # Canonical issuance belongs to the ingestion owner, never the code role.
        test_managed_pr_waits_for_real_canonical_authority_then_registers_and_retires(
            code_connect,
            instant,
            tmp_path,
            upgrade_vectors=True,
            detached_base=True,
            canonical_connect=lambda: psycopg.connect(url),
        )
        with code_connect() as c, pytest.raises(psycopg.errors.InsufficientPrivilege):
            c.execute("UPDATE evidence.route_outbox SET status='published'")
        with code_connect() as c, pytest.raises(psycopg.errors.InsufficientPrivilege):
            c.execute("CREATE TABLE public.unapproved_code_table(value integer)")
