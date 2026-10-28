"""Ground ordinary instructions, then persist exact host-issued work admission.

Resolvers may use native readers or a separately bounded interpreter. Their output
does not grant authority: a current installed policy builds and authorizes work.
No model, provider call, secret, background task or semantic store lives here.
"""

import hashlib
import json
import re
import unicodedata
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from typing import Annotated, Any, Literal

from psycopg import Connection
from psycopg.rows import dict_row
from pydantic import Field, TypeAdapter, model_validator

from fyralis.execution.contracts import Key, Text, WorkInput, WorkRequest
from fyralis.execution.preparation_contracts import (
    PreparationCommand,
    PreparationTemplate,
    PreparedCommand,
    preparation_digest,
)
from fyralis.execution.store import WorkConflict
from fyralis.foundation import AccessLabel, Contract, PrincipalContext, can_read

WorkKind = Literal["execute", "build_tool", "learn_demonstration", "maintain_outcome"]


class GroundedReference(Contract):
    """An exact native binding and the original source custody for its resolution."""

    key: Key
    connection_id: Key
    native_kind: Key
    native_id: Key
    canonical_id: Key | None = None
    revision: Key | None = None
    source_reference: Key
    source_version: Key
    access: AccessLabel


class GroundingResult(Contract):
    status: Literal["resolved", "needs_clarification", "denied"]
    policy_id: Key | None = None
    policy_version: Annotated[int, Field(ge=1)] | None = None
    references: Annotated[tuple[GroundedReference, ...], Field(max_length=64)] = ()
    question: Text | None = None

    @model_validator(mode="after")
    def coherent(self) -> "GroundingResult":
        if self.status == "resolved" and (
            not self.references
            or self.policy_id is None
            or self.policy_version is None
            or self.question is not None
        ):
            raise ValueError("Resolved work requires exact references and one installed policy")
        if self.status == "needs_clarification" and not self.question:
            raise ValueError("Ambiguous work requires an actionable clarification")
        if len({ref.key for ref in self.references}) != len(self.references):
            raise ValueError("Grounded reference keys must be unique")
        return self


class WorkPreparationNeeded(ValueError):
    """Request-scoped clarification/denial; never a mutable preparer-wide cache."""

    def __init__(self, result: GroundingResult):
        self.result = result
        super().__init__(result.question or "Current company work admission is unavailable")


class CompanyReferenceCandidate(Contract):
    """A native reader's candidate; context/defaults guide selection, never access."""

    reference: GroundedReference
    aliases: Annotated[tuple[Key, ...], Field(min_length=1, max_length=24)]
    context_ids: frozenset[str] = frozenset()
    is_default: bool = False


def _normalized(value: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


def _mentions(text: str, value: str) -> tuple[tuple[int, int], ...]:
    alias = re.escape(_normalized(value))
    return tuple((m.start(), m.end()) for m in re.finditer(r"(?<!\w)" + alias + r"(?!\w)", text))


class CompanyReferenceResolver:
    """Bounded exact directory grounding for case/person/destination-style slots.

    Native readers supply a small candidate set, currentness and evidenced defaults.
    Explicit mentions precede defaults; namesakes remain ambiguous without current
    case context. This intentionally does not infer recipients from arbitrary prose.
    More complex interpretations must first produce a clarified instruction.
    """

    def __init__(
        self,
        *,
        candidates: Callable[[PrincipalContext], tuple[CompanyReferenceCandidate, ...]],
        current: Callable[[PrincipalContext, GroundedReference], bool],
        policy_id: str,
        policy_version: int,
        kind: WorkKind,
        required_keys: tuple[str, ...] = ("case", "person", "destination"),
        context_ids: Callable[[PrincipalContext, str, str], frozenset[str]] = lambda p, m, o: (
            frozenset()
        ),
    ):
        if not required_keys or len(set(required_keys)) != len(required_keys):
            raise ValueError("Reference slots must be nonempty and unique")
        self.candidates, self.current = candidates, current
        self.policy_id, self.policy_version, self.kind = policy_id, policy_version, kind
        self.required_keys, self.context_ids = required_keys, context_ids

    def __call__(
        self, principal: PrincipalContext, message: str, outcome: str, kind: str
    ) -> GroundingResult:
        if kind != self.kind:
            return GroundingResult(status="denied")
        candidates = self.candidates(principal)
        if len(candidates) > 256:
            raise ValueError("Native reference search must narrow its candidates before grounding")
        if len(message) > 16000 or len(outcome) > 4000:
            raise ValueError("Grounding instruction exceeds its bounded input")
        # Outcome is a model interpretation; only the actual instruction supplies
        # explicit identity mentions. Current conversation context is separately read.
        text = _normalized(message)
        context = self.context_ids(principal, message, outcome)
        chosen: list[GroundedReference] = []
        for key in self.required_keys:
            options = tuple(
                item
                for item in candidates
                if item.reference.key == key and can_read(item.reference.access, principal)
            )
            destination = (
                re.search(
                    r"\b(?:via|using|through|over|by|on|send (?:an? )?)\s*"
                    r"(email|e-mail|slack|microsoft teams|teams|sms|whatsapp)\b",
                    text,
                )
                if key == "destination"
                else None
            )
            selected = self._select(
                destination.group(1) if destination else text,
                options,
                context,
                allow_defaults=destination is None,
            )
            # No stale/withdrawn source can silently fall back to another recipient.
            if len(selected) != 1 or not self.current(principal, selected[0].reference):
                return GroundingResult(
                    status="needs_clarification",
                    question=f"Specify the current {key}; its identity is missing or ambiguous.",
                )
            ref = selected[0].reference
            chosen.append(ref)
            # Later slots (e.g. destination) must prefer the explicitly selected person
            # over the case owner's default. Context is replaced at each precise step.
            context = frozenset({ref.native_id, *(x for x in (ref.canonical_id,) if x is not None)})
        return GroundingResult(
            status="resolved",
            policy_id=self.policy_id,
            policy_version=self.policy_version,
            references=tuple(chosen),
        )

    @staticmethod
    def _select(
        text: str,
        options: tuple[CompanyReferenceCandidate, ...],
        context: frozenset[str],
        *,
        allow_defaults: bool = True,
    ) -> tuple[CompanyReferenceCandidate, ...]:
        exact = tuple(
            item
            for item in options
            if _mentions(text, item.reference.native_id)
            or (
                item.reference.canonical_id is not None
                and _mentions(text, item.reference.canonical_id)
            )
        )
        spans = [
            (item, start, end)
            for item in options
            for alias in item.aliases
            for start, end in _mentions(text, alias)
        ]
        explicit = exact or tuple(
            item
            for item in options
            if any(
                candidate == item
                and not any(
                    outer_start <= start
                    and end <= outer_end
                    and (outer_start, outer_end) != (start, end)
                    for _, outer_start, outer_end in spans
                )
                for candidate, start, end in spans
            )
        )
        if len(explicit) == 1:
            return explicit
        if explicit:
            contextual = tuple(item for item in explicit if item.context_ids & context)
            return contextual if len(contextual) == 1 else explicit
        if not allow_defaults:
            return ()
        contextual_defaults = tuple(
            item for item in options if item.is_default and item.context_ids & context
        )
        if contextual_defaults:
            return contextual_defaults
        return tuple(item for item in options if item.is_default and not item.context_ids)


References = tuple[GroundedReference, ...]


class PreparationEnvelope(Contract):
    """Issued preparation snapshot in the existing admission journal, not new truth."""

    format_version: Literal[1] = 1
    command: PreparationCommand
    references: References = ()
    inputs: tuple[WorkInput, ...] = ()
    template: PreparationTemplate


def admission_references(raw: str) -> References:
    """Retain immutable legacy array decoding alongside the explicit new envelope."""
    if isinstance(json.loads(raw), list):
        return TypeAdapter(References).validate_json(raw)
    return PreparationEnvelope.model_validate_json(raw).references


BuildWork = Callable[[PrincipalContext, str, str, str, References], WorkRequest]
AuthorizeWork = Callable[[PrincipalContext, WorkRequest, References], bool]
ResolveWork = Callable[[PrincipalContext, str, str, str], GroundingResult]


@dataclass(frozen=True)
class GroundedWorkPolicy:
    """Trusted host code owns resource/check/tool/limit construction and rechecking.

    ``authorize`` must read current native authority and resource bindings. A policy
    version change withdraws its old admissions. A demonstration cannot install one.
    """

    policy_id: str
    version: int
    kind: WorkKind
    build: BuildWork
    authorize: AuthorizeWork

    def __post_init__(self) -> None:
        if not self.policy_id or len(self.policy_id) > 200 or self.version < 1:
            raise ValueError("An installed policy needs a stable identity and positive version")


def instruction_digest(message: str, outcome: str, kind: str) -> str:
    # Keep this identical to WorkService.prepare_intent's original instruction binding.
    return hashlib.sha256(
        json.dumps([message, outcome, kind], separators=(",", ":")).encode()
    ).hexdigest()


class GroundedWorkAdmission:
    def __init__(
        self,
        connect: Callable[[], Connection[Any]],
        *,
        policies: Callable[[PrincipalContext], tuple[GroundedWorkPolicy, ...]] = lambda p: (),
        resolve: ResolveWork = lambda p, m, o, k: GroundingResult(status="denied"),
        authorize_command: Callable[
            [PrincipalContext, WorkRequest, PreparationEnvelope, str, int], bool
        ]
        | None = None,
    ):
        self.connect, self.policies, self.resolve = connect, policies, resolve
        self.authorize_command = authorize_command

    def selected_command(
        self, principal: PrincipalContext, command: PreparationCommand
    ) -> PreparationCommand | None:
        """Recover selection before consulting a changed catalog or company defaults."""
        row = self._load(principal, command_id=command.command_id)
        if row is None:
            return None
        request = WorkRequest.model_validate_json(row["request_json"])
        if request.preparation_version != 1:
            raise WorkConflict("This command belongs to a retained legacy preparation")
        envelope = PreparationEnvelope.model_validate_json(row["references_json"])
        original = envelope.command
        proposed = command.model_copy(update={"selection": original.selection})
        if proposed != original or (
            command.selection is not None and command.selection != original.selection
        ):
            raise WorkConflict("This command already names different preparation values")
        self._recover(principal, row, preparation_digest(original))
        return original

    def recover_command(
        self, principal: PrincipalContext, command: PreparationCommand
    ) -> PreparedCommand | None:
        row = self._load(principal, command_id=command.command_id)
        if row is None:
            return None
        request = self._recover(principal, row, preparation_digest(command))
        if request.preparation_version != 1:
            raise WorkConflict("This command belongs to a retained legacy preparation")
        envelope = PreparationEnvelope.model_validate_json(row["references_json"])
        if envelope.command != command:
            raise WorkConflict("Stored preparation does not match the complete command")
        return PreparedCommand(request, envelope.inputs)

    def issue_command(
        self,
        principal: PrincipalContext,
        command: PreparationCommand,
        request: WorkRequest,
        envelope: PreparationEnvelope,
        *,
        policy_id: str,
        policy_version: int,
    ) -> PreparedCommand:
        if (
            request.command_id != command.command_id
            or request.outcome != command.outcome
            or request.admission_id is not None
            or request.instruction_digest is not None
            or request.preparation_version != 1
            or not request.planning_required
            or request.resource_ids is None
            or envelope.command != command
        ):
            raise ValueError("Generic admission requires exact scoped planned preparation")
        request = request.model_copy(
            update={
                "admission_id": "admission:" + uuid.uuid4().hex,
                "instruction_digest": preparation_digest(command),
            }
        )
        if self.authorize_command is None or not self.authorize_command(
            principal, request, envelope, policy_id, policy_version
        ):
            raise PermissionError("Current native authority does not cover preparation")
        with self.connect() as conn:
            conn.execute(
                "INSERT INTO tool_execution.work_admissions "
                "(tenant_id,principal_id,admission_id,command_id,instruction_digest,"
                "policy_id,policy_version,kind,request_json,references_json) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                (
                    str(principal.tenant_id),
                    str(principal.principal_id),
                    request.admission_id,
                    command.command_id,
                    request.instruction_digest,
                    policy_id,
                    policy_version,
                    command.kind,
                    request.model_dump_json(),
                    envelope.model_dump_json(),
                ),
            )
        recovered = self.recover_command(principal, command)
        if recovered is None:
            raise WorkConflict("Preparation admission was not persisted")
        return recovered

    def command_envelope(
        self, principal: PrincipalContext, request: WorkRequest
    ) -> PreparationEnvelope:
        row = self._load(principal, admission_id=request.admission_id)
        if (
            row is None
            or request.preparation_version != 1
            or not self._authorized(principal, request, row)
        ):
            raise PermissionError("Preparation snapshot is no longer authorized")
        return PreparationEnvelope.model_validate_json(row["references_json"])

    def explain(
        self, principal: PrincipalContext, message: str, outcome: str, kind: str
    ) -> GroundingResult:
        """Return clarification or grounded references without issuing executable work."""
        result = self.resolve(principal, message, outcome, kind)
        if any(not can_read(ref.access, principal) for ref in result.references):
            return GroundingResult(status="denied")
        if result.status == "resolved" and self._policy(principal, result, kind) is None:
            return GroundingResult(status="denied")
        return result

    def _policy(
        self, principal: PrincipalContext, result: GroundingResult, kind: str
    ) -> GroundedWorkPolicy | None:
        matching = [
            policy
            for policy in self.policies(principal)
            if policy.policy_id == result.policy_id
            and policy.version == result.policy_version
            and policy.kind == kind
        ]
        return matching[0] if len(matching) == 1 else None

    def _load(
        self,
        principal: PrincipalContext,
        *,
        command_id: str | None = None,
        admission_id: str | None = None,
    ) -> dict[str, Any] | None:
        field, identity = (
            ("command_id", command_id) if command_id is not None else ("admission_id", admission_id)
        )
        with self.connect() as conn, conn.cursor(row_factory=dict_row) as cursor:
            return cursor.execute(
                "SELECT * FROM tool_execution.work_admissions "
                f"WHERE tenant_id=%s AND principal_id=%s AND {field}=%s",
                (str(principal.tenant_id), str(principal.principal_id), identity),
            ).fetchone()

    def __call__(
        self, principal: PrincipalContext, command_id: str, message: str, outcome: str, kind: str
    ) -> WorkRequest | None:
        result = self.prepare_result(principal, command_id, message, outcome, kind)
        return result if isinstance(result, WorkRequest) else None

    def prepare_result(
        self, principal: PrincipalContext, command_id: str, message: str, outcome: str, kind: str
    ) -> WorkRequest | GroundingResult:
        """Resolve once and return either exact issued work or its targeted correction."""
        digest = instruction_digest(message, outcome, kind)
        previous = self._load(principal, command_id=command_id)
        if previous is not None:
            return self._recover(principal, previous, digest)
        result = self.explain(principal, message, outcome, kind)
        if result.status != "resolved":
            return result
        policy = self._policy(principal, result, kind)
        if policy is None:
            return GroundingResult(status="denied")
        request = policy.build(principal, command_id, message, outcome, result.references)
        if (
            request.command_id != command_id
            or request.outcome != outcome
            or request.resource_ids is None
            or request.admission_id is not None
            or request.instruction_digest is not None
            or not request.planning_required
        ):
            raise ValueError(
                "Grounded policies must issue scoped planned work for this instruction"
            )
        request = request.model_copy(
            update={
                "admission_id": "admission:" + uuid.uuid4().hex,
                "instruction_digest": digest,
            }
        )
        if not policy.authorize(principal, request, result.references):
            return GroundingResult(status="denied")
        # Only this issuer writes admission rows. An untrusted submitter cannot create a
        # row or change a stored request. Concurrent preparation recovers the first issue.
        with self.connect() as conn:
            conn.execute(
                "INSERT INTO tool_execution.work_admissions "
                "(tenant_id,principal_id,admission_id,command_id,instruction_digest,"
                "policy_id,policy_version,kind,request_json,references_json) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                (
                    str(principal.tenant_id),
                    str(principal.principal_id),
                    request.admission_id,
                    command_id,
                    digest,
                    policy.policy_id,
                    policy.version,
                    policy.kind,
                    request.model_dump_json(),
                    TypeAdapter(References).dump_json(result.references).decode(),
                ),
            )
        issued = self._load(principal, command_id=command_id)
        if issued is None:
            raise WorkConflict("Grounded admission was not persisted")
        return self._recover(principal, issued, digest)

    def _recover(
        self, principal: PrincipalContext, row: dict[str, Any], digest: str
    ) -> WorkRequest:
        if row["instruction_digest"] != digest:
            raise WorkConflict("This command already names a different grounded instruction")
        request = WorkRequest.model_validate_json(row["request_json"])
        if not self._authorized(principal, request, row):
            raise PermissionError("Grounded work policy or source authority has changed")
        return request

    def _authorized(
        self, principal: PrincipalContext, request: WorkRequest, row: dict[str, Any]
    ) -> bool:
        if request != WorkRequest.model_validate_json(row["request_json"]):
            return False
        references = admission_references(row["references_json"])
        if any(not can_read(ref.access, principal) for ref in references):
            return False
        if request.preparation_version == 1:
            envelope = PreparationEnvelope.model_validate_json(row["references_json"])
            return (
                row["instruction_digest"] == preparation_digest(envelope.command)
                and self.authorize_command is not None
                and self.authorize_command(
                    principal, request, envelope, row["policy_id"], row["policy_version"]
                )
            )
        matching = [
            policy
            for policy in self.policies(principal)
            if policy.policy_id == row["policy_id"]
            and policy.version == row["policy_version"]
            and policy.kind == row["kind"]
        ]
        return len(matching) == 1 and matching[0].authorize(principal, request, references)

    def authorize(self, principal: PrincipalContext, request: WorkRequest) -> bool:
        if request.admission_id is None:
            return False
        row = self._load(principal, admission_id=request.admission_id)
        return row is not None and self._authorized(principal, request, row)

    def references(self, principal: PrincipalContext, request: WorkRequest) -> References:
        """Read issued bindings only after current native policy and source checks."""
        if request.admission_id is None:
            raise PermissionError("This request has no grounded admission")
        row = self._load(principal, admission_id=request.admission_id)
        if row is None or not self._authorized(principal, request, row):
            raise PermissionError("Grounded references are no longer authorized")
        return admission_references(row["references_json"])

    def labels(self, principal: PrincipalContext, request: WorkRequest) -> tuple[AccessLabel, ...]:
        return tuple(dict.fromkeys(ref.access for ref in self.references(principal, request)))
