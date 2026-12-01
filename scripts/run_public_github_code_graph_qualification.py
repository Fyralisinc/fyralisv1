"""Qualify one exact public GitHub repository through the local Level-1 code graph."""

from __future__ import annotations

import argparse
import json
import os
import tempfile
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from pydantic import ValidationError

from fyralis.code_index.public_qualification import (
    PublicGitHubRepositoryV1,
    PublicRepositoryArchiveLimitsV1,
    PublicRepositoryQualificationError,
    extract_public_repository_archive_v1,
    qualify_public_repository_tree_v1,
    validate_public_repository_metadata_v1,
)

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]


class _NoRedirects(HTTPRedirectHandler):
    def redirect_request(self, request, file_pointer, code, message, headers, new_url):  # type: ignore[no-untyped-def]
        raise PublicRepositoryQualificationError("public GitHub qualification rejected a redirect")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository", required=True, help="canonical lowercase owner/name")
    parser.add_argument("--repository-id", required=True, type=int)
    parser.add_argument("--commit-sha", required=True)
    parser.add_argument("--output-root", required=True, type=Path)
    parser.add_argument("--maximum-archive-bytes", type=int, default=500_000_000)
    parser.add_argument("--maximum-files", type=int, default=100_000)
    parser.add_argument("--maximum-extracted-bytes", type=int, default=2_000_000_000)
    parser.add_argument("--acknowledge-public-read", action="store_true")
    return parser


def _external_output(path: Path) -> Path:
    if not path.is_absolute():
        raise PublicRepositoryQualificationError("qualification output root must be absolute")
    resolved = path.resolve()
    if resolved == REPOSITORY_ROOT or REPOSITORY_ROOT in resolved.parents:
        raise PublicRepositoryQualificationError(
            "qualification output root must be outside the repository"
        )
    resolved.mkdir(parents=True, exist_ok=True)
    resolved.chmod(0o700)
    if resolved.stat().st_mode & 0o077:
        raise PublicRepositoryQualificationError("qualification output root has broad permissions")
    return resolved


def _read_exact_url(url: str, *, maximum_bytes: int, timeout_seconds: float = 60.0) -> bytes:
    request = Request(
        url,
        method="GET",
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "fyralis-public-code-qualification-v1",
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )
    try:
        with build_opener(_NoRedirects()).open(request, timeout=timeout_seconds) as response:
            if response.status != 200 or response.geturl() != url:
                raise PublicRepositoryQualificationError(
                    "public GitHub qualification response identity is invalid"
                )
            declared = response.headers.get("Content-Length")
            if declared is not None and int(declared) > maximum_bytes:
                raise PublicRepositoryQualificationError(
                    "public GitHub qualification response exceeds its byte bound"
                )
            value = bytes(response.read(maximum_bytes + 1))
    except PublicRepositoryQualificationError:
        raise
    except (HTTPError, URLError, TimeoutError, OSError, ValueError) as error:
        raise PublicRepositoryQualificationError(
            "public GitHub qualification request failed safely"
        ) from error
    if not value or len(value) > maximum_bytes:
        raise PublicRepositoryQualificationError(
            "public GitHub qualification response exceeds its byte bound"
        )
    return value


def _atomic_write(path: Path, content: bytes) -> None:
    descriptor, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, 0o600)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def _repository(args: argparse.Namespace) -> PublicGitHubRepositoryV1:
    parts = args.repository.split("/")
    if len(parts) != 2:
        raise PublicRepositoryQualificationError("repository must be canonical owner/name")
    return PublicGitHubRepositoryV1(
        owner=parts[0],
        name=parts[1],
        repository_id=args.repository_id,
        commit_sha=args.commit_sha,
    )


def _run(args: argparse.Namespace) -> dict[str, object]:
    if not args.acknowledge_public_read:
        raise PublicRepositoryQualificationError("public GitHub read was not acknowledged")
    repository = _repository(args)
    output_root = _external_output(args.output_root)
    receipt_path = output_root / "qualification-receipt.json"
    if receipt_path.exists():
        raise PublicRepositoryQualificationError("qualification receipt already exists")
    limits = PublicRepositoryArchiveLimitsV1(
        maximum_archive_bytes=args.maximum_archive_bytes,
        maximum_files=args.maximum_files,
        maximum_extracted_bytes=args.maximum_extracted_bytes,
    )
    api_root = f"https://api.github.com/repos/{repository.full_name}"
    metadata = _read_exact_url(api_root, maximum_bytes=1_000_000)
    commit = _read_exact_url(f"{api_root}/commits/{repository.commit_sha}", maximum_bytes=2_000_000)
    provider = validate_public_repository_metadata_v1(repository, metadata, commit)
    archive_url = (
        f"https://codeload.github.com/{repository.full_name}/tar.gz/{repository.commit_sha}"
    )
    archive = _read_exact_url(archive_url, maximum_bytes=limits.maximum_archive_bytes)
    with tempfile.TemporaryDirectory(prefix="fyralis-public-github-") as temporary:
        root = Path(temporary) / "repository"
        archive_summary = extract_public_repository_archive_v1(archive, root, limits=limits)
        graph = qualify_public_repository_tree_v1(root, repository)
    receipt: dict[str, object] = {
        "schema_version": 1,
        "operation": "public_github_code_graph_qualification",
        "provider": provider,
        "archive": archive_summary.model_dump(mode="json"),
        "graph": graph,
        "credential_used": False,
        "github_write_performed": False,
        "model_or_think_invoked": False,
        "production_qualified": False,
    }
    _atomic_write(
        receipt_path,
        json.dumps(receipt, indent=2, sort_keys=True, ensure_ascii=False).encode() + b"\n",
    )
    return receipt


def main() -> int:
    try:
        receipt = _run(_parser().parse_args())
    except (PublicRepositoryQualificationError, ValidationError) as error:
        raise SystemExit(f"public GitHub qualification failed safely: {error}") from None
    graph = receipt["graph"]
    assert isinstance(graph, dict)
    print(
        "public GitHub graph qualified: "
        f"selected={graph['selected_files']} parsed={graph['parsed_files']} "
        f"symbols={graph['symbols']} edges={graph['edges']} credential_used=false"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
