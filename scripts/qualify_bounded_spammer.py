"""Provider-free native load gate against an explicitly selected disposable mock run.

Requires the spammer and Fyralis source roots and their Python dependencies. This
test-only transport executes unchanged fixed-origin native HTTP requests through
the real DB-backed ASGI apps; no production URL or validation is configurable.
"""

from __future__ import annotations

import argparse
import asyncio
import io
import json
import time
from datetime import UTC, datetime
from email.message import Message
from types import SimpleNamespace
from urllib.error import HTTPError
from urllib.parse import urlsplit
from uuid import UUID

import asyncpg
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr

from fyralis.connectors.ashby import native as ashby
from fyralis.connectors.hibob import native as hibob
from fyralis.connectors.runtime.custody import capture_raw_page_v3
from fyralis.connectors.runtime.fakes import InMemoryRawBroker, InMemoryRawObjectStore
from fyralis.connectors.runtime.types import RawCaptureMessageV3, RawDeliveryV1
from fyralis.ingestion import ProducerVersionsV1, deserialize_normalized_envelope


class Response(io.BytesIO):
    def __init__(self, response):
        super().__init__(response.content)
        self.status = response.status_code
        self.headers = Message()
        for key, value in response.headers.items():
            self.headers[key] = value


class ASGIOpener:
    def __init__(self, client, loop, expected_origin):
        self.client, self.loop, self.expected_origin = client, loop, expected_origin
        self.requests = 0

    def open(self, request, *, timeout):
        url = urlsplit(request.full_url)
        assert f"{url.scheme}://{url.netloc}" == self.expected_origin
        self.requests += 1
        response = asyncio.run_coroutine_threadsafe(
            self.client.request(
                request.method, url.path, content=request.data, headers=dict(request.header_items())
            ),
            self.loop,
        ).result(timeout=timeout)
        wrapped = Response(response)
        if response.status_code >= 400:
            raise HTTPError(
                request.full_url, response.status_code, "mock rejection", wrapped.headers, wrapped
            )
        return wrapped


def replay(normalizer, broker, objects, index):
    message = RawCaptureMessageV3.model_validate_json(broker.messages[index])
    delivery = RawDeliveryV1(
        stream_name=message.stream_name, partition=0, offset=index, message=broker.messages[index]
    )
    raw = objects.read(message.object_key)
    first = normalizer(message, raw, delivery)
    assert first == normalizer(message, raw, delivery), "credential-free replay drift"
    snapshots = [
        output for output in first if output.stream_name.startswith("fyralis.v1.normalized.")
    ]
    for output in snapshots:
        deserialize_normalized_envelope(output.payload)
    return len(snapshots), len(raw)


def hibob_load(config, opener):
    client = hibob.HiBobReadOnlyClientV1(config, SecretStr("provider-free"), sleep=lambda _: None)
    client._http._opener = opener
    objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()
    checkpoint = hibob.HiBobCheckpointV1(
        authority_digest=hibob.authority_digest(config),
        run_id="spammer-load",
        captured_at=datetime(2026, 11, 6, tzinfo=UTC),
    )
    state = SimpleNamespace(current=checkpoint)

    def advance(previous, successor):
        assert previous == state.current
        state.current = successor

    state.advance = advance
    total = raw_bytes = 0
    versions = ProducerVersionsV1(
        connector_version="load-v1", parser_version="load-v1", normalizer_version="load-v1"
    )
    batches = (len(config.selected_employee_ids) + config.batch_size - 1) // config.batch_size
    for index in range(batches + 1):
        previous = state.current
        hibob.capture_next(
            config,
            previous,
            client=client,
            objects=objects,
            reader=objects,
            broker=broker,
            checkpoints=state,
            current_authority=lambda: config,
        )
        count, size = replay(
            hibob.HiBobRawNormalizerV1(config, previous, producer_versions=versions),
            broker,
            objects,
            index,
        )
        total += count
        raw_bytes += size
    assert total == len(config.selected_employee_ids)
    return {
        "snapshots": total,
        "raw_pages": len(broker.messages),
        "raw_bytes": raw_bytes,
        "http_requests": opener.requests,
    }


def ashby_load(config, opener, expected):
    client = ashby.AshbyClientV1(config, lambda _: SecretStr("provider-free"), sleep=lambda _: None)
    client._opener = opener
    objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()
    position = ashby.AshbyPositionV1(cycle_id="b" * 32)
    versions = ProducerVersionsV1(
        connector_version="load-v1", parser_version="load-v1", normalizer_version="load-v1"
    )
    total = raw_bytes = 0
    while position is not None:
        page = client.jobs_page(position)
        command = ashby.capture_command(config, page, captured_at=datetime(2026, 11, 6, tzinfo=UTC))
        capture_raw_page_v3(command, page, objects=objects, broker=broker)
        count, size = replay(
            ashby.AshbyRawNormalizerV1(config, position, producer_versions=versions),
            broker,
            objects,
            len(broker.messages) - 1,
        )
        total += count
        raw_bytes += size
        terminal = page.response.syncToken
        position = ashby.next_position(page)
    assert total == expected and terminal
    # A terminal incremental read must produce an explicit empty control, no deletion.
    page = client.jobs_page(ashby.AshbyPositionV1(cycle_id="c" * 32, sync_token=terminal))
    assert not page.response.results and not page.response.moreDataAvailable
    return {
        "snapshots": total,
        "raw_pages": len(broker.messages),
        "raw_bytes": raw_bytes,
        "http_requests": opener.requests,
        "incremental_empty": True,
    }


async def qualify(dsn, run_id):
    from spammers.ashby import state as ashby_state
    from spammers.ashby.app import create_app as ashby_app
    from spammers.hibob import state as hibob_state
    from spammers.hibob.app import create_app as hibob_app

    async with asyncpg.create_pool(dsn, min_size=1, max_size=4) as pool:
        ids = tuple(
            await pool.fetchval(
                "SELECT array_agg(e.employee_id ORDER BY e.employee_id) FROM app_hibob.employees e "
                "JOIN app_hibob.companies c ON c.id=e.company_pk WHERE c.run_id=$1",
                run_id,
            )
        )
        company = await pool.fetchval(
            "SELECT company_id FROM app_hibob.companies WHERE run_id=$1", run_id
        )
        expected = await pool.fetchval(
            "SELECT count(*) FROM app_ashby.entities e JOIN "
            "app_ashby.organizations o ON o.id=e.org_pk WHERE o.run_id=$1 AND e.kind='job'",
            run_id,
        )
        hibob_state._STATE = hibob_state.HibobMockState(pool=pool, run_id=run_id)
        ashby_state._STATE = ashby_state.AshbyMockState(pool=pool, run_id=run_id)
        common = dict(
            tenant_id="tenant-load",
            connector_installation_id="spammer-load",
            installation_generation=1,
            enabled=True,
            required_compartments=frozenset({"private"}),
        )
        hconfig = hibob.HiBobInstallationV1(
            **common,
            source_instance_id="hibob:load",
            company_id=int(company),
            company_binding_attestation="attestation:spammer-load",
            service_user_id="spammer",
            credential_reference="secret-ref:spammer/load",
            selected_employee_ids=ids,
            batch_size=50,
            selected_fields=(
                hibob.HiBobSelectedFieldV1(id="root.firstName", category_id="root", type="text"),
                hibob.HiBobSelectedFieldV1(id="root.id", category_id="root", type="text"),
                hibob.HiBobSelectedFieldV1(id="work.department", category_id="work", type="list"),
            ),
        )
        aconfig = ashby.AshbyAuthorityV1(
            **common,
            source_instance_id="ashby:load",
            organization_id="alpenlabs",
            organization_attestation_reference="attestation:spammer-load",
            credential_reference="secret://spammer/load",
        )
        async with (
            AsyncClient(transport=ASGITransport(app=hibob_app()), base_url="http://mock") as hc,
            AsyncClient(transport=ASGITransport(app=ashby_app()), base_url="http://mock") as ac,
        ):
            loop = asyncio.get_running_loop()
            results = await asyncio.gather(
                asyncio.to_thread(
                    hibob_load, hconfig, ASGIOpener(hc, loop, "https://api.hibob.com")
                ),
                asyncio.to_thread(
                    ashby_load, aconfig, ASGIOpener(ac, loop, "https://api.ashbyhq.com"), expected
                ),
                return_exceptions=True,
            )
            return {
                name: (
                    {"error": type(result).__name__, "message": str(result)}
                    if isinstance(result, Exception)
                    else result
                )
                for name, result in zip(("hibob", "ashby"), results, strict=True)
            }


if __name__ == "__main__":
    import os

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", type=UUID, required=True)
    args = parser.parse_args()
    started = time.monotonic()
    result = asyncio.run(qualify(os.environ["SPAMMERS_DB_URL"], args.run_id))
    print(
        json.dumps(
            {
                "run_id": str(args.run_id),
                "seconds": round(time.monotonic() - started, 3),
                "provider_free": True,
                "sources": result,
            },
            indent=2,
        )
    )
    raise SystemExit(int(any("error" in value for value in result.values())))
