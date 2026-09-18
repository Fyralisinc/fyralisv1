import hashlib
import os
import stat
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from fyralis.code_index.types import CodeFileV1

CodePathSelectorV1 = Callable[[str], "CodePathSelectionV1"]

_EXCLUDED_DIRECTORIES = frozenset(
    {".git", ".hg", ".svn", ".venv", "node_modules", "vendor", "dist", "build"}
)
_POLICY_DESCRIPTION = (
    "fyralis-code-selection-v1:python-only;exclude-vcs-venv-node_modules-vendor-dist-build;"
    "exclude-symlink-binary-oversize"
)
CODE_FILE_SELECTION_POLICY_DIGEST_V1 = hashlib.sha256(_POLICY_DESCRIPTION.encode()).hexdigest()
MULTI_LANGUAGE_CODE_FILE_SELECTION_POLICY_DIGEST_V1 = hashlib.sha256(
    b"fyralis-code-selection-v1:python-rust-go;"
    b"exclude-vcs-venv-node_modules-vendor-dist-build;exclude-symlink-binary-oversize"
).hexdigest()


@dataclass(frozen=True)
class CodePathSelectionV1:
    language: str | None
    exclusion_reason: str | None


@dataclass(frozen=True)
class CodeInventoryEntryV1:
    file: CodeFileV1
    content: bytes | None


def _validated_path(path: str) -> str:
    segments = path.split("/")
    if (
        path.startswith("/")
        or "\\" in path
        or "\x00" in path
        or any(segment in {"", ".", ".."} for segment in segments)
    ):
        raise ValueError("code path must be a normalized repository-relative path")
    return path


def select_code_path_v1(
    path: str, *, enabled_languages: frozenset[str] = frozenset({"python"})
) -> CodePathSelectionV1:
    normalized = _validated_path(path)
    if not enabled_languages or not enabled_languages <= {"python", "rust", "go"}:
        raise ValueError("enabled code languages must be a non-empty supported subset")
    if any(segment in _EXCLUDED_DIRECTORIES for segment in normalized.split("/")[:-1]):
        return CodePathSelectionV1(language=None, exclusion_reason="excluded_directory")
    if normalized.endswith(".py") and "python" in enabled_languages:
        return CodePathSelectionV1(language="python", exclusion_reason=None)
    if normalized.endswith(".rs") and "rust" in enabled_languages:
        return CodePathSelectionV1(language="rust", exclusion_reason=None)
    if normalized.endswith(".go") and "go" in enabled_languages:
        return CodePathSelectionV1(language="go", exclusion_reason=None)
    return CodePathSelectionV1(language=None, exclusion_reason="unsupported_language")


def inventory_repository_v1(
    root: Path,
    generation_id: str,
    *,
    maximum_file_bytes: int = 1_000_000,
    maximum_inventory_files: int = 100_000,
    maximum_inventory_bytes: int = 2_000_000_000,
    enabled_languages: frozenset[str] = frozenset({"python"}),
    path_selector: CodePathSelectorV1 | None = None,
) -> tuple[CodeInventoryEntryV1, ...]:
    if maximum_file_bytes < 1 or maximum_inventory_files < 1 or maximum_inventory_bytes < 1:
        raise ValueError("code inventory bounds must be positive")
    resolved_root = root.resolve(strict=True)
    if not resolved_root.is_dir():
        raise ValueError("code repository root must be a directory")
    entries: list[CodeInventoryEntryV1] = []
    inventory_bytes = 0
    for directory, directory_names, file_names in os.walk(resolved_root, followlinks=False):
        directory_names[:] = sorted(
            name for name in directory_names if name not in _EXCLUDED_DIRECTORIES
        )
        file_names.sort()
        directory_path = Path(directory)
        for filename in file_names:
            if len(entries) >= maximum_inventory_files:
                raise ValueError("code repository exceeds the file inventory bound")
            absolute = directory_path / filename
            relative = absolute.relative_to(resolved_root).as_posix()
            selection = (
                select_code_path_v1(relative, enabled_languages=enabled_languages)
                if path_selector is None
                else path_selector(relative)
            )
            if type(selection) is not CodePathSelectionV1 or (
                (selection.language is None) == (selection.exclusion_reason is None)
            ):
                raise ValueError("code path selector returned an invalid decision")
            exclusion = selection.exclusion_reason
            content: bytes | None = None
            metadata = absolute.lstat()
            byte_size = metadata.st_size
            inventory_bytes += byte_size
            if inventory_bytes > maximum_inventory_bytes:
                raise ValueError("code repository exceeds the byte inventory bound")
            digest = hashlib.sha256(b"").hexdigest()
            if stat.S_ISLNK(metadata.st_mode):
                exclusion = "symbolic_link"
                digest = hashlib.sha256(os.readlink(absolute).encode("utf-8")).hexdigest()
            elif not stat.S_ISREG(metadata.st_mode):
                exclusion = "special_file"
            elif byte_size > maximum_file_bytes:
                exclusion = "file_too_large"
                hasher = hashlib.sha256()
                with absolute.open("rb") as stream:
                    for block in iter(lambda: stream.read(1024 * 1024), b""):
                        hasher.update(block)
                digest = hasher.hexdigest()
            else:
                raw = absolute.read_bytes()
                digest = hashlib.sha256(raw).hexdigest()
                if exclusion is None:
                    if b"\x00" in raw:
                        exclusion = "binary_content"
                    else:
                        try:
                            raw.decode("utf-8", errors="strict")
                        except UnicodeDecodeError:
                            exclusion = "invalid_utf8"
                        else:
                            content = raw
                elif exclusion in {"unsupported_language", "unsupported_syntax_language"}:
                    try:
                        raw.decode("utf-8", errors="strict")
                    except UnicodeDecodeError:
                        exclusion = f"{exclusion}_binary"
            entries.append(
                CodeInventoryEntryV1(
                    file=CodeFileV1(
                        generation_id=generation_id,
                        path=relative,
                        blob_digest=digest,
                        language=selection.language if exclusion is None else None,
                        byte_size=byte_size,
                        excluded=exclusion is not None,
                        exclusion_reason=exclusion,
                    ),
                    content=content,
                )
            )
    return tuple(sorted(entries, key=lambda item: item.file.path))
