"""Minimal edge image process, mounted local credential/key files only."""

import argparse
import hashlib
import importlib
import importlib.util
import json
import os
import platform
import resource
import ssl
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path


def private_bytes(path):
    value = Path(path)
    if value.stat().st_mode & 0o077:
        raise ValueError("edge private file permissions rejected")
    return value.read_bytes()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("role", choices=["agent", "provider", "probe"])
    parser.add_argument("configuration", nargs="?")
    args = parser.parse_args()
    # No inherited central client setting survives into the local edge runtime.
    for key in list(os.environ):
        if key.startswith(
            (
                "AWS_",
                "PG",
                "POSTGRES_",
                "KAFKA_",
                "FYRALIS_TEST_",
                "FYRALIS_DATABASE_",
                "FYRALIS_AUTHORITY_DATABASE_",
                "FYRALIS_ERP_DOCKER_",
                "FYRALIS_ERP_KAFKA_",
                "FYRALIS_ERP_S3_",
            )
        ):
            del os.environ[key]
    if args.role == "probe":
        importlib.import_module("fyralis.connectors.erp_synthetic.edge")
        denied = {
            name: importlib.util.find_spec(name) is None
            for name in ("psycopg", "boto3", "confluent_kafka")
        }
        assert all(denied.values())
        assert not any(name in sys.modules for name in denied)
        assert not any(
            key.startswith(
                (
                    "AWS_",
                    "PG",
                    "POSTGRES_",
                    "KAFKA_",
                    "FYRALIS_TEST_",
                    "FYRALIS_DATABASE_",
                    "FYRALIS_AUTHORITY_DATABASE_",
                    "FYRALIS_ERP_DOCKER_",
                    "FYRALIS_ERP_S3_",
                    "FYRALIS_ERP_KAFKA_",
                )
            )
            for key in os.environ
        )
        print(
            json.dumps(
                {
                    "runtime": platform.python_version(),
                    "entrypoint_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                    "central_dependencies_absent": denied,
                    "central_environment_absent": True,
                    "source_hashes": json.loads(Path("/app/source-hashes.json").read_text()),
                },
                sort_keys=True,
            )
        )
        return
    config = json.loads(Path(args.configuration).read_text())
    if args.role == "provider":
        from fyralis.connectors.erp_synthetic.synthetic import SyntheticCorpus, SyntheticErpService

        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(config["certificate"], config["private_key"])
        with SyntheticErpService(
            SyntheticCorpus(Path(config["manifest"])),
            bind_host="0.0.0.0",
            port=8080,
            ssl_context=context,
            initial_concurrency=config["initial_concurrency"],
        ) as service:
            while True:
                if "health_receipt" in config:
                    Path(config["health_receipt"]).write_text(json.dumps(service.health()))
                time.sleep(0.05)
    else:
        from fyralis.connectors.erp_synthetic.edge import (
            EdgeGatewayRejected,
            EdgeProviderConfiguration,
            EdgeTransportUnavailable,
            ErpEdgeAgent,
            ErpGatewayClient,
        )
        from fyralis.connectors.erp_synthetic.spool import EncryptedErpSpool

        gateway = ErpGatewayClient(
            config["gateway"],
            ca=config["ca"],
            certificate=config["certificate"],
            private_key=config["private_key"],
        )
        context = ssl.create_default_context(cafile=config["ca"])
        spool = EncryptedErpSpool(Path(config["spool"]), private_bytes(config["spool_key"]))
        try:
            agent = ErpEdgeAgent(
                config["company_id"],
                gateway,
                spool,
                {
                    config["configuration_reference"]: EdgeProviderConfiguration(
                        config["provider"],
                        lambda: private_bytes(config["provider_credential"]).decode().strip(),
                        context,
                    )
                },
            )
            resources = list(config["resources"])
            limit = config["max_pages"]
            workers = config["workers"]
            if (
                not 1 <= len(resources) <= 8
                or len(set(resources)) != len(resources)
                or type(limit) is not int
                or not 1 <= limit <= 64
                or type(workers) is not int
                or not 1 <= workers <= 2
            ):
                raise ValueError("edge operation bounds rejected")
            allowed = {kind for kind in ("parties", "products", "invoices", "inventory_movements")}
            allowed |= {
                f"{kind}:{lane}" for kind in tuple(allowed) for lane in ("live", "backfill")
            }
            if not set(resources) <= allowed:
                raise ValueError("edge resource catalog rejected")
            startup_pending = spool.pending()
            pending = [a.resource_id for a, _ in startup_pending]
            upload_only = {
                a.resource_id for a, completion in startup_pending if completion is not None
            }
            if not set(pending) <= set(resources):
                raise ValueError("pending spool resource is outside approved operation")
            resources = list(dict.fromkeys(pending + resources))
            queue = list(resources)
            lock = threading.RLock()
            fresh_dispatches = 0
            stopped = threading.Event()
            slots = threading.Semaphore(limit)
            counts = {resource: 0 for resource in resources}
            errors = []
            deadline = time.monotonic() + 120
            max_group = 4 if config["configuration_reference"].endswith("/capacity") else 5
            events = 0

            def event(kind, resource_id):
                nonlocal events
                if "events_file" not in config:
                    return
                with lock:
                    if events >= 1024:
                        raise ValueError("edge proof event bound reached")
                    events += 1
                    record = {
                        "event": kind,
                        "resource_id": resource_id,
                        "monotonic": time.monotonic(),
                        "process_peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                        "spool": spool.health(),
                    }
                    with Path(config["events_file"]).open("a") as stream:
                        stream.write(json.dumps(record, sort_keys=True) + "\n")
                        stream.flush()

            def work():
                nonlocal fresh_dispatches
                local_agent = ErpEdgeAgent(
                    agent.company_id, agent.gateway, agent.spool, agent.configurations
                )
                while not stopped.is_set():
                    if time.monotonic() >= deadline:
                        raise ValueError("bounded edge operation deadline elapsed")
                    if not slots.acquire(blocking=False):
                        return
                    with lock:
                        if not queue:
                            slots.release()
                            return
                        lane = ":backfill" if fresh_dispatches % 13 == 12 else ":live"
                        selected = next(
                            (
                                index
                                for index, resource in enumerate(queue)
                                if resource.endswith(lane)
                            ),
                            0,
                        )
                        resource_id = queue.pop(selected)
                        if resource_id in upload_only:
                            upload_only.remove(resource_id)
                        else:
                            fresh_dispatches += 1
                    local_agent.after_stage = lambda stage, resource=resource_id: event(
                        stage, resource
                    )
                    acknowledged = False
                    try:
                        event("job_started", resource_id)
                        while True:
                            try:
                                acknowledgement = local_agent.process_one(resource_id=resource_id)
                                break
                            except EdgeTransportUnavailable:
                                event("transport_deferred", resource_id)
                                if time.monotonic() >= deadline:
                                    raise
                                time.sleep(1)
                        acknowledged = True
                        with lock:
                            counts[resource_id] += 1
                            if counts[resource_id] > max_group:
                                raise ValueError("edge per-resource page bound reached")
                            print(
                                json.dumps(acknowledgement.model_dump(mode="json"), sort_keys=True),
                                flush=True,
                            )
                        if not acknowledgement.cycle_complete:
                            with lock:
                                queue.append(resource_id)
                    except EdgeGatewayRejected as rejection:
                        if rejection.condition == "not_eligible":
                            with lock:
                                queue.append(resource_id)
                            time.sleep(1)
                        elif rejection.condition != "resource_complete":
                            raise
                    finally:
                        if not acknowledged:
                            slots.release()

            def guarded_work():
                try:
                    work()
                except Exception as error:
                    with lock:
                        errors.append(error)
                    stopped.set()

            with ThreadPoolExecutor(max_workers=workers) as pool:
                futures = [pool.submit(guarded_work) for _ in range(workers)]
                for future in futures:
                    future.result()
            if errors:
                raise errors[0]
        finally:
            spool.close()


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        import traceback

        print(
            json.dumps(
                {
                    "condition": "edge_action_required",
                    "error_type": type(error).__name__,
                    "gateway_condition": getattr(error, "condition", None),
                    "frames": [
                        {"file": Path(f.filename).name, "line": f.lineno}
                        for f in traceback.extract_tb(error.__traceback__)
                    ],
                }
            ),
            flush=True,
        )
        raise SystemExit(1) from None
