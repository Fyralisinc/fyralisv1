"""Read committed requester clarifications from their native Work commands."""

from pydantic import Field

from fyralis.execution import WorkFrame, WorkService
from fyralis.execution.contracts import Status
from fyralis.foundation import Contract, PrincipalContext


class SavedReply(Contract):
    message: str = Field(min_length=1, max_length=4000)
    committed_version: int = Field(ge=1)


class WorkDetail(Contract):
    work: WorkFrame
    last_reply: SavedReply | None


class WorkReplyHandoff(Contract):
    work_id: str
    pursuit_id: str | None
    outcome: str
    current_version: int
    status: Status
    last_reply: SavedReply


class LatestReply(Contract):
    handoff: WorkReplyHandoff | None


def read_detail(service: WorkService, principal: PrincipalContext, work_id: str) -> WorkDetail:
    result = service.read_with_committed_reply(principal, work_id)
    assert result is not None
    frame, reply = result
    return WorkDetail(
        work=frame,
        last_reply=SavedReply(committed_version=reply[0], message=reply[1]) if reply else None,
    )


def latest_reply(service: WorkService, principal: PrincipalContext) -> LatestReply:
    result = service.read_with_committed_reply(principal, None)
    if result is None:
        return LatestReply(handoff=None)
    frame, reply = result
    assert reply is not None
    step = frame.request.goal_step
    return LatestReply(
        handoff=WorkReplyHandoff(
            work_id=frame.request.command_id,
            pursuit_id=step.pursuit_id if step else None,
            outcome=frame.request.outcome,
            status=frame.status,
            current_version=frame.version,
            last_reply=SavedReply(committed_version=reply[0], message=reply[1]),
        )
    )
