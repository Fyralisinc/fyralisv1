"""Identical saved Discord authority crosses native policy/current-reader processes."""

import json
import subprocess
import sys
from pathlib import Path

import psycopg
import pytest
from psycopg.conninfo import make_conninfo

from fyralis.app.database_access import bind_tenant_session
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from tests.app.test_source_onboarding_discord_runtime import ENGINEERING, _authority
from tests.deployment.test_database_access_postgres import _disposable_database

_REFERENCE = "secret://fixture/discord-cross-seed"
_CHILD = """
import hashlib,json,sys
from pathlib import Path
import psycopg
from fyralis.app.database_access import bind_tenant_session
from fyralis.app.discord_gateway_runtime import discord_gateway_selection_digest_v1
from fyralis.app.discord_sourceauthority import CurrentDiscordSelectionV1
from fyralis.app.managed_native_chat_authority import current_managed_chat_authority_v2
from fyralis.app.source_activation_discord import discord_acquisition_installation_v1
from fyralis.connectors.discord import DiscordNativeAuthorityV1
from fyralis.connectors.runtime import PostgresAcquisitionState
from fyralis.foundation import SystemClock

try:
    phase,configuration_path,authority_path,channel=sys.argv[1:]
    configuration=json.loads(Path(configuration_path).read_text())
    original=Path(authority_path).read_bytes()
    authority=DiscordNativeAuthorityV1.model_validate_json(original,strict=True)
    selection=CurrentDiscordSelectionV1(authority,(channel,))
    readonly=phase=='consumer'
    def connect():
        options='-c statement_timeout=15000 -c default_transaction_read_only='
        c=psycopg.connect(configuration['dsn'],connect_timeout=10,
            options=options+('on' if readonly else 'off'))
        try:
            bind_tenant_session(c,str(authority.tenant_id))
            with c.transaction():
                flags=c.execute("SELECT current_user,rolsuper,rolbypassrls,"
                    "current_setting('transaction_read_only'),current_setting('fyralis.tenant_id'),"
                    "EXISTS(SELECT 1 FROM pg_tables WHERE tableowner=current_user AND schemaname "
                    "IN ('evidence','connector_runtime','objects','ingestion')) "
                    "FROM pg_roles WHERE rolname=current_user").fetchone()
                assert flags==(configuration['role'],False,False,'on' if readonly else 'off',
                               str(authority.tenant_id),False)
            assert c.info.transaction_status.name=='IDLE'
            return c
        except BaseException:
            c.close()
            raise
    if phase=='producer':
        installation=discord_acquisition_installation_v1(selection,
            credential_reference=configuration['reference'],maximum_concurrent_leases=2)
        PostgresAcquisitionState(connect).register_installation(installation,now=SystemClock().now())
    else:
        assert phase=='consumer'
    trusted=current_managed_chat_authority_v2(connect,selection.trusted_authority)
    assert trusted is not None
    print(json.dumps({'ok':True,'authority_json_sha256':hashlib.sha256(original).hexdigest(),
        'authority_digest':trusted.authority_digest,
        'selection_digest':discord_gateway_selection_digest_v1(selection),
        'intent_count':len(authority.granted_intents),'native_current_authority_accepted':True,
        'nonowner_tenant_role_verified':True,'readonly_consumer':readonly}))
except Exception as error:
    print(json.dumps({'ok':False,'error_type':type(error).__name__}))
    raise SystemExit(1)
"""


@pytest.mark.postgres
def test_saved_discord_authority_seed_one_policy_accepts_seed_two_readonly_current_reader(tmp_path):
    with _disposable_database() as (dsn, roles, passwords):
        role = roles["source-runtime"]
        native_dsn = make_conninfo(dsn, user=role, password=passwords["source-runtime"])

        def connect():
            c = psycopg.connect(native_dsn)
            bind_tenant_session(c, "tenant-atlas")
            return c

        authority = _authority().model_copy(update={"enabled": True})
        store = PostgresSourceConnectionStoreV1(connect, tenant_id="tenant-atlas")
        lifecycle = SourceConnectionLifecycleV1(
            connector_installation_id=authority.connector_installation_id,
            installation_generation=3,
            canary_item_limit=2,
            commit_transition=store.commit_transition,
        )
        lifecycle.record_authorization_ready(
            installation_generation=3,
            secret_reference=SourceSecretReferenceV1(secret_id=_REFERENCE),
        )
        lifecycle.record_authority_verified(
            installation_generation=3,
            authority_reference=(
                f"discord-installation:{authority.application_id}:"
                f"{authority.bot_user_id}:{authority.guild_id}"
            ),
        )
        lifecycle.record_scope_selected(installation_generation=3, scope_ids=(ENGINEERING,))
        lifecycle.record_bounded_canary_passed(installation_generation=3, item_count=1)
        lifecycle.record_ready(installation_generation=3)
        lifecycle.activate(installation_generation=3)
        authority_path, configuration_path = tmp_path / "authority.json", tmp_path / "native.json"
        authority_path.write_text(authority.model_dump_json())
        configuration_path.write_text(
            json.dumps({"dsn": native_dsn, "role": role, "reference": _REFERENCE})
        )
        for path in (authority_path, configuration_path):
            path.chmod(0o600)

        def child(phase, seed):
            result = subprocess.run(
                [
                    sys.executable,
                    "-c",
                    _CHILD,
                    phase,
                    str(configuration_path),
                    str(authority_path),
                    ENGINEERING,
                ],
                cwd=Path(__file__).resolve().parents[2],
                env={
                    "PYTHONHASHSEED": str(seed),
                    "PYTHONPATH": str(Path(__file__).resolve().parents[2] / "src"),
                },
                capture_output=True,
                text=True,
                timeout=45,
            )
            # Child output contains only fixed status/types and synthetic authority hashes.
            # Never forward stderr, connection configuration or an arbitrary exception string.
            output = json.loads(result.stdout)
            if result.returncode or not output.get("ok"):
                raise AssertionError(f"{phase} native handoff rejected: {output.get('error_type')}")
            return output

        producer, consumer = child("producer", 1), child("consumer", 2)
        assert producer.pop("readonly_consumer") is False
        assert consumer.pop("readonly_consumer") is True
        assert producer == consumer
        assert producer["intent_count"] == len(authority.granted_intents) == 4
