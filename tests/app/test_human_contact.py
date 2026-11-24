"""Agreed contact windows only affect attention; native inbox remains voluntary."""

from datetime import UTC, datetime

import pytest

from fyralis.app.human_contact import ContactPolicy, ContactWindow


def test_overnight_local_weekday_and_dst_do_not_create_or_shorten_snoozes():
    p = ContactPolicy(
        timezone="America/Los_Angeles",
        windows=(ContactWindow(weekdays=(0,), start="22:00", end="06:00"),),
    )
    assert p.allows_attention(datetime(2026, 11, 10, 7, tzinfo=UTC))  # Monday 23:00
    assert p.allows_attention(datetime(2026, 11, 10, 13, tzinfo=UTC))  # Tuesday 05:00
    assert p.next_transition(datetime(2026, 11, 10, 13, tzinfo=UTC)) == datetime(
        2026, 11, 10, 14, tzinfo=UTC
    )
    assert not p.allows_attention(datetime(2026, 11, 10, 14, tzinfo=UTC))
    assert not p.allows_attention(datetime(2026, 11, 11, 7, tzinfo=UTC))
    fall = ContactPolicy(
        timezone="America/Los_Angeles",
        windows=(ContactWindow(weekdays=(6,), start="01:00", end="02:00"),),
    )
    assert fall.allows_attention(datetime(2026, 11, 1, 8, 30, tzinfo=UTC))
    assert fall.allows_attention(datetime(2026, 11, 1, 9, 30, tzinfo=UTC))
    with pytest.raises(ValueError):
        ContactPolicy(timezone="invalid", windows=p.windows)
    with pytest.raises(ValueError):
        ContactWindow(weekdays=(0,), start="25:00", end="06:00")


def test_attention_gates_highlighting_without_blocking_explicit_inbox(monkeypatch):
    import asyncio
    from types import SimpleNamespace

    import httpx2 as httpx

    from fyralis.foundation import PrincipalContext
    from fyralis.product.human_inquiries import ProductHumanInquiryHttpApp

    seen = []
    service = SimpleNamespace(inbox=lambda p: seen.append(p) or ["eligible-question"])
    p = PrincipalContext(tenant_id="team", principal_id="maya", policy_version=1)
    policy = ContactPolicy(
        timezone="UTC", windows=(ContactWindow(weekdays=(0,), start="09:00", end="17:00"),)
    )
    http = ProductHumanInquiryHttpApp(service, authenticate=lambda _: p, contact_policy=policy)

    async def exercise():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=http), base_url="http://test"
        ) as client:
            monkeypatch.setattr(ContactPolicy, "allows_attention", lambda *args: False)
            assert (await client.get("/human-questions/attention")).json()["count"] == 0
            assert not seen
            assert (await client.get("/human-questions")).json() == {"items": ["eligible-question"]}
            monkeypatch.setattr(ContactPolicy, "allows_attention", lambda *args: True)
            assert (await client.get("/human-questions/attention")).json()["count"] == 1

    asyncio.run(exercise())
