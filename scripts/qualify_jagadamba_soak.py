#!/usr/bin/env python3
"""Qualify private Jagadamba staging using only synthetic data."""

import argparse
import importlib
import os
import signal
import socket
import sys
from pathlib import Path


def refuse_external_network(event, payload):
    if event == "socket.connect":
        endpoint = payload[1]
        if isinstance(endpoint, tuple) and endpoint[0] not in {"127.0.0.1", "::1"}:
            raise PermissionError("Synthetic Jagadamba staging uses loopback services only")
    if event == "subprocess.Popen" and Path(payload[0]).name not in {
        "openssl",
        "pg_dump",
        "pg_restore",
    }:
        raise PermissionError("Unexpected child process during synthetic staging")


def stop_cleanly(_signal, _frame):
    raise KeyboardInterrupt("Synthetic staging stop requested")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("release", type=Path, help="Sealed, archive-expanded Jagadamba release")
    parser.add_argument("output", type=Path, help="New durable directory for status and evidence")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument(
        "--smoke",
        action="store_true",
        help="Run an invoice-only HTTPS and recovery check without starting the soak clock",
    )
    modes.add_argument(
        "--preflight",
        action="store_true",
        help="Check the full workload once without running the simulated schedule",
    )
    modes.add_argument(
        "--real-time",
        action="store_true",
        help="Run for 72 actual hours instead of the default accelerated simulation",
    )
    args = parser.parse_args()
    release = args.release.resolve()
    source = Path(__file__).resolve().parents[1]
    package = importlib.import_module("fyralis")
    if release == source or Path(package.__file__).resolve() != release / "src/fyralis/__init__.py":
        parser.error("Use the installed source and dependencies of the selected release")
    # subprocess and psycopg C transports also receive local-only configuration.
    for name in ("PGHOST", "PGHOSTADDR", "PGSERVICE", "PGSERVICEFILE", "PGPORT", "PGUSER"):
        os.environ.pop(name, None)
    os.umask(0o077)
    sys.path.insert(0, str(release))
    sys.path.insert(1, str(source))
    sys.addaudithook(refuse_external_network)
    signal.signal(signal.SIGTERM, stop_cleanly)
    from tests.support.jagadamba_soak_workload import run_soak

    result = run_soak(
        release,
        args.output.resolve(),
        smoke=args.smoke,
        preflight=args.preflight,
        simulate=not (args.smoke or args.preflight or args.real_time),
    )
    print(f"{result['status']} on {socket.gethostname()} ({result['elapsed_seconds']:.1f}s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
