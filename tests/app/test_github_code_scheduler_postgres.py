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


def scheduler(connect, instant, tmp_path, url, *, objects=None, code_objects=None, fault=None):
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
    )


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


def test_managed_pr_waits_for_real_canonical_authority_then_registers_and_retires(
    connection_factory,
    instant,
    tmp_path,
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
    branch["commit"]["sha"] = "b" * 40
    outputs[1] = (200, {}, json.dumps(branch).encode())
    outputs[2] = (
        200,
        {},
        json.dumps([{"number": 94, "state": "open", "head": {"sha": "a" * 40}}]).encode(),
    )
    closing = responses()
    closing[1] = outputs[1]
    with mock_github([*outputs, *pull_responses(), *closing]) as (url, _server):
        worker = scheduler(connection_factory, instant, tmp_path, url)
        for _ in range(14):
            worker.tick(maximum_requests=2)
        with connection_factory() as c:
            assert sorted(
                r[0]
                for r in c.execute("SELECT branch_role FROM retrieval.code_index_jobs").fetchall()
            ) == ["default", "pull_request_head_overlay"]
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
        _setup(connection_factory, tmp_path / "canonical", source=source)
        ledger = EvidenceLedger(connection_factory, clock=FrozenClock(NOW))
        coordinator = IngestionCoordinator(
            connection_factory,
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
            connection_factory,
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
        # A complete provider closure inventory retires code even before canonical poll catches up.
        future = FrozenClock(instant + timedelta(minutes=6))
        worker.clock = future
        worker.acquirer.clock = future
        for _ in range(5):
            worker.tick(maximum_requests=2)
        assert worker.registry.active_overlays(worker._code()) == ()
        with connection_factory() as c:
            assert c.execute("SELECT count(*) FROM retrieval.code_index_jobs").fetchone() == (2,)
            assert c.execute(
                "SELECT status FROM retrieval.github_code_acquisitions WHERE pull_number=94"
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
