"""The media lane uses the project's authenticated CLI and bounded typed file inputs."""

import json
import sys
from dataclasses import replace

import pytest

from fyralis.providers import CodexCliConfig, CodexCliProtocolError, CodexMediaTransport
from fyralis.providers.codex_media import media_turn_input


def fake_media_cli(directory, reading, *, fault=None):
    """Real stdio process, entirely synthetic server, never a provider executable."""
    executable = directory / "fixture-media-server"
    body = f"""#!{sys.executable}
import sys,json
from pathlib import Path
reading={reading!r}
fault={fault!r}
thread='fixture-thread'
def emit(value):
 print(json.dumps(value),flush=True)
for line in sys.stdin:
 value=json.loads(line)
 method=value['method']; ordinal=value.get('id')
 if method=='initialize':
  emit({{'id':ordinal,'result':{{'userAgent':'synthetic'}}}})
 elif method=='model/list':
  emit({{'id':ordinal,'result':{{'data':[{{'model':'gpt-6-sol',
   'inputModalities':(
    ['text','image'] if fault=='unsupported_audio' else ['text','image','audio'])}}]}}}})
 elif method=='thread/start':
  p=value['params']
  assert p['ephemeral'] and p['approvalPolicy']=='never'
  assert not any(p['config']['features'].values())
  assert all(not v['enabled'] for v in p['config']['mcp_servers'].values())
  assert all(not v['enabled'] for v in p['config']['plugins'].values())
  assert p['dynamicTools']==[]
  if fault=='mcp':
   emit({{'method':'mcpServer/startupStatus/updated','params':{{'threadId':thread,
    'name':'unexpected','status':'starting'}}}})
  emit({{'id':ordinal,'result':{{'thread':{{'id':thread}},'model':p['model'],
   'approvalPolicy':'never','sandbox':{{
    'type':'workspaceWrite' if fault=='policy' else 'readOnly'}}}}}})
 elif method=='turn/start':
  p=value['params']
  assert p['outputSchema']['additionalProperties'] is False
  assert p['effort']=='medium'
  assert all(Path(x['path']).read_bytes() for x in p['input'] if x['type']!='text')
  emit({{'id':ordinal,'result':{{'turn':{{'id':'turn1','status':'inProgress'}}}}}})
  if fault=='eof': sys.exit(0)
  emit({{'method':'item/completed','params':{{'threadId':thread,'turnId':'turn1',
    'item':{{'type':'userMessage','content':p['input']}}}}}})
  emit({{'method':'thread/tokenUsage/updated','params':{{'threadId':thread,
    'tokenUsage':{{'total':{{'inputTokens':123,'outputTokens':60}}}}}}}})
  emit({{'method':'item/completed','params':{{'threadId':thread,'turnId':'turn1',
    'item':{{'type':'commandExecution' if fault=='tool' else 'agentMessage',
     'phase':'final_answer','text':json.dumps(reading)}}}}}})
  emit({{'method':'turn/completed','params':{{'threadId':thread,'turn':{{
    'id':'foreign' if fault=='foreign' else 'turn1','status':'completed'}}}}}})
"""
    executable.write_text(body)
    executable.chmod(0o700)
    return CodexMediaTransport(
        replace(CodexCliConfig(), executable=str(executable), timeout_seconds=5)
    )


def test_native_file_inputs_are_typed_and_preserve_order(tmp_path):
    image, audio = tmp_path / "original.png", tmp_path / "original.wav"
    image.write_bytes(b"image")
    audio.write_bytes(b"audio")
    result = media_turn_input("read the originals", (("localImage", image), ("localAudio", audio)))
    assert result == [
        {"type": "text", "text": "read the originals"},
        {"type": "localImage", "path": str(image.resolve())},
        {"type": "localAudio", "path": str(audio.resolve())},
    ]
    assert all("api_key" not in str(item) for item in result)


def test_integration_overrides_disable_nested_sources_without_copying_secrets(tmp_path):
    import tomllib

    from fyralis.providers.codex_media import disabled_integrations, inline_toml

    config = tmp_path / "config.toml"
    config.write_text(
        '[mcp_servers.source]\nurl="https://example.invalid"\n'
        'token="secret"\n[plugins."tool@provider"]\nenabled=true\n'
    )
    settings = disabled_integrations(config)
    assert settings == {
        "mcp_servers": {"source": {"enabled": False}},
        "plugins": {"tool@provider": {"enabled": False}},
    }
    assert "secret" not in str(settings) and "example.invalid" not in str(settings)
    assert tomllib.loads("config=" + inline_toml(settings))["config"] == settings


@pytest.mark.parametrize(
    "fault", [None, "policy", "eof", "tool", "foreign", "mcp", "unsupported_audio"]
)
def test_cli_stdio_success_and_protocol_failures(tmp_path, monkeypatch, fault):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    source = tmp_path / "source.wav"
    source.write_bytes(b"synthetic original")
    reading = {
        "units": [
            {
                "unit": 1,
                "coverage": "limited",
                "limitations": ["machine reading"],
                "fragments": [{"kind": "text", "text": "source content"}],
            }
        ]
    }
    transport = fake_media_cli(tmp_path, reading, fault=fault)
    receipts = []

    def run():
        return transport.read(
            prompt="Read this source",
            schema={"type": "object", "additionalProperties": False},
            files=(("localAudio", source),),
            workspace=tmp_path,
            receipt_sink=receipts.append,
        )

    if fault is None:
        result = run()
        assert json.loads(result.text) == reading
        assert result.input_tokens == 123 and result.output_tokens == 60
        assert result.thread_id == "fixture-thread"
    else:
        with pytest.raises(CodexCliProtocolError):
            run()
    assert len(receipts) == 1
    events = json.loads(receipts[0])["events"]
    assert events
    if fault in {"policy", "mcp", "unsupported_audio"}:
        assert not any(x.get("method") == "turn/completed" for x in events)
        assert not any(x.get("method") == "turn/start" for x in json.loads(receipts[0])["requests"])


@pytest.mark.parametrize("unsupported", [False, True])
def test_dispatch_reservation_occurs_only_after_modality_admission(tmp_path, unsupported):
    from fyralis.providers import ConversationAllowanceExceeded

    source = tmp_path / "source.wav"
    source.write_bytes(b"synthetic")
    transport = fake_media_cli(tmp_path, {}, fault="unsupported_audio" if unsupported else None)
    reserved = []
    receipts = []

    def reserve():
        reserved.append(True)
        raise ConversationAllowanceExceeded("bounded synthetic hold")

    transport.before_model_turn = reserve
    with pytest.raises((ConversationAllowanceExceeded, CodexCliProtocolError)):
        transport.read(
            prompt="read",
            schema={"type": "object"},
            files=(("localAudio", source),),
            workspace=tmp_path,
            receipt_sink=receipts.append,
        )
    assert reserved == ([] if unsupported else [True])
    assert not any(e.get("method") == "turn/start" for e in json.loads(receipts[0])["requests"])


def test_media_reply_honors_configured_response_limit(tmp_path):
    source = tmp_path / "input.wav"
    source.write_bytes(b"synthetic")
    reading = {"reading": "A" * 70_000}
    transport = fake_media_cli(tmp_path, reading)
    payload_bytes = len(json.dumps(reading).encode())
    transport.config = replace(transport.config, response_bytes=payload_bytes - 1)
    args = {
        "prompt": "Read",
        "schema": {"type": "object", "additionalProperties": False},
        "files": (("localAudio", source),),
        "workspace": tmp_path,
    }
    with pytest.raises(CodexCliProtocolError, match="exceeds response limit"):
        transport.read(**args)
    transport.config = replace(transport.config, response_bytes=payload_bytes)
    assert json.loads(transport.read(**args).text) == reading
