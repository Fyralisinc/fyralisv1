"""Drive an isolated headless Chrome through packaged pilot controls and record observed results."""

import json
import os
from pathlib import Path
import subprocess
import time


class PilotBrowser:
    def __init__(self, directory: Path, config: dict):
        self.directory = Path(directory)
        self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.requests = self.directory / "requests"
        self.results = self.directory / "results"
        self.requests.mkdir(exist_ok=True)
        self.results.mkdir(exist_ok=True)
        if tuple(self.requests.iterdir()) or tuple(self.results.iterdir()):
            raise ValueError("Use a fresh receipt directory for each browser run")
        (self.directory / "config.json").write_text(json.dumps(config, indent=2) + "\n")
        environment = os.environ.copy()
        self.log = (self.directory / "browser.log").open("w")
        self.process = subprocess.Popen(
            ["node", str(Path(__file__).with_name("browser.mjs")), str(self.directory)],
            env=environment,
            stdout=self.log,
            stderr=subprocess.STDOUT,
        )
        self.counter = 0
        self._shutdown_role = config.get("roles", ["operator"])[0]
        self._wait(self.results / "ready.json", 30)

    def _wait(self, path: Path, seconds: float) -> dict:
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            if path.is_file():
                return json.loads(path.read_text())
            if self.process.poll() is not None:
                raise RuntimeError(f"Browser exited before {path.name}. See {self.log.name}")
            time.sleep(0.1)
        raise TimeoutError(f"Browser timed out at {path}. See {self.log.name}")

    def perform(self, name: str, steps: list[dict], *, role="operator", timeout=60, **checks):
        self.counter += 1
        file = f"{self.counter:03d}-{name}.json"
        if not name or not all(char.islower() or char.isdecimal() or char == "-" for char in name):
            raise ValueError("Phase names must be lowercase letters, numbers or hyphens")
        request = self.requests / file
        part = request.with_suffix(".part")
        part.write_text(json.dumps({"role": role, "steps": steps, **checks}, indent=2) + "\n")
        part.replace(request)
        observation = self._wait(self.results / file, timeout)
        if not observation["ok"]:
            raise AssertionError(
                f"{request.name}: {observation['error']}. See {self.results / file}"
            )
        return observation

    def close(self):
        try:
            if self.process.poll() is None:
                self.perform("finish", [], role=self._shutdown_role, stop=True, timeout=12)
                try:
                    self.process.wait(timeout=20)
                except subprocess.TimeoutExpired:
                    self.process.terminate()
        finally:
            if self.process.poll() is None:
                self.process.terminate()
                self.process.wait(timeout=6)
            self.log.close()
