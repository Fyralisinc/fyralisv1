import json
from dataclasses import replace

import pytest

from fyralis.app.github_code_acquisition import DurableGitHubCodeAcquirer
from fyralis.connectors.github import GitHubCapabilityV1
from fyralis.connectors.github.errors import GitHubAcquisitionConflict
from fyralis.connectors.runtime import InMemoryRawObjectStore
from fyralis.foundation import FrozenClock
from tests.connectors.test_github_acquisition_runtime import (
    authority,
    config,
    credential,
    mock_github,
)
from tests.connectors.test_github_code_snapshot import responses as recursive_responses


def responses():
    values = recursive_responses()
    tree = json.loads(values[2][2])
    tree["tree"][0]["path"] = "worker.py"
    values[2] = (200, {}, json.dumps(tree).encode())
    values.insert(2, (200, {}, b"[]"))
    return values


def setup(connect, instant, url, *, objects=None, fault=None, current=None):
    a = authority(
        enabled_capabilities=(
            GitHubCapabilityV1.METADATA,
            GitHubCapabilityV1.CONTENTS,
            GitHubCapabilityV1.PULL_REQUESTS,
        )
    )
    configuration = replace(config(url, authority=a), max_requests=2)
    return DurableGitHubCodeAcquirer(
        connect,
        configuration=configuration,
        credential=credential,
        current_authority=current or (lambda: a),
        objects=objects or InMemoryRawObjectStore(),
        clock=FrozenClock(instant),
        fault=fault,
    )


def test_two_request_ticks_restart_to_complete_and_materialize_exact_bytes(
    connection_factory, instant, tmp_path
):
    objects = InMemoryRawObjectStore()
    with mock_github(responses()) as (url, server):
        worker = setup(connection_factory, instant, url, objects=objects)
        job = worker.schedule(501)
        assert worker.tick(job, maximum_requests=2) == 2
        assert len(server.requests) == 2
        resumed = setup(connection_factory, instant, url, objects=objects)
        assert resumed.schedule(501) == job
        assert resumed.tick(job, maximum_requests=2) == 2
        assert len(server.requests) == 4
        assert resumed.tick(job, maximum_requests=2) == 1
        assert resumed.tick(job, maximum_requests=2) == 0
        root, capture, row = resumed.materialize(job, tmp_path)
    assert (root / "worker.py").read_bytes() == b"def checkpoint():\n    return 'ready'\n"
    assert capture.commit_sha == "a" * 40 and capture.tree_sha == "d" * 40
    assert row["status"] == "captured"
    assert objects.write_count == 5


def test_crash_after_object_seal_replays_without_second_provider_read(
    connection_factory, instant, tmp_path
):
    objects = InMemoryRawObjectStore()

    def fail(stage):
        if stage == "after_raw_custody":
            raise RuntimeError("process died before checkpoint")

    with mock_github(responses()) as (url, server):
        worker = setup(connection_factory, instant, url, objects=objects, fault=fail)
        job = worker.schedule(501)
        with pytest.raises(RuntimeError):
            worker.tick(job, maximum_requests=1)
        assert len(server.requests) == 1
        resumed = setup(connection_factory, instant, url, objects=objects)
        assert resumed.tick(job, maximum_requests=1) == 1
        assert len(server.requests) == 1
        while resumed.tick(job, maximum_requests=2):
            pass
        root, _, _ = resumed.materialize(job, tmp_path)
    assert (root / "worker.py").is_file()
    assert len(server.requests) == 5


def test_revocation_between_ticks_preserves_checkpoint_and_denies_materialization(
    connection_factory, instant, tmp_path
):
    objects = InMemoryRawObjectStore()
    current = [
        authority(
            enabled_capabilities=(
                GitHubCapabilityV1.METADATA,
                GitHubCapabilityV1.CONTENTS,
                GitHubCapabilityV1.PULL_REQUESTS,
            )
        )
    ]
    with mock_github(responses()) as (url, server):
        worker = setup(
            connection_factory, instant, url, objects=objects, current=lambda: current[0]
        )
        job = worker.schedule(501)
        worker.tick(job, maximum_requests=2)
        current[0] = current[0].model_copy(update={"enabled": False})
        with pytest.raises(GitHubAcquisitionConflict, match="authority changed"):
            worker.tick(job, maximum_requests=2)
        assert len(server.requests) == 2
        with pytest.raises(GitHubAcquisitionConflict):
            worker.materialize(job, tmp_path)


def pull_responses(number=94, *, base_sha="b" * 40):
    values = responses()
    repo = values[0]
    pull = {
        "id": 94001,
        "number": number,
        "state": "open",
        "changed_files": 1,
        "head": {"sha": "a" * 40, "repo": {"id": 501}},
        "base": {"sha": base_sha, "repo": {"id": 501}},
    }
    commit = {"sha": "a" * 40, "commit": {"tree": {"sha": "d" * 40}}}

    def response(value):
        return (200, {}, json.dumps(value).encode())

    return [
        repo,
        response(pull),
        response(commit),
        response([{"filename": "worker.py", "status": "modified"}]),
        values[3],
        values[4],
        response(pull),
    ]


def test_pull_snapshot_resumes_changed_paths_and_verifies_final_head(
    connection_factory, instant, tmp_path
):
    with mock_github(pull_responses()) as (url, server):
        worker = setup(connection_factory, instant, url)
        job = worker.schedule(501, pull_number=94, expected_head_sha="a" * 40)
        while worker.tick(job, maximum_requests=2):
            pass
        root, capture, row = worker.materialize(job, tmp_path)
    assert capture.commit_sha == "a" * 40
    assert row["metadata"]["base_sha"] == "b" * 40
    assert row["metadata"]["changed_paths"] == ["worker.py"]
    assert (root / "worker.py").is_file()
    assert len(server.requests) == 7


def test_more_than_one_thousand_requests_resume_without_increasing_tick_budget(
    connection_factory, instant, tmp_path
):
    import base64
    import hashlib

    values = responses()[:3]
    root_entries = []
    trees = []
    blobs = {}
    for group in range(11):
        tree_sha = f"{group + 1:040x}"
        root_entries.append(
            {"path": f"part{group:02d}", "type": "tree", "mode": "040000", "sha": tree_sha}
        )
        entries = []
        for index in range(group * 100, min((group + 1) * 100, 1003)):
            content = f"VALUE = {index}\n".encode()
            sha = hashlib.sha1(f"blob {len(content)}\0".encode() + content).hexdigest()
            entries.append(
                {
                    "path": f"f{index:04d}.py",
                    "type": "blob",
                    "mode": "100644",
                    "sha": sha,
                    "size": len(content),
                }
            )
            blobs[sha] = {
                "sha": sha,
                "size": len(content),
                "encoding": "base64",
                "content": base64.b64encode(content).decode(),
            }
        trees.append({"sha": tree_sha, "truncated": False, "tree": entries})

    def response(value):
        return (200, {}, json.dumps(value).encode())

    values.extend(
        [
            response({"sha": "d" * 40, "truncated": False, "tree": root_entries}),
            *(response(tree) for tree in trees),
            *(response(blobs[sha]) for sha in sorted(blobs)),
        ]
    )
    raw = InMemoryRawObjectStore()
    with mock_github(values) as (url, server):
        worker = setup(connection_factory, instant, url, objects=raw)
        worker.configuration = replace(worker.configuration, max_requests=1000, max_resources=10000)
        acquisition = worker.schedule(501)
        ticks = 0
        while True:
            before = len(server.requests)
            processed = worker.tick(acquisition, maximum_requests=10)
            assert len(server.requests) - before <= 10 and processed <= 10
            ticks += 1
            if ticks == 50:
                worker = setup(connection_factory, instant, url, objects=raw)
                worker.configuration = replace(
                    worker.configuration, max_requests=1000, max_resources=10000
                )
                assert worker.schedule(501) == acquisition
            if not processed:
                break
        root, capture, row = worker.materialize(acquisition, tmp_path)
    assert len(server.requests) == 1018 and ticks > 100
    assert capture.file_count == 1003 and row["status"] == "captured"
    assert len(list(root.rglob("*.py"))) == 1003


@pytest.mark.parametrize(
    "key,digest,completed",
    [
        (None, "0" * 64, True),
        ("raw/v3/" + "0" * 64, None, True),
        ("raw/v3/" + "0" * 64, "0" * 64, False),
    ],
)
def test_checkpoint_receipt_requires_all_custody_fields(
    connection_factory, instant, key, digest, completed
):
    import psycopg

    with mock_github([]) as (url, _server):
        worker = setup(connection_factory, instant, url)
        acquisition = worker.schedule(501)
        with connection_factory() as c, pytest.raises(psycopg.errors.CheckViolation):
            c.execute(
                """UPDATE retrieval.github_code_requests
                SET object_key=%s,content_digest=%s,completed_at=%s
                WHERE acquisition_id=%s""",
                (key, digest, instant if completed else None, acquisition),
            )


def test_predecessor_waiting_for_schedule_lock_cannot_supersede_successor(
    connection_factory, instant
):
    with mock_github([]) as (url, _server):
        old = setup(connection_factory, instant, url)
        current = old.configuration.authority.model_copy(update={"installation_generation": 8})
        successor = setup(connection_factory, instant, url, current=lambda: current)
        successor.configuration = replace(successor.configuration, authority=current)
        acquisition = successor.schedule(501)
        calls = [0]

        def changing_authority():
            calls[0] += 1
            return old.configuration.authority if calls[0] == 1 else current

        old.current_authority = changing_authority
        with pytest.raises(GitHubAcquisitionConflict):
            old.schedule(501)
        assert successor.schedule(501) == acquisition
        with connection_factory() as c:
            assert c.execute(
                "SELECT installation_generation,status FROM retrieval.github_code_acquisitions"
            ).fetchall() == [(8, "acquiring")]


def test_materialization_outage_cleans_staging_then_recovers_without_provider_reads(
    connection_factory, instant, tmp_path, monkeypatch
):
    from fyralis.connectors.runtime import RawObjectStoreUnavailable

    with mock_github(responses()) as (url, server):
        worker = setup(connection_factory, instant, url)
        acquisition = worker.schedule(501)
        while worker.tick(acquisition, maximum_requests=2):
            pass
        original = worker.objects.read

        def unavailable(_key):
            raise RawObjectStoreUnavailable("synthetic object-store outage")

        monkeypatch.setattr(worker.objects, "read", unavailable)
        with pytest.raises(RawObjectStoreUnavailable):
            worker.materialize(acquisition, tmp_path)
        assert list(tmp_path.iterdir()) == []
        monkeypatch.setattr(worker.objects, "read", original)
        root, capture, _ = worker.materialize(acquisition, tmp_path)
        assert (root / "worker.py").is_file() and capture.file_count == 1
        assert len(server.requests) == 5
