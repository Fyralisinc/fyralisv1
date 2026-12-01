"""Own the awake assertion in the long-lived trial process, never a setup command."""

import json
import os
import subprocess
import threading
import time
from datetime import UTC, datetime
from pathlib import Path

from fyralis.foundation import PursuitDispatchDenied


class AwakeTrialHost:
    def __init__(self, receipt: Path):
        self.receipt = Path(receipt)
        self.process = None
        self.lock = threading.RLock()
        self.state = {"status": "new", "host_pid": os.getpid(), "failure": None}

    def _save(self):
        self.receipt.parent.mkdir(parents=True, exist_ok=True)
        pending = self.receipt.with_suffix(".pending")
        pending.write_text(json.dumps(self.state, indent=2) + "\n")
        pending.replace(self.receipt)

    def _deny(self, category, message):
        if self.state["failure"] is None:
            self.state["failure"] = {
                "category": category,
                "type": "PursuitDispatchDenied",
                "message": message,
                "error_code": "pursuit_stopped",
                "observed_at": datetime.now(UTC).isoformat(),
            }
        self._save()
        raise PursuitDispatchDenied(message, reason="stopped")

    def _check(self, *, starting=False):
        if self.process is None or self.process.poll() is not None:
            self._deny("owned_awake_helper_stopped", "The trial's owned awake helper stopped")
        assertions = self._probe("assertions")
        if f"pid {self.process.pid}(caffeinate)" not in assertions:
            if starting:
                return False
            self._deny(
                "owned_awake_assertion_missing", "The trial's owned awake assertion is missing"
            )
        self.state["last_checked_at"] = datetime.now(UTC).isoformat()
        self._save()
        return True

    def _probe(self, kind):
        try:
            return subprocess.run(
                ["pmset", "-g", kind], check=True, capture_output=True, text=True
            ).stdout
        except (OSError, subprocess.CalledProcessError) as error:
            self._deny(
                "host_probe_failed", f"Cannot inspect trial host {kind}: {type(error).__name__}"
            )

    def __enter__(self):
        with self.lock:
            if self.state["status"] != "new":
                self._deny("host_already_used", "A closed trial host cannot be reopened")
            try:
                self.process = subprocess.Popen(
                    ["/usr/bin/caffeinate", "-ims", "-w", str(os.getpid())],
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                self.state.update(
                    helper_pid=self.process.pid, started_at=datetime.now(UTC).isoformat()
                )
                # Registration is asynchronous; only startup gets a bounded local wait.
                for _ in range(20):
                    if self._check(starting=True):
                        self.state["status"] = "active"
                        self._save()
                        return self
                    time.sleep(0.05)
                self._deny(
                    "owned_awake_assertion_missing", "The owned awake assertion did not register"
                )
            except OSError as error:
                try:
                    self._deny(
                        "awake_helper_start_failed",
                        f"Cannot start the owned awake helper: {type(error).__name__}",
                    )
                finally:
                    self.close()
            except BaseException:
                self.close()
                raise

    def require(self):
        with self.lock:
            if self.state["status"] != "active":
                self._deny("host_not_active", "The trial host is not active")
            self._check()

    def close(self):
        with self.lock:
            if self.process is not None and self.process.poll() is None:
                self.process.terminate()
                self.process.wait(timeout=2)
            self.state["status"] = "closed"
            self.state["closed_at"] = datetime.now(UTC).isoformat()
            self._save()

    def __exit__(self, *error):
        self.close()
