"""Qualify named-tunnel origin rules and managed Services without Cloudflare credentials."""

from __future__ import annotations

import json
import os
import subprocess
import time
import uuid
from pathlib import Path
from typing import Any

import psycopg
from confluent_kafka import Consumer, TopicPartition

from scripts.qualify_local_github_managed_roles import ROOT, K, kubectl, ready_pod, snapshot, wait
from scripts.render_local_github_tunnel_config import tunnel_config

IMAGE = (
    "cloudflare/cloudflared@sha256:b94b96edf2c9c4360f8879c8580cfaa99077f19c849ec595ca2f711b27d4f344"
)
CONTROL = "fyralis.v1.control.github"

PROBE = r"""
import base64,hashlib,hmac,http.client,json,os,socket,ssl,sys,uuid
from urllib.parse import urlsplit
from pathlib import Path
from confluent_kafka import Consumer,TopicPartition
from fyralis.app.source_poll_runtime_environment import _object_configuration
from fyralis.connectors.runtime import RawCaptureMessageV3,S3RawObjectStore
v=json.loads(sys.argv[1]); origin=v['rules'][1]; u=urlsplit(origin['service'])
assert origin['originRequest']['noTLSVerify'] is False
def tls_request(path):
    c=http.client.HTTPConnection(u.hostname,u.port,timeout=30)
    context=ssl.create_default_context(cadata=v['ca'])
    c.sock=context.wrap_socket(socket.create_connection((u.hostname,u.port),10),
                              server_hostname=origin['originRequest']['originServerName'])
    try:
        c.request('GET',path);r=c.getresponse();r.read();return r.status
    finally:c.close()
assert tls_request('/healthz')==200 and tls_request('/')==200 and tls_request('/sources')==401
try:
    with socket.create_connection((u.hostname,u.port),10) as s:
        with ssl.create_default_context().wrap_socket(s,server_hostname='localhost'):pass
except ssl.SSLCertVerificationError:pass
else:raise AssertionError('untrusted origin certificate must be rejected')
c=Consumer({'bootstrap.servers':os.environ['FYRALIS_RAW_KAFKA_BOOTSTRAP_SERVERS'],
            'group.id':'managed-origin-probe-'+uuid.uuid4().hex,'enable.auto.commit':False})
objects=S3RawObjectStore(_object_configuration(dict(os.environ)))
try:
    c.assign([TopicPartition('fyralis.v1.raw.github',v['raw_partition'],v['raw_offset'])])
    r=c.poll(15);assert r is not None and not r.error() and r.offset()==v['raw_offset']
    m=RawCaptureMessageV3.model_validate_json(r.value(),strict=True)
    assert m.ingress_kind=='github_webhook_wakeup'
    envelope=json.loads(objects.read_verified(m.object_key,expected_digest=m.object_content_digest))
finally:c.close();objects.close()
body=base64.b64decode(envelope['body_base64']);guid=str(uuid.uuid4());bad_guid=str(uuid.uuid4())
secret=Path('/var/run/secrets/fyralis/github/webhook-secret').read_bytes().strip()
sig='sha256='+hmac.new(secret,body,hashlib.sha256).hexdigest()
u=urlsplit(v['rules'][0]['service'])
def post(signature,delivery):
    c=http.client.HTTPConnection(u.hostname,u.port,timeout=30)
    try:
        c.request('POST','/webhooks/github',body=body,headers={
            'Content-Type':'application/json','X-GitHub-Event':envelope['event_name'],
            'X-GitHub-Delivery':delivery,'X-Hub-Signature-256':signature})
        r=c.getresponse();r.read();return r.status
    finally:c.close()
assert post('sha256'+'='+'0'*64,bad_guid)==503
assert post(sig,guid)==204
print(json.dumps({'health_status':200,'login_status':200,'unauthenticated_sources_status':401,
    'untrusted_ca_rejected':True,'signed_webhook_status':204,'bad_signature_status':503,
    'local_signed_delivery_guid':guid,'rejected_delivery_guid':bad_guid}))
"""


def main() -> None:
    os.umask(0o077)
    run = ROOT / ("managed-ingress-" + uuid.uuid4().hex[:12])
    run.mkdir(mode=0o700)
    baseline = snapshot()
    (run / "baseline.json").write_text(json.dumps(baseline, indent=2) + "\n")
    # Reserved test-only DNS name; never changes the live origin or provider destination.
    hostname = "connect.fyralis.invalid"
    config = tunnel_config(hostname)
    (run / "cloudflare-api-config.json").write_text(json.dumps(config, indent=2) + "\n")
    local = run / "cloudflared-config.json"
    local.write_text(json.dumps(config["config"]))
    cli = [
        "docker",
        "run",
        "--rm",
        "--network",
        "none",
        "-v",
        f"{local}:/config.json:ro",
        "-v",
        f"{ROOT}/tls/tls.crt:/etc/cloudflared/origin-ca/tls.crt:ro",
        IMAGE,
        "tunnel",
        "--config",
        "/config.json",
        "ingress",
    ]
    # The Docker image is non-root; these two files contain public configuration/CA only.
    local.chmod(0o644)
    outputs = [subprocess.check_output([*cli, "validate"], stderr=subprocess.STDOUT).decode()]
    rules = config["config"]["ingress"]  # type: ignore[index]
    for path, expected in [
        ("/webhooks/github", rules[0]["service"]),
        ("/webhooks/github?delivery=1", rules[0]["service"]),
        ("/sources", rules[1]["service"]),
        ("/webhooks/github/extra", rules[1]["service"]),
    ]:
        output = subprocess.check_output(
            [*cli, "rule", f"https://{hostname}{path}"], stderr=subprocess.STDOUT
        ).decode()
        assert expected in output
        outputs.append(output)
    output = subprocess.check_output(
        [*cli, "rule", "https://unrelated.invalid/webhooks/github"], stderr=subprocess.STDOUT
    ).decode()
    assert "http_status:404" in output
    outputs.append(output)
    (run / "cloudflared-rule-validation.txt").write_text("\n".join(outputs))
    previous = json.loads(
        Path("docs/reports/artifacts/github-public-ingress-20261114.json").read_text()
    )
    custody = previous["provider_qualification"]["native_webhook_custody"]
    parameters = {
        "rules": rules,
        "ca": (ROOT / "tls/tls.crt").read_text(),
        "raw_partition": custody["raw_partition"],
        "raw_offset": custody["raw_offset"],
    }
    audit = Consumer(
        {
            "bootstrap.servers": "127.0.0.1:19092",
            "group.id": "managed-ingress-audit",
            "enable.auto.commit": False,
        }
    )
    metadata = audit.list_topics(timeout=15)
    starts = {
        p: audit.get_watermark_offsets(TopicPartition(CONTROL, p), timeout=5)[1]
        for p in metadata.topics[CONTROL].partitions
    }

    def probe() -> Any:
        result = subprocess.run(
            [
                *K,
                "exec",
                "-i",
                "deployment/github-webhook",
                "-c",
                "role",
                "--",
                "python",
                "-",
                json.dumps(parameters),
            ],
            input=PROBE.encode(),
            stdout=subprocess.PIPE,
            check=True,
        )
        return json.loads(result.stdout)

    try:
        before = probe()
        replacements = {}
        for role in ("onboarding", "webhook"):
            old = wait(lambda role=role: ready_pod(role), role + " ready")
            started = time.monotonic()
            kubectl("delete", "pod", old["metadata"]["name"], "--wait=false")

            def replaced(role: str = role, old: Any = old) -> Any:
                pod = ready_pod(role)
                return pod if pod and pod["metadata"]["uid"] != old["metadata"]["uid"] else None

            current = wait(replaced, role + " replacement")
            replacements[role] = {
                "new_pod_uid": current["metadata"]["uid"],
                "seconds_to_ready": round(time.monotonic() - started, 3),
            }
        after = probe()
        required = {before["local_signed_delivery_guid"], after["local_signed_delivery_guid"]}
        rejected = {before["rejected_delivery_guid"], after["rejected_delivery_guid"]}

        def completed() -> Any:
            results = {}
            for p, start in starts.items():
                high = audit.get_watermark_offsets(TopicPartition(CONTROL, p), timeout=5)[1]
                assert high - start <= 100
                if high == start:
                    continue
                audit.assign([TopicPartition(CONTROL, p, start)])
                for expected in range(start, high):
                    message = audit.poll(15)
                    assert (
                        message is not None and not message.error() and message.offset() == expected
                    )
                    value = message.value()
                    assert value is not None
                    payload = json.loads(value)
                    guid = payload["delivery_id"]
                    assert guid not in rejected
                    if guid not in required:
                        continue
                    with psycopg.connect(
                        "postgresql://postgres@127.0.0.1:55439/fyralis_github_local"
                    ) as db:
                        row = db.execute(
                            "SELECT outcome FROM ingestion.pipeline_delivery_receipts "
                            "WHERE stream_name=%s AND partition_id=%s AND offset_id=%s",
                            (CONTROL, p, expected),
                        ).fetchone()
                    if row == ("CONTROL_COMPLETE",):
                        results[guid] = {"partition": p, "offset": expected}
            return results if set(results) == required else None

        controls = wait(completed, "signed controls after service restart")
        final = snapshot()
        for key in ("states", "backfill", "predecessor_captures", "canonical", "quarantined"):
            assert final[key] == baseline[key], key
        report = {
            "scope": "local_named_tunnel_config_and_actual_managed_services",
            "cloudflared_image": IMAGE,
            "reserved_test_hostname": hostname,
            "cloudflared_offline_validation": True,
            "rule_selection_cases": 5,
            "service_urls_unchanged": True,
            "before": before,
            "after": after,
            "pod_replacements": replacements,
            "completed_controls": controls,
            "baseline": baseline,
            "final": final,
            "named_tunnel_live": False,
            "cloudflare_account_or_domain_available": False,
            "think_enabled": False,
        }
        (run / "receipt.json").write_text(json.dumps(report, indent=2) + "\n")
        print(json.dumps({"private_run_directory": str(run), **report}), flush=True)
    finally:
        audit.close()


if __name__ == "__main__":
    main()
