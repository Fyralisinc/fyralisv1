from __future__ import annotations

import pytest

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
