from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import SecretStr

from fyralis.app.source_connection_lifecycle import (
    SourceConnectionGenerationError,
    SourceConnectionLifecycleV1,
    SourceConnectionStateV1,
)
from fyralis.app.source_onboarding import TrialOnboardingError, write_private_contract
from fyralis.app.source_onboarding_google_gmail import GoogleGmailSourceOnboardingBridgeV1
from fyralis.connectors.gmail.types import (
    GMAIL_READONLY_SCOPE,
    GmailAuthorizationModeV1,
    GmailInstallationConfigV1,
    GmailMailboxV1,
)
from fyralis.connectors.google_workspace import dwd
from fyralis.connectors.http import EnvironmentSecretReferenceV1, SourceHttpLimitsV1
from tests.connectors.test_google_workspace_directory import user
from tests.connectors.test_google_workspace_dwd import (
    CapturingOpener,
    authority,
    private_key_pem,
    service_account_json,
)
from tests.connectors.test_source_http import mock_source


def response(payload: dict) -> tuple:
    return 200, {"Content-Type": "application/json"}, json.dumps(payload).encode()


def directory(*, suspended: bool = False, bob_suspended: bool = True) -> tuple:
    return response(
        {
            "kind": "admin#directory#users",
            "users": [
                user("alice-id", "alice@example.com", suspended=suspended),
                user("bob-id", "bob@example.com", suspended=bob_suspended),
                user("outside-allowlist", "carol@example.com"),
            ],
        }
    )


def profile(email: str = "alice@example.com") -> tuple:
    return response(
        {"emailAddress": email, "messagesTotal": 4, "threadsTotal": 4, "historyId": "12"}
    )


def configuration(base_url: str) -> GmailInstallationConfigV1:
    return GmailInstallationConfigV1(
        tenant_id="tenant-atlas",
        source_instance_id="gmail:atlas",
        connector_installation_id="gmail-atlas",
        installation_generation=1,
        api_url=base_url,
        credential_reference=EnvironmentSecretReferenceV1(variable_name="GMAIL_DWD_KEY"),
        authorization_mode=GmailAuthorizationModeV1.DOMAIN_WIDE_DELEGATION,
        granted_scopes=(GMAIL_READONLY_SCOPE,),
        selected_mailboxes=tuple(
            GmailMailboxV1(
                email_address=f"{name}@example.com",
                owner_principal_id=f"principal-{name}",
            )
            for name in ("alice", "bob", "carol")
        ),
        http_limits=SourceHttpLimitsV1(max_attempts=1),
        query="label:work",
        label_ids=("label-1",),
    )


def setup(tmp_path: Path, base_url: str, monkeypatch: pytest.MonkeyPatch):
    current = [authority()]
    key = service_account_json(private_key_pem())
    resolved = []
    tokens = CapturingOpener(
        [
            b'{"access_token":"directory-token","expires_in":3600,"token_type":"Bearer"}',
            b'{"access_token":"gmail-token","expires_in":3600,"token_type":"Bearer"}',
        ]
        * 10
    )
    monkeypatch.setattr(dwd, "build_opener", lambda *args: tokens)

    def resolve(reference):
        resolved.append(reference)
        assert reference.secret_id == current[0].key_reference.secret_id
        return key

    lifecycle = SourceConnectionLifecycleV1(
        connector_installation_id="gmail-atlas",
        installation_generation=1,
        canary_item_limit=2,
    )
    kwargs = dict(
        authority=current[0],
        current_authority=lambda: current[0],
        resolve_secret=resolve,
        configuration=configuration(base_url),
        directory_base_url=base_url,
        directory_customer_id="C-atlas",
        administrator_subject="alice@example.com",
        disabled_configuration_path=tmp_path / "disabled.json",
        activation_directory=tmp_path / "active",
    )
    return (
        GoogleGmailSourceOnboardingBridgeV1(lifecycle=lifecycle, **kwargs),
        kwargs,
        current,
        resolved,
    )


@pytest.mark.parametrize("count", [0, 2])
def test_disabled_canary_review_activation_and_recovery(tmp_path, monkeypatch, count):
    messages = [{"id": str(i), "threadId": str(i)} for i in range(count)]
    responses = [
        directory(),
        directory(),
        directory(),
        profile(),
        response(
            {
                "resultSizeEstimate": 20,
                "messages": messages,
                "nextPageToken": "ignored",
            }
        ),
        directory(),
        directory(),
    ]
    with mock_source(responses) as (base_url, requests):
        bridge, kwargs, current, resolved = setup(tmp_path, base_url, monkeypatch)
        assert bridge.connect(installation_generation=1) == ("alice@example.com",)
        bridge.select_mailboxes(installation_generation=1, mailbox_addresses=("alice@example.com",))
        disabled = GmailInstallationConfigV1.model_validate_json(
            (tmp_path / "disabled.json").read_bytes()
        )
        assert disabled.enabled is False
        assert disabled.selected_mailboxes[0].owner_principal_id == "principal-alice"
        assert bridge.run_canary(installation_generation=1) == count
        assert not (tmp_path / "active").exists()
        with pytest.raises(TrialOnboardingError, match="reviewed"):
            bridge.activate(installation_generation=1)
        bridge.mark_ready(installation_generation=1)
        bridge.activate(installation_generation=1)
        enabled = GmailInstallationConfigV1.model_validate_json(
            (tmp_path / "active/gmail-installation.json").read_bytes()
        )
        assert enabled == disabled.model_copy(update={"enabled": True})
        restored = SourceConnectionLifecycleV1.restore(
            snapshot=bridge.lifecycle.snapshot, receipts=bridge.lifecycle.receipts
        )
        GoogleGmailSourceOnboardingBridgeV1(lifecycle=restored, **kwargs)
        assert restored.snapshot.state is SourceConnectionStateV1.ACTIVE
        assert resolved and resolved[0].secret_id == current[0].key_reference.secret_id
        message_requests = [path for path, _ in requests if "/messages?" in path]
        assert len(message_requests) == 1
        assert "maxResults=2" in message_requests[0] and "labelIds=label-1" in message_requests[0]
        assert "pageToken" not in message_requests[0]
        assert "private_key" not in (tmp_path / "disabled.json").read_text()
        assert "alice@example.com" not in str(bridge.lifecycle.receipts)


def test_stale_generation_and_changed_authority_do_no_provider_work(tmp_path, monkeypatch):
    with mock_source([]) as (base_url, requests):
        bridge, _, current, resolved = setup(tmp_path, base_url, monkeypatch)
        with pytest.raises(SourceConnectionGenerationError):
            bridge.connect(installation_generation=2)
        current[0] = current[0].model_copy(update={"authority_generation": 2})
        with pytest.raises(TrialOnboardingError, match="changed"):
            bridge.connect(installation_generation=1)
        assert requests == [] and resolved == []


def test_connection_rejects_when_no_mapped_mailbox_is_active(tmp_path, monkeypatch):
    with mock_source([directory(suspended=True)]) as (base_url, _):
        bridge, _, _, _ = setup(tmp_path, base_url, monkeypatch)
        with pytest.raises(TrialOnboardingError, match="failed safely"):
            bridge.connect(installation_generation=1)
        assert bridge.lifecycle.snapshot.state is SourceConnectionStateV1.AUTHORIZATION_READY
        assert bridge.available_mailboxes == ()


def test_canary_is_representative_first_mailbox_only(tmp_path, monkeypatch):
    rows = [directory(bob_suspended=False) for _ in range(3)]
    rows.extend([profile(), response({"resultSizeEstimate": 0})])
    with mock_source(rows) as (base_url, requests):
        bridge, _, _, _ = setup(tmp_path, base_url, monkeypatch)
        selected = ("alice@example.com", "bob@example.com")
        assert bridge.connect(installation_generation=1) == selected
        assert bridge.available_mailboxes == selected
        bridge.select_mailboxes(installation_generation=1, mailbox_addresses=selected)
        assert bridge.run_canary(installation_generation=1) == 0
        gmail_requests = [path for path, _ in requests if "/gmail/" in path]
        assert len(gmail_requests) == 2
        assert all("alice%40example.com" in path for path in gmail_requests)
        assert bridge.lifecycle.snapshot.selected_scope_ids == selected


def test_mismatched_projected_key_is_rejected_safely(tmp_path, monkeypatch):
    with mock_source([]) as (base_url, requests):
        bridge, kwargs, _, _ = setup(tmp_path, base_url, monkeypatch)
        wrong_key = (
            service_account_json(private_key_pem())
            .get_secret_value()
            .replace('"client_id": "123456789012345678901"', '"client_id": "999999999999999999999"')
        )
        kwargs["resolve_secret"] = lambda _: SecretStr(wrong_key)
        bridge = GoogleGmailSourceOnboardingBridgeV1(lifecycle=bridge.lifecycle, **kwargs)
        with pytest.raises(TrialOnboardingError, match="failed safely") as error:
            bridge.connect(installation_generation=1)
        assert "private_key" not in str(error.value)
        assert bridge.lifecycle.snapshot.state is SourceConnectionStateV1.AUTHORIZATION_READY
        assert requests == []


def test_restart_does_not_reinterpret_reviewed_owner_mapping(tmp_path, monkeypatch):
    with mock_source([directory(), directory()]) as (base_url, _):
        bridge, kwargs, _, _ = setup(tmp_path, base_url, monkeypatch)
        bridge.connect(installation_generation=1)
        bridge.select_mailboxes(installation_generation=1, mailbox_addresses=("alice@example.com",))
        original = kwargs["configuration"]
        kwargs["configuration"] = original.model_copy(update={"query": "broader-query"})
        with pytest.raises(TrialOnboardingError, match="authority changed"):
            GoogleGmailSourceOnboardingBridgeV1(lifecycle=bridge.lifecycle, **kwargs)


@pytest.mark.parametrize("fault", ["identity", "oversize", "suspended"])
def test_probe_failures_stay_disabled(tmp_path, monkeypatch, fault):
    rows = [directory(), directory(), directory(suspended=fault == "suspended")]
    if fault != "suspended":
        rows.append(profile("bob@example.com" if fault == "identity" else "alice@example.com"))
    if fault == "oversize":
        rows.append(
            response(
                {
                    "resultSizeEstimate": 3,
                    "messages": [{"id": str(i), "threadId": str(i)} for i in range(3)],
                }
            )
        )
    with mock_source(rows) as (base_url, _):
        bridge, _, _, _ = setup(tmp_path, base_url, monkeypatch)
        bridge.connect(installation_generation=1)
        bridge.select_mailboxes(installation_generation=1, mailbox_addresses=("alice@example.com",))
        with pytest.raises(TrialOnboardingError, match="safely"):
            bridge.run_canary(installation_generation=1)
        assert bridge.lifecycle.snapshot.state is SourceConnectionStateV1.SCOPE_SELECTED
        assert not (tmp_path / "active").exists()


def test_recovery_rejects_changed_owner_mapping_and_disabled_artifact(tmp_path, monkeypatch):
    with mock_source([directory(), directory(), directory(), directory()]) as (base_url, _):
        bridge, kwargs, _, _ = setup(tmp_path, base_url, monkeypatch)
        bridge.connect(installation_generation=1)
        bridge.select_mailboxes(installation_generation=1, mailbox_addresses=("alice@example.com",))
        restored = SourceConnectionLifecycleV1.restore(
            snapshot=bridge.lifecycle.snapshot, receipts=bridge.lifecycle.receipts
        )
        GoogleGmailSourceOnboardingBridgeV1(lifecycle=restored, **kwargs)
        path = tmp_path / "disabled.json"
        disabled = GmailInstallationConfigV1.model_validate_json(path.read_bytes())
        path.unlink()
        write_private_contract(
            path,
            disabled.model_copy(
                update={
                    "selected_mailboxes": (
                        disabled.selected_mailboxes[0].model_copy(
                            update={"owner_principal_id": "wrong-owner"}
                        ),
                    )
                }
            ),
        )
        with pytest.raises(TrialOnboardingError, match="reviewed selection"):
            GoogleGmailSourceOnboardingBridgeV1(lifecycle=restored, **kwargs)
