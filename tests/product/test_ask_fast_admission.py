import asyncio
from types import SimpleNamespace

from fyralis.foundation import TenantId
from fyralis.product.ask import ProductAskHttpApp
from tests.retrieval.conftest import principal


def test_stored_lookup_completes_while_all_generation_slots_are_occupied():
    actor = principal(TenantId("fast-admission"))
    answer = object()

    class Store:
        def run(self, service, viewer, request_id, *, lookup_only=False):
            assert viewer == actor
            if lookup_only:
                return answer if request_id == "stored" else None
            raise AssertionError("Generation cannot start until admitted")

    async def check():
        app = ProductAskHttpApp(
            SimpleNamespace(product_requests=Store()), authenticate=lambda _: actor
        )
        for _ in range(4):
            await app._run_slots.acquire()
        pending = app._start_request(actor, "generated")
        try:
            direct = app._start_request(actor, "stored")
            assert await asyncio.wait_for(direct, 0.5) is answer
            assert not pending.done()
        finally:
            pending.cancel()
            await asyncio.gather(pending, return_exceptions=True)
            for _ in range(4):
                app._run_slots.release()

    asyncio.run(check())
