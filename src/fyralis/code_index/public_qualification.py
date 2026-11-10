from __future__ import annotations

import hashlib
import io
import json
import os
import re
import shutil
import tarfile
import tempfile
from collections import Counter
from pathlib import Path, PurePosixPath
from typing import Annotated, Protocol

from pydantic import Field, field_validator

from fyralis.code_index.manifests import DEPENDENCY_RESOLVER_DISABLED_DIGEST_V1
from fyralis.code_index.selection import (
    MULTI_LANGUAGE_CODE_FILE_SELECTION_POLICY_DIGEST_V1,
    inventory_repository_v1,
)
from fyralis.code_index.tree_sitter import (
    GO_GRAMMAR_ID_V1,
    MULTI_LANGUAGE_CHUNKING_POLICY_DIGEST_V1,
    MULTI_LANGUAGE_GRAMMAR_BUNDLE_DIGEST_V1,
    PYTHON_GRAMMAR_ID_V1,
    RUST_GRAMMAR_ID_V1,
    GoStructuralAnalyzerV1,
    PythonStructuralAnalyzerV1,
    RustStructuralAnalyzerV1,
    StructuralAnalysisV1,
)
from fyralis.code_index.types import (
    CodeIndexGenerationIdentityV1,
    CodeNodeKindV1,
    derive_code_index_generation_id_v1,
)
from fyralis.foundation import Contract, SourceInstanceId, TenantId


class PublicRepositoryQualificationError(RuntimeError):
    pass


class PublicGitHubRepositoryV1(Contract):
    owner: Annotated[str, Field(pattern=r"^[a-z0-9](?:[a-z0-9-]{0,38})$")]
    name: Annotated[str, Field(pattern=r"^[a-z0-9._-]{1,100}$")]
    repository_id: Annotated[int, Field(gt=0)]
    commit_sha: Annotated[str, Field(pattern=r"^[a-f0-9]{40}$")]

    @field_validator("owner", "name")
    @classmethod
    def repository_segment_is_canonical(cls, value: str) -> str:
        if value in {".", ".."} or value.endswith(".") or ".." in value:
            raise ValueError("public GitHub repository segment is not canonical")
        return value

    @property
    def full_name(self) -> str:
        return f"{self.owner}/{self.name}"


class PublicRepositoryArchiveLimitsV1(Contract):
    maximum_archive_bytes: Annotated[int, Field(ge=1, le=1_000_000_000)] = 500_000_000
    maximum_files: Annotated[int, Field(ge=1, le=500_000)] = 100_000
    maximum_extracted_bytes: Annotated[int, Field(ge=1, le=5_000_000_000)] = 2_000_000_000


class PublicRepositoryArchiveSummaryV1(Contract):
    archive_sha256: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    archive_bytes: Annotated[int, Field(ge=1)]
    file_count: Annotated[int, Field(ge=1)]
    extracted_bytes: Annotated[int, Field(ge=0)]


class _StructuralAnalyzerV1(Protocol):
    def analyze(self, generation_id: str, path: str, source: bytes) -> StructuralAnalysisV1: ...


def _strict_json_object(raw: bytes, label: str) -> dict[str, object]:
    if not raw or len(raw) > 1_000_000:
        raise PublicRepositoryQualificationError(f"public GitHub {label} response size is invalid")
    try:
        value = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise PublicRepositoryQualificationError(
            f"public GitHub {label} response is not valid JSON"
        ) from error
    if not isinstance(value, dict):
        raise PublicRepositoryQualificationError(f"public GitHub {label} response is not an object")
    return value


def validate_public_repository_metadata_v1(
    repository: PublicGitHubRepositoryV1,
    metadata_bytes: bytes,
    commit_bytes: bytes,
) -> dict[str, object]:
    metadata = _strict_json_object(metadata_bytes, "repository")
    if (
        type(metadata.get("id")) is not int
        or metadata["id"] != repository.repository_id
        or metadata.get("full_name") != repository.full_name
    ):
        raise PublicRepositoryQualificationError("public GitHub repository identity does not match")
    if metadata.get("private") is not False:
        raise PublicRepositoryQualificationError("GitHub repository is not verified public")
    if type(metadata.get("archived")) is not bool:
        raise PublicRepositoryQualificationError("public GitHub archived state is invalid")
    default_branch = metadata.get("default_branch")
    if (
        not isinstance(default_branch, str)
        or not default_branch.strip()
        or len(default_branch) > 255
    ):
        raise PublicRepositoryQualificationError("public GitHub default branch is invalid")
    commit = _strict_json_object(commit_bytes, "commit")
    if commit.get("sha") != repository.commit_sha:
        raise PublicRepositoryQualificationError("public GitHub commit does not match")
    return {"archived": metadata["archived"], "default_branch": default_branch}


def _archive_path(name: str) -> tuple[str, str]:
    if not name or name.startswith("/") or "\\" in name or "\x00" in name:
        raise PublicRepositoryQualificationError("public repository archive path is unsafe")
    parts = PurePosixPath(name).parts
    if len(parts) < 2 or any(part in {"", ".", ".."} for part in parts):
        raise PublicRepositoryQualificationError("public repository archive path is unsafe")
    relative = "/".join(parts[1:])
    if not relative:
        raise PublicRepositoryQualificationError("public repository archive path is empty")
    return parts[0], relative


def extract_public_repository_archive_v1(
    archive_bytes: bytes,
    destination: Path,
    *,
    limits: PublicRepositoryArchiveLimitsV1,
) -> PublicRepositoryArchiveSummaryV1:
    if not archive_bytes or len(archive_bytes) > limits.maximum_archive_bytes:
        raise PublicRepositoryQualificationError("public repository archive exceeds its byte bound")
    if destination.exists():
        raise PublicRepositoryQualificationError("public repository extraction destination exists")
    parent = destination.parent.resolve(strict=True)
    temporary = Path(tempfile.mkdtemp(prefix=".fyralis-public-github-", dir=parent))
    os.chmod(temporary, 0o700)
    file_count = 0
    extracted_bytes = 0
    root_name: str | None = None
    seen_paths: set[str] = set()
    seen_casefolded: set[str] = set()
    try:
        try:
            with tarfile.open(fileobj=io.BytesIO(archive_bytes), mode="r:gz") as archive:
                for member in archive:
                    if member.isdir():
                        continue
                    if not member.isfile():
                        raise PublicRepositoryQualificationError(
                            "public repository archive contains a non-regular file"
                        )
                    member_root, relative = _archive_path(member.name)
                    if root_name is None:
                        root_name = member_root
                    elif member_root != root_name:
                        raise PublicRepositoryQualificationError(
                            "public repository archive has multiple roots"
                        )
                    if relative in seen_paths or relative.casefold() in seen_casefolded:
                        raise PublicRepositoryQualificationError(
                            "public repository archive contains a duplicate path"
                        )
                    seen_paths.add(relative)
                    seen_casefolded.add(relative.casefold())
                    file_count += 1
                    extracted_bytes += member.size
                    if file_count > limits.maximum_files:
                        raise PublicRepositoryQualificationError(
                            "public repository archive exceeds its file bound"
                        )
                    if extracted_bytes > limits.maximum_extracted_bytes:
                        raise PublicRepositoryQualificationError(
                            "public repository archive exceeds its extraction bound"
                        )
                    source = archive.extractfile(member)
                    if source is None:
                        raise PublicRepositoryQualificationError(
                            "public repository archive file is unreadable"
                        )
                    target = temporary.joinpath(*relative.split("/"))
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.parent.chmod(0o700)
                    written = 0
                    with target.open("xb") as output:
                        os.chmod(target, 0o600)
                        while block := source.read(1024 * 1024):
                            written += len(block)
                            if written > member.size:
                                raise PublicRepositoryQualificationError(
                                    "public repository archive member size changed"
                                )
                            output.write(block)
                    if written != member.size:
                        raise PublicRepositoryQualificationError(
                            "public repository archive member is truncated"
                        )
        except (tarfile.TarError, EOFError) as error:
            raise PublicRepositoryQualificationError(
                "public repository archive is invalid"
            ) from error
        if file_count == 0:
            raise PublicRepositoryQualificationError("public repository archive has no files")
        temporary.replace(destination)
    except Exception:
        shutil.rmtree(temporary, ignore_errors=True)
        raise
    return PublicRepositoryArchiveSummaryV1(
        archive_sha256=hashlib.sha256(archive_bytes).hexdigest(),
        archive_bytes=len(archive_bytes),
        file_count=file_count,
        extracted_bytes=extracted_bytes,
    )


def _generation_id(repository: PublicGitHubRepositoryV1) -> str:
    return derive_code_index_generation_id_v1(
        CodeIndexGenerationIdentityV1(
            tenant_id=TenantId("tenant-public-qualification"),
            source_instance_id=SourceInstanceId(f"github-public:{repository.full_name}"),
            installation_generation=1,
            provider_repository_id=repository.repository_id,
            repository_commit_sha=repository.commit_sha,
            branch_role="default",
            file_selection_policy_digest=MULTI_LANGUAGE_CODE_FILE_SELECTION_POLICY_DIGEST_V1,
            tree_sitter_grammar_bundle_digest=MULTI_LANGUAGE_GRAMMAR_BUNDLE_DIGEST_V1,
            tree_sitter_grammars=tuple(
                sorted((GO_GRAMMAR_ID_V1, PYTHON_GRAMMAR_ID_V1, RUST_GRAMMAR_ID_V1))
            ),
            chunking_policy_digest=MULTI_LANGUAGE_CHUNKING_POLICY_DIGEST_V1,
            scip_indexer_matrix_digest=None,
            dependency_resolver_policy_digest=DEPENDENCY_RESOLVER_DISABLED_DIGEST_V1,
            embedding_model_digest=None,
            embedding_dimensions=None,
            graph_schema_version=1,
        )
    )


def qualify_public_repository_tree_v1(
    root: Path, repository: PublicGitHubRepositoryV1
) -> dict[str, object]:
    generation_id = _generation_id(repository)
    languages = frozenset({"python", "rust", "go"})
    inventory = inventory_repository_v1(root, generation_id, enabled_languages=languages)
    analyzers: dict[str, _StructuralAnalyzerV1] = {
        "python": PythonStructuralAnalyzerV1(),
        "rust": RustStructuralAnalyzerV1(),
        "go": GoStructuralAnalyzerV1(),
    }
    language_counts: Counter[str] = Counter()
    symbol_kinds: Counter[str] = Counter()
    relationships: Counter[str] = Counter()
    exclusion_reasons: Counter[str] = Counter()
    parse_errors: list[str] = []
    node_ids: list[str] = []
    known_nodes: set[tuple[CodeNodeKindV1, str]] = set()
    edge_references: list[tuple[CodeNodeKindV1, str]] = []
    chunks = 0
    symbols = 0
    edges = 0
    parsed_files = 0
    symbol_files = 0
    symbol_name_span_mismatches = 0
    per_file_symbols: list[tuple[str, int]] = []
    for entry in inventory:
        known_nodes.add((CodeNodeKindV1.FILE, entry.file.path))
        if entry.file.excluded:
            assert entry.file.exclusion_reason is not None
            exclusion_reasons[entry.file.exclusion_reason] += 1
            continue
        assert entry.content is not None and entry.file.language is not None
        language_counts[entry.file.language] += 1
        analysis = analyzers[entry.file.language].analyze(
            generation_id, entry.file.path, entry.content
        )
        parse_errors.extend(analysis.parse_error_digests)
        if not analysis.parse_error_digests:
            parsed_files += 1
        if analysis.symbols:
            symbol_files += 1
        per_file_symbols.append((entry.file.path, len(analysis.symbols)))
        chunks += len(analysis.chunks)
        symbols += len(analysis.symbols)
        edges += len(analysis.edges)
        for chunk in analysis.chunks:
            node_ids.append(chunk.chunk_id)
            known_nodes.add((CodeNodeKindV1.CHUNK, chunk.chunk_id))
        lines = entry.content.decode("utf-8").splitlines()
        for symbol in analysis.symbols:
            node_ids.append(symbol.symbol_id)
            known_nodes.add((CodeNodeKindV1.SYMBOL, symbol.symbol_id))
            symbol_kinds[symbol.symbol_kind] += 1
            name = re.split(r"::|\.", symbol.qualified_name)[-1]
            span = "\n".join(lines[symbol.start_line - 1 : symbol.end_line])
            if name not in span:
                symbol_name_span_mismatches += 1
        for edge in analysis.edges:
            node_ids.append(edge.edge_id)
            relationships[edge.relationship.value] += 1
            edge_references.append((edge.source.node_kind, edge.source.node_key))
            if edge.target is not None:
                edge_references.append((edge.target.node_kind, edge.target.node_key))
    selected_files = sum(language_counts.values())
    inventory_identity = [
        [item.file.path, item.file.blob_digest, item.file.language, item.file.exclusion_reason]
        for item in inventory
    ]
    receipt: dict[str, object] = {
        "schema_version": 1,
        "repository": {
            "full_name": repository.full_name,
            "repository_id": repository.repository_id,
            "commit_sha": repository.commit_sha,
        },
        "generation_id": generation_id,
        "inventory_digest": hashlib.sha256(
            json.dumps(inventory_identity, separators=(",", ":"), ensure_ascii=False).encode()
        ).hexdigest(),
        "total_files": len(inventory),
        "selected_files": selected_files,
        "excluded_files": len(inventory) - selected_files,
        "parsed_files": parsed_files,
        "failed_files": selected_files - parsed_files,
        "symbol_bearing_files": symbol_files,
        "languages": dict(sorted(language_counts.items())),
        "exclusion_reasons": dict(sorted(exclusion_reasons.items())),
        "chunks": chunks,
        "symbols": symbols,
        "edges": edges,
        "symbol_kinds": dict(sorted(symbol_kinds.items())),
        "relationships": dict(sorted(relationships.items())),
        "parse_error_digests": sorted(set(parse_errors)),
        "duplicate_node_ids": len(node_ids) - len(set(node_ids)),
        "dangling_edges": sum(reference not in known_nodes for reference in edge_references),
        "symbol_name_span_mismatches": symbol_name_span_mismatches,
        "top_symbol_files": [
            {"path": path, "symbols": count}
            for path, count in sorted(per_file_symbols, key=lambda item: (-item[1], item[0]))[:20]
        ],
        "semantic_level": 1,
        "cross_file_semantic_edges": 0,
    }
    receipt["receipt_digest"] = hashlib.sha256(
        json.dumps(receipt, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    ).hexdigest()
    return receipt
