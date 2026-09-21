from __future__ import annotations

import hashlib
import json
import math
import re
import unicodedata
import urllib.error
import urllib.request
from collections import Counter
from collections.abc import Callable
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError

from fyralis.entity_resolution.api import GenericMentionExtractor
from fyralis.entity_resolution.extraction import RuleBasedEnglishMentionExtractor
from fyralis.entity_resolution.types import GenericMentionProposal
from fyralis.objects import Mention, ObjectKind

_MAX_CONTENT_CHARACTERS = 100_000
_MAX_ENTITIES = 256
_DEFAULT_LABELS = (
    "person",
    "organization",
    "project",
    "software system",
    "document",
)
_ASCII_HANDLE = re.compile(r"(?<![\w@])@[A-Za-z0-9][A-Za-z0-9_.-]{1,63}")
_IDENTITY_SLUG = re.compile(
    r"(?<![\w/])(?=[a-z0-9][a-z0-9._/-]{2,79}\b)(?:[a-z0-9]+[-_/])+[a-z0-9._/-]+"
)
_FILENAME = re.compile(r"(?<![\w/])[\w.-]+\.(?:md|pdf|docx?|txt|rst)(?!\w)", re.UNICODE)
_TOKEN = re.compile(r"\w+", re.UNICODE)
_SLUG_CONTEXT = re.compile(
    r"\b(?:api|app|backend|frontend|repo(?:sitory)?|service|system|web)\b", re.IGNORECASE
)
_FIELD_LABELS = frozenset(
    {
        "approval",
        "approved",
        "are",
        "assignee",
        "author",
        "dependencies",
        "description",
        "done",
        "does",
        "final",
        "engineering",
        "launch",
        "product",
        "ready",
        "related",
        "reporter",
        "reviewer",
        "status",
        "title",
        "yes",
    }
)
_PERSON_ROLE = re.compile(
    r"(?:assignee|author|by|owner|reporter|reviewer)\s*:\s*$", re.IGNORECASE
)
_SYSTEM_WORDS = frozenset(
    {"api", "app", "backend", "checkout", "engine", "frontend", "portal", "repository", "service"}
)
_DOCUMENT_WORDS = frozenset(
    {"architecture", "brief", "document", "memo", "note", "report", "specification"}
)
_PROJECT_WORDS = frozenset(
    {"initiative", "pay", "payments", "platform", "product", "program", "project"}
)
_ORGANIZATION_WORDS = frozenset(
    {"company", "corp", "corporation", "foundation", "group", "inc", "labs", "systems"}
)
_NON_ENTITY_ACRONYMS = frozenset({"CI", "PR"})


class GlinerTransportError(RuntimeError):
    pass


class _GlinerEntity(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    text: str = Field(min_length=1)
    start: int = Field(ge=0)
    end: int = Field(gt=0)
    label: str = Field(min_length=1)
    score: float = Field(ge=0.0, le=1.0)


_GLINER_RESPONSE = TypeAdapter(tuple[_GlinerEntity, ...])


class GlinerHttpMentionExtractor:
    """Bounded provider-neutral adapter for a deployed GLiNER inference service."""

    def __init__(
        self,
        endpoint: str,
        *,
        model_id: str,
        model_version: str,
        labels: tuple[str, ...] = _DEFAULT_LABELS,
        threshold: float = 0.55,
        timeout_seconds: float = 10.0,
        opener: Callable[..., Any] | None = None,
    ) -> None:
        if not endpoint.startswith(("http://", "https://")):
            raise ValueError("GLiNER endpoint must be HTTP(S)")
        if not model_id.strip() or not model_version.strip():
            raise ValueError("GLiNER model identity cannot be blank")
        if not labels or len(set(labels)) != len(labels):
            raise ValueError("GLiNER labels must be non-empty and unique")
        if not 0.0 <= threshold <= 1.0:
            raise ValueError("GLiNER threshold must be within [0, 1]")
        if timeout_seconds <= 0:
            raise ValueError("GLiNER timeout must be positive")
        self._endpoint = endpoint
        self._model_id = model_id
        self._model_version = model_version
        self._labels = labels
        self._threshold = threshold
        self._timeout_seconds = timeout_seconds
        self._opener = opener or urllib.request.urlopen

    @property
    def extractor_id(self) -> str:
        return f"gliner-http/{self._model_id}"

    @property
    def extractor_version(self) -> str:
        return self._model_version

    def extract(self, content: str) -> tuple[GenericMentionProposal, ...]:
        if len(content) > _MAX_CONTENT_CHARACTERS:
            raise GlinerTransportError("GLiNER content exceeds the bounded request size")
        body = json.dumps(
            {
                "text": content,
                "labels": self._labels,
                "threshold": self._threshold,
            },
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
        request = urllib.request.Request(
            self._endpoint,
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with self._opener(request, timeout=self._timeout_seconds) as response:
                payload = response.read()
        except (OSError, TimeoutError, urllib.error.URLError) as error:
            raise GlinerTransportError("GLiNER inference transport failed") from error
        try:
            raw = json.loads(payload)
            values = raw["entities"] if isinstance(raw, dict) else raw
            entities = _GLINER_RESPONSE.validate_python(values)
        except (json.JSONDecodeError, KeyError, TypeError, ValidationError) as error:
            raise GlinerTransportError("GLiNER inference response is invalid") from error
        if len(entities) > _MAX_ENTITIES:
            raise GlinerTransportError("GLiNER inference exceeds the entity bound")
        proposals: list[GenericMentionProposal] = []
        for entity in sorted(entities, key=lambda item: (item.start, -item.end, item.label)):
            if entity.end > len(content) or content[entity.start : entity.end] != entity.text:
                raise GlinerTransportError("GLiNER entity span does not match canonical content")
            kind = _kind_for_label(entity.label)
            if kind is None:
                continue
            proposals.append(
                GenericMentionProposal(
                    mention=Mention(text=entity.text, start=entity.start, end=entity.end),
                    candidate_kinds=(kind,),
                )
            )
        return tuple(proposals)


class UnicodeIdentityMentionExtractor:
    """Provider-free multilingual fallback for names, handles, slugs and documents."""

    def __init__(self) -> None:
        self._proper_names = RuleBasedEnglishMentionExtractor()

    @property
    def extractor_id(self) -> str:
        return "fyralis.unicode-identity-fallback"

    @property
    def extractor_version(self) -> str:
        return "1"

    def extract(self, content: str) -> tuple[GenericMentionProposal, ...]:
        proposals = [
            GenericMentionProposal(
                mention=item.mention,
                candidate_kinds=kinds,
            )
            for item in self._proper_names.extract(content)
            if (kinds := _fallback_kinds(content, item)) is not None
        ]
        occupied = [(item.mention.start, item.mention.end) for item in proposals]
        for pattern, kind in (
            (_ASCII_HANDLE, ObjectKind.PERSON),
            (_FILENAME, ObjectKind.DOCUMENT),
            (_IDENTITY_SLUG, ObjectKind.SYSTEM),
        ):
            for match in pattern.finditer(content):
                span = (match.start(), match.end())
                if any(span[0] < end and start < span[1] for start, end in occupied):
                    continue
                if kind == ObjectKind.SYSTEM and not _slug_is_identity(content, span):
                    continue
                proposals.append(
                    GenericMentionProposal(
                        mention=Mention(text=match.group(0), start=span[0], end=span[1]),
                        candidate_kinds=(kind,),
                    )
                )
                occupied.append(span)
        proposals.sort(key=lambda item: (item.mention.start, item.mention.end))
        if len(proposals) > _MAX_ENTITIES:
            raise ValueError("generic extraction exceeds the observation limit")
        return tuple(proposals)


class ResilientGenericMentionExtractor:
    """Use configured GLiNER first and fail closed to deterministic extraction."""

    def __init__(
        self,
        primary: GenericMentionExtractor | None,
        fallback: GenericMentionExtractor | None = None,
    ) -> None:
        self._primary = primary
        self._fallback = fallback or UnicodeIdentityMentionExtractor()

    @property
    def extractor_id(self) -> str:
        primary = "disabled" if self._primary is None else self._primary.extractor_id
        return f"fyralis.resilient-generic[{primary}|{self._fallback.extractor_id}]"

    @property
    def extractor_version(self) -> str:
        primary = "0" if self._primary is None else self._primary.extractor_version
        return f"1:{primary}:{self._fallback.extractor_version}"

    def extract(self, content: str) -> tuple[GenericMentionProposal, ...]:
        if self._primary is None:
            return self._fallback.extract(content)
        try:
            return self._primary.extract(content)
        except GlinerTransportError:
            return self._fallback.extract(content)


class HashingEntityEmbeddingTransport:
    """Deterministic bounded character-ngram embeddings for candidate recall."""

    def __init__(self, dimensions: int = 256) -> None:
        if not 64 <= dimensions <= 2_048:
            raise ValueError("hashing embedding dimensions must be between 64 and 2048")
        self._dimensions = dimensions
        self._model_digest = hashlib.sha256(
            f"fyralis-hashing-character-ngram-v1:{dimensions}".encode()
        ).hexdigest()

    @property
    def model_id(self) -> str:
        return "fyralis-hashing-character-ngram"

    @property
    def model_digest(self) -> str:
        return self._model_digest

    @property
    def dimensions(self) -> int:
        return self._dimensions

    def embed(self, texts: tuple[str, ...]) -> tuple[tuple[float, ...], ...]:
        return tuple(self._embed_one(text) for text in texts)

    def _embed_one(self, text: str) -> tuple[float, ...]:
        normalized = " ".join(_TOKEN.findall(unicodedata.normalize("NFKC", text).casefold()))
        features = Counter[str]()
        padded = f"  {normalized}  "
        for size in (2, 3, 4):
            features.update(padded[index : index + size] for index in range(len(padded) - size + 1))
        vector = [0.0] * self._dimensions
        for feature, count in features.items():
            digest = hashlib.sha256(feature.encode("utf-8")).digest()
            index = int.from_bytes(digest[:4], "big") % self._dimensions
            sign = 1.0 if digest[4] & 1 else -1.0
            vector[index] += sign * count
        norm = math.sqrt(sum(value * value for value in vector))
        if norm == 0:
            return tuple(vector)
        return tuple(value / norm for value in vector)


def _kind_for_label(label: str) -> ObjectKind | None:
    normalized = label.strip().casefold().replace("_", " ")
    return {
        "person": ObjectKind.PERSON,
        "organization": ObjectKind.ORGANIZATION,
        "project": ObjectKind.PROJECT,
        "software": ObjectKind.SYSTEM,
        "software system": ObjectKind.SYSTEM,
        "system": ObjectKind.SYSTEM,
        "document": ObjectKind.DOCUMENT,
    }.get(normalized)


def _slug_is_identity(content: str, span: tuple[int, int]) -> bool:
    value = content[span[0] : span[1]]
    if "/" in value or value.endswith(("-api", "-app", "-service", "-web")):
        return True
    window = content[max(0, span[0] - 32) : min(len(content), span[1] + 32)]
    return _SLUG_CONTEXT.search(window) is not None


def _fallback_kinds(
    content: str,
    proposal: GenericMentionProposal,
) -> tuple[ObjectKind, ...] | None:
    mention = proposal.mention
    surface = unicodedata.normalize("NFKC", mention.text).strip()
    normalized = surface.casefold().rstrip(".")
    if normalized in _FIELD_LABELS:
        return None
    if surface in _NON_ENTITY_ACRONYMS:
        return None
    words = _TOKEN.findall(normalized)
    if not words:
        return None
    before = content[max(0, mention.start - 80) : mention.start]
    after = content[mention.end : min(len(content), mention.end + 80)]
    last = words[-1]
    if after.lstrip().startswith(":") or _PERSON_ROLE.search(before):
        return (ObjectKind.PERSON,)
    if last in _DOCUMENT_WORDS:
        return (ObjectKind.DOCUMENT,)
    if last in _ORGANIZATION_WORDS:
        return (ObjectKind.ORGANIZATION,)
    if last in _SYSTEM_WORDS or normalized in {"api", "ui"}:
        return (ObjectKind.SYSTEM,)
    if len(proposal.candidate_kinds) < len(ObjectKind):
        return proposal.candidate_kinds
    if last in _PROJECT_WORDS:
        return (ObjectKind.PROJECT,)
    if len(words) in {2, 3} and after.lstrip().casefold().startswith(
        ("approved", "has approved", "owns", "reviewed", "was ")
    ):
        return (ObjectKind.PERSON,)
    if re.fullmatch(r"[A-Z]{2,8}", surface):
        return (ObjectKind.PROJECT,)
    nearby = f"{before} {after}".casefold()
    if after.lstrip().casefold().startswith(("is ready", "is on track", "launch")):
        return (ObjectKind.PROJECT,)
    if re.search(r"\b(?:platform|product|program|project)\b", nearby):
        return (ObjectKind.PROJECT,)
    return None
