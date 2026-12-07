"""Shared handoff facade over native durable owners; no second application ledger.

The bridge must persist native admission/effects before returning. Recovery repeats the
same native identity, never manufactures a new command or resets an allowance.
"""

from fyralis.foundation import PrincipalContext
from fyralis.gateway.contracts.channel import ChannelInput, ChannelOutput
from fyralis.gateway.ports.application import ChannelApplicationPort


class NativeChannelStore:
    def __init__(self, application: ChannelApplicationPort) -> None:
        self.application = application

    def handoff(self, principal: PrincipalContext, request: ChannelInput) -> ChannelOutput:
        return self.application.dispatch(principal, request)

    async def handoff_async(
        self, principal: PrincipalContext, request: ChannelInput
    ) -> ChannelOutput:
        return await self.application.dispatch_async(principal, request)
