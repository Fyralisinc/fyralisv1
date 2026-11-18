"""Synthetic source authority bytes must survive separate process hash seeds."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = r"""
import hashlib,json
from fyralis.app.discord_sourceauthority import CurrentDiscordSelectionV1
from fyralis.app.discord_gateway_runtime import discord_gateway_selection_digest_v1
from fyralis.connectors.discord.normalization import (
 DiscordRawNormalizerV1,discord_authority_digest_v1,
)
from fyralis.connectors.runtime import deserialize_raw_capture_message
from tests.connectors.test_chat_native_transport import captured,VERSIONS,DISCORD_FIXTURES
raw=b'['+(DISCORD_FIXTURES/'native_message.json').read_bytes()+b']'
authority,objects,delivery=captured('discord',raw,ingress='discord_rest',resource_kind='channel_messages',resource_id='300000000000000003/start')
grants=frozenset({'GUILDS','GUILD_MESSAGES','GUILD_MESSAGE_REACTIONS','MESSAGE_CONTENT'})
authority=authority.model_copy(update={'granted_intents':grants})
selection=CurrentDiscordSelectionV1(authority,('300000000000000003',))
changed=authority.model_copy(update={'granted_intents':grants|{'GUILD_MEMBERS'}})
changed_selection=CurrentDiscordSelectionV1(changed,selection.selected_channel_ids)
output=DiscordRawNormalizerV1(authority,producer_versions=VERSIONS)(deserialize_raw_capture_message(delivery.message),raw,delivery)
assert len(output)==1 and output[0].kind.value=='normalized_envelope'
sha=lambda b:hashlib.sha256(b).hexdigest()
print(json.dumps({
 'authority_digest':discord_authority_digest_v1(authority),
 'selection_digest':discord_gateway_selection_digest_v1(selection),
 'model_dump_json_sha256':sha(authority.model_dump_json().encode()),
 'normalized_same_wire_sha256':sha(output[0].payload),
 'changed_authority_digest':discord_authority_digest_v1(changed),
 'changed_selection_digest':discord_gateway_selection_digest_v1(changed_selection),
 'python_frozenset_preserved':isinstance(authority.model_dump(mode='python')['granted_intents'],frozenset),
 'permissions_preserved':authority.granted_intents==grants,
},sort_keys=True))
"""


@pytest.fixture(scope="module")
def observations():
    root = Path(__file__).resolve().parents[2]
    result = []
    for seed in range(1, 6):
        process = subprocess.run(
            [sys.executable, "-c", SCRIPT],
            cwd=root,
            env={"PYTHONHASHSEED": str(seed), "PYTHONPATH": str(root / "src"), "PATH": os.defpath},
            capture_output=True,
            text=True,
            timeout=30,
            check=True,
        )
        result.append(json.loads(process.stdout))
    return result


@pytest.mark.parametrize(
    "field",
    [
        "authority_digest",
        "selection_digest",
        "model_dump_json_sha256",
        "normalized_same_wire_sha256",
    ],
)
def test_identical_source_authority_and_same_wire_semantics_are_cross_process_stable(
    observations, field
):
    digests = {row[field] for row in observations}
    assert len(digests) == 1, {"field": field, "distinct_digests": sorted(digests)}


def test_python_grants_remain_frozenset_and_changed_grant_changes_both_digests(observations):
    for row in observations:
        assert row["python_frozenset_preserved"] and row["permissions_preserved"]
        assert row["changed_authority_digest"] != row["authority_digest"]
        assert row["changed_selection_digest"] != row["selection_digest"]
