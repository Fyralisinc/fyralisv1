"""Keep the qualification-only localhost forward bound to the current ready UI pod."""

import argparse
import ipaddress
import json
import signal
import subprocess
from threading import Event


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kubectl", required=True)
    parser.add_argument("--kubeconfig", required=True)
    parser.add_argument("--log", required=True)
    parser.add_argument("--namespace", default="local-qualification")
    parser.add_argument("--local-port", type=int, default=8790)
    parser.add_argument("--pod-selector", default="app=collaboration-onboarding")
    parser.add_argument("--target-port", type=int, default=8443)
    parser.add_argument("--local-address", type=ipaddress.ip_address, default="127.0.0.1")
    args = parser.parse_args()
    if not args.local_address.is_loopback:
        parser.error("local address must be loopback")
    if not 1 <= args.target_port <= 65535:
        parser.error("target port must be between 1 and 65535")
    if not 1024 <= args.local_port <= 65535:
        parser.error("local port must be between 1024 and 65535")
    stopped = Event()
    for kind in (signal.SIGTERM, signal.SIGINT):
        signal.signal(kind, lambda *_: stopped.set())
    command = [args.kubectl, "--kubeconfig", args.kubeconfig, "-n", args.namespace]
    forward: subprocess.Popen[bytes] | None = None
    selected = None

    def close_forward() -> None:
        if forward is not None and forward.poll() is None:
            forward.terminate()
            try:
                forward.wait(timeout=5)
            except subprocess.TimeoutExpired:
                forward.kill()
                forward.wait()

    with open(args.log, "ab") as output:
        try:
            while not stopped.is_set():
                result = subprocess.run(
                    [*command, "get", "pods", "-l", args.pod_selector, "-o", "json"],
                    capture_output=True,
                    timeout=10,
                )
                if result.returncode == 0:
                    pods = [
                        pod
                        for pod in json.loads(result.stdout)["items"]
                        if not pod["metadata"].get("deletionTimestamp")
                        and any(
                            c["type"] == "Ready" and c["status"] == "True"
                            for c in pod["status"].get("conditions", [])
                        )
                    ]
                    pod = max(pods, key=lambda p: p["metadata"]["creationTimestamp"], default=None)
                    uid = pod["metadata"]["uid"] if pod else None
                    if (
                        pod is not None
                        and uid
                        and (uid != selected or forward is None or forward.poll() is not None)
                    ):
                        close_forward()
                        forward = subprocess.Popen(
                            [
                                *command,
                                "port-forward",
                                "pod/" + pod["metadata"]["name"],
                                f"{args.local_port}:{args.target_port}",
                                f"--address={args.local_address}",
                            ],
                            stdout=output,
                            stderr=output,
                        )
                        selected = uid
                stopped.wait(2)
        finally:
            close_forward()


if __name__ == "__main__":
    main()
