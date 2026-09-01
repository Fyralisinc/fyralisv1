from fyralis.foundation import HandleKind, PrincipalContext, RunHandle, TenantId
from fyralis.memory import MemoryEditBatch
from fyralis.objects import GroundingResult, Mention, Resolution, ResolutionKind
from fyralis.retrieval import SearchRequest, SearchResultBundle
from fyralis.semantic_loop import (
    MemoryToolCall,
    MemoryToolName,
    SemanticTurnResponse,
    parse_memory_tool_call,
)


class OracleObjects:
    def __init__(self, resolutions: dict[str, tuple[RunHandle, ...]]) -> None:
        self._resolutions = resolutions

    def resolve(
        self, tenant_id: TenantId, text: str, principal: PrincipalContext | None = None
    ) -> Resolution:
        del tenant_id
        del principal
        handles = self._resolutions.get(text, ())
        mention = Mention(text=text, start=0, end=len(text))
        if len(handles) == 1:
            kind = ResolutionKind.RESOLVED
        elif handles:
            kind = ResolutionKind.AMBIGUOUS
        else:
            kind = ResolutionKind.UNRESOLVED
        return Resolution(
            mention=mention,
            kind=kind,
            object_handles=handles,
            explanation="fixed oracle resolution",
        )

    def ground(
        self, tenant_id: TenantId, meaning: str, candidate_handles: tuple[RunHandle, ...]
    ) -> GroundingResult:
        del tenant_id
        resolution = self.resolve(TenantId("oracle"), meaning)
        allowed = set(candidate_handles)
        filtered: list[Resolution] = []
        handles = tuple(handle for handle in resolution.object_handles if handle in allowed)
        if handles:
            kind = ResolutionKind.RESOLVED if len(handles) == 1 else ResolutionKind.AMBIGUOUS
        else:
            kind = ResolutionKind.UNRESOLVED
        filtered.append(
            Resolution(
                mention=resolution.mention,
                kind=kind,
                object_handles=handles,
                explanation=resolution.explanation,
            )
        )
        return GroundingResult(
            meaning=meaning,
            resolutions=tuple(filtered),
            object_registry_version=0,
        )


class OracleRetrieval:
    def __init__(self, results: dict[str, SearchResultBundle]) -> None:
        self._results = results

    def search_by_query(self, request: SearchRequest) -> SearchResultBundle:
        query = "\n".join(request.questions)
        try:
            return self._results[query]
        except KeyError as error:
            raise LookupError(f"no Oracle Retrieval fixture for {query!r}") from error


class OracleSemanticActions:
    def __init__(self, outcomes: dict[str, SemanticTurnResponse]) -> None:
        self._outcomes = outcomes

    def for_case(self, case_id: str) -> SemanticTurnResponse:
        try:
            return self._outcomes[case_id]
        except KeyError as error:
            raise LookupError(f"no Oracle Semantic Action for {case_id}") from error

    @staticmethod
    def validate_tool_call(tool: MemoryToolName, arguments: MemoryToolCall) -> MemoryToolCall:
        return parse_memory_tool_call(tool, arguments)

    @staticmethod
    def validate_batch(batch: MemoryEditBatch) -> MemoryEditBatch:
        return MemoryEditBatch.model_validate(batch.model_dump())


def object_handle(token: str) -> RunHandle:
    return RunHandle(kind=HandleKind.OBJECT, token=token)
