import gzip
import io
import json
import tarfile
from argparse import Namespace
from pathlib import Path

import pytest

from fyralis.code_index.public_qualification import (
    PublicGitHubRepositoryV1,
    PublicRepositoryArchiveLimitsV1,
    PublicRepositoryQualificationError,
    extract_public_repository_archive_v1,
    qualify_public_repository_tree_v1,
    validate_public_repository_metadata_v1,
)
from scripts.run_public_github_code_graph_qualification import _run

FIXTURES = Path(__file__).parent / "fixtures" / "rust_go_v1"


def test_public_runner_requires_explicit_live_read_acknowledgement() -> None:
    with pytest.raises(PublicRepositoryQualificationError, match="not acknowledged"):
        _run(Namespace(acknowledge_public_read=False))


def _archive(entries: tuple[tuple[str, bytes, str], ...]) -> bytes:
    output = io.BytesIO()
    with (
        gzip.GzipFile(fileobj=output, mode="wb", mtime=0) as compressed,
        tarfile.open(fileobj=compressed, mode="w") as archive,
    ):
        for name, content, kind in entries:
            item = tarfile.TarInfo(name)
            item.mtime = 0
            if kind == "file":
                item.size = len(content)
                archive.addfile(item, io.BytesIO(content))
            elif kind == "symlink":
                item.type = tarfile.SYMTYPE
                item.linkname = content.decode()
                archive.addfile(item)
            else:
                raise AssertionError(kind)
    return output.getvalue()


def _repository() -> PublicGitHubRepositoryV1:
    return PublicGitHubRepositoryV1(
        owner="alpenlabs",
        name="alpen",
        repository_id=795558005,
        commit_sha="a" * 40,
    )


def test_public_metadata_requires_the_exact_public_repository_and_commit() -> None:
    repository = _repository()
    metadata = json.dumps(
        {
            "id": repository.repository_id,
            "full_name": "alpenlabs/alpen",
            "private": False,
            "archived": False,
            "default_branch": "main",
        }
    ).encode()
    commit = json.dumps({"sha": repository.commit_sha}).encode()

    result = validate_public_repository_metadata_v1(repository, metadata, commit)

    assert result == {"archived": False, "default_branch": "main"}
    with pytest.raises(PublicRepositoryQualificationError, match="identity"):
        validate_public_repository_metadata_v1(
            repository,
            metadata.replace(b"795558005", b"795558006"),
            commit,
        )
    with pytest.raises(PublicRepositoryQualificationError, match="public"):
        validate_public_repository_metadata_v1(
            repository,
            metadata.replace(b"false", b"true", 1),
            commit,
        )
    with pytest.raises(PublicRepositoryQualificationError, match="commit"):
        validate_public_repository_metadata_v1(
            repository, metadata, json.dumps({"sha": "b" * 40}).encode()
        )


def test_archive_extraction_is_exact_bounded_and_rejects_links_and_traversal(
    tmp_path: Path,
) -> None:
    archive = _archive(
        (
            ("alpen-commit/src/lib.rs", b"pub fn verify() -> bool { true }\n", "file"),
            ("alpen-commit/cmd/main.go", b"package main\nfunc main() {}\n", "file"),
        )
    )

    summary = extract_public_repository_archive_v1(
        archive,
        tmp_path / "safe",
        limits=PublicRepositoryArchiveLimitsV1(
            maximum_archive_bytes=10_000,
            maximum_files=10,
            maximum_extracted_bytes=10_000,
        ),
    )

    assert summary.file_count == 2
    assert summary.extracted_bytes == 61
    assert (tmp_path / "safe" / "src" / "lib.rs").is_file()
    for name, content, kind in (
        ("root/../escape", b"bad", "file"),
        ("root/link", b"/etc/passwd", "symlink"),
    ):
        with pytest.raises(PublicRepositoryQualificationError):
            extract_public_repository_archive_v1(
                _archive(((name, content, kind),)),
                tmp_path / f"bad-{kind}",
                limits=PublicRepositoryArchiveLimitsV1(),
            )
    with pytest.raises(PublicRepositoryQualificationError, match="file bound"):
        extract_public_repository_archive_v1(
            archive,
            tmp_path / "too-many",
            limits=PublicRepositoryArchiveLimitsV1(
                maximum_archive_bytes=10_000,
                maximum_files=1,
                maximum_extracted_bytes=10_000,
            ),
        )
    with pytest.raises(PublicRepositoryQualificationError, match="extraction bound"):
        extract_public_repository_archive_v1(
            archive,
            tmp_path / "too-large",
            limits=PublicRepositoryArchiveLimitsV1(
                maximum_archive_bytes=10_000,
                maximum_files=10,
                maximum_extracted_bytes=60,
            ),
        )


def test_public_tree_receipt_is_deterministic_content_free_and_measures_graph_quality(
    tmp_path: Path,
) -> None:
    root = tmp_path / "repository"
    root.mkdir()
    (root / "consensus.rs").write_bytes((FIXTURES / "consensus.rs").read_bytes())
    (root / "verifier.go").write_bytes((FIXTURES / "verifier.go").read_bytes())
    (root / "README.md").write_text("public documentation", encoding="utf-8")

    first = qualify_public_repository_tree_v1(root, _repository())
    replay = qualify_public_repository_tree_v1(root, _repository())

    assert first == replay
    assert first["selected_files"] == 2
    assert first["parsed_files"] == 2
    assert first["failed_files"] == 0
    assert first["languages"] == {"go": 1, "rust": 1}
    assert first["symbols"] > 0
    assert first["edges"] > 0
    assert first["dangling_edges"] == 0
    assert first["duplicate_node_ids"] == 0
    assert first["symbol_name_span_mismatches"] == 0
    serialized = json.dumps(first, sort_keys=True)
    assert "return block" not in serialized
    assert "public documentation" not in serialized
