from typing import Protocol, TypeVar

from fyralis.foundation import PrincipalContext
from fyralis.gateway.contracts.channel import ChannelInput, ChannelOutput


class ChannelApplicationPort(Protocol):
    def dispatch(self, principal: PrincipalContext, request: ChannelInput) -> ChannelOutput: ...

    async def dispatch_async(
        self, principal: PrincipalContext, request: ChannelInput
    ) -> ChannelOutput: ...


TNative = TypeVar("TNative")


class SourceApplicationPort(Protocol[TNative]):
    """Bind existing native read owners without another acquisition state machine."""

    def bind_native_reads(self, owners: tuple[TNative, ...]) -> tuple[TNative, ...]: ...
