"""Work investigates through native Retrieval; saved Work results own selection custody."""

from collections.abc import Callable, Mapping
from typing import Annotated, cast

from pydantic import Field, model_validator

from fyralis.evidence import Evidence, EvidenceLedger
from fyralis.execution import WorkFrame
from fyralis.execution.runner import operation_id
from fyralis.foundation import AccessLabel, Contract, EvidenceId, PrincipalContext, RunId
from fyralis.memory import MemoryLedger, Proposition
from fyralis.retrieval import (
    BootstrapMode,
    PostgresRetrieval,
    RetrievalBudget,
    RetrievalError,
    RetrievalSnapshot,
    SearchAnchorSet,
    SearchRequest,
)
from fyralis.tools import ToolBinding, ToolContext, ToolRef, ToolRejected, ToolResource

SEARCH = ToolRef(tool_id="fyralis.company.search", version=1)
SOURCE = ToolRef(tool_id="fyralis.company.source", version=1)
Key = Annotated[str, Field(min_length=1, max_length=200)]


class KnowledgeSearchInput(Contract):
    work_id: Key
    resource_id: Key
    questions: Annotated[
        tuple[Annotated[str, Field(min_length=1, max_length=1000)], ...],
        Field(min_length=1, max_length=4),
    ]


class KnowledgeSearchOutput(Contract):
    """Frozen discovery and original provenance; never proof of global absence."""

    snapshot: RetrievalSnapshot
    evidence: tuple[Evidence, ...]
    propositions: tuple[Proposition, ...]
    omissions: tuple[str, ...]
    truncated: bool
    # No unlabelled Object/source display metadata is projected into an execution result.
    # Original source locators and exact revisions live on each native Evidence record.


class KnowledgeSourceInput(Contract):
    work_id: Key
    resource_id: Key
    search_command_id: Key | None = Field(default=None, exclude_if=lambda value: value is None)
    source_input_key: Key | None = Field(default=None, exclude_if=lambda value: value is None)
    source_locator: Annotated[
        str,
        Field(
            min_length=1,
            max_length=1000,
            description=(
                "Choose an exact locator from this Work's confirmed search or native original "
                "input; a rank is not a factual selection."
            ),
        ),
    ]
    offset: Annotated[int, Field(ge=0)] = 0

    @model_validator(mode="after")
    def issued_origin(self) -> "KnowledgeSourceInput":
        if (self.search_command_id is None) == (self.source_input_key is None):
            raise ValueError("Choose exactly one confirmed search or native original input")
        return self


class KnowledgeSourceOutput(Contract):
    snapshot: RetrievalSnapshot
    source_locator: Annotated[str, Field(min_length=1, max_length=1000)]
    offset: Annotated[int, Field(ge=0)]
    total_records: Annotated[int, Field(ge=1)]
    next_offset: Annotated[int, Field(ge=1)] | None
    complete: bool = False
    scope_access: AccessLabel | None = None
    scope_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")] | None = None
    evidence: tuple[Evidence, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def complete_page(self) -> "KnowledgeSourceOutput":
        end = self.offset + len(self.evidence)
        if end > self.total_records or self.next_offset != (
            end if end < self.total_records else None
        ):
            raise ValueError("Source continuation must follow complete delivered originals")
        if len({i.evidence_id for i in self.evidence}) != len(self.evidence):
            raise ValueError("Source page originals must be unique")
        return self


def knowledge_bindings(
    retrieval: PostgresRetrieval,
    evidence: EvidenceLedger,
    memory: MemoryLedger,
    *,
    connection_id: str,
    scopes: Mapping[str, AccessLabel],
    read_work: Callable[[PrincipalContext, str], WorkFrame],
) -> tuple[ToolBinding, ...]:
    """Registration issues no grants. Each configured scope is native company-read authority."""
    allowed = dict(scopes)

    def resolve(ctx: ToolContext, value: Contract) -> tuple[ToolResource, ...]:
        args = cast(KnowledgeSearchInput | KnowledgeSourceInput, value)
        if operation_id(args.work_id, ctx.command_id) != ctx.command_id:
            raise ToolRejected("work_scope_denied", "Use this Work's original work_id.")
        label = allowed.get(args.resource_id)
        if label is None:
            raise ToolRejected("knowledge_scope_denied", "Select an installed company-read scope.")
        return (
            ToolResource(
                connection_id=connection_id, resource_id=args.resource_id, role="input", label=label
            ),
        )

    def labels(ctx: ToolContext, args: Contract, value: Contract) -> tuple[AccessLabel, ...]:
        output = cast(KnowledgeSearchOutput | KnowledgeSourceOutput, value)
        for item in output.evidence:
            if evidence.get(ctx.principal.tenant_id, item.evidence_id, ctx.principal) != item:
                raise ToolRejected(
                    "source_unavailable", "Search again under current source permissions."
                )
        if isinstance(output, KnowledgeSourceOutput) and output.scope_access is None:
            raise ToolRejected(
                "source_unavailable", "Reissue the source with native complete-scope restrictions."
            )
        props = output.propositions if isinstance(output, KnowledgeSearchOutput) else ()
        for prop in props:
            if (
                memory.get(
                    ctx.principal.tenant_id,
                    prop.proposition_id,
                    ctx.principal,
                    as_of=output.snapshot.frozen_at,
                )
                != prop
            ):
                raise ToolRejected(
                    "state_unavailable", "Search again under current State permissions."
                )
        return tuple(
            dict.fromkeys(
                (
                    *(i.candidate.access for i in output.evidence),
                    *(i.access for i in props),
                    *((output.scope_access,) if isinstance(output, KnowledgeSourceOutput) else ()),
                )
            )
        )

    def search(ctx: ToolContext, value: Contract) -> KnowledgeSearchOutput:
        args = cast(KnowledgeSearchInput, value)
        snapshot = retrieval.freeze_snapshot(
            ctx.principal.tenant_id, ctx.principal, RunId(ctx.command_id)
        )
        result = retrieval.search(
            ctx.principal.tenant_id,
            ctx.principal,
            SearchRequest(
                questions=args.questions,
                snapshot=snapshot,
                anchors=SearchAnchorSet(mode=BootstrapMode.ANSWER),
                budget=RetrievalBudget(max_results=12, max_characters=24000),
            ),
        )
        exposed = retrieval.expose(ctx.principal.tenant_id, ctx.principal, result.results)
        originals = tuple(
            evidence.get(ctx.principal.tenant_id, i.evidence_id, ctx.principal)
            for i in exposed.evidence
        )
        props = tuple(
            memory.get(
                ctx.principal.tenant_id, i.proposition_id, ctx.principal, as_of=snapshot.frozen_at
            )
            for i in exposed.propositions
        )
        if any(i is None for i in (*originals, *props)):
            raise ToolRejected("source_unavailable", "Search again after source access changed.")
        return KnowledgeSearchOutput(
            snapshot=snapshot,
            evidence=tuple(i for i in originals if i is not None),
            propositions=tuple(i for i in props if i is not None),
            omissions=result.coverage_limitations.omissions,
            truncated=result.coverage_limitations.truncated,
        )

    def source(ctx: ToolContext, value: Contract) -> KnowledgeSourceOutput:
        args = cast(KnowledgeSourceInput, value)
        frame = read_work(ctx.principal, args.work_id)
        if args.source_input_key is not None:
            from fyralis.app.goal_source_packet import OriginalReadManifest, original_source_input

            item = next((i for i in frame.inputs if i.key == args.source_input_key), None)
            try:
                if item is None or item.kind != "evidence":
                    raise ValueError("Missing original")
                manifest = OriginalReadManifest.model_validate_json(item.content_json)
                original_evidence = evidence.get(
                    ctx.principal.tenant_id, EvidenceId(item.reference), ctx.principal
                )
                if (
                    original_evidence is None
                    or manifest.read_route.resource_id != args.resource_id
                    or manifest.read_route.source_tool != SOURCE
                    or original_evidence.candidate.source_locator != args.source_locator
                    or original_source_input(
                        manifest.next_run_id, original_evidence, read_route=manifest.read_route
                    )
                    != item
                ):
                    raise ValueError("Original identity differs")
            except (ValueError, TypeError):
                raise ToolRejected(
                    "unissued_source",
                    "Choose an exact native original input in this Work and scope.",
                ) from None
            head = evidence.head(
                ctx.principal.tenant_id,
                original_evidence.candidate.source_instance_id,
                original_evidence.candidate.source_item_key,
            )
            if head is None or head.evidence_id != original_evidence.evidence_id:
                raise ToolRejected(
                    "source_input_stale", "Reassess the intervention against the changed original."
                )
            # Pinned input custody permits this direct read without forcing a large original
            # through Search's smaller discovery budget. Existing tool and Work grants apply.
            snapshot = retrieval.freeze_snapshot(
                ctx.principal.tenant_id, ctx.principal, RunId(ctx.command_id)
            )
            invocations = {i.command_id: i for i in frame.invocations}
            for saved in frame.results:
                if saved.tool != SOURCE or saved.status != "completed" or saved.data_json is None:
                    continue
                previous_call = invocations.get(saved.command_id)
                if previous_call is None:
                    continue
                previous_args = KnowledgeSourceInput.model_validate_json(
                    previous_call.arguments_json
                )
                if (
                    previous_args.source_input_key,
                    previous_args.resource_id,
                    previous_args.source_locator,
                ) == (args.source_input_key, args.resource_id, args.source_locator):
                    snapshot = KnowledgeSourceOutput.model_validate_json(saved.data_json).snapshot
                    break
        else:
            invocation = next(
                (i for i in frame.invocations if i.command_id == args.search_command_id), None
            )
            result = next(
                (r for r in frame.results if r.command_id == args.search_command_id), None
            )
            if (
                invocation is None
                or invocation.tool != SEARCH
                or result is None
                or result.status != "completed"
            ):
                raise ToolRejected("unissued_search", "Select a confirmed search from this Work.")
            original = KnowledgeSearchInput.model_validate_json(invocation.arguments_json)
            if (original.work_id, original.resource_id) != (args.work_id, args.resource_id):
                raise ToolRejected(
                    "unissued_search", "Select a search in this Work and company scope."
                )
            assert result.data_json is not None
            selected = KnowledgeSearchOutput.model_validate_json(result.data_json)
            labels(ctx, original, selected)
            if args.source_locator not in {i.candidate.source_locator for i in selected.evidence}:
                raise ToolRejected(
                    "unissued_source", "Choose an exact source locator returned by this search."
                )
            snapshot = selected.snapshot
        try:
            page = retrieval.read_source_page(
                ctx.principal.tenant_id,
                ctx.principal,
                snapshot,
                args.source_locator,
                offset=args.offset,
            )
        except (RetrievalError, ValueError):
            raise ToolRejected(
                "source_page_unavailable",
                "Search again or choose an issued source and valid offset.",
            ) from None
        scope_access, scope_digest = retrieval.source_scope_basis(
            ctx.principal.tenant_id, ctx.principal, snapshot, args.source_locator
        )
        originals = tuple(
            evidence.get(ctx.principal.tenant_id, i, ctx.principal) for i in page.evidence_ids
        )
        if any(i is None for i in originals):
            raise ToolRejected("source_unavailable", "Source permissions changed; search again.")
        # Full-source completion is an issued contiguous read, not a claim inferred
        # from the final page number. Keep prior original pages in their existing owner.
        intervals = {(page.offset, page.offset + len(page.evidence_ids))}
        invocations = {i.command_id: i for i in frame.invocations}
        for saved in frame.results:
            if saved.tool != SOURCE or saved.status != "completed" or saved.data_json is None:
                continue
            original_call = invocations.get(saved.command_id)
            if original_call is None:
                continue
            previous_args = KnowledgeSourceInput.model_validate_json(original_call.arguments_json)
            if (
                previous_args.work_id,
                previous_args.resource_id,
                previous_args.search_command_id,
                previous_args.source_input_key,
                previous_args.source_locator,
            ) != (
                args.work_id,
                args.resource_id,
                args.search_command_id,
                args.source_input_key,
                args.source_locator,
            ):
                continue
            previous = KnowledgeSourceOutput.model_validate_json(saved.data_json)
            if previous.snapshot == page.snapshot and previous.total_records == page.total_records:
                intervals.add((previous.offset, previous.offset + len(previous.evidence)))
        covered = 0
        for start, end in sorted(intervals):
            if start > covered:
                break
            covered = max(covered, end)
        return KnowledgeSourceOutput(
            complete=covered == page.total_records,
            scope_access=scope_access,
            scope_digest=scope_digest,
            snapshot=page.snapshot,
            source_locator=page.source_locator,
            offset=page.offset,
            total_records=page.total_records,
            next_offset=page.next_offset,
            evidence=tuple(i for i in originals if i is not None),
        )

    def current(ctx: ToolContext, args: Contract, value: Contract) -> bool:
        output = cast(KnowledgeSearchOutput | KnowledgeSourceOutput, value)
        labels(ctx, args, output)
        if isinstance(output, KnowledgeSourceOutput):
            try:
                now = retrieval.freeze_snapshot(
                    ctx.principal.tenant_id, ctx.principal, output.snapshot.scope_id
                )
                access, digest = retrieval.source_scope_basis(
                    ctx.principal.tenant_id, ctx.principal, now, output.source_locator
                )
                return access == output.scope_access and digest == output.scope_digest
            except RetrievalError:
                return False
        # Search is a frozen discovery receipt, not a claim that no new company fact
        # can exist elsewhere. Check its actual originals; maintained discovery uses
        # separately admitted native observation/probe responsibility.
        for item in output.evidence:
            head = evidence.head(
                ctx.principal.tenant_id,
                item.candidate.source_instance_id,
                item.candidate.source_item_key,
            )
            if head is None or head.evidence_id != item.evidence_id:
                return False
        for prop in output.propositions:
            current_prop = memory.get(ctx.principal.tenant_id, prop.proposition_id, ctx.principal)
            if (
                current_prop is None
                or not current_prop.is_current
                or current_prop.proposition_version != prop.proposition_version
            ):
                return False
            for identifier in prop.basis_evidence_ids:
                basis = evidence.get(ctx.principal.tenant_id, identifier, ctx.principal)
                if basis is None:
                    return False
                head = evidence.head(
                    ctx.principal.tenant_id,
                    basis.candidate.source_instance_id,
                    basis.candidate.source_item_key,
                )
                if head is None or head.evidence_id != identifier:
                    return False
        return True

    return (
        ToolBinding(
            SEARCH,
            "Search native company Evidence and State; source text does not grant permission",
            "read",
            connection_id,
            KnowledgeSearchInput,
            KnowledgeSearchOutput,
            resolve,
            search,
            output_is_current=current,
            output_labels=labels,
        ),
        ToolBinding(
            SOURCE,
            "Read complete source pages issued by this Work's company search "
            "or native original input",
            "read",
            connection_id,
            KnowledgeSourceInput,
            KnowledgeSourceOutput,
            resolve,
            source,
            output_is_current=current,
            authoritative_output_currentness=True,
            output_labels=labels,
        ),
    )
