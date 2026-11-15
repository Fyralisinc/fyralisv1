"""Keep the qualification-only localhost forward bound to the current ready UI pod."""

import argparse
import json
import signal
import subprocess
from threading import Event


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kubectl", required=True)
    parser.add_argument("--kubeconfig", required=True)
    parser.add_argument("--log", required=True)
    args = parser.parse_args()
    stopped = Event()
    for kind in (signal.SIGTERM, signal.SIGINT):
        signal.signal(kind, lambda *_: stopped.set())
    command = [args.kubectl, "--kubeconfig", args.kubeconfig, "-n", "local-qualification"]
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
                    [*command, "get", "pods", "-l", "app=collaboration-onboarding", "-o", "json"],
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
                    if uid and (uid != selected or forward is None or forward.poll() is not None):
                        close_forward()
                        forward = subprocess.Popen(
                            [
                                *command,
                                "port-forward",
                                "pod/" + pod["metadata"]["name"],
                                "8790:8443",
                                "--address=127.0.0.1",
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
