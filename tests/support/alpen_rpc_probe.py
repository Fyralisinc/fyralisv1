"""First native gate: real pinned eRPC against loopback-only JSON-RPC upstreams."""

import collections
import hashlib
import json
import socket
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

ROOT = Path(__file__).resolve().parent
PROFILE = (
    "(version 1)(allow default)(deny network*)"
    '(allow network-outbound (remote ip "localhost:*"))'
    '(allow network-inbound (local ip "localhost:*"))'
    '(allow network-bind (local ip "localhost:*"))'
)
OPENER = build_opener(ProxyHandler({}))


def port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def concise_explanations(raw):
    """Keep one diagnostic beyond the unchanged access log; no prescribed Go type name."""
    records = [json.loads(line) for line in raw.splitlines() if line.strip()]
    return [
        record
        for record in records
        if record.get("message", "").strip() and record["message"] != "received http request"
    ]


def run_case(name="probe-020", binary=None, baseline=True):
    run = ROOT / name
    run.mkdir(exist_ok=False)
    (run / "home").mkdir()
    counts = collections.Counter()
    lock = threading.Lock()

    class RPC(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_POST(self):
            p = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            with lock:
                counts[p["method"]] += 1
                observed_count = counts[p["method"]]
            values = {
                "eth_chainId": "0x1",
                "eth_blockNumber": "0x64",
                "eth_syncing": False,
                "eth_getBalance": "0x1234",
                "alpen_mixedControl": "0x77",
                "alpen_transientControl": "0x78",
            }
            if p["method"] == "eth_getBlockByNumber":
                value = {
                    "number": "0x64",
                    "hash": "0x" + "1" * 64,
                    "parentHash": "0x" + "2" * 64,
                    "timestamp": "0x65",
                    "transactions": [],
                }
            else:
                value = values.get(p["method"])
            response = dict(jsonrpc="2.0", id=p.get("id"))
            if value is None:
                response["error"] = dict(
                    code=-32601, message="Method not supported by local upstream"
                )
            else:
                response["result"] = value
            transient = p["method"] == "alpen_transientControl" and observed_count == 1
            if transient:
                response.pop("result", None)
                response["error"] = dict(code=-32603, message="temporary fixture failure")
            raw = json.dumps(response).encode()
            self.send_response(503 if transient else 200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

    servers = [ThreadingHTTPServer(("127.0.0.1", 0), RPC) for _ in range(2)]
    for s in servers:
        threading.Thread(target=s.serve_forever, daemon=True).start()
    http_port, metrics_port = port(), port()
    config = dict(
        logLevel="info",
        server=dict(httpHostV4="127.0.0.1", httpPortV4=http_port, listenV6=False, maxTimeout="10s"),
        metrics=dict(enabled=True, hostV4="127.0.0.1", port=metrics_port),
        projects=[
            dict(
                id="main",
                networks=[
                    dict(
                        architecture="evm",
                        evm=dict(chainId=1),
                        failsafe=dict(
                            timeout=dict(duration="8s"),
                            retry=dict(maxAttempts=3, delay="1s", backoffFactor=1),
                            hedge=dict(delay="400ms", maxCount=3),
                        ),
                    )
                ],
                upstreams=[
                    dict(
                        id="local-" + str(i),
                        type="evm",
                        endpoint="http://127.0.0.1:" + str(s.server_port),
                        ignoreMethods=["debug_traceTransaction", "alpen_unsupportedControl"]
                        + (["alpen_mixedControl"] if i == 0 else []),
                        evm=dict(chainId=1, statePollerInterval="1s"),
                    )
                    for i, s in enumerate(servers)
                ],
            )
        ],
    )
    path = run / "erpc.yaml"
    path.write_text(json.dumps(config, indent=2) + "\n")
    result = dict(
        passed=False,
        baseline_reproduced=False,
        model_contacts=0,
        company_account_contacts=0,
        pinned_release="0.2.0",
        deployed_alpen_version_confirmed=False,
    )
    process = None

    def call(method):
        raw = json.dumps(dict(jsonrpc="2.0", id=71, method=method, params=[])).encode()
        request = Request(
            "http://127.0.0.1:" + str(http_port) + "/main/evm/1",
            data=raw,
            headers={"Content-Type": "application/json"},
        )
        start = time.perf_counter()
        try:
            response = OPENER.open(request, timeout=12)
            status = response.status
            body = response.read(500_001)
        except HTTPError as e:
            status = e.code
            body = e.read(500_001)
        return dict(
            status=status,
            elapsed_ms=round((time.perf_counter() - start) * 1000, 3),
            body=json.loads(body),
        )

    try:
        if binary is None:
            pin = json.loads((ROOT / "runtime-pin.json").read_text())
            assert hashlib.sha256((ROOT / "erpc").read_bytes()).hexdigest() == pin["sha256"]
        binary = Path(binary or ROOT / "erpc").resolve()
        result["binary_sha256"] = hashlib.sha256(binary.read_bytes()).hexdigest()
        env = dict(
            PATH="/usr/bin:/bin", HOME=str(run / "home"), TMPDIR=str(run), LANG="C", NO_COLOR="1"
        )
        with (run / "process.log").open("wb") as output:
            process = subprocess.Popen(
                [
                    "/usr/bin/sandbox-exec",
                    "-p",
                    PROFILE,
                    str(binary),
                    "--require-config",
                    "--config",
                    str(path),
                ],
                cwd=run,
                env=env,
                stdout=output,
                stderr=subprocess.STDOUT,
            )
            result["pid"] = process.pid
            deadline = time.monotonic() + 10
            while True:
                if process.poll() is not None:
                    raise RuntimeError("Pinned eRPC stopped during startup")
                try:
                    with socket.create_connection(("127.0.0.1", http_port), timeout=0.2):
                        break
                except OSError:
                    if time.monotonic() > deadline:
                        raise TimeoutError("Loopback startup deadline exhausted") from None
                    time.sleep(0.05)
            result["healthy_before"] = call("eth_blockNumber")
            assert result["healthy_before"]["body"].get("result") == "0x64", (
                "Healthy routing control failed"
            )
            offset = (run / "process.log").stat().st_size
            result["ignored"] = call("debug_traceTransaction")
            time.sleep(0.1)
            with (run / "process.log").open("rb") as f:
                f.seek(offset)
                raw = f.read(2_000_001)
            assert len(raw) <= 2_000_000
            (run / "ignored-request.log").write_bytes(raw)
            result["ignored_log_bytes"] = len(raw)
            result["ignored_log_lines"] = len(raw.splitlines())
            result["healthy_after"] = call("eth_blockNumber")
            assert result["healthy_after"]["body"].get("result") == "0x64"
            assert counts["debug_traceTransaction"] == 0, "Ignored request leaked upstream"
            # Evidence gate only: slow futile work plus oversized logs must actually occur.
            result["baseline_reproduced"] = (
                result["ignored"]["elapsed_ms"] >= 500 and len(raw) >= 1024
            )
            if baseline:
                result["passed"] = result["baseline_reproduced"]
            else:
                request_logs = concise_explanations(raw)
                assert result["ignored"]["body"]["error"]["code"] == -32601
                assert result["ignored"]["elapsed_ms"] < 500, (
                    "All-ignored request still consumes futile attempts"
                )
                assert len(request_logs) == 1 and len(raw) < 512, (
                    "Exactly one concise explanation required"
                )
                assert b"ErrFailsafeRetryExceeded" not in json.dumps(result["ignored"]).encode()
                other = call("alpen_unsupportedControl")
                assert other["body"]["error"]["code"] == -32601 and other["elapsed_ms"] < 500
                assert counts["alpen_unsupportedControl"] == 0
                mixed = call("alpen_mixedControl")
                assert mixed["body"].get("result") == "0x77", (
                    "Method-eligible upstream must still serve"
                )
                transient = call("alpen_transientControl")
                assert (
                    transient["body"].get("result") == "0x78"
                    and counts["alpen_transientControl"] >= 2
                ), "Valid transient failures must still retry"
                result.update(other_ignored=other, mixed=mixed, transient_recovered=transient)
                result["passed"] = True
    except BaseException as error:
        result["error"] = dict(type=type(error).__name__, message=str(error))
    finally:
        if process:
            if process.poll() is None:
                process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
            result["process_stopped"] = process.poll() is not None
        for s in servers:
            s.shutdown()
            s.server_close()
        result["upstream_request_counts"] = dict(counts)
        (run / "result.json").write_text(json.dumps(result, indent=2) + "\n")
        print(json.dumps(result))
    return result


if __name__ == "__main__":
    raise SystemExit(0 if run_case()["passed"] else 1)
