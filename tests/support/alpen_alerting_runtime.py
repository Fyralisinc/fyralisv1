"""Fixed local Alpen replay. No model-selected commands or external accounts."""

import hashlib
import importlib.util
import json
import os
import resource
import signal
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlparse

from fyralis.tools import ToolRejected

MUTABLE = ("common/errors.go", "erpc/networks.go", "erpc/projects.go", "erpc/http_server.go")


def revision(checkout):
    for name in MUTABLE:
        path = checkout / name
        if path.resolve() != path:
            raise ToolRejected(
                "outside_scope", "Source must be a regular owned path, not a symlink."
            )
    return hashlib.sha256(
        json.dumps(
            {name: hashlib.sha256((checkout / name).read_bytes()).hexdigest() for name in MUTABLE},
            sort_keys=True,
        ).encode()
    ).hexdigest()


def sandbox(read_roots, write_roots, *, executable=None, outgoing=(), incoming=(), build=False):
    rules = ["(version 1)", "(allow default)", "(deny network*)"]
    reads = [
        "/System",
        "/usr",
        "/Library/Apple",
        "/private/var/db/timezone",
        "/private/var/db/dyld",
        "/dev/null",
        "/dev/urandom",
        "/dev/random",
        *read_roots,
        *write_roots,
    ]
    read_filters = " ".join("(subpath " + json.dumps(str(path)) + ")" for path in reads)
    write_filters = " ".join(
        "(subpath " + json.dumps(str(path)) + ")" for path in ["/dev/null", *write_roots]
    )
    private = '(require-any (subpath "/Users") (subpath "/private") (subpath "/Volumes"))'
    rules.append(
        "(deny file-read-data (require-all "
        + private
        + " (require-not (require-any "
        + read_filters
        + "))))"
    )
    rules.append("(deny file-write* (require-not (require-any " + write_filters + ")))")
    for port in outgoing:
        rules.append('(allow network-outbound (remote ip "localhost:' + str(port) + '"))')
    for port in incoming:
        rules.append(
            '(allow network-bind network-inbound (local ip "localhost:' + str(port) + '"))'
        )
    return "\n".join(rules)


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class LocalReplay:
    def __init__(self, assets, output):
        self.assets, self.output = Path(assets).resolve(), Path(output).resolve()
        self.output.mkdir(parents=True, exist_ok=True)
        proof = json.loads((self.assets / "native-replay-proof.json").read_text())
        for name in ("probe.py", "alert_probe.py"):
            assert (
                hashlib.sha256((self.assets / name).read_bytes()).hexdigest()
                == proof["sha256"][name]
            )

    def rpc(self, binary, name, *, baseline=False):
        probe = _load(Path(__file__).with_name("alpen_rpc_probe.py"), "alpen_native_probe")
        probe.ROOT = self.output

        def confined(argv, **kwargs):
            assert (
                argv[0] == "/usr/bin/sandbox-exec"
                and Path(argv[3]).resolve() == Path(binary).resolve()
            )
            config = json.loads(Path(argv[argv.index("--config") + 1]).read_text())
            upstreams = config["projects"][0]["upstreams"]
            assert all(urlparse(u["endpoint"]).hostname == "127.0.0.1" for u in upstreams)
            run = Path(kwargs["cwd"]).resolve()
            profile = sandbox(
                [Path(binary).resolve(), run],
                [run],
                executable=binary,
                outgoing=[urlparse(u["endpoint"]).port for u in upstreams],
                incoming=[config["server"]["httpPortV4"], config["metrics"]["port"]],
            )
            (run / "sandbox.sb").write_text(profile)

            def limit_logs():
                resource.setrlimit(resource.RLIMIT_FSIZE, (16 * 1024 * 1024, 16 * 1024 * 1024))

            return subprocess.Popen(
                [*argv[:2], profile, *argv[3:]], **kwargs, preexec_fn=limit_logs
            )

        probe.subprocess = SimpleNamespace(
            Popen=confined, STDOUT=subprocess.STDOUT, TimeoutExpired=subprocess.TimeoutExpired
        )
        return probe.run_case(name, binary, baseline=baseline)

    def alerts(self, noise, name):
        probe = _load(self.assets / "probe.py", "alpen_alert_probe_dependency")
        previous = sys.modules.get("probe")
        sys.modules["probe"] = probe
        try:
            alert = _load(self.assets / "alert_probe.py", "alpen_native_alerts")
        finally:
            if previous is None:
                sys.modules.pop("probe", None)
            else:
                sys.modules["probe"] = previous
        # Keep immutable assets at their pinned paths; only output belongs to this run.
        old_root = alert.ROOT
        folder = self.output / name
        for asset in ("loki", "grafana-runtime"):
            link = self.output / asset
            if not link.exists():
                link.symlink_to(old_root / asset)
        alert.ROOT = self.output
        result = alert.run_case(name, noise)
        if not result.get("completed"):
            raise RuntimeError("Immutable alert fixture failed: " + json.dumps(result.get("error")))
        assert folder.joinpath("result.json").is_file()
        return result

    def build(self, checkout, name):
        checkout = Path(checkout).resolve()
        run = self.output / name
        run.mkdir(exist_ok=False)
        for folder in ("home", "tmp"):
            (run / folder).mkdir()
        binary = run / "erpc"
        cache, modules, toolchain = (
            self.assets / "go-cache",
            self.assets / "go-path",
            self.assets / "toolchain/go",
        )
        profile = sandbox([checkout, toolchain, modules, cache], [run, cache], build=True)
        (run / "sandbox.sb").write_text(profile)
        env = dict(
            PATH="/usr/bin:/bin",
            HOME=str(run / "home"),
            TMPDIR=str(run / "tmp"),
            LANG="C",
            TZ="UTC",
            GOTOOLCHAIN="local",
            GOTELEMETRY="off",
            CGO_ENABLED="0",
            GOCACHE=str(cache),
            GOPATH=str(modules),
            GOPROXY="off",
            GOSUMDB="off",
        )
        command = [
            "/usr/bin/sandbox-exec",
            "-p",
            profile,
            str(toolchain / "bin/go"),
            "build",
            "-buildvcs=false",
            "-mod=readonly",
            "-p",
            "2",
            "-o",
            str(binary),
            "./cmd/erpc",
        ]
        with (run / "build.log").open("wb") as log:
            process = subprocess.Popen(
                command,
                cwd=checkout,
                env=env,
                stdout=log,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
            try:
                code = process.wait(timeout=120)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGTERM)
                try:
                    process.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    os.killpg(process.pid, signal.SIGKILL)
                    process.wait(timeout=3)
                raise TimeoutError("Fixed offline Go build exceeded 120 seconds") from None
        return binary if code == 0 else None, (run / "build.log").read_text()[-8000:]

    def evaluate(self, checkout, name):
        source = revision(checkout)
        binary, errors = self.build(checkout, name + "-build")
        result = dict(done=True, goal_met=False, source_revision=source, run_id=name)
        if binary is None:
            result.update(build_ok=False, feedback=errors)
        else:
            rpc = self.rpc(binary, name + "-rpc")
            if "ignored" not in rpc or "healthy_after" not in rpc:
                raise RuntimeError(
                    "RPC fixture did not reach its required observation: " + json.dumps(rpc)
                )
            raw = (self.output / (name + "-rpc") / "ignored-request.log").read_text()
            alerts = self.alerts(raw.splitlines() * 30, name + "-alerts")
            result.update(
                build_ok=True,
                rpc_ok=rpc["passed"],
                elapsed_ms=rpc["ignored"]["elapsed_ms"],
                log_bytes=rpc["ignored_log_bytes"],
                alert_delivered=alerts["real_fault_alerts"] > 0,
                query_status=alerts["loki_query"]["status"],
                feedback=rpc.get("error"),
            )
            result["goal_met"] = (
                rpc["passed"] and result["alert_delivered"] and result["query_status"] == 200
            )
        assert revision(checkout) == source, "Read-only checks changed the source"
        (self.output / (name + "-measurement.json")).write_text(json.dumps(result, indent=2) + "\n")
        return result
