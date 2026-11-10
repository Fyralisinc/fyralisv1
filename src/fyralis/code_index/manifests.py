import hashlib
import json
import re
import tomllib
from dataclasses import dataclass
from importlib.metadata import version as distribution_version
from pathlib import Path
from typing import Any

import yaml  # type: ignore[import-untyped]
from packaging.requirements import InvalidRequirement, Requirement
from packaging.utils import canonicalize_name

from fyralis.code_index.selection import CodeInventoryEntryV1
from fyralis.code_index.types import (
    CodeEdgeAuthorityV1,
    CodeEdgeRelationshipV1,
    CodeEdgeV1,
    CodeNodeKindV1,
    CodeNodeReferenceV1,
    CodeRepositoryMappingV1,
)

DEPENDENCY_RESOLVER_DISABLED_DIGEST_V1 = hashlib.sha256(
    b"fyralis-code-dependency-resolver-v1\x00disabled"
).hexdigest()
_POLICY_DOMAIN = (
    b"fyralis-code-dependency-resolver-v1\x00declared-manifests-v1\x00"
    b"packaging==26.3\x00pyyaml==6.0.3\x00"
)
_PARSER_VERSIONS = {"packaging": "26.3", "PyYAML": "6.0.3"}
_MAXIMUM_MANIFEST_BYTES = 1_000_000
_EDGE_DOMAIN = b"fyralis-code-manifest-edge-v1\x00"
_MAPPING_EDGE_DOMAIN = b"fyralis-code-catalog-edge-v1\x00"
_NPM_NAME = re.compile(r"^(?:@[a-z0-9][a-z0-9._-]*/)?[a-z0-9][a-z0-9._-]*$")
_GITHUB_USE = re.compile(
    r"^(?P<owner>[A-Za-z0-9][A-Za-z0-9_.-]*)/"
    r"(?P<repository>[A-Za-z0-9][A-Za-z0-9_.-]*)"
    r"(?:/[A-Za-z0-9_./-]+)?@[^\s]+$"
)


class _UniqueSafeLoader(yaml.SafeLoader):  # type: ignore[misc]
    pass


def _construct_unique_mapping(loader: Any, node: Any, deep: bool = False) -> dict[object, object]:
    loader.flatten_mapping(node)
    value: dict[object, object] = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        try:
            duplicate = key in value
        except TypeError as error:
            raise ValueError("workflow YAML key must be scalar") from error
        if duplicate:
            raise ValueError(f"workflow contains a duplicate YAML key: {key}")
        value[key] = loader.construct_object(value_node, deep=deep)
    return value


_UniqueSafeLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG,
    _construct_unique_mapping,
)


@dataclass(frozen=True, order=True)
class DeclaredDependencyV1:
    path: str
    external_locator: str


@dataclass(frozen=True)
class ManifestDependencyAnalysisV1:
    document_count: int
    declarations: tuple[DeclaredDependencyV1, ...]
    ignored_reference_count: int
    mapped_declaration_count: int
    unmapped_declaration_count: int
    edges: tuple[CodeEdgeV1, ...]


def _validated_mappings(
    values: tuple[CodeRepositoryMappingV1, ...],
) -> tuple[CodeRepositoryMappingV1, ...]:
    mappings = tuple(
        CodeRepositoryMappingV1.model_validate(value.model_dump(mode="python"), strict=True)
        for value in values
    )
    locators = [value.external_locator for value in mappings]
    if len(locators) != len(set(locators)):
        raise ValueError("repository mappings contain a duplicate external locator")
    return tuple(sorted(mappings, key=lambda value: value.external_locator))


def derive_dependency_resolver_policy_digest_v1(
    repository_mappings: tuple[CodeRepositoryMappingV1, ...],
) -> str:
    mappings = _validated_mappings(repository_mappings)
    payload = json.dumps(
        [value.model_dump(mode="json") for value in mappings],
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    ).encode()
    return hashlib.sha256(_POLICY_DOMAIN + payload).hexdigest()


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    value: dict[str, Any] = {}
    for key, item in pairs:
        if key in value:
            raise ValueError(f"manifest contains a duplicate JSON key: {key}")
        value[key] = item
    return value


def _pypi_locator(value: object) -> str:
    if not isinstance(value, str):
        raise ValueError("Python dependency declaration must be a string")
    try:
        requirement = Requirement(value)
    except InvalidRequirement as error:
        raise ValueError("Python dependency declaration is not valid PEP 508") from error
    return f"pypi:{canonicalize_name(requirement.name)}"


def _pyproject_dependencies(payload: bytes) -> tuple[set[str], int]:
    try:
        root = tomllib.loads(payload.decode("utf-8", errors="strict"))
    except (UnicodeDecodeError, tomllib.TOMLDecodeError) as error:
        raise ValueError("pyproject manifest is invalid") from error
    project = root.get("project", {})
    if not isinstance(project, dict):
        raise ValueError("pyproject project table must be an object")
    raw: list[object] = []
    dependencies = project.get("dependencies", [])
    if not isinstance(dependencies, list):
        raise ValueError("pyproject dependencies must be an array")
    raw.extend(dependencies)
    optional = project.get("optional-dependencies", {})
    if not isinstance(optional, dict):
        raise ValueError("pyproject optional dependencies must be an object")
    for group in optional.values():
        if not isinstance(group, list):
            raise ValueError("pyproject optional dependency group must be an array")
        raw.extend(group)
    return {_pypi_locator(value) for value in raw}, 0


def _package_json_dependencies(payload: bytes) -> tuple[set[str], int]:
    try:
        root = json.loads(payload, object_pairs_hook=_reject_duplicate_keys)
    except (json.JSONDecodeError, UnicodeDecodeError) as error:
        raise ValueError("package manifest is invalid") from error
    if not isinstance(root, dict):
        raise ValueError("package manifest must be an object")
    values: set[str] = set()
    for field in ("dependencies", "devDependencies", "optionalDependencies", "peerDependencies"):
        group = root.get(field, {})
        if not isinstance(group, dict):
            raise ValueError(f"package manifest {field} must be an object")
        for name, version in group.items():
            if not isinstance(version, str) or not _NPM_NAME.fullmatch(name):
                raise ValueError("package manifest dependency must have a canonical npm name")
            values.add(f"npm:{name}")
    return values, 0


def _workflow_dependencies(payload: bytes) -> tuple[set[str], int]:
    try:
        text = payload.decode("utf-8", errors="strict")
        root = yaml.load(text, Loader=_UniqueSafeLoader)
    except UnicodeDecodeError as error:
        raise ValueError("workflow manifest must be UTF-8") from error
    except yaml.YAMLError as error:
        raise ValueError("workflow manifest is invalid YAML") from error
    if not isinstance(root, dict):
        raise ValueError("workflow manifest must be an object")
    jobs = root.get("jobs", {})
    if not isinstance(jobs, dict):
        raise ValueError("workflow jobs must be an object")
    values: set[str] = set()
    ignored = 0

    def collect(raw: object) -> None:
        nonlocal ignored
        if not isinstance(raw, str):
            raise ValueError("workflow uses reference must be a string")
        external = _GITHUB_USE.fullmatch(raw)
        if external is None:
            ignored += 1
            return
        values.add(
            "github:" + external.group("owner").lower() + "/" + external.group("repository").lower()
        )

    for job in jobs.values():
        if not isinstance(job, dict):
            raise ValueError("workflow job must be an object")
        if "uses" in job:
            collect(job["uses"])
        steps = job.get("steps", [])
        if not isinstance(steps, list):
            raise ValueError("workflow steps must be an array")
        for step in steps:
            if not isinstance(step, dict):
                raise ValueError("workflow step must be an object")
            if "uses" in step:
                collect(step["uses"])
    return values, ignored


def _manifest_kind(path: str) -> str | None:
    name = path.rsplit("/", 1)[-1]
    if name == "pyproject.toml":
        return "pyproject"
    if name == "package.json":
        return "package_json"
    if path.startswith(".github/workflows/") and name.endswith((".yml", ".yaml")):
        return "github_workflow"
    return None


def _edge_id(domain: bytes, value: object) -> str:
    raw = json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode()
    return "edge_v1_" + hashlib.sha256(domain + raw).hexdigest()


def analyze_manifest_dependencies_v1(
    root: Path,
    *,
    generation_id: str,
    inventory: tuple[CodeInventoryEntryV1, ...],
    repository_mappings: tuple[CodeRepositoryMappingV1, ...],
) -> ManifestDependencyAnalysisV1:
    if any(
        distribution_version(package) != expected for package, expected in _PARSER_VERSIONS.items()
    ):
        raise RuntimeError("manifest parser runtime does not match the dependency policy")
    mappings = _validated_mappings(repository_mappings)
    mapping_by_locator = {value.external_locator: value for value in mappings}
    resolved_root = root.resolve(strict=True)
    inventory_paths = [item.file.path for item in inventory]
    if len(inventory_paths) != len(set(inventory_paths)):
        raise ValueError("manifest inventory contains duplicate paths")
    if any(item.file.generation_id != generation_id for item in inventory):
        raise ValueError("manifest inventory does not belong to the requested generation")
    documents = [item for item in inventory if _manifest_kind(item.file.path) is not None]
    declarations: set[DeclaredDependencyV1] = set()
    ignored = 0
    for item in sorted(documents, key=lambda value: value.file.path):
        if item.file.exclusion_reason != "unsupported_language":
            raise ValueError("manifest document was excluded by inventory policy")
        path = resolved_root / item.file.path
        if path.is_symlink() or not path.is_file():
            raise ValueError("manifest document is not a regular repository file")
        payload = path.read_bytes()
        if hashlib.sha256(payload).hexdigest() != item.file.blob_digest:
            raise ValueError("manifest document changed after inventory")
        if len(payload) != item.file.byte_size or len(payload) > _MAXIMUM_MANIFEST_BYTES:
            raise ValueError("manifest document size does not match bounded inventory")
        kind = _manifest_kind(item.file.path)
        if kind == "pyproject":
            locators, skipped = _pyproject_dependencies(payload)
        elif kind == "package_json":
            locators, skipped = _package_json_dependencies(payload)
        else:
            locators, skipped = _workflow_dependencies(payload)
        ignored += skipped
        declarations.update(DeclaredDependencyV1(item.file.path, locator) for locator in locators)

    sorted_declarations = tuple(sorted(declarations))
    edges: list[CodeEdgeV1] = []
    mapped_locators: set[str] = set()
    for declaration in sorted_declarations:
        source = CodeNodeReferenceV1(node_kind=CodeNodeKindV1.FILE, node_key=declaration.path)
        target = CodeNodeReferenceV1(
            node_kind=CodeNodeKindV1.EXTERNAL_PACKAGE,
            node_key=declaration.external_locator,
        )
        declared_value = [generation_id, declaration.path, declaration.external_locator]
        edges.append(
            CodeEdgeV1(
                edge_id=_edge_id(_EDGE_DOMAIN, declared_value),
                generation_id=generation_id,
                source=source,
                relationship=CodeEdgeRelationshipV1.DECLARES_DEPENDENCY,
                target=target,
                unresolved_target_locator=None,
                authority=CodeEdgeAuthorityV1.MANIFEST_DECLARED,
                producer="fyralis-manifest-analyzer",
                producer_version="v1",
            )
        )
        mapping = mapping_by_locator.get(declaration.external_locator)
        if mapping is None:
            continue
        mapped_locators.add(declaration.external_locator)
    for locator in sorted(mapped_locators):
        mapping = mapping_by_locator[locator]
        mapping_value = [
            generation_id,
            locator,
            mapping.target_provider_repository_id,
            mapping.approval_reference,
        ]
        edges.append(
            CodeEdgeV1(
                edge_id=_edge_id(_MAPPING_EDGE_DOMAIN, mapping_value),
                generation_id=generation_id,
                source=CodeNodeReferenceV1(
                    node_kind=CodeNodeKindV1.EXTERNAL_PACKAGE, node_key=locator
                ),
                relationship=CodeEdgeRelationshipV1.REFERENCES,
                target=CodeNodeReferenceV1(
                    node_kind=CodeNodeKindV1.REPOSITORY,
                    node_key=f"github_repository_id:{mapping.target_provider_repository_id}",
                ),
                unresolved_target_locator=None,
                authority=CodeEdgeAuthorityV1.CATALOG_APPROVED,
                producer="fyralis-approved-repository-catalog",
                producer_version=mapping.approval_reference,
            )
        )
    edges.sort(key=lambda value: value.edge_id)
    mapped_declarations = sum(
        declaration.external_locator in mapped_locators for declaration in sorted_declarations
    )
    return ManifestDependencyAnalysisV1(
        document_count=len(documents),
        declarations=sorted_declarations,
        ignored_reference_count=ignored,
        mapped_declaration_count=mapped_declarations,
        unmapped_declaration_count=len(sorted_declarations) - mapped_declarations,
        edges=tuple(edges),
    )
