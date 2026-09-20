from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import tempfile
from collections import defaultdict
from collections.abc import Sequence
from pathlib import Path
from time import perf_counter

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from fyralis.entity_resolution.types import GenericMentionProposal
from fyralis.objects import Mention, ObjectKind

_MODEL = "gpt-5.6-luna"
_PROMPT_VERSION = "fyralis-scenario-clustering-v2"


class ScenarioAIRecord(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    record_id: int = Field(ge=1)
    source_type: str = Field(min_length=1)
    source_instance: str = Field(min_length=1)
    source_item: str = Field(min_length=1)
    content: str = Field(min_length=1)


class ScenarioAIMention(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    record_id: int = Field(ge=1)
    surface: str = Field(min_length=1)
    object_kind: ObjectKind
    cluster_key: str = Field(min_length=1)


class ScenarioAICluster(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    cluster_key: str = Field(min_length=1)
    canonical_name: str = Field(min_length=1)
    object_kind: ObjectKind


class ScenarioAIModelOutput(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    mentions: tuple[ScenarioAIMention, ...] = Field(max_length=512)
    clusters: tuple[ScenarioAICluster, ...] = Field(max_length=256)

    @model_validator(mode="after")
    def unique_clusters(self) -> ScenarioAIModelOutput:
        keys = [item.cluster_key for item in self.clusters]
        if len(keys) != len(set(keys)):
            raise ValueError("cluster keys must be unique")
        return self


class ValidatedScenarioMention(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    record_id: int
    surface: str
    start: int
    end: int
    object_kind: ObjectKind
    cluster_key: str


class ValidatedScenarioCluster(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    cluster_key: str
    canonical_name: str
    object_kind: ObjectKind
    aliases: tuple[str, ...]
    record_ids: tuple[int, ...]
    evidence_roots: tuple[str, ...]
    source_instances: tuple[str, ...]
    mention_count: int
    state: str
    constraint_conflicts: tuple[str, ...] = ()


class ScenarioAIReceipt(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    model_id: str
    prompt_version: str
    model_digest: str
    elapsed_ms: float
    provider_calls: int
    mentions: tuple[ValidatedScenarioMention, ...]
    clusters: tuple[ValidatedScenarioCluster, ...]
    rejected_proposals: tuple[str, ...]


class ScenarioAIMentionExtractor:
    def __init__(self, records: Sequence[ScenarioAIRecord], receipt: ScenarioAIReceipt) -> None:
        content_by_id = {item.record_id: item.content for item in records}
        proposals: dict[str, list[GenericMentionProposal]] = defaultdict(list)
        for mention in receipt.mentions:
            content = content_by_id[mention.record_id]
            proposals[content].append(
                GenericMentionProposal(
                    mention=Mention(
                        text=mention.surface,
                        start=mention.start,
                        end=mention.end,
                    ),
                    candidate_kinds=(mention.object_kind,),
                )
            )
        self._proposals = {
            content: tuple(sorted(items, key=lambda item: item.mention.start))
            for content, items in proposals.items()
        }

    @property
    def extractor_id(self) -> str:
        return "fyralis.scenario-ai-typed-mentions"

    @property
    def extractor_version(self) -> str:
        return "1"

    def extract(self, content: str) -> tuple[GenericMentionProposal, ...]:
        return self._proposals.get(content, ())


def resolve_scenario_with_luna(
    records: Sequence[ScenarioAIRecord],
    *,
    cannot_link_pairs: tuple[tuple[str, str], ...] = (),
    timeout_seconds: float = 180.0,
) -> ScenarioAIReceipt:
    if not records:
        raise ValueError("scenario AI requires at least one evidence record")
    schema = _strict_schema(ScenarioAIModelOutput.model_json_schema(mode="validation"))
    instructions = _instructions(records)
    model_digest = _digest(
        {
            "model": _MODEL,
            "prompt_version": _PROMPT_VERSION,
            "reasoning_effort": "low",
            "schema": schema,
        }
    )
    started = perf_counter()
    with tempfile.TemporaryDirectory(prefix="fyralis-scenario-ai-") as directory:
        workspace = Path(directory)
        schema_path = workspace / "output.schema.json"
        response_path = workspace / "output.json"
        schema_path.write_text(json.dumps(schema), encoding="utf-8")
        completed = subprocess.run(
            _command(workspace, schema_path, response_path),
            input=instructions,
            cwd=workspace,
            text=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            timeout=timeout_seconds,
            check=False,
        )
        if completed.returncode != 0:
            detail = completed.stderr.strip().splitlines()[-1:] or ["unknown Codex error"]
            raise RuntimeError(f"Luna scenario resolution failed: {detail[0]}")
        try:
            output = ScenarioAIModelOutput.model_validate_json(response_path.read_bytes())
        except (OSError, ValidationError) as error:
            raise RuntimeError("Luna returned an invalid scenario resolution response") from error
    mentions, clusters, rejected = _validate_output(records, output, cannot_link_pairs)
    return ScenarioAIReceipt(
        model_id=f"codex/{_MODEL}",
        prompt_version=_PROMPT_VERSION,
        model_digest=model_digest,
        elapsed_ms=round((perf_counter() - started) * 1_000, 3),
        provider_calls=1,
        mentions=mentions,
        clusters=clusters,
        rejected_proposals=rejected,
    )


def _instructions(records: Sequence[ScenarioAIRecord]) -> str:
    payload = [item.model_dump(mode="json") for item in records]
    return f"""You are the bounded entity-clustering stage of Fyralis.
Use only the evidence records below. Do not invent people, projects, systems, organizations,
documents, or aliases. Extract identity-bearing named mentions and group only mentions that refer
to the same real-world entity. Keep related entities separate: project vs component, organization
vs environment, document vs project, and similarly named people. Usernames or partial names may
join a full name only when the local evidence strongly supports it. Preserve historical identity
while ignoring changing
roles or status because those are state, not identity.

Be exhaustive about identity-bearing lowercase aliases: usernames, repository slugs, service names,
filenames, environment names, and contextual multiword aliases. A cluster must have at least one
mention. Include every supported alias occurrence, but do not turn generic words into entities when
their referent is not established by the record.

For each mention, return the exact case-sensitive surface copied from its record, the record_id, one
Object kind, and a stable opaque cluster_key. Return each cluster_key once with a concise canonical
name and the same Object kind. Do not extract dates, statuses, generic role words, pronouns, or
issue status phrases. Do not include reasoning or prose outside the structured response.

EVIDENCE RECORDS:
{json.dumps(payload, ensure_ascii=False, indent=2)}"""


def _validate_output(
    records: Sequence[ScenarioAIRecord],
    output: ScenarioAIModelOutput,
    cannot_link_pairs: tuple[tuple[str, str], ...],
) -> tuple[
    tuple[ValidatedScenarioMention, ...],
    tuple[ValidatedScenarioCluster, ...],
    tuple[str, ...],
]:
    record_by_id = {item.record_id: item for item in records}
    cluster_by_key = {item.cluster_key: item for item in output.clusters}
    rejected: list[str] = []
    expanded: list[ValidatedScenarioMention] = []
    occupied: dict[int, list[tuple[int, int]]] = defaultdict(list)
    ordered = sorted(output.mentions, key=lambda item: (-len(item.surface), item.record_id))
    seen_proposals: set[tuple[int, str, ObjectKind, str]] = set()
    for proposal in ordered:
        identity = (
            proposal.record_id,
            proposal.surface,
            proposal.object_kind,
            proposal.cluster_key,
        )
        if identity in seen_proposals:
            continue
        seen_proposals.add(identity)
        record = record_by_id.get(proposal.record_id)
        cluster = cluster_by_key.get(proposal.cluster_key)
        if record is None or cluster is None or cluster.object_kind != proposal.object_kind:
            rejected.append(f"invalid lineage for {proposal.surface!r}")
            continue
        matches = tuple(re.finditer(re.escape(proposal.surface), record.content))
        if not matches:
            rejected.append(
                f"surface absent from record {proposal.record_id}: {proposal.surface!r}"
            )
            continue
        for match in matches:
            span = (match.start(), match.end())
            if any(span[0] < end and start < span[1] for start, end in occupied[record.record_id]):
                continue
            occupied[record.record_id].append(span)
            expanded.append(
                ValidatedScenarioMention(
                    record_id=record.record_id,
                    surface=proposal.surface,
                    start=span[0],
                    end=span[1],
                    object_kind=proposal.object_kind,
                    cluster_key=proposal.cluster_key,
                )
            )
    expanded.sort(key=lambda item: (item.record_id, item.start, item.end))
    mentions_by_cluster: dict[str, list[ValidatedScenarioMention]] = defaultdict(list)
    for mention in expanded:
        mentions_by_cluster[mention.cluster_key].append(mention)
    validated_clusters: list[ValidatedScenarioCluster] = []
    for cluster in output.clusters:
        mentions = mentions_by_cluster.get(cluster.cluster_key, [])
        if not mentions:
            rejected.append(f"cluster without validated mentions: {cluster.cluster_key}")
            continue
        record_ids = tuple(sorted({item.record_id for item in mentions}))
        evidence_roots = tuple(
            sorted(
                {
                    f"{record_by_id[item].source_instance}:{record_by_id[item].source_item}"
                    for item in record_ids
                }
            )
        )
        source_instances = tuple(
            sorted({record_by_id[item].source_instance for item in record_ids})
        )
        aliases = tuple(sorted({item.surface for item in mentions}, key=str.casefold))
        alias_keys = {_phrase_key(item) for item in aliases}
        conflicts = tuple(
            f"{left} != {right}"
            for left, right in cannot_link_pairs
            if _phrase_key(left) in alias_keys and _phrase_key(right) in alias_keys
        )
        state = (
            "conflict"
            if conflicts
            else (
                "canonical"
                if len(evidence_roots) >= 3 and len(source_instances) >= 2
                else "provisional"
            )
        )
        validated_clusters.append(
            ValidatedScenarioCluster(
                cluster_key=cluster.cluster_key,
                canonical_name=cluster.canonical_name,
                object_kind=cluster.object_kind,
                aliases=aliases,
                record_ids=record_ids,
                evidence_roots=evidence_roots,
                source_instances=source_instances,
                mention_count=len(mentions),
                state=state,
                constraint_conflicts=conflicts,
            )
        )
    return tuple(expanded), tuple(validated_clusters), tuple(rejected)


def _command(workspace: Path, schema_path: Path, response_path: Path) -> tuple[str, ...]:
    bundled = Path.home() / ".codex" / "plugins" / ".plugin-appserver" / "codex"
    executable = shutil.which("codex") or (str(bundled) if bundled.is_file() else "codex")
    return (
        executable,
        "exec",
        "--ephemeral",
        "--ignore-user-config",
        "--ignore-rules",
        "--skip-git-repo-check",
        "--sandbox",
        "read-only",
        "--color",
        "never",
        "--enable",
        "code_mode",
        "--enable",
        "code_mode_only",
        "--disable",
        "shell_tool",
        "--disable",
        "unified_exec",
        "--disable",
        "apps",
        "--disable",
        "multi_agent",
        "--config",
        'approval_policy="never"',
        "--config",
        'web_search="disabled"',
        "--config",
        'shell_environment_policy.inherit="none"',
        "--model",
        _MODEL,
        "--config",
        'model_reasoning_effort="low"',
        "--cd",
        str(workspace),
        "--output-schema",
        str(schema_path),
        "--output-last-message",
        str(response_path),
        "-",
    )


def _strict_schema(value: object) -> object:
    if isinstance(value, list):
        return [_strict_schema(item) for item in value]
    if not isinstance(value, dict):
        return value
    strict = {key: _strict_schema(item) for key, item in value.items()}
    properties = strict.get("properties")
    if strict.get("type") == "object" and isinstance(properties, dict):
        strict["additionalProperties"] = False
        strict["required"] = list(properties)
    return strict


def _digest(value: object) -> str:
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


def _phrase_key(value: str) -> tuple[str, ...]:
    return tuple(sorted(re.findall(r"[a-z0-9]+", value.casefold())))
