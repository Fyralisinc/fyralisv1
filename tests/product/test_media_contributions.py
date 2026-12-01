"""Authenticated source-only saves must be durable and never invoke a model."""

import asyncio

import httpx2 as httpx

from fyralis.app import compose_runtime
from fyralis.product.human_inquiries import ProductHumanInquiryHttpApp
from tests.capabilities.test_inquiry_loop import NoModel
from tests.connectors.test_media_reading_core import audio
from tests.retrieval.conftest import principal


def test_authenticated_upload_is_saved_without_inference(connection_factory, tenant):
    from fyralis.connectors.runtime import InMemoryRawObjectStore

    runtime = compose_runtime(connection_factory, NoModel(), media_objects=InMemoryRawObjectStore())
    person = principal(tenant)
    api = ProductHumanInquiryHttpApp(runtime.human_inquiries, authenticate=lambda _: person)

    async def exercise():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=api), base_url="http://test"
        ) as client:
            response = await client.put(
                "/media/uploads/voice-1",
                content=audio(),
                headers={"Content-Type": "application/octet-stream"},
            )
            assert response.status_code == 200, response.text
            assert response.json()["state"] == "captured"
            assert response.json()["kind"] == "audio"
            assert (await client.get("/media/uploads/voice-1/original")).content == audio()
            assert (
                await client.put("/media/uploads/voice-1", content=audio())
            ).json() == response.json()

    asyncio.run(exercise())


def test_original_and_upload_identity_stay_principal_and_tenant_scoped(connection_factory, tenant):
    from fyralis.connectors.runtime import InMemoryRawObjectStore

    runtime = compose_runtime(connection_factory, NoModel(), media_objects=InMemoryRawObjectStore())
    original = principal(tenant)
    current = [None]
    api = ProductHumanInquiryHttpApp(runtime.human_inquiries, authenticate=lambda _: current[0])

    async def exercise():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=api), base_url="http://test"
        ) as client:
            assert (await client.put("/media/uploads/private", content=audio())).status_code == 401
            current[0] = original
            assert (await client.put("/media/uploads/private", content=audio())).status_code == 200
            assert (
                await client.put("/media/uploads/private", content=audio() + b"changed")
            ).status_code == 409
            current[0] = original.model_copy(update={"principal_id": "other"})
            assert (await client.get("/media/uploads/private/original")).status_code == 403
            assert (await client.put("/media/uploads/private", content=audio())).status_code == 403
            current[0] = original.model_copy(update={"tenant_id": "other-tenant"})
            assert (await client.get("/media/uploads/private/original")).status_code == 403

    asyncio.run(exercise())


def test_single_host_raw_store_survives_restart_and_refuses_immutable_collision(tmp_path):
    import hashlib

    import pytest

    from fyralis.connectors import LocalRawObjectStore
    from fyralis.connectors.runtime import RawCustodyConflict

    data = audio()
    digest = hashlib.sha256(data).hexdigest()
    key = "raw/v3/" + digest
    LocalRawObjectStore(tmp_path).put_if_absent(key, data, digest)
    assert LocalRawObjectStore(tmp_path).read(key) == data
    assert LocalRawObjectStore(tmp_path).put_if_absent(key, data, digest).content_digest == digest
    other = b"different"
    with pytest.raises(RawCustodyConflict):
        LocalRawObjectStore(tmp_path).put_if_absent(key, other, hashlib.sha256(other).hexdigest())
    with pytest.raises(ValueError):
        LocalRawObjectStore(tmp_path).read("../outside")
