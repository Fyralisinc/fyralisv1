"""Measure a provider-free Jagadamba qualification on one sealed release."""

from __future__ import annotations

import hashlib
import json
import math
import os
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from pathlib import Path

FULL_SOAK_SECONDS = 72 * 60 * 60
PROBE_SECONDS = 60
REFRESH_SECONDS = 300
BACKUP_SECONDS = 600
LIMITS = {"overview": 2, "query": 3, "ask": 60}


class SimulatedSoakClock:
    interval_seconds = 6 * 60 * 60
    backup_interval_seconds = 24 * 60 * 60

    def __init__(self, start: datetime):
        self.start = start
        self.elapsed_seconds = 0

    def now(self) -> datetime:
        return self.start + timedelta(seconds=self.elapsed_seconds)

    def advance(self) -> None:
        self.elapsed_seconds += self.interval_seconds

    def receipt(self, samples: dict, actual_elapsed_seconds: float) -> dict:
        expected_rounds = 1 + FULL_SOAK_SECONDS // self.interval_seconds
        return {
            **samples,
            "elapsed_seconds": actual_elapsed_seconds,
            "simulated_elapsed_seconds": samples["elapsed_seconds"],
            "simulation_complete": (
                samples["complete"]
                and samples["rounds"] == expected_rounds
                and samples["refresh_count"] == expected_rounds
            ),
            "complete": False,
        }


class SoakJournal:
    """Flush each hashed entry before accepting a new observation."""

    def __init__(self, path: Path):
        self.path = path
        self.sequence = 0
        self.previous: str | None = None

    def __enter__(self):
        self.file = self.path.open("x", encoding="utf-8")
        return self

    def __exit__(self, *_):
        self.file.close()

    def write(self, event: str, data: dict) -> str:
        entry = {
            "sequence": self.sequence + 1,
            "at": datetime.now(UTC).isoformat(),
            "previous_sha256": self.previous,
            "event": event,
            "data": data,
        }
        digest = hashlib.sha256(_json(entry).encode()).hexdigest()
        self.file.write(_json({**entry, "sha256": digest}) + "\n")
        self.file.flush()
        os.fsync(self.file.fileno())
        self.sequence += 1
        self.previous = digest
        return digest


def _json(value) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def verify_journal(path: Path) -> tuple[dict, ...]:
    previous = None
    verified = []
    for line in path.read_bytes().splitlines(keepends=True):
        if not line.endswith(b"\n"):
            # A running writer may be appending the next observation.
            break
        entry = json.loads(line)
        digest = entry.pop("sha256")
        if (
            entry["sequence"] != len(verified) + 1
            or entry["previous_sha256"] != previous
            or hashlib.sha256(_json(entry).encode()).hexdigest() != digest
        ):
            raise ValueError("The soak journal no longer matches its observation chain")
        previous = digest
        verified.append({**entry, "sha256": digest})
    return tuple(verified)


def write_status(path: Path, status: dict) -> None:
    part = path.with_suffix(".part")
    with part.open("w", encoding="utf-8") as handle:
        handle.write(json.dumps(status, indent=2, sort_keys=True, allow_nan=False) + "\n")
        handle.flush()
        os.fsync(handle.fileno())
    part.replace(path)


class SoakSamples:
    def __init__(self, wall: datetime, elapsed: float, cadence: int):
        self.wall, self.elapsed, self.cadence = wall, elapsed, cadence
        self.last_wall, self.last_elapsed = wall, elapsed
        self.rounds = 0
        self.gaps = 0
        self.latencies: dict[str, list[float]] = defaultdict(list)
        self.refresh: list[float] = []

    def _gap(self, wall: datetime, elapsed: float) -> bool:
        # A wall-clock jump or suspended host cannot create healthy qualifying time.
        minimum = min((wall - self.last_wall).total_seconds(), elapsed - self.last_elapsed)
        maximum = max((wall - self.last_wall).total_seconds(), elapsed - self.last_elapsed)
        return minimum < 0 or maximum > 2 * self.cadence

    def round(self, wall: datetime, elapsed: float, durations: dict[str, list[float]]) -> None:
        self.gaps += self._gap(wall, elapsed)
        self.last_wall, self.last_elapsed = wall, elapsed
        self.rounds += 1
        for operation, times in durations.items():
            self.latencies[operation].extend(times)

    def observe_refresh(self, seconds: float) -> None:
        self.refresh.append(seconds)

    def verdict(self, wall: datetime, elapsed: float) -> dict:
        elapsed_seconds = min((wall - self.wall).total_seconds(), elapsed - self.elapsed)
        p95 = {
            name: sorted(times)[math.ceil(0.95 * len(times)) - 1]
            for name, times in sorted(self.latencies.items())
            if times
        }
        gaps = self.gaps + self._gap(wall, elapsed)
        refresh_max = max(self.refresh, default=None)
        thresholds_passed = (
            all(name in p95 and p95[name] < limit for name, limit in LIMITS.items())
            and refresh_max is not None
            and refresh_max <= REFRESH_SECONDS
        )
        return {
            "elapsed_seconds": max(0, elapsed_seconds),
            "rounds": self.rounds,
            "cadence_gaps": gaps,
            "p95_seconds": p95,
            "sample_counts": {name: len(times) for name, times in self.latencies.items()},
            "refresh_count": len(self.refresh),
            "max_refresh_seconds": refresh_max,
            "thresholds_passed": thresholds_passed,
            "complete": elapsed_seconds >= FULL_SOAK_SECONDS and gaps == 0 and thresholds_passed,
        }
