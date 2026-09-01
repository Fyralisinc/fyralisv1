from fyralis.foundation import PrincipalContext, PropositionId, TenantId, can_read
from fyralis.memory import Proposition


class CanonicalReaderFake:
    def __init__(self, propositions: tuple[Proposition, ...] = ()) -> None:
        self._items = {item.proposition_id: item for item in propositions}

    def get(
        self, tenant_id: TenantId, proposition_id: PropositionId, principal: PrincipalContext
    ) -> Proposition | None:
        item = self._items.get(proposition_id)
        if item is None or item.tenant_id != tenant_id or not can_read(item.access, principal):
            return None
        return item

    def current(self, tenant_id: TenantId, principal: PrincipalContext) -> tuple[Proposition, ...]:
        return tuple(
            item
            for item in self._items.values()
            if item.tenant_id == tenant_id and item.is_current and can_read(item.access, principal)
        )
