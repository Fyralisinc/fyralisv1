from __future__ import annotations

from types import SimpleNamespace

import pytest

from fyralis.app.whatsapp_gateway_runtime import (
    attach_environment_whatsapp_media_v1,
    whatsapp_tenant_connection_factory,
)
from scripts.run_whatsapp_gateway_core import run_questions


def test_question_runner_rejects_open_company_mode_before_provider_setup(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("FYRALIS_WHATSAPP_MODE", "company")

    with pytest.raises(ValueError, match="restricted bot admission mode"):
        run_questions()


def test_question_runner_requires_allowlist_principal_but_not_api_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("FYRALIS_WHATSAPP_MODE", "bot")
    monkeypatch.delenv("FYRALIS_WHATSAPP_ALLOWED_USERS", raising=False)
    with pytest.raises(ValueError, match="FYRALIS_WHATSAPP_ALLOWED_USERS"):
        run_questions()

    monkeypatch.setenv("FYRALIS_WHATSAPP_ALLOWED_USERS", "+15550000001")
    monkeypatch.delenv("FYRALIS_WHATSAPP_ASK_PRINCIPAL_ID", raising=False)
    with pytest.raises(ValueError, match="FYRALIS_WHATSAPP_ASK_PRINCIPAL_ID"):
        run_questions()

    monkeypatch.setenv("FYRALIS_WHATSAPP_ASK_PRINCIPAL_ID", "whatsapp-reader")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("FYRALIS_DATABASE_URL", raising=False)
    with pytest.raises(ValueError, match="FYRALIS_DATABASE_URL"):
        run_questions()


def test_media_ask_composition_rejects_a_different_media_principal(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    values = {
        "FYRALIS_WHATSAPP_MEDIA_ENABLED": "true",
        "FYRALIS_TENANT_ID": "tenant-a",
        "FYRALIS_WHATSAPP_INSTALLATION_ID": "company-whatsapp",
        "FYRALIS_WHATSAPP_INSTALLATION_GENERATION": "1",
        "FYRALIS_DATABASE_URL": "postgresql://unused",
        "FYRALIS_WHATSAPP_MEDIA_PRINCIPAL_ID": "media-reader",
        "FYRALIS_WHATSAPP_MEDIA_POLICY_VERSION": "1",
        "FYRALIS_WHATSAPP_ASK_PRINCIPAL_ID": "ask-reader",
        "FYRALIS_WHATSAPP_ASK_POLICY_VERSION": "1",
    }
    for name, value in values.items():
        monkeypatch.setenv(name, value)
    with pytest.raises(ValueError, match="one exact shared principal"):
        attach_environment_whatsapp_media_v1(
            SimpleNamespace(intake_allowed_senders=None),
            object(),
            questions=object(),  # type: ignore[arg-type]
        )


def test_gateway_and_shared_question_runtime_keep_tenant_binding_across_transactions(
    empty_postgres_database_url: str,
) -> None:
    connect = whatsapp_tenant_connection_factory(empty_postgres_database_url, "tenant-a")
    with connect() as connection:
        for _ in range(2):
            with connection.transaction():
                assert connection.execute(
                    "SELECT current_setting('fyralis.tenant_id', true)"
                ).fetchone() == ("tenant-a",)


def test_question_runner_accepts_self_chat_authority_before_provider_setup(monkeypatch):
    monkeypatch.setenv("FYRALIS_WHATSAPP_MODE", "self-chat")
    monkeypatch.setenv("FYRALIS_WHATSAPP_ALLOWED_USERS", "15550000001")
    monkeypatch.delenv("FYRALIS_WHATSAPP_ASK_PRINCIPAL_ID", raising=False)
    with pytest.raises(ValueError, match="FYRALIS_WHATSAPP_ASK_PRINCIPAL_ID"):
        run_questions()
