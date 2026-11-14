import base64
import hashlib
import json

import pytest

from fyralis.connectors.github import GitHubCapabilityV1
from fyralis.connectors.github.code_snapshot import capture_github_default_code_v1
from fyralis.connectors.github.errors import GitHubAcquisitionConflict, GitHubAcquisitionError
from tests.connectors.test_github_acquisition_runtime import (
    authority,
    config,
    credential,
    mock_github,
)


def responses(*, path="src/worker.py", mode="100644", truncated=False, corrupt=False):
    content = b"def checkpoint():\n    return 'ready'\n"
    sha = hashlib.sha1(f"blob {len(content)}\0".encode() + content).hexdigest()
    values = [
        {"id": 501, "owner": {"id": 7001, "type": "Organization"}, "default_branch": "main"},
        {"name": "main", "commit": {"sha": "a" * 40, "commit": {"tree": {"sha": "d" * 40}}}},
        {
            "sha": "d" * 40,
            "truncated": truncated,
            "tree": [
                {"path": path, "type": "blob", "mode": mode, "sha": sha, "size": len(content)}
            ],
        },
        {
            "sha": sha,
            "size": len(content),
            "encoding": "base64",
            "content": base64.b64encode(b"x" * len(content) if corrupt else content).decode(),
        },
    ]
    return [(200, {}, json.dumps(value).encode()) for value in values]


def run_capture(tmp_path, *, values=None, seal=None, request_budget=1000, **bounds):
    root = tmp_path / "staging"
    root.mkdir(mode=0o700)
    saved = {}

    def custody(path, raw):
        saved[path] = raw
        return hashlib.sha256(raw).hexdigest()

    with mock_github(values or responses()) as (url, server):
        configuration = config(
            url,
            authority=authority(
                enabled_capabilities=(GitHubCapabilityV1.METADATA, GitHubCapabilityV1.CONTENTS)
            ),
        )
        from dataclasses import replace

        configuration = replace(configuration, max_requests=request_budget)
        capture = capture_github_default_code_v1(
            configuration,
            credential(),
            repository_id=501,
            destination=root,
            current_authority=lambda: configuration.authority,
            seal_response=seal or custody,
            **bounds,
        )
    return capture, root, saved, server.requests


def test_native_commit_tree_blob_and_response_manifest_are_sealed(tmp_path):
    capture, root, saved, requests = run_capture(tmp_path)
    assert capture.commit_sha == "a" * 40 and capture.tree_sha == "d" * 40
    assert (root / "src/worker.py").read_text().startswith("def checkpoint")
    manifest = saved[f"/repositories/501/code-capture-manifest/{'a' * 40}"]
    assert hashlib.sha256(manifest).hexdigest() == capture.upstream_custody_digest
    assert len(json.loads(manifest)) == 4
    assert all(request["method"] == "GET" for request in requests)
    assert requests[2]["path"].startswith(f"/repositories/501/git/trees/{'d' * 40}")


@pytest.mark.parametrize(
    "options, message",
    [
        ({"path": "../escape.py"}, "path"),
        ({"mode": "120000"}, "symlink"),
        ({"truncated": True}, "truncated"),
        ({"corrupt": True}, "Git identity"),
    ],
)
def test_native_snapshot_rejects_unsafe_or_incomplete_provider_bytes(tmp_path, options, message):
    with pytest.raises((GitHubAcquisitionError, GitHubAcquisitionConflict), match=message):
        run_capture(tmp_path, values=responses(**options))


def test_native_snapshot_custody_failure_and_budget_are_not_success(tmp_path):
    with pytest.raises(GitHubAcquisitionConflict, match="custody"):
        run_capture(tmp_path, seal=lambda _path, _raw: "0" * 64)
    assert list((tmp_path / "staging").iterdir()) == []


def test_native_snapshot_rejects_byte_bound_before_any_blob_write(tmp_path):
    with pytest.raises(GitHubAcquisitionError, match="bounds"):
        run_capture(tmp_path, maximum_bytes=1)
    assert list((tmp_path / "staging").iterdir()) == []


@pytest.mark.parametrize("budget", [5, 6])
def test_oversized_recursive_tree_recovers_through_bounded_subtrees(tmp_path, budget):
    original = responses()
    root = {
        "sha": "d" * 40,
        "truncated": False,
        "tree": [{"path": "src", "type": "tree", "mode": "040000", "sha": "b" * 40}],
    }
    subtree = json.loads(original[2][2])
    subtree["sha"] = "b" * 40
    subtree["tree"][0]["path"] = "worker.py"
    values = [
        *original[:2],
        (200, {}, json.dumps({"padding": "x" * 70000}).encode()),
        (200, {}, json.dumps(root).encode()),
        (200, {}, json.dumps(subtree).encode()),
        original[3],
    ]
    if budget == 5:
        with pytest.raises(GitHubAcquisitionError, match="request budget"):
            run_capture(tmp_path, values=values, request_budget=budget)
        assert list((tmp_path / "staging").iterdir()) == []
        return
    capture, staging, saved, requests = run_capture(tmp_path, values=values, request_budget=budget)
    assert capture.file_count == 1 and (staging / "src/worker.py").is_file()
    assert len(requests) == 6
    assert (
        len(saved) == 6
    )  # Five accepted responses and their manifest; oversized body is rejected.
    assert requests[2]["path"].endswith("?recursive=1")
    assert "?" not in requests[3]["path"]


def test_request_budget_fails_before_blobs_and_corrected_request_can_complete(tmp_path):
    with pytest.raises(GitHubAcquisitionError, match="request budget"):
        run_capture(tmp_path, request_budget=3)
    assert list((tmp_path / "staging").iterdir()) == []
    corrected = tmp_path / "corrected"
    corrected.mkdir()
    capture, _, _, _ = run_capture(corrected, request_budget=4)
    assert capture.file_count == 1
